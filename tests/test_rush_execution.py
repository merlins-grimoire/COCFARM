from types import SimpleNamespace

from farmbot import upgradable, townhall
from farmbot.config import Config
from farmbot.tasks import upgrade, build_list
from farmbot.tasks.search import Loot
import json
import pytest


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
    monkeypatch.setattr(upgrade, "upgrade_row", lambda *args: build_list.UPGRADED)
    assert upgrade._spend(game, row, {"gold": 1000}, lambda *args: None,
                          "Cannon", build_list.HOME, verify=True) == build_list.FAILED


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
    readings = iter([Loot(1000, 300, 0), Loot(1000, 100, 0)])
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: next(readings), {"elixir"}, total=2,
                           survey=w.survey, village=w.village, now=w.now, report=report) == 1
    assert report["refresh"] and w.survey.pending_action() is None


def test_unverified_payment_is_not_replayed_even_after_switching_profile(profile_world, monkeypatch):
    w = profile_world
    sent = []
    monkeypatch.setattr(upgrade, "upgrade_row", lambda *a: sent.append(True) or build_list.UPGRADED)
    readings = iter([Loot(1000, 300, 0), None])
    report = {}
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: next(readings), {"elixir"}, total=2,
                           survey=w.survey, village=w.village, now=w.now, report=report) == 0
    assert w.survey.pending_action()["name"] == "Army Camp"
    w.cfg.upgrade.strategy = "existing"
    assert upgrade.upgrade(w.game, w.cfg, lambda *a: None, {"elixir"}, total=2,
                           survey=w.survey, report={}) == 0
    assert sent == [True]
