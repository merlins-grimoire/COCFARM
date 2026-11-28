from unittest.mock import Mock
import random

import pytest

from farmbot import bot as module
from farmbot.config import Config
from farmbot.game import T
from farmbot.tasks.search import Loot


class SavedSequence:
    """Synthetic screen transitions; no device or game input implementation."""
    def __init__(self, phase='home'):
        self.phase, self.elapsed = phase, 0.0
        self.rng = random.Random(0)
        self.ledger = Mock(village='home')
        self.device = None
        self.note = Mock()
        self.refreshes = 0

    def clock(self):
        return self.elapsed

    def wait(self, seconds, **kwargs):
        self.elapsed += seconds
        if self.phase == 'loading' and self.elapsed >= 2:
            self.phase = 'chest'

    def refresh(self):
        self.refreshes += 1

    def uses(self, name):
        return False

    def has(self, name):
        return name in (T.BATTLE, T.STAR_BONUS_CLAIM)

    def find(self, name):
        return ((name == T.BATTLE and self.phase in ('home', 'claim'))
                or (name == T.STAR_BONUS_CLAIM and self.phase == 'claim'))


def make_bot(game):
    cfg = Config()
    cfg.human.enabled = False
    cfg.bot.max_attacks = 1
    cfg.bot.history = ''
    cfg.search.min_own_gold_share = 0
    records = []
    bot = module.Bot(game, cfg, notifier=Mock(), on_attack=records.append)
    return bot, records


def test_last_attack_handles_delayed_claim_chest_before_settling(monkeypatch):
    game = SavedSequence()
    bot, records = make_bot(game)
    for name in ('_check_display', '_log_device', '_tire', 'ensure_game_running', '_mend_pinch',
                 'maintain_village', '_extra', '_deploy_alert', '_progress_update', 'take_break'):
        setattr(bot, name, Mock())
    for name in ('_check_account_first', 'check_account', '_games_building', '_leave_for_upgrades',
                 '_rest_for_town_hall'):
        setattr(bot, name, Mock(return_value=False))
    bot.pause_reason = Mock(return_value=None)
    bot._star_bonus_due = Mock(return_value=object())
    bot._games_note = Mock()
    bot.session_fields = Mock(return_value={})
    before, after = Loot(1000, 1000, 0), Loot(1200, 1300, 0)
    def read():
        game.refresh()
        return before if game.phase == 'home' and game.elapsed == 0 else (
            after if game.phase == 'home' else None)
    bot.read_resources = Mock(side_effect=read)
    monkeypatch.setattr(module.screens, 'settle', Mock(return_value=module.screens.Screen.HOME))
    monkeypatch.setattr(module.language, 'warn_once', Mock())
    monkeypatch.setattr(module.search, 'start_search', Mock(return_value=0))
    monkeypatch.setattr(module.search, 'search', Mock(return_value=Loot(200, 300, 0)))
    def battle(*args, **kwargs):
        game.phase = 'claim'
        bot.pause_event.set()  # normal Pause requested as the sole battle finishes
        return Loot(200, 300, 0)
    attack = Mock(side_effect=battle)
    monkeypatch.setattr(module.attack, 'attack', attack)
    monkeypatch.setattr(module.village, 'clear_popups', Mock(side_effect=lambda game: setattr(game, 'phase', 'loading')))
    monkeypatch.setattr(module.village, 'in_chest_room', lambda game: game.phase == 'chest')
    handler = Mock(side_effect=lambda game: (setattr(game, 'phase', 'home'), 1)[1])
    monkeypatch.setattr(module.village, 'open_event_chests', handler)
    bot.recover = Mock(side_effect=AssertionError('No recovery or input replay'))
    bot.run()  # real run -> real cycle -> real post-claim settlement -> real gain accounting
    assert handler.call_count == attack.call_count == bot.attacks == 1
    assert game.phase == 'home' and bot.pause_event.is_set()
    assert len(records) == 1 and records[0].after == after
    assert records[0].gained == Loot(200, 300, 0)
    assert bot.gained == Loot(200, 300, 0) and bot._pending is None
    assert module.search.start_search.call_count == module.search.search.call_count == 1
    bot.recover.assert_not_called()


@pytest.mark.parametrize('phase', ['unknown', 'chest'])
def test_unclear_home_never_accepts_plausible_balances(monkeypatch, phase):
    game = SavedSequence(phase)
    bot, _ = make_bot(game)
    bot.read_resources = Mock(side_effect=lambda: (game.refresh(), Loot(1234, 5678, 0))[1])
    pending = object()
    bot._pending = pending
    monkeypatch.setattr(module.village, 'in_chest_room', lambda game: game.phase == 'chest')
    handler = Mock(return_value=1)  # count is not proof of Home
    monkeypatch.setattr(module.village, 'open_event_chests', handler)
    assert bot._settled_resources() is None
    assert bot._pending is pending
    assert handler.call_count == (1 if phase == 'chest' else 0)


def test_chest_handler_failure_stays_unsettled_without_recovery(monkeypatch):
    game = SavedSequence('chest')
    bot, _ = make_bot(game)
    bot.read_resources = Mock(side_effect=lambda: (game.refresh(), None)[1])
    monkeypatch.setattr(module.village, 'in_chest_room', lambda game: True)
    handler = Mock(side_effect=RuntimeError('synthetic unavailable reward'))
    monkeypatch.setattr(module.village, 'open_event_chests', handler)
    assert bot._settled_resources() is None
    handler.assert_called_once_with(game)


def test_normal_home_keeps_two_readings_and_no_chest_input(monkeypatch):
    game = SavedSequence()
    bot, _ = make_bot(game)
    amount = Loot(1000, 2000, 0)
    bot.read_resources = Mock(side_effect=lambda: (game.refresh(), amount)[1])
    monkeypatch.setattr(module.village, 'in_chest_room', lambda game: False)
    handler = Mock()
    monkeypatch.setattr(module.village, 'open_event_chests', handler)
    assert bot._settled_resources() == amount
    assert bot.read_resources.call_count == game.refreshes == 2
    handler.assert_not_called()


def test_existing_handler_consuming_poll_budget_leaves_unsettled(monkeypatch):
    game = SavedSequence('chest')
    bot, _ = make_bot(game)
    bot.read_resources = Mock(side_effect=lambda: (game.refresh(), None)[1])
    monkeypatch.setattr(module.village, 'in_chest_room', lambda game: game.phase == 'chest')
    def finish(game):
        game.phase = 'home'
        game.elapsed += module.SETTLED_READ_WAIT
        return 1
    handler = Mock(side_effect=finish)
    monkeypatch.setattr(module.village, 'open_event_chests', handler)
    assert bot._settled_resources() is None
    assert handler.call_count == bot.read_resources.call_count == 1


def test_owner_stop_during_chest_is_not_swallowed(monkeypatch):
    game = SavedSequence('chest')
    bot, _ = make_bot(game)
    bot.read_resources = Mock(side_effect=lambda: (game.refresh(), None)[1])
    monkeypatch.setattr(module.village, 'in_chest_room', lambda game: True)
    monkeypatch.setattr(module.village, 'open_event_chests', Mock(side_effect=module.Stopped()))
    with pytest.raises(module.Stopped):
        bot._settled_resources()
