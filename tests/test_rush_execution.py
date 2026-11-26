from types import SimpleNamespace

from farmbot import gamedata, upgradable, townhall
from farmbot.config import Config
from farmbot.tasks import upgrade, build_list
from farmbot.tasks.search import Loot
import json
import pytest
from datetime import datetime
from farmbot.bot import Bot
from collections import Counter


def test_unknown_village_holds_before_any_ui(monkeypatch):
    cfg = Config()
    cfg.upgrade.enabled = True
    cfg.upgrade.strategy = "strategic_rush"
    def unexpected(*args, **kwargs):
        raise AssertionError("unknown village must not interact with UI")
    monkeypatch.setattr(upgrade, "_open_list", unexpected)
    report = {}
    assert upgrade.upgrade(SimpleNamespace(), cfg, unexpected, {"gold"}, report=report) == 0
    assert "village" in report["strategy_status"].lower()
    assert report["idle"] is False


def test_pending_upgrade_survives_survey_save(tmp_path):
    v = townhall.Village(10)
    survey = upgradable.Survey(tmp_path / "ExampleFarm.upgradable.json", v, "2026-11-24")
    assert survey.start_action("Army Camp", "elixir", 100)
    survey.record("buildings", {"Army Camp"})
    restored = upgradable.Survey(survey.path, v, survey.today)
    assert restored.pending_action()["name"] == "Army Camp"
    assert not restored.start_action("Clan Castle", "gold", 50)
    restored.finish_action()
    assert restored.pending_action() is None


def test_pending_upgrade_requires_durable_profile_path():
    survey = upgradable.Survey(None, townhall.Village(10), "2026-11-24")
    assert not survey.start_action("Army Camp", "elixir", 100)


def test_strict_payment_never_claims_success_without_resource_read(monkeypatch):
    game = SimpleNamespace()
    row = build_list.Row("gold", 100, 0, 0, 10)
    def unexpected(*args):
        raise AssertionError("unreadable pre-payment balance must not send input")
    monkeypatch.setattr(upgrade, "upgrade_row", unexpected)
    assert upgrade._spend(game, row, {"gold": 1000}, lambda *args: None,
                          "Cannon", build_list.HOME, verify=True) == upgrade._PAYMENT_NOT_SENT


@pytest.fixture
def profile_world(monkeypatch, tmp_path):
    cfg = Config()
    cfg.upgrade.enabled = cfg.upgrade.buildings = True
    cfg.upgrade.strategy = "strategic_rush"
    cfg.upgrade.builders = 2
    cfg.upgrade.new_buildings = cfg.upgrade.town_hall = cfg.upgrade.lab = False
    cfg.upgrade.only = ["Army Camp", "Clan Castle"]
    now = 1_800_000_000
    village = townhall.parse(json.dumps({"timestamp": now, "buildings": [
        {"data": townhall.TOWN_HALL, "lvl": 10}, {"data": 1000071, "lvl": 3},
        {"data": 1000000, "lvl": 6}]}))
    survey = upgradable.Survey(tmp_path / "ExampleFarm.upgradable.json", village, "2026-11-24")
    rows = {"Army Camp": [build_list.Row("elixir", 200, 0, 100, 10)],
            "Clan Castle": [build_list.Row("gold", 50, 0, 200, 10)]}
    def scan(game, lst, which="buildings", priced=None, **kwargs):
        if kwargs.get('kind_filter') == build_list.T.FILTER_NEW:
            return set()
        if priced is not None:
            priced.update(rows)
        return set(rows)
    for name in ["forget_filters", "open_tab", "close_all_windows", "deselect"]:
        monkeypatch.setattr(upgrade, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(upgrade, "_open_list", lambda *args: True)
    monkeypatch.setattr(upgrade, "free_builders", lambda *args: 2)
    monkeypatch.setattr(upgrade, "upgradable_names", scan)
    monkeypatch.setattr(upgrade, "set_filter", lambda *args: True)
    monkeypatch.setattr(upgrade, "find_row", lambda game, money, price, name, *args: rows[name][0])
    game = SimpleNamespace(has=lambda name: True, clock=lambda: 10.0)
    return SimpleNamespace(cfg=cfg, village=village, survey=survey, rows=rows, game=game, now=now)


def test_unaffordable_priority_does_not_buy_cheaper_fallback(profile_world, monkeypatch):
    w = profile_world
    def no_payment(*args):
        raise AssertionError("must fund the Army Camp instead of buying Clan Castle")
    monkeypatch.setattr(upgrade, "upgrade_row", no_payment)
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: Loot(1000, 100, 0), {"gold", "elixir"},
                           total=2, survey=w.survey, village=w.village, now=w.now, report=report) == 0
    assert "Army Camp" in report["strategy_status"]
    assert report["reserve"] == {"elixir"}
    assert w.survey.pending_action() is None


