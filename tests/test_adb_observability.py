"""Passive transport/readiness observations must not change device behavior."""
import logging
import socket
import struct
from types import SimpleNamespace

import pytest

from farmbot import device
from farmbot.bot import Bot
from farmbot.device import DeviceError


class Replies:
    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def sendall(self, data):
        self.sent.append(data[4:].decode())

    def recv(self, size):
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        if len(item) > size:
            self.replies.insert(0, item[size:])
        return item[:size]


@pytest.mark.parametrize('v2,replies,phase,retained,requests', [
    (False, [socket.timeout()], 'transport-request', 0, 1),
    (False, [b'OKAY', socket.timeout()], 'service-request', 0, 2),
    (False, [b'OKAY', b'OKAY', b'abcd', socket.timeout()], 'raw-stream', 4, 2),
    (True, [b'OKAY', b'OKAY', struct.pack('<BI', 1, 3), b'abc', socket.timeout()], 'v2-header', 3, 2),
    # The partial packet is not retained as output: never report this as all wire bytes.
    (True, [b'OKAY', b'OKAY', struct.pack('<BI', 1, 5), b'ab', socket.timeout()], 'v2-payload', 0, 2),
])
def test_timeout_observes_exact_phase_and_retained_output_without_retry(
        monkeypatch, caplog, v2, replies, phase, retained, requests):
    sock = Replies(replies)
    monkeypatch.setattr(device.socket, 'create_connection', lambda *a, **k: sock)
    ticks = iter([10.0, 40.0])
    monkeypatch.setattr(device, 'time', SimpleNamespace(monotonic=lambda: next(ticks)))
    service = 'shell,v2,raw:echo SYNTHETIC_SECRET' if v2 else 'exec:screencap'
    with caplog.at_level(logging.INFO), pytest.raises(DeviceError, match='adb timed out:'):
        device._server_call(15037, 'TestSerial', service, v2=v2)
    messages = [r.getMessage() for r in caplog.records if r.name == 'farmbot.device']
    assert len(messages) == 1
    assert f'phase={phase}' in messages[0]
    assert f'retained_output_bytes={retained}' in messages[0]
    assert 'elapsed=30.000' in messages[0]
    assert 'SYNTHETIC_SECRET' not in messages[0] and 'abcd' not in messages[0]
    assert sock.sent == ['host:transport:TestSerial', service][:requests]
    assert sock.closed and sock.replies == []


def test_successful_raw_stream_keeps_bytes_and_sends_no_extra_command(monkeypatch, caplog):
    sock = Replies([b'OKAY', b'OKAY', b'abc', b'def', b''])
    monkeypatch.setattr(device.socket, 'create_connection', lambda *a, **k: sock)
    with caplog.at_level(logging.INFO):
        assert device._server_call(15037, 'TestSerial', 'exec:screencap') == b'abcdef'
    assert sock.sent == ['host:transport:TestSerial', 'exec:screencap']
    assert not caplog.records and sock.closed


def test_shell_eof_observes_missing_exit_without_reclassifying_result(monkeypatch, caplog):
    sock = Replies([b'OKAY', b'OKAY', struct.pack('<BI', 1, 3), b'abc', b''])
    monkeypatch.setattr(device.socket, 'create_connection', lambda *a, **k: sock)
    with caplog.at_level(logging.INFO):
        assert device._server_call(15037, 'TestSerial', 'shell,v2,raw:echo test', v2=True) == b'abc'
    assert any('exit_status=absent' in r.getMessage() and 'retained_output_bytes=3' in r.getMessage()
               for r in caplog.records)
    assert sock.sent == ['host:transport:TestSerial', 'shell,v2,raw:echo test']


@pytest.mark.parametrize('code', [0, 252])
def test_shell_exit_code_and_output_are_unchanged(monkeypatch, code):
    sock = Replies([b'OKAY', b'OKAY', struct.pack('<BI', 1, 3), b'abc',
                    struct.pack('<BI', 3, 1), bytes([code])])
    monkeypatch.setattr(device.socket, 'create_connection', lambda *a, **k: sock)
    if code:
        with pytest.raises(DeviceError, match=r'adb failed \(252\)'):
            device._server_call(15037, 'TestSerial', 'shell,v2,raw:echo test', v2=True)
    else:
        assert device._server_call(15037, 'TestSerial', 'shell,v2,raw:echo test', v2=True) == b'abc'
    assert sock.sent == ['host:transport:TestSerial', 'shell,v2,raw:echo test']


