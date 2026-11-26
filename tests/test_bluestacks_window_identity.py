"""A companion window must not hide a positively identified player window."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from farmbot import bluestacks, claims, ports
from farmbot.config import DeviceConfig
from farmbot.device import DeviceError


@pytest.fixture
def player():
    install = bluestacks.Install(Path('BlueStacks'), Path('data'), True, [
        bluestacks.Instance('Pie64', 'TestInstance', 5555),
        bluestacks.Instance('Pie64_1', 'OtherInstance', 5565)])
    with patch.object(bluestacks, 'find_install', return_value=install), \
            patch.object(ports, 'process_path', return_value=install.player_exe), \
            patch.object(claims, '_started', return_value=100):
        yield install


def test_generic_main_title_uses_unique_same_process_visible_title(player):
    # Removing the fallback recreates the observed generic-main-window failure.
    with patch.object(bluestacks, '_visible_window_titles',
                      return_value=['HD-Player', 'TestInstance'], create=True):
        assert bluestacks.players('123\t\tHD-Player', strict=True) == [(123, 'Pie64')]


@pytest.mark.parametrize('titles', [[], ['HD-Player'], ['Unknown'],
                                   ['TestInstance', 'OtherInstance']])
def test_unidentified_or_ambiguous_visible_titles_remain_unknown(player, titles):
    with patch.object(bluestacks, '_visible_window_titles', return_value=titles, create=True):
        with pytest.raises(DeviceError):
            bluestacks.players('123\t\tHD-Player', strict=True)


@pytest.mark.parametrize('image', [None, Path('Elsewhere/HD-Player.exe')])
def test_fallback_still_requires_installed_executable(player, image):
    with patch.object(bluestacks, '_visible_window_titles', return_value=['TestInstance'], create=True), \
            patch.object(ports, 'process_path', return_value=image):
        with pytest.raises(DeviceError):
            bluestacks.players('123\t\tHD-Player', strict=True)


@pytest.mark.parametrize('started', [(100, 101), (None, None), (100, None)])
def test_fallback_rejects_replaced_or_unreadable_process(player, started):
    with patch.object(bluestacks, '_visible_window_titles', return_value=['TestInstance'], create=True), \
            patch.object(claims, '_started', side_effect=started):
        with pytest.raises(DeviceError):
            bluestacks.players('123\t\tHD-Player', strict=True)


def test_existing_command_line_and_exact_title_do_not_enumerate_windows(player):
    with patch.object(bluestacks, '_visible_window_titles',
                      side_effect=AssertionError('unnecessary fallback'), create=True):
        assert bluestacks.players('123\tHD-Player.exe --instance Pie64', strict=True) == [(123, 'Pie64')]
        assert bluestacks.players('123\t\tTestInstance', strict=True) == [(123, 'Pie64')]


def test_fallback_identity_tracks_replacement_pid(player):
    with patch.object(bluestacks, '_visible_window_titles', return_value=['TestInstance'], create=True), \
            patch.object(bluestacks, '_player_listing', side_effect=[
                '123\t\tHD-Player', '124\t\tHD-Player']):
        first = bluestacks.emulator_identity(DeviceConfig())
        assert first == (123,)
        assert bluestacks.emulator_identity(DeviceConfig()) != first


@pytest.mark.parametrize('same_pid', [True, False, 'replaced-window', 'growing-title'])
def test_native_enumerator_requires_same_pid_and_visible_window(player, same_pid):
    import ctypes
    from ctypes import wintypes

    windows = {1: (123, 'HD-Player', True),
               2: (123 if same_pid else 456, 'TestInstance', True),
               3: (123, 'OtherInstance', False)}

    def enumerate_windows(callback, data):
        for hwnd in windows:
            callback(hwnd, data)
        return True

    seen = {}

    def owner(hwnd, pointer):
        seen[hwnd] = seen.get(hwnd, 0) + 1
        pid = 456 if hwnd == 2 and same_pid == 'replaced-window' and seen[hwnd] > 1 else windows[hwnd][0]
        ctypes.cast(pointer, ctypes.POINTER(wintypes.DWORD)).contents.value = pid
        return 1

    def text(hwnd, buffer, size):
        buffer.value = windows[hwnd][1]
        return len(buffer.value)

    lengths = {}

    def length(hwnd):
        lengths[hwnd] = lengths.get(hwnd, 0) + 1
        return len(windows[hwnd][1]) + (10 if hwnd == 2 and same_pid == 'growing-title'
                                      and lengths[hwnd] > 1 else 0)

    native = SimpleNamespace(EnumWindows=enumerate_windows, GetWindowThreadProcessId=owner,
                             IsWindowVisible=lambda h: windows[h][2],
                             GetWindowTextLengthW=length, GetWindowTextW=text)
    with patch.object(ctypes, 'WinDLL', return_value=native):
        if same_pid is True:
            assert bluestacks.players('123\t\tHD-Player', strict=True) == [(123, 'Pie64')]
        else:
            with pytest.raises(DeviceError):
                bluestacks.players('123\t\tHD-Player', strict=True)


def test_failed_native_window_query_is_not_absence(player):
    import ctypes

    native = SimpleNamespace(**{name: (lambda *args: 0) for name in (
        'EnumWindows', 'IsWindowVisible', 'GetWindowThreadProcessId',
        'GetWindowTextLengthW', 'GetWindowTextW')})
    with patch.object(ctypes, 'WinDLL', return_value=native), pytest.raises(DeviceError):
        bluestacks.players('123\t\tHD-Player', strict=True)