def test_verified_payment_clears_intent_and_requests_refresh(profile_world, monkeypatch):
    w = profile_world
    def pay(*args):
        assert w.survey.pending_action()["name"] == "Army Camp"
        return build_list.UPGRADED
    monkeypatch.setattr(upgrade, "upgrade_row", pay)
    readings = iter([Loot(1000, 300, 0), Loot(1000, 300, 0), Loot(1000, 100, 0)])
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: next(readings), {"elixir"}, total=2,
                           survey=w.survey, village=w.village, now=w.now, report=report) == 1
    assert report["refresh"] and w.survey.pending_action() is None


def test_unverified_payment_is_not_replayed_even_after_switching_profile(profile_world, monkeypatch):
    w = profile_world
    sent = []
    monkeypatch.setattr(upgrade, "upgrade_row", lambda *a: sent.append(True) or build_list.UPGRADED)
    readings = iter([Loot(1000, 300, 0), Loot(1000, 300, 0), None])
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: next(readings), {"elixir"}, total=2,
                           survey=w.survey, village=w.village, now=w.now, report=report) == 0
    assert w.survey.pending_action()["name"] == "Army Camp"
    w.cfg.upgrade.strategy = "existing"
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: None, {"elixir"}, total=2,
                           survey=w.survey, report={}) == 0
    assert sent == [True]


@pytest.mark.parametrize("enabled,strategy,has_village", [
    (True, "strategic_rush", True), (True, "existing", False), (False, "existing", True)])
def test_bot_pending_intent_blocks_walls_without_full_storage(tmp_path, monkeypatch,
                                                            enabled, strategy, has_village):
    from farmbot.tasks import village as village_tasks
    cfg = Config()
    cfg.upgrade.enabled, cfg.upgrade.strategy = enabled, strategy
    cfg.walls.enabled, cfg.walls.only_when_full = True, False
    data = townhall.Village(10)
    path = tmp_path / "ExampleFarm.village.json"
    survey = upgradable.Survey(upgradable.path_for(path), data, "2026-11-24")
    assert survey.start_action("Army Camp", "elixir", 100)
    bot = Bot.__new__(Bot)
    bot.config, bot.village = cfg, data if has_village else None
    bot._account, bot._village_path = "ExampleFarm", lambda account: path
    bot._now = lambda: datetime(2026, 11, 24, 12)
    messages = []
    bot.status = messages.append
    bot.game = SimpleNamespace(ledger=SimpleNamespace(begin=lambda *a: None))
    bot.full_storages = lambda *a, **k: set()
    bot._upgrade_amounts_reached = lambda: set()
    bot._why_no_upgrades = lambda: None
    bot._walls_known = None
    bot._not_yet = lambda *a: False
    def no_wall_payment(*args, **kwargs):
        raise AssertionError("pending intent bypassed at the Bot wall-spending entry")
    monkeypatch.setattr(village_tasks, "upgrade_walls", no_wall_payment)
    bot._upgrades()
    assert messages and "unverified" in messages[-1].lower()
    assert survey.pending_action()["name"] == "Army Camp"


def test_restrictive_targets_never_call_unfiltered_free_placement(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.new_buildings = True
    def excluded_free(*args):
        raise AssertionError("unfiltered free placement bypasses allowed buildings")
    monkeypatch.setattr(upgrade, "_free_buildings", excluded_free)
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: Loot(100, 100, 0), {"elixir"}, total=2,
                           survey=w.survey, village=w.village, now=w.now, report=report) == 0


def test_gold_funding_allows_independent_elixir_research(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.lab = True
    w.cfg.upgrade.research_only = ["Barbarian"]
    w.rows.clear()
    w.rows.update({"Clan Castle": [build_list.Row("gold", 200, 0, 100, 10)],
                   "Barbarian": [build_list.Row("elixir", 50, 0, 200, 10)]})
    monkeypatch.setattr(upgrade, "tab_free", lambda *a: 1)
    sent = []
    monkeypatch.setattr(upgrade, "upgrade_row", lambda game, row, lst: sent.append(row.kind) or build_list.UPGRADED)
    readings = iter([Loot(100, 100, 0), Loot(100, 100, 0), Loot(100, 50, 0)])
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: next(readings), {"gold", "elixir"}, total=2,
                           survey=w.survey, village=w.village, now=w.now, report=report) == 1
    assert sent == ["elixir"] and "gold" in report["reserve"]