def test_offline_reply_metadata_identifies_transport_failure_without_retry(monkeypatch, caplog):
    sock = Replies([b'FAIL', b'000e', b'device offline'])
    monkeypatch.setattr(device.socket, 'create_connection', lambda *a, **k: sock)
    with caplog.at_level(logging.INFO), pytest.raises(DeviceError, match='adb failed: device offline'):
        device._server_call(15037, 'TestSerial', 'exec:screencap')
    assert sock.sent == ['host:transport:TestSerial']
    assert any('ADB failure metadata:' in r.getMessage() and 'phase=transport-request' in r.getMessage()
               and 'retained_output_bytes=0' in r.getMessage() for r in caplog.records)


def test_nonzero_shell_exit_metadata_preserves_remote_status(monkeypatch, caplog):
    sock = Replies([b'OKAY', b'OKAY', struct.pack('<BI', 3, 1), b'\xfc'])
    monkeypatch.setattr(device.socket, 'create_connection', lambda *a, **k: sock)
    with caplog.at_level(logging.INFO), pytest.raises(DeviceError, match=r'adb failed \(252\)'):
        device._server_call(15037, 'TestSerial', 'shell,v2,raw:echo test', v2=True)
    assert any('phase=v2-exit' in r.getMessage() and 'remote_exit=252' in r.getMessage()
               for r in caplog.records)


class Readiness:
    def __init__(self, boot='1', uptime='25.0 0.0', error_phase=None):
        self.boot, self.uptime, self.error_phase = boot, uptime, error_phase
        self.calls, self.waits, self.elapsed = [], [], 0.0
        self.game = SimpleNamespace(device=self, clock=lambda: self.elapsed, wait=self.wait)

    def shell(self, *args):
        self.calls.append(args)
        if args[0] == self.error_phase:
            raise DeviceError('synthetic offline')
        return self.boot if args[0] == 'getprop' else f'{float(self.uptime.split()[0]) + self.elapsed} 0.0'

    def wait(self, seconds, **kwargs):
        self.waits.append(seconds)
        self.elapsed += seconds

    def status(self, message):
        pass


@pytest.mark.parametrize('uptime,waits', [('25.0 0.0', []), ('9.0 0.0', [11.0])])
def test_readiness_metadata_preserves_existing_settle_wait(caplog, uptime, waits):
    probe = Readiness(uptime=uptime)
    with caplog.at_level(logging.INFO):
        Bot._wait_for_android(probe)
    assert probe.waits == waits
    assert probe.calls == [('getprop', 'sys.boot_completed'), ('cat', '/proc/uptime')] * (2 if waits else 1)
    assert any('Android readiness metadata:' in r.getMessage() and 'boot_completed=1' in r.getMessage()
               for r in caplog.records)


@pytest.mark.parametrize('error_phase', ['getprop', 'cat'])
def test_unknown_readiness_is_observed_without_fallthrough(caplog, error_phase):
    probe = Readiness(error_phase=error_phase)
    with caplog.at_level(logging.INFO), pytest.raises(DeviceError):
        Bot._wait_for_android(probe)
    assert probe.waits == [2] * 45
    assert len(probe.calls) == (45 if error_phase == 'getprop' else 90)
    assert any('outcome=unknown' in r.getMessage() and 'decision=wait' in r.getMessage()
               for r in caplog.records)


def test_boot_deadline_is_observed_and_blocks_startup(caplog):
    probe = Readiness(boot='0', uptime='100.0 0.0')
    with caplog.at_level(logging.INFO), pytest.raises(DeviceError):
        Bot._wait_for_android(probe)
    assert probe.waits == [2] * 45
    assert probe.calls == [('getprop', 'sys.boot_completed')] * 45
    assert any('boot_completed=not-1' in r.getMessage() and 'decision=wait' in r.getMessage()
               for r in caplog.records)
