"""Synthetic counterexamples for profile row provenance and independent research."""
import time

import pytest

from farmbot.tasks import build_list, upgrade
from farmbot.tasks.search import Loot
from test_rush_execution import profile_world


def run(w, report, loot=None):
    return upgrade.upgrade(w.game, w.cfg, lambda *a: loot or Loot(50, 100, 0), {'gold', 'elixir'},
                           total=2, survey=w.survey, village=w.village, now=w.now, report=report)


def test_capacity_redirect_never_relabels_existing_storage_as_new(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.only = ['Army Camp', 'Elixir Storage']
    w.cfg.upgrade.new_buildings = True
    w.cfg.storage.elixir = 1000
    w.cfg.storage.read_on = time.strftime('%Y-%m-%d', time.localtime(w.now))
    camp = build_list.Row('elixir', 5000, 0, 100, 10)
    old_storage = build_list.Row('elixir', 400, 0, 200, 10)
    new_storage = build_list.Row('elixir', 2500, 0, 300, 10)
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        priced.update({'Army Camp': [camp], 'Elixir Storage': [new_storage] if kind_filter else [old_storage, new_storage]})
        return set(priced)
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    sent = []
    monkeypatch.setattr(upgrade, '_profile_payment', lambda *a, **k: sent.append(a[7]) or 1)
    report = {}
    assert run(w, report) == 0
    assert sent == [] and report['reserve'] == {'elixir'}
    assert 'Elixir Storage' in report['strategy_status']


def test_capacity_redirect_to_verified_existing_storage_uses_existing_filter(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.only = ['Army Camp', 'Elixir Storage']
    w.cfg.upgrade.new_buildings = True
    w.cfg.storage.elixir = 1000  # Cached capacity can lag the actual balance after storage changes.
    w.cfg.storage.read_on = time.strftime('%Y-%m-%d', time.localtime(w.now))
    camp = build_list.Row('elixir', 5000, 0, 100, 10)
    storage = build_list.Row('elixir', 400, 0, 200, 10)
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        priced['Army Camp'] = [camp]
        if not kind_filter:
            priced['Elixir Storage'] = [storage]
        return set(priced)
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    chosen = []
    def pay(game, reader, full, budget, survey, report, name, row, lst, which, new=False):
        chosen.append((name, row, new))
        return 1
    monkeypatch.setattr(upgrade, '_profile_payment', pay)
    assert run(w, {}, Loot(50, 6000, 0)) == 1
    assert chosen == [('Elixir Storage', storage, False)]


def test_new_disabled_cannot_pay_mixed_new_row_as_existing(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.new_buildings = False
    old = build_list.Row('elixir', 200, 0, 100, 10)
    new = build_list.Row('elixir', 50, 0, 200, 10)
    scans = []
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        scans.append(kind_filter)
        priced['Army Camp'] = [new] if kind_filter else [old, new]
        return set(priced)
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    def no_free_placement(*a):
        raise AssertionError('New placement disabled: survey only, no free placement')
    monkeypatch.setattr(upgrade, '_free_buildings', no_free_placement)
    sent = []
    monkeypatch.setattr(upgrade, '_profile_payment', lambda *a, **k: sent.append(a[7]) or 1)
    report = {}
    assert run(w, report) == 0
    assert sent == [] and build_list.T.FILTER_NEW in scans
    assert 'ambiguous' in report['strategy_status']


@pytest.mark.parametrize('storage_state', ['missing', 'excluded', 'new'])
def test_gold_capacity_hold_allows_independent_elixir_research(profile_world, monkeypatch, storage_state):
    w = profile_world
    w.cfg.upgrade.lab = True
    w.cfg.upgrade.research_only = ['Barbarian']
    w.cfg.upgrade.only = ['Clan Castle'] if storage_state == 'excluded' else ['Clan Castle', 'Gold Storage']
    w.cfg.storage.gold = 100
    w.cfg.storage.read_on = time.strftime('%Y-%m-%d', time.localtime(w.now))
    building = build_list.Row('gold', 200, 0, 100, 10)
    storage = build_list.Row('gold', 100, 0, 200, 10)
    research = build_list.Row('elixir', 50, 0, 300, 10)
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        if which == 'research':
            priced['Barbarian'] = [research]
        elif kind_filter:
            if storage_state == 'new':
                priced['Gold Storage'] = [storage]
        else:
            priced['Clan Castle'] = [building]
            if storage_state != 'missing':
                priced['Gold Storage'] = [storage]
        return set(priced)
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    monkeypatch.setattr(upgrade, 'free_lab', lambda *a: 1)
    monkeypatch.setattr(upgrade, 'tab_free', lambda *a: 1)
    sent = []
    def pay(game, reader, full, budget, survey, report, name, row, *args, **kwargs):
        sent.append((name, row.kind))
        report['reserve'] = {row.kind}
        return 1
    monkeypatch.setattr(upgrade, '_profile_payment', pay)
    report = {}
    assert run(w, report) == 1
    assert sent == [('Barbarian', 'elixir')]
    assert report['reserve'] == {'gold', 'elixir'}


def test_lab_uses_open_list_counter_when_home_build_button_is_hidden(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.buildings = False
    w.cfg.upgrade.lab = True
    w.cfg.upgrade.research_only = ['Barbarian']
    w.rows.clear()
    w.rows['Barbarian'] = [build_list.Row('elixir', 50, 0, 100, 10)]
    w.game.refresh = lambda: None
    w.game.find = lambda *a, **k: None  # Home HUD is hidden by the open upgrade drawer.
    monkeypatch.setattr(upgrade, 'free_lab', build_list.free_lab)
    def open_tab(game, tab, *args):
        game.active_tab = tab
    monkeypatch.setattr(upgrade, 'open_tab', open_tab)
    def counter(game, tab, *args):
        assert game.active_tab == tab == 'army'
        return 1
    monkeypatch.setattr(upgrade, 'tab_free', counter)
    sent = []
    monkeypatch.setattr(upgrade, '_profile_payment', lambda *a, **k: sent.append(a[6]) or 1)
    assert run(w, {}) == 1
    assert sent == ['Barbarian']
