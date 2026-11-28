"""Default guide order may fall back; explicit restrictions and spending holds may not."""
from types import SimpleNamespace

import pytest

from farmbot import rush, townhall, upgradable
from farmbot.tasks import build_list, row_names, upgrade
from farmbot.tasks.search import Loot
from test_rush_execution import profile_world


@pytest.fixture
def research_world(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.lab = True
    w.cfg.upgrade.only = []
    w.cfg.upgrade.builders = 0  # one builder working, one kept free
    w.cfg.upgrade.research_only = []
    w.village = townhall.Village(3, timestamp=w.now, builders=2,
                                 buildings={rush.TOWN_HALL: (3, 1), rush.LAB: (1, 1)},
                                 building_levels={rush.TOWN_HALL: {3: 1}, rush.LAB: {1: 1}})
    w.survey = upgradable.Survey(w.survey.path, w.village, w.survey.today)
    w.rows.clear()
    w.rows['Archer'] = [build_list.Row('elixir', 20000, 0, 200, 10)]
    w.unpriced, w.paid, w.incomplete = set(), [], False
    def scan(game, lst, which='buildings', priced=None, **kwargs):
        if kwargs.get('kind_filter') == build_list.T.FILTER_NEW:
            return set()
        if which == 'research' and w.incomplete:
            return None
        mapping = {name: rows for name, rows in w.rows.items()
                   if (name in row_names.RESEARCHABLE) == (which == 'research')}
        if priced is not None:
            priced.update(mapping)
        return set(mapping) | (w.unpriced if which == 'research' else set())
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    monkeypatch.setattr(upgrade, 'free_builders', lambda *a: 1)
    monkeypatch.setattr(upgrade, 'tab_free', lambda *a: 1)
    def pay(game, row, lst):
        assert w.survey.pending_action()['price'] == row.price
        w.paid.append(next(name for name, rows in w.rows.items() if row in rows))
        return build_list.UPGRADED
    monkeypatch.setattr(upgrade, 'upgrade_row', pay)
    return w


def run(w, full=None):
    report = {}
    def resources(*args):
        spent = [w.rows[name][0] for name in w.paid]
        return Loot(61000 - sum(r.price for r in spent if r.kind == 'gold'),
                    80000 - sum(r.price for r in spent if r.kind == 'elixir'), 0)
    count = upgrade.upgrade(w.game, w.cfg, resources, full if full is not None else {'gold', 'elixir'},
                            total=2, survey=w.survey, village=w.village, now=w.now, report=report)
    return count, report


def test_default_th3_archer_only_uses_verified_executor(research_world):
    w = research_world
    count, report = run(w)
    assert count == 1 and w.paid == ['Archer']
    assert w.survey.pending_action() is None
    assert 'Started Archer' in report['strategy_status']


def test_preferred_available_research_wins_over_cheaper_fallback(research_world):
    w = research_world
    w.rows['Goblin'] = [build_list.Row('elixir', 45000, 0, 300, 10)]
    assert run(w)[0] == 1 and w.paid == ['Goblin']


def test_fallback_uses_existing_canonical_order_not_row_order(research_world):
    w = research_world
    archer = w.rows.pop('Archer')
    w.rows['Giant'] = [build_list.Row('elixir', 10000, 0, 300, 10)]
    w.rows['Archer'] = archer
    assert run(w)[0] == 1 and w.paid == ['Archer']


@pytest.mark.parametrize('location', ['upgrade', 'top_level'])
@pytest.mark.parametrize('configured', ['Goblin', ['Goblin']])
def test_custom_restriction_never_expands(research_world, location, configured):
    w = research_world
    if location == 'upgrade':
        w.cfg.upgrade.research_only = configured
    else:
        # Legacy callers can supply the supported top-level shape.
        w.cfg = SimpleNamespace(**vars(w.cfg), research_only=configured)
    count, report = run(w)
    assert count == 0 and w.paid == []
    assert 'research target' in report['strategy_status'].lower()


def test_unreadable_preferred_price_holds_cheaper_fallback(research_world):
    w = research_world
    w.unpriced.add('Goblin')
    count, report = run(w)
    assert count == 0 and w.paid == []
    assert 'Goblin: research price unreadable' in report['strategy_status']


def test_unaffordable_preferred_holds_cheaper_fallback(research_world):
    w = research_world
    w.rows['Goblin'] = [build_list.Row('elixir', 90000, 0, 300, 10)]
    count, report = run(w)
    assert count == 0 and w.paid == []
    assert 'Funding Goblin' in report['strategy_status'] and report['reserve'] == {'elixir'}


def test_building_reserved_currency_cannot_fund_fallback(research_world):
    w = research_world
    w.rows['Army Camp'] = [build_list.Row('elixir', 90000, 0, 100, 10)]
    count, report = run(w)
    assert count == 0 and w.paid == [] and report['reserve'] == {'elixir'}


def test_gold_builder_hold_allows_independent_default_fallback(research_world):
    w = research_world
    w.rows['Clan Castle'] = [build_list.Row('gold', 100000, 0, 100, 10)]
    count, report = run(w)
    assert count == 1 and w.paid == ['Archer']
    assert report['reserve'] == {'gold', 'elixir'}


def test_fallback_never_spends_currency_outside_full_gate(research_world):
    w = research_world
    count, report = run(w, {'gold'})
    assert count == 0 and w.paid == []
    assert 'Funding Archer' in report['strategy_status']


def test_unreadable_fallback_price_holds(research_world):
    w = research_world
    w.rows.clear()
    w.unpriced.add('Archer')
    count, report = run(w)
    assert count == 0 and w.paid == []
    assert 'Archer: research price unreadable' in report['strategy_status']


def test_incomplete_research_survey_does_not_fall_back(research_world):
    w = research_world
    w.incomplete = True
    count, report = run(w)
    assert count == 0 and w.paid == [] and 'incomplete' in report['strategy_status']


@pytest.mark.parametrize('lab_free', [0, None])
def test_busy_or_unknown_lab_does_not_spend(research_world, monkeypatch, lab_free):
    w = research_world
    monkeypatch.setattr(upgrade, 'tab_free', lambda *a: lab_free)
    assert run(w)[0] == 0 and w.paid == []


def test_disabled_lab_does_not_spend(research_world):
    w = research_world
    w.cfg.upgrade.lab = False
    assert run(w)[0] == 0 and w.paid == []


def test_pending_intent_blocks_fallback_without_replay(research_world):
    w = research_world
    assert w.survey.start_action('Goblin', 'elixir', 45000)
    pending = w.survey.pending_action().copy()
    assert run(w)[0] == 0 and w.paid == []
    assert w.survey.pending_action() == pending


@pytest.mark.parametrize('th', [3, 6, 7, 19])
def test_default_policy_is_guide_prefix_then_canonical_supported_names(th):
    cfg = SimpleNamespace(upgrade=SimpleNamespace(research_only=[]))
    preferred = ('Barbarian', 'Goblin', 'Balloon')
    if th >= 7:
        preferred += ('Wall Breaker', 'Archer')
    order = rush.research_priorities(cfg, th)
    assert order == tuple(dict.fromkeys((*preferred, *row_names.RESEARCHABLE)))
    assert rush.research_priorities(cfg, 2) == ()
