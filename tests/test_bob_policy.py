import copy
import json
from types import SimpleNamespace as NS

from farmbot import bob, townhall

NOW = 1_800_000_000
CTL, BH, LAB, DC, AT, MM = bob.CTL, bob.BH, bob.LAB, bob.DC, bob.AT, bob.MM


def cfg(b=True, h=True, lab=True, home=True):
    return NS(builder=NS(upgrade_buildings=b, upgrade_heroes=h, upgrade_lab=lab), upgrade=NS(buildings=home, only=[]))


def V(levels, bh=9, hut=True, **kw):
    v = townhall.Village(10, builder_hall=bh, builder_levels={BH: bh, **levels}, timestamp=NOW, **kw)
    if hut:
        v.buildings[bob.HUT] = (1, 1)
    return v


def export(ctl, hut):
    b = [{"data": 1000001, "lvl": 10}, {"data": 1000015, "lvl": 1, "cnt": 5}]
    if hut:
        b.append({"data": 1000064, "lvl": 1})
    return json.dumps({"buildings": b, "buildings2": [{"data": 1000065, "lvl": ctl}, {"data": 1000034, "lvl": 9}]})


def test_parser_builder_count():
    assert townhall.parse(export(1, True)).builders == 5
    assert townhall.parse(export(5, False)).builders == 5
    assert townhall.parse(export(5, True)).builders == 6


def test_complete_profile_is_empty():
    v = V({CTL: 5})
    assert bob.progress(v)["complete"] is True
    c = cfg()
    assert bob.building_priorities(c, v) == bob.research_priorities(c, v) == bob.home_priorities(c, v) == ()
    assert bob.progress(V({CTL: 5}, hut=False))["complete"] is False


def test_troop_18_skips_research_and_star_lab():
    v = V({LAB: 3, 4000031: 18, 4000041: 5})
    assert bob.research_priorities(cfg(), v) == ()
    assert "Star Laboratory" not in bob.building_priorities(cfg(), v)
    v = V({LAB: 3, 4000031: 10, 4000041: 12})
    assert bob.research_priorities(cfg(), v) == ("Baby Dragon",)


def test_defense_9_skips_mortar_9():
    assert "Multi Mortar" in bob.building_priorities(cfg(), V({MM: 8, DC: 4, AT: 6}))
    v = V({MM: 9, DC: 4, AT: 6})
    assert bob.progress(v)["defense"] is True
    assert "Multi Mortar" not in bob.building_priorities(cfg(), v)


def test_trap_and_builder_hall_are_not_defenses():
    assert bob.progress(V({15000004: 9}))["defense"] is False


def test_hero_total_45():
    c = cfg()
    v = V({bob.MACHINE: 25, bob.COPTER: 20})
    assert bob.progress(v)["heroes"] is True
    assert "Battle Machine" not in bob.building_priorities(c, v)
    v = V({bob.MACHINE: 30, bob.COPTER: 10})
    assert bob.building_priorities(c, v)[-2:] == ("Battle Copter", "Battle Machine")


def test_gearups_unknown_until_credited_and_partial_progress():
    assert bob.progress(V({CTL: 1}))["gearups"] is None
    assert bob.progress(V({CTL: 2}))["gearups"] is True
    p = bob.progress(V({bob.MACHINE: 30}))
    assert p["hero_total"] == 30 and p["heroes"] is None
    assert "UNVERIFIED" in p["note"]


def test_unknown_state_is_not_complete():
    v = townhall.Village(10, timestamp=NOW)
    assert bob.progress(v)["complete"] is None and bob.progress(v)["troop"] is None
    assert bob.building_priorities(cfg(), v) == ()


def test_home_prereqs_only_missing_levels():
    v = V({CTL: 1}, building_levels={1000008: {5: 1, 7: 1}, 1000009: {9: 2}, 1000013: {8: 1}})
    assert bob.home_priorities(cfg(), v) == ("Archer Tower",)
    v.builder_levels[CTL] = 2
    assert bob.home_priorities(cfg(), v) == ()


def test_toggles_and_no_mutation():
    v = V({LAB: 1, 4000031: 5, bob.MACHINE: 10, bob.COPTER: 10})
    c = cfg()
    before = copy.deepcopy((c, v))
    on = bob.building_priorities(c, v)
    assert (c, v) == before
    assert "Battle Machine" in on and "Star Laboratory" in on
    assert "Battle Machine" not in bob.building_priorities(cfg(h=False), v)
    assert bob.building_priorities(cfg(b=False, h=False), v) == ()
    assert bob.research_priorities(cfg(lab=False), v) == ()
    assert bob.home_priorities(cfg(home=False), V({CTL: 1}, building_levels={1000008: {1: 1}})) == ()


def test_block_stale_future_expired():
    v = V({CTL: 1})
    assert bob.block(v, NOW + 10) is None
    assert bob.block(v, NOW + 86401)
    assert bob.block(v, NOW - 301)
    v.timestamp = 0
    assert bob.block(v, NOW)
    assert bob.block(V({}, bh=0), NOW)
    assert bob.block(V({CTL: 1}, builder_finishing={"builders": (NOW - 1,)}), NOW)


def test_air_bombs_are_a_defense_not_a_trap():
    assert bob.progress(V({1000054: 9}))["defense"] is True


def test_missing_export_holds():
    assert bob.block(None, NOW)


def test_unplaced_level_zero_hut_does_not_unlock_builder():
    v = V({CTL: 5}, hut=False)
    v.buildings[bob.HUT] = (0, 1)
    assert bob.progress(v)["complete"] is False


def test_known_upgrading_hero_is_not_completed_or_reselected():
    v = V({CTL:2,LAB:9,MM:9,4000041:18,bob.MACHINE:20,bob.COPTER:15},
          builder_upgrading=frozenset({bob.COPTER}))
    picks = bob.building_priorities(cfg(),v)
    assert 'Battle Copter' not in picks and 'Battle Machine' in picks
    assert bob.progress(v)['heroes'] is False


def test_star_lab_not_upgraded_beyond_required_nine():
    assert 'Star Laboratory' not in bob.building_priorities(cfg(),V({CTL:2,LAB:9,4000041:17}))
