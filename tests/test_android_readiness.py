"""Readiness is positive, bounded and precedes normal startup operations."""
from types import SimpleNamespace

import pytest

from farmbot import bot, display
from farmbot.bot import Bot
from farmbot.config import Config
from farmbot.device import DeviceError
from farmbot.game import Stopped


class Probe:
    _wait_for_android = Bot._wait_for_android
    _check_display = Bot._check_display
    ensure_game_running = Bot.ensure_game_running

    def __init__(self, boot='1', uptime=25.0, failures=0):
        self.boot, self.uptime, self.failures = boot, uptime, failures
        self.trace, self.waits, self.elapsed = [], [], 0.0
        self.config = Config()
        self.game = SimpleNamespace(device=self, clock=lambda: self.elapsed, wait=self.wait, screen=None)
        self.notifier = SimpleNamespace(send=lambda *a: None)

    def shell(self, *args):
        self.trace.append(args[0])
        if args[0] == 'getprop':
            if self.failures:
                self.failures -= 1
                raise DeviceError('synthetic boot transport unknown')
            return self.boot
        return f'{self.uptime + self.elapsed} 0.0' if isinstance(self.uptime, float) else self.uptime

    def wait(self, seconds, **kwargs):
        self.waits.append(seconds)
        self.elapsed += seconds

    def status(self, message):
        pass

    def foreground_package(self):
        self.trace.append('foreground')
        return self.config.device.package


def test_transient_unknown_is_polled_until_positive_boot_and_settled_uptime():
    probe = Probe(uptime=9.0, failures=1)
    Bot._wait_for_android(probe)
    assert probe.waits == [2, 9.0]
    assert probe.trace == ['getprop', 'getprop', 'cat', 'getprop', 'cat']


def test_settle_wait_is_confirmed_before_readiness_returns():
    probe = Probe(uptime=9.0)
    Bot._wait_for_android(probe)
    assert probe.waits == [11.0]
    assert probe.trace == ['getprop', 'cat', 'getprop', 'cat']


@pytest.mark.parametrize('boot,failures', [('0', 0), ('', 0), ('1', 100)])
def test_unverified_boot_cannot_fall_through_at_existing_deadline(monkeypatch, boot, failures):
    monkeypatch.setattr(bot, 'STARTUP_TIMEOUT', 6)
    probe = Probe(boot=boot, failures=failures)
    with pytest.raises(DeviceError):
        Bot._wait_for_android(probe)
    assert probe.waits == [2, 2, 2]
    assert probe.trace == ['getprop'] * 3
    assert probe.elapsed == 6


@pytest.mark.parametrize('uptime', ['', 'not-a-number', 'nan', 'inf', '-1'])
def test_invalid_uptime_never_counts_as_positive_readiness(monkeypatch, uptime):
    monkeypatch.setattr(bot, 'STARTUP_TIMEOUT', 6)
    probe = Probe(uptime=uptime)
    with pytest.raises(DeviceError):
        Bot._wait_for_android(probe)
    assert probe.trace == ['getprop', 'cat'] * 3
    assert probe.waits == [2, 2, 2]


def test_stop_during_readiness_propagates_without_another_probe():
    probe = Probe(boot='0')
    def stop(seconds, **kwargs):
        raise Stopped()
    probe.game.wait = stop
    with pytest.raises(Stopped):
        Bot._wait_for_android(probe)
    assert probe.trace == ['getprop']


def test_readiness_precedes_display_check(monkeypatch):
    probe = Probe()
    monkeypatch.setattr(display, 'check', lambda device, fix: probe.trace.append('display') or [])
    Bot._check_display(probe)
    assert probe.trace == ['getprop', 'cat', 'display']


def test_readiness_precedes_foreground_even_when_game_is_already_open():
    probe = Probe()
    Bot.ensure_game_running(probe)
    assert probe.trace == ['getprop', 'cat', 'foreground']


@pytest.mark.parametrize('operation', ['display', 'foreground'])
def test_unknown_readiness_blocks_display_and_foreground(monkeypatch, operation):
    monkeypatch.setattr(bot, 'STARTUP_TIMEOUT', 6)
    probe = Probe(failures=100)
    monkeypatch.setattr(display, 'check', lambda device, fix: probe.trace.append('display') or [])
    with pytest.raises(DeviceError):
        (Bot._check_display if operation == 'display' else Bot.ensure_game_running)(probe)
    assert probe.trace == ['getprop'] * 3


def test_replacement_device_is_checked_in_recovery_before_display_and_foreground(monkeypatch):
    original, replacement = Probe(), Probe()
    def failed_game_restart():
        raise DeviceError('synthetic game restart failed')
    original.restart_game = failed_game_restart
    original._reopen_device = lambda: replacement
    monkeypatch.setattr(display, 'check', lambda device, fix: device.trace.append('display') or [])
    Bot.recover(original)
    assert original.game.device is replacement
    assert replacement.trace == ['getprop', 'cat', 'display', 'getprop', 'cat', 'foreground']


def test_window_only_device_without_shell_keeps_existing_path():
    probe = Probe()
    probe.game.device = SimpleNamespace()
    assert Bot._wait_for_android(probe) is None
    assert probe.trace == []
