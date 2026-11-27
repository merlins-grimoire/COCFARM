"""Use the effective Android display without rewriting an already correct override."""
from types import SimpleNamespace

import pytest

from farmbot import display
from farmbot.bot import Bot
from farmbot.config import Config
from farmbot.device import DeviceError


class DisplayDevice:
    def __init__(self, size, density='Physical density: 240'):
        self.size, self.density = size, density
        self.calls, self.stopped = [], []

    def shell(self, *args):
        self.calls.append(args)
        if len(args) == 2:
            return self.size if args[1] == 'size' else self.density
        return ''

    def stop_app(self, package):
        self.stopped.append(package)


@pytest.mark.parametrize('size', [
    'Physical size: 860x672',
    'Physical size: 1032x672\nOverride size: 860x672',
    'Physical size: 1032x672\nOverride size: 672x860',
    'Physical size: 860x672\nOverride size: 860x672',
])
@pytest.mark.parametrize('fix', [False, True])
def test_correct_effective_size_is_silent_and_read_only(size, fix):
    device = DisplayDevice(size)
    assert display.check(device, fix=fix) == []
    assert device.calls == [('wm', 'size'), ('wm', 'density')]


@pytest.mark.parametrize('size,command', [
    ('Physical size: 1032x672', ('wm', 'size', '860x672')),
    ('Physical size: 860x672\nOverride size: 1280x720', ('wm', 'size', 'reset')),
    ('Physical size: 1032x672\nOverride size: 1280x720', ('wm', 'size', '860x672')),
    ('Physical size: 1032x672\nOverride size: 1032x672', ('wm', 'size', '860x672')),
])
def test_real_size_mismatch_keeps_existing_single_correction(size, command):
    device = DisplayDevice(size)
    assert len(display.check(device, fix=True)) == 1
    assert device.calls == [('wm', 'size'), ('wm', 'density'), command]


def test_correct_override_with_wrong_density_only_corrects_density():
    device = DisplayDevice('Physical size: 1032x672\nOverride size: 860x672',
                           'Physical density: 240\nOverride density: 320')
    assert len(display.check(device, fix=True)) == 1
    assert device.calls == [('wm', 'size'), ('wm', 'density'), ('wm', 'density', 'reset')]


def test_manual_mismatch_warns_without_writing():
    device = DisplayDevice('Physical size: 1032x672\nOverride size: 1280x720')
    assert len(display.check(device, fix=False)) == 1
    assert device.calls == [('wm', 'size'), ('wm', 'density')]


@pytest.mark.parametrize('output', ['', 'unrecognized output', 'Physical size: unknown'])
def test_unreadable_size_is_left_alone(output):
    device = DisplayDevice(output)
    assert display.check(device, fix=True) == []
    assert device.calls == [('wm', 'size'), ('wm', 'density')]


def test_read_error_is_left_alone():
    def failed(*args):
        raise DeviceError('synthetic display read failure')
    assert display.check(SimpleNamespace(shell=failed), fix=True) == []


def test_correct_override_does_not_close_game_in_bot_display_check():
    device = DisplayDevice('Physical size: 1032x672\nOverride size: 860x672')
    config = Config()
    config.device.mode = 'bluestacks'
    screen = object()
    probe = SimpleNamespace(config=config, game=SimpleNamespace(device=device, screen=screen),
                            _wait_for_android=lambda: None)
    Bot._check_display(probe)
    assert device.stopped == []
    assert probe.game.screen is screen
    assert device.calls == [('wm', 'size'), ('wm', 'density')]