def test_research_cannot_take_the_building_reserved_currency(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.lab = True
    w.cfg.upgrade.research_only = ["Barbarian"]
    w.rows["Barbarian"] = [build_list.Row("elixir", 50, 0, 300, 10)]
    monkeypatch.setattr(upgrade, "tab_free", lambda *a: 1)
    def no_payment(*args):
        raise AssertionError("research spent the Army Camp's reserved elixir")
    monkeypatch.setattr(upgrade, "upgrade_row", no_payment)
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: Loot(1000, 100, 0), {"gold", "elixir"}, total=2,
                           survey=w.survey, village=w.village, now=w.now, report=report) == 0
    assert report["reserve"] == {"elixir"}


@pytest.mark.parametrize("strategy,bob_selected,expected_walls", [
    ("existing", False, 1), ("strategic_rush", False, 0), ("existing", True, 0)])
def test_profile_funding_prevents_walls_from_siphoning_resources(tmp_path, monkeypatch,
                                                               strategy, bob_selected, expected_walls):
    from farmbot.tasks import village as village_tasks
    cfg = Config()
    cfg.upgrade.enabled, cfg.upgrade.strategy = True, strategy
    cfg.builder.upgrade_strategy = "bob" if bob_selected else "existing"
    cfg.walls.enabled, cfg.walls.only_when_full = True, False
    bot = Bot.__new__(Bot)
    bot.config, bot._account = cfg, "ExampleFarm"
    bot.village = townhall.Village(10, builder_hall=9, builder_levels={1000034:9,1000065:1},
                                   building_levels={1000008:{5:1}})
    bot._village_path = lambda account: tmp_path / "ExampleFarm.village.json"
    bot._now = lambda:datetime(2026,11,24,12)
    bot.status = lambda *a:None
    bot.game = SimpleNamespace(ledger=SimpleNamespace(begin=lambda *a:None))
    bot.full_storages, bot._upgrade_amounts_reached = lambda *a,**k:set(), lambda:set()
    bot._why_no_upgrades, bot._not_yet = lambda:None, lambda *a:False
    bot._walls_known, bot.session = None, Counter()
    walls=[]
    monkeypatch.setattr(village_tasks,"upgrade_walls",lambda *a,**k:walls.append(True) or 0)
    bot._upgrades()
    assert len(walls) == expected_walls


def test_actual_bot_free_placement_keeps_walls_held_until_refresh(profile_world, monkeypatch):
    from farmbot.tasks import village as village_tasks
    w = profile_world
    w.cfg.upgrade.only = []
    w.cfg.upgrade.new_buildings = True
    w.cfg.walls.enabled, w.cfg.walls.only_when_full = True, False
    w.village.builders, w.village.read_on = 2, "2026-11-24"
    w.game.ledger = SimpleNamespace(begin=lambda *a:None)
    w.game.built_new = 0
    monkeypatch.setattr(upgrade,"_free_buildings",lambda *a:1)
    bot = Bot.__new__(Bot)
    bot.config, bot.village, bot.game = w.cfg, w.village, w.game
    bot._account = "ExampleFarm"
    bot._village_path = lambda account:w.survey.path.with_name("ExampleFarm.village.json")
    bot._now = lambda:datetime.fromtimestamp(w.now)
    bot._on_village, bot._upgrade_report = None, None
    bot._village_tries, bot.session = {}, Counter()
    bot.status = lambda *a:None
    bot.full_storages = lambda *a,**k:{"gold","elixir"}
    bot._recheck_storages, bot._upgrade_amounts_reached = lambda *a:False, lambda:set()
    bot.read_resources = lambda *a:Loot(1000,100,0)
    bot._walls_known = None
    bot._not_yet = lambda *a:False
    def no_wall_input(*args, **kwargs):
        raise AssertionError("free placement released funding before fresh progress")
    monkeypatch.setattr(village_tasks,"upgrade_walls",no_wall_input)
    bot._upgrades()
    assert not w.village.read_on and bot.session["upgrades"] == 1
    assert bot._rush_reserved == {"gold","elixir","dark"}


