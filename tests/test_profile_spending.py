"""Profile spending regressions using synthetic state and existing execution paths."""
from collections import Counter
from datetime import datetime
from types import SimpleNamespace

import pytest

from farmbot import bob, townhall, upgradable
from farmbot.bot import Bot
from farmbot.config import BuilderConfig, Config
from farmbot.tasks import build_list, upgrade, village as village_tasks
from farmbot.tasks.search import Loot
from test_rush_execution import profile_world


def test_busy_builder_target_keeps_funding_at_actual_bot_wall_entry(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.builders = 0  # Two builders, one working, one deliberately kept free.
    w.cfg.walls.enabled, w.cfg.walls.only_when_full = True, False
    w.village.builders, w.village.read_on = 2, '2026-11-24'
    monkeypatch.setattr(upgrade, 'free_builders', lambda *a: 1)
    w.game.ledger = SimpleNamespace(begin=lambda *a: None)
    w.game.built_new = 0
    bot = Bot.__new__(Bot)
    bot.config, bot.village, bot.game = w.cfg, w.village, w.game
    bot._account = 'ExampleFarm'
    bot._village_path = lambda account: w.survey.path.with_name('ExampleFarm.village.json')
    bot._now = lambda: datetime.fromtimestamp(w.now)
    bot._on_village, bot._upgrade_report = None, None
    bot._village_tries, bot.session = {}, Counter()
    messages, walls = [], []
    bot.status = messages.append
    bot.full_storages = lambda *a, **k: {'gold', 'elixir'}
    bot._recheck_storages, bot._upgrade_amounts_reached = lambda *a: False, lambda: set()
    bot.read_resources = lambda *a: Loot(1000, 100, 0)
    bot._walls_known, bot._not_yet = None, lambda *a: False
    monkeypatch.setattr(village_tasks, 'upgrade_walls', lambda *a, **k: walls.append(True) or 0)
    bot._upgrades()
    assert walls == []
    assert bot._rush_reserved == {'elixir'}
    assert any('builder' in m.lower() and 'waiting' in m.lower() for m in messages)


def test_busy_gold_target_allows_independent_elixir_lab(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.builders, w.cfg.upgrade.lab = 0, True
    w.cfg.upgrade.research_only = ['Barbarian']
    w.rows.clear()
    w.rows.update({'Clan Castle': [build_list.Row('gold', 200, 0, 100, 10)],
                   'Barbarian': [build_list.Row('elixir', 50, 0, 200, 10)]})
    monkeypatch.setattr(upgrade, 'free_builders', lambda *a: 1)
    monkeypatch.setattr(upgrade, 'tab_free', lambda *a: 1)
    paid = []
    monkeypatch.setattr(upgrade, 'upgrade_row', lambda game, row, lst: paid.append(row.kind) or build_list.UPGRADED)
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: Loot(100, 50 if paid else 100, 0),
                           {'gold', 'elixir'}, total=2, survey=w.survey, village=w.village,
                           now=w.now, report=report) == 1
    assert paid == ['elixir'] and report['reserve'] == {'gold', 'elixir'}


@pytest.mark.parametrize('before,after,expected,inputs', [
    (1000, 999, 0, 1), (1000, 750, 0, 1), (900, 700, 1, 1),
    (None, 800, 0, 0), (150, 0, 0, 0), (1000, None, 0, 1),
])
def test_profile_intent_requires_fresh_exact_payment_evidence(tmp_path, monkeypatch,
                                                             before, after, expected, inputs):
    survey = upgradable.Survey(tmp_path / 'ExampleFarm.upgradable.json', townhall.Village(10), '2026-11-24')
    row = build_list.Row('gold', 200, 0, 100, 10)
    monkeypatch.setattr(upgrade, 'set_filter', lambda *a: True)
    monkeypatch.setattr(upgrade, 'find_row', lambda *a: row)
    events, paid = [], []
    def pay(*args):
        assert survey.pending_action()['price'] == 200
        events.append('pay')
        paid.append(True)
        return build_list.UPGRADED
    monkeypatch.setattr(upgrade, 'upgrade_row', pay)
    def read(*args):
        events.append('read')
        value = after if paid else before
        return None if value is None else Loot(value, 0, 0)
    report = {}
    assert upgrade._profile_payment(SimpleNamespace(), read, {'gold'}, {'gold': 1000}, survey,
                                    report, 'Cannon', row, build_list.HOME, 'buildings') == expected
    assert len(paid) == inputs
    assert events == (['read', 'pay', 'read'] if inputs else ['read'])
    restored = upgradable.Survey(survey.path, survey.village, survey.today)
    assert (restored.pending_action() is None) == bool(expected or not inputs)
    if not expected and inputs:
        cfg = Config()  # Even switching to Existing must not replay this intent.
        assert upgrade.upgrade(SimpleNamespace(), cfg, read, {'gold'}, survey=restored, report={}) == 0
        assert len(paid) == inputs


def test_existing_payment_keeps_legacy_single_read_behavior(monkeypatch):
    row = build_list.Row('gold', 200, 0, 100, 10)
    events = []
    monkeypatch.setattr(upgrade, 'upgrade_row', lambda *a: events.append('pay') or build_list.UPGRADED)
    def read(*args):
        events.append('read')
        return Loot(999, 0, 0)
    assert upgrade._spend(SimpleNamespace(), row, {'gold': 1000}, read, 'Cannon', build_list.HOME) == build_list.UPGRADED
    assert events == ['pay', 'read']


def test_verified_new_placement_uses_shifted_before_and_unshifted_after(tmp_path, monkeypatch):
    survey = upgradable.Survey(tmp_path / 'ExampleFarm.upgradable.json', townhall.Village(10), '2026-11-24')
    row = build_list.Row('gold', 50, 0, 100, 10)
    filters, reads, paid = [], [], []
    monkeypatch.setattr(upgrade, 'set_filter', lambda game, money, kind, *a: filters.append(kind) or True)
    monkeypatch.setattr(upgrade, 'find_row', lambda *a: row)
    monkeypatch.setattr(upgrade, 'upgrade_row', lambda *a: paid.append(True) or build_list.PLACED)
    def read(*args):
        reads.append(args)
        return Loot(250 if paid else 300, 0, 0)
    game, report = SimpleNamespace(built_new=0), {}
    assert upgrade._profile_payment(game, read, {'gold'}, {'gold': 300}, survey, report,
                                    'Gold Mine', row, build_list.BUILDER, 'buildings', new=True) == 1
    assert filters == [build_list.T.FILTER_NEW]
    assert reads == [(build_list.HUD_SHIFT_PX,), ()]
    assert game.built_new == 1 and survey.pending_action() is None and report['refresh']


@pytest.fixture
def builder_rows(tmp_path, monkeypatch):
    cfg = BuilderConfig()
    cfg.upgrade, cfg.upgrade_strategy, cfg.upgrade_builders = True, 'bob', 2
    v = townhall.Village(10, timestamp=1_800_000_000, builder_hall=9,
        builder_levels={bob.BH: 9, bob.CTL: 1, bob.LAB: 9, 4000041: 18,
                        bob.DC: 3, bob.AT: 6, bob.MM: 9, bob.MACHINE: 25, bob.COPTER: 20})
    survey = upgradable.Survey(tmp_path / 'ExampleFarm.upgradable.json', v, '2026-11-24')
    old = build_list.Row('gold', 200, 0, 100, 10)
    new = build_list.Row('gold', 50, 0, 200, 10)
    for name in ['forget_filters', 'open_tab', 'close_all_windows', '_leave']:
        monkeypatch.setattr(upgrade, name, lambda *a, **k: None)
    monkeypatch.setattr(upgrade, '_open_list', lambda *a: True)
    monkeypatch.setattr(upgrade, 'free_builders', lambda *a: 2)
    monkeypatch.setattr(upgrade, '_free_buildings', lambda *a: 0)
    monkeypatch.setattr(upgrade, 'tab_free', lambda *a: 0)
    return SimpleNamespace(cfg=cfg, village=v, survey=survey, old=old, new=new,
                           game=SimpleNamespace(has=lambda *a: True))


@pytest.mark.parametrize('hall', [8, 9])
def test_builder_same_name_new_and_upgrade_rows_hold_without_payment(builder_rows, monkeypatch, hall):
    w = builder_rows
    w.village.builder_hall = w.village.builder_levels[bob.BH] = hall
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        priced['Double Cannon'] = [w.new] if kind_filter else [w.old, w.new]
        return {'Double Cannon'}
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    paid = []
    monkeypatch.setattr(upgrade, '_profile_payment', lambda *a, **k: paid.append(True) or 1)
    report = {}
    assert upgrade.upgrade_builder_base(w.game, w.cfg, lambda *a: Loot(1000, 1000, 0), {'gold'},
        village=w.village, survey=w.survey, total=2, now=1_800_000_010, report=report) == 0
    assert paid == [] and report['reserve']
    assert 'ambiguous' in report['strategy_status'].lower()


@pytest.mark.parametrize('hall,target,is_new', [(8, 'Gold Mine', True), (9, 'Double Cannon', False)])
def test_builder_distinct_rows_keep_selection_provenance(builder_rows, monkeypatch, hall, target, is_new):
    w = builder_rows
    w.village.builder_hall = w.village.builder_levels[bob.BH] = hall
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        if kind_filter:
            priced['Gold Mine'] = [w.new]
            return {'Gold Mine'}
        priced['Double Cannon'] = [w.old]
        return {'Double Cannon'}
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    selected = []
    def pay(game, read, full, budget, survey, report, name, row, lst, which, new=False):
        selected.append((name, row, new))
        return 1
    monkeypatch.setattr(upgrade, '_profile_payment', pay)
    assert upgrade.upgrade_builder_base(w.game, w.cfg, lambda *a: Loot(1000, 1000, 0), {'gold'},
        village=w.village, survey=w.survey, total=2, now=1_800_000_010, report={}) == 1
    assert selected == [(target, w.new if is_new else w.old, is_new)]
