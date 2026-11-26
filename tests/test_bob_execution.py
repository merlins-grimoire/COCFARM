from types import SimpleNamespace
import json

from farmbot import bob, townhall, upgradable
from farmbot.config import BuilderConfig
from farmbot.tasks import upgrade
import pytest
import random
from datetime import datetime
from collections import Counter
from farmbot.bot import Bot
from farmbot.config import Config
from farmbot import screens
from farmbot.tasks import builder, village as village_tasks


def test_missing_builder_export_holds_before_ui():
    cfg = BuilderConfig()
    cfg.upgrade, cfg.upgrade_strategy = True, "bob"
    report = {}
    def no_ui(*args):
        raise AssertionError("no UI input without builder progress")
    assert upgrade.upgrade_builder_base(SimpleNamespace(), cfg, no_ui, {"gold"}, report=report) == 0
    assert "export" in report["strategy_status"].lower()


def test_completed_profile_never_falls_back_to_ordinary_upgrades(tmp_path):
    cfg = BuilderConfig()
    cfg.upgrade, cfg.upgrade_strategy = True, "bob"
    v = townhall.Village(10, buildings={bob.HUT:(1,1)}, builder_hall=9,
                         builder_levels={bob.BH:9,bob.CTL:5}, timestamp=1_800_000_000)
    survey = upgradable.Survey(tmp_path / "ExampleFarm.upgradable.json",v,"2026-11-24")
    report = {}
    def no_ui(*args):
        raise AssertionError("completed B.O.B must not spend")
    assert upgrade.upgrade_builder_base(SimpleNamespace(), cfg, no_ui, {"gold"},
        village=v, survey=survey, now=1_800_000_010, report=report) == 0
    assert report["strategy_complete"] and report["reserve"] == {"gold","elixir"}


def test_pending_builder_action_holds_even_when_profile_is_switched(tmp_path):
    cfg = BuilderConfig()
    cfg.upgrade = True
    v = townhall.Village(10)
    survey = upgradable.Survey(tmp_path / "ExampleFarm.upgradable.json",v,"2026-11-24")
    assert survey.start_action("Star Laboratory","elixir",100)
    report = {}
    assert upgrade.upgrade_builder_base(SimpleNamespace(), cfg, lambda:None, {"gold"},
        village=v, survey=survey, report=report) == 0
    assert "unverified" in report["strategy_status"].lower()


@pytest.mark.parametrize("strategy,pending,complete,expected_walls", [
    ("existing", False, False, 1), ("existing", True, False, 0),
    ("bob", False, False, 0), ("bob", False, True, 0)])
def test_actual_builder_cycle_guards_walls_before_resource_threshold(tmp_path, monkeypatch,
                                                                    strategy, pending, complete, expected_walls):
    cfg = Config()
    cfg.builder.upgrade_strategy, cfg.builder.upgrade, cfg.builder.walls = strategy, True, True
    cfg.builder.collect_resources = False
    cfg.bot.read_village = False
    data = townhall.Village(10, timestamp=1_800_000_000, read_on="2026-11-24", builder_hall=9,
                            builder_levels={bob.BH:9, bob.CTL:5 if complete else 1})
    if complete:
        data.buildings[bob.HUT] = (1,1)
    path = tmp_path / "ExampleFarm.village.json"
    survey = upgradable.Survey(upgradable.path_for(path),data,"2026-11-24")
    if pending:
        assert survey.start_action("Star Laboratory","elixir",100)
    bot = Bot.__new__(Bot)
    bot.config, bot.village, bot._account = cfg, data, "ExampleFarm"
    bot._village_path, bot._now = lambda account:path, lambda:datetime(2026,11,24,12)
    bot.check_account = lambda:False
    bot.read_storage_max = lambda *a:None
    bot.checkpoint = lambda:None
    bot._clock_tower, bot._elixir_cart = lambda:None, lambda:False
    bot.full_storages = lambda *a,**k:set()
    bot._wake_on = lambda:False
    bot._left_selected, bot._builder_walls_known = False, None
    bot.session = Counter()
    bot.status = lambda *a:None
    class BeforeBattle(Exception): pass
    def stop_before_battle(): raise BeforeBattle()
    def phase(village, name):
        if name == "battle":
            raise BeforeBattle()
    bot.game = SimpleNamespace(ledger=SimpleNamespace(begin=phase), rng=random.Random(0),
                               uses=lambda *a:False, zoom_out=stop_before_battle)
    monkeypatch.setattr(screens,"settle",lambda *a:screens.Screen.BUILDER)
    monkeypatch.setattr(village_tasks,"clear_popups",lambda *a:None)
    monkeypatch.setattr(builder,"back_to_first_base",lambda *a:None)
    walls=[]
    monkeypatch.setattr(builder,"upgrade_walls",lambda *a,**k:walls.append(True) or 0)
    with pytest.raises(BeforeBattle):
        bot.builder_cycle()
    assert len(walls) == expected_walls


def test_builder_target_uses_existing_verified_payment(tmp_path, monkeypatch):
    from farmbot.tasks.build_list import Row, UPGRADED
    from farmbot.tasks.search import Loot
    cfg = BuilderConfig()
    cfg.upgrade, cfg.upgrade_strategy, cfg.upgrade_builders = True, "bob", 2
    v = townhall.Village(10, timestamp=1_800_000_000, builder_hall=9,
                         builder_levels={bob.BH:9,bob.CTL:2,bob.LAB:8,4000041:17,
                                         bob.MM:9,bob.MACHINE:25,bob.COPTER:20})
    survey = upgradable.Survey(tmp_path / "ExampleFarm.upgradable.json",v,"2026-11-24")
    row = Row("elixir",200,0,100,10)
    for name in ["forget_filters","open_tab","close_all_windows","_leave"]:
        monkeypatch.setattr(upgrade,name,lambda *a,**k:None)
    monkeypatch.setattr(upgrade,"_open_list",lambda *a:True)
    monkeypatch.setattr(upgrade,"free_builders",lambda *a:2)
    monkeypatch.setattr(upgrade,"_free_buildings",lambda *a:0)
    monkeypatch.setattr(upgrade,"set_filter",lambda *a:True)
    monkeypatch.setattr(upgrade,"find_row",lambda *a:row)
    def scan(game,lst,which="buildings",priced=None,kind_filter=None):
        if kind_filter:
            return set()
        priced["Star Laboratory"]=[row]
        return {"Star Laboratory"}
    monkeypatch.setattr(upgrade,"upgradable_names",scan)
    def pay(game,here,lst):
        assert lst.builder_base and survey.pending_action()["name"] == "Star Laboratory"
        return UPGRADED
    monkeypatch.setattr(upgrade,"upgrade_row",pay)
    readings=iter([Loot(100,300,0),Loot(100,300,0),Loot(100,100,0)])
    report={}
    assert upgrade.upgrade_builder_base(SimpleNamespace(has=lambda *a:True),cfg,lambda *a:next(readings),
        {"elixir"},village=v,survey=survey,total=2,now=1_800_000_010,report=report) == 1
    assert report["refresh"] and survey.pending_action() is None