@pytest.mark.parametrize('new_name', ['Gold Mine', 'Laboratory'])
def test_new_placement_precedes_existing_offense(profile_world, monkeypatch, new_name):
    w = profile_world
    w.cfg.upgrade.only = []
    w.cfg.upgrade.new_buildings = True
    old = build_list.Row('elixir', 200, 0, 100, 10)
    new = build_list.Row('gold', 50, 0, 200, 10)
    monkeypatch.setattr(upgrade, '_free_buildings', lambda *a: 0)
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        priced.update({new_name: [new]} if kind_filter else {'Laboratory': [old]})
        return set(priced)
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    chosen = []
    def payment(game, reader, full, budget, survey, report, name, row, lst, which, new=False):
        chosen.append((name, row, new))
        return 1
    monkeypatch.setattr(upgrade, '_profile_payment', payment)
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: Loot(1000, 1000, 0), {'gold', 'elixir'},
                           total=2, survey=w.survey, village=w.village, now=w.now, report={}) == 1
    assert chosen == [(new_name, new, True)]


@pytest.mark.parametrize('new_name', ['Gold Mine', 'Wall'])
def test_unpriced_new_placement_holds_before_town_hall(profile_world, monkeypatch, new_name):
    w = profile_world
    w.cfg.upgrade.only = []
    w.cfg.upgrade.new_buildings = w.cfg.upgrade.town_hall = True
    monkeypatch.setattr(upgrade, '_free_buildings', lambda *a: 0)
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        if kind_filter:
            return {new_name, gamedata.BUILDINGS[townhall.BUILDERS_HUT]}
        priced['Town Hall'] = build_list.Row('gold', 100, 0, 100, 10),
        return set(priced)
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    def no_payment(*a, **k):
        raise AssertionError('unknown placement cost must not allow Town Hall payment')
    monkeypatch.setattr(upgrade, '_profile_payment', no_payment)
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: Loot(1000, 1000, 0), {'gold', 'elixir'},
                           total=2, survey=w.survey, village=w.village, now=w.now, report=report) == 0
    assert new_name in report['strategy_status']
    assert report['reserve'] == {'gold', 'elixir', 'dark'}


@pytest.mark.parametrize('new_name', [None, 'Gold Mine', 'Laboratory'])
def test_optional_new_gem_hut_does_not_block_ordinary_offense(profile_world, monkeypatch, new_name):
    w = profile_world
    w.cfg.upgrade.only = []
    w.cfg.upgrade.new_buildings = True
    hut = gamedata.BUILDINGS[townhall.BUILDERS_HUT]
    old = build_list.Row('elixir', 200, 0, 100, 10)
    new = build_list.Row('gold', 50, 0, 200, 10)
    monkeypatch.setattr(upgrade, '_free_buildings', lambda *a: 0)
    def scan(game, lst, which='buildings', priced=None, kind_filter=None):
        if kind_filter:
            if new_name:
                priced[new_name] = [new]
            return {hut, new_name} if new_name else {hut}
        priced['Laboratory'] = [old]
        return set(priced)
    monkeypatch.setattr(upgrade, 'upgradable_names', scan)
    chosen = []
    def payment(game, reader, full, budget, survey, report, name, row, lst, which, new=False):
        assert name != hut, 'ordinary resource profile must not dispatch a gem-hut purchase'
        chosen.append((name, row, new))
        return 1
    monkeypatch.setattr(upgrade, '_profile_payment', payment)
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: Loot(1000, 1000, 0), {'gold', 'elixir'},
                           total=2, survey=w.survey, village=w.village, now=w.now, report={}) == 1
    assert chosen == [(new_name or 'Laboratory', new if new_name else old, bool(new_name))]


def test_running_lab_upgrade_does_not_starve_independent_research(profile_world, monkeypatch):
    w = profile_world
    w.cfg.upgrade.only = []
    w.cfg.upgrade.lab = True
    w.cfg.upgrade.research_only = ['Barbarian']
    w.village.building_levels[1000007] = {1: 1}
    w.village.finishing[1000007] = (w.now + 3600,)
    w.rows.clear()
    w.rows.update({'Laboratory': [build_list.Row('elixir', 200, 0, 100, 10)],
                   'Clan Castle': [build_list.Row('gold', 200, 0, 200, 10)],
                   'Barbarian': [build_list.Row('elixir', 50, 0, 300, 10)]})
    monkeypatch.setattr(upgrade, 'tab_free', lambda *a: 1)
    paid = []
    monkeypatch.setattr(upgrade, 'upgrade_row', lambda game, row, lst: paid.append(row.kind) or build_list.UPGRADED)
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: Loot(100, 50 if paid else 100, 0),
                           {'gold', 'elixir'}, total=2, survey=w.survey, village=w.village,
                           now=w.now, report=report) == 1
    assert paid == ['elixir'] and report['reserve'] == {'gold', 'elixir'}
