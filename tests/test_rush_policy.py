import copy
import json
from types import SimpleNamespace as NS

from farmbot import gamedata, rush, townhall as t

NOW = 1_800_000_000.0
AVAIL = set(gamedata.BUILDINGS.values())


def raw(th, rows=(), ts=int(NOW) - 60, **extra):
    b = [{'data': 1000001, 'lvl': th, 'cnt': 1}]
    if th >= 4 and not any(r[0] == 1000071 for r in rows):
        b.append({'data': 1000071, 'lvl': max((v for k,v in {4:1,8:2,9:3,11:5,13:7,15:9}.items() if k <= th), default=0), 'cnt': 1})
    for r in rows:
        d = {'data': r[0], 'lvl': r[1], 'cnt': r[2]}
        if len(r) > 3:
            d['timer'] = r[3]
        b.append(d)
    data = {'buildings': b, **extra}
    if ts is not None:
        data['timestamp'] = ts
    return data


def export(th, rows=(), ts=int(NOW) - 60, **extra):
    return t.parse(json.dumps(raw(th, rows, ts, **extra)))


def cfg(**kw):
    up = dict(only=(), buildings=True, town_hall=True, research_only=())
    up.update(kw)
    return NS(upgrade=NS(**up))


def names(v, **kw):
    return rush.home_priorities(cfg(**kw), v, AVAIL)


R, MA, MG, SW = rush.RICOCHET, rush.MULTI_ARCHER, rush.MULTI_GEAR, rush.SUPER_WIZARD
CANNON, ARCHER, EAGLE = rush.CANNON, rush.ARCHER, rush.EAGLE


def test_missing_stale_future_unknown_th():
    assert 'no village' in rush.home_block(None, NOW)
    assert rush.home_block(export(5, ts=None), NOW)
    assert 'older' in rush.home_block(export(5, ts=int(NOW) - 90000), NOW)
    assert 'future' in rush.home_block(export(5, ts=int(NOW) + 5000), NOW)
    assert 'unsupported' in rush.home_block(export(1), NOW)
    assert rush.home_block(export(20), NOW)
    assert rush.home_block(export(5), NOW) is None


def test_expired_timer_requires_fresh_data():
    v = export(5, [(CANNON, 3, 1, 100)], ts=int(NOW) - 1000)
    assert 'expired' in rush.home_block(v, NOW)
    assert export(5, [(CANNON, 3, 1, 600)]) is not None
    assert rush.home_block(export(5, [(CANNON, 3, 1, 600)]), NOW) is None
    hall = export(5, [(rush.TOWN_HALL, 5, 1, 100)], ts=int(NOW) - 1000)
    assert 'expired' in rush.home_block(hall, NOW)
    assert hall.town_hall == 5  # never promoted from the timer


def test_mixed_cannon_levels_are_not_four_qualified():
    base = [(ARCHER, 21, 4), (EAGLE, 7, 1)]
    mixed = export(16, [(CANNON, 21, 2), (CANNON, 20, 2)] + base)
    assert rush._finished(mixed, CANNON, 21) == 2
    n = names(mixed)
    assert 'Cannon' in n and 'Ricochet Cannon' not in n
    assert 'Multi-Archer Tower' in n and 'Town Hall' not in n
    ready = export(16, [(CANNON, 21, 4)] + base)
    n = names(ready)
    assert 'Ricochet Cannon' in n and 'Cannon' not in n


def test_th16_gate():
    rows = [(R, 1, 2), (MA, 1, 2), (EAGLE, 7, 1)]
    assert rush.town_hall_block(export(16)) is not None
    assert rush.town_hall_block(export(16, rows)) is None
    assert 'Eagle' in rush.town_hall_block(export(16, [(R, 1, 2), (MA, 1, 2), (EAGLE, 6, 1)]))
    assert 'Town Hall' in names(export(16, rows))


def test_th17_th18_gates():
    rows = [(R, 1, 3), (MA, 1, 3)]
    assert rush.town_hall_block(export(17, rows)) is not None
    assert rush.town_hall_block(export(17, rows + [(MG, 1, 1)])) is None
    assert rush.town_hall_block(export(18, [(SW, 1, 1)])) is not None
    assert rush.town_hall_block(export(18, [(SW, 1, 2)])) is None
    assert 'Super Wizard Tower' in names(export(18, [(rush.WIZARD, 17, 4)]))
    assert 'Wizard Tower' in names(export(18, [(rush.WIZARD, 17, 3)]))


def test_in_progress_merge_is_not_finished():
    v = export(16, [(R, 1, 1), (R, 1, 1, 3600), (MA, 1, 2), (EAGLE, 7, 1)])
    assert rush._finished(v, R) == 1
    assert rush.town_hall_block(v) is not None


def test_hero_hall_floor_blocks_town_hall():
    low = export(13, [(rush.HERO_HALL, 6, 1)])
    assert 'Town Hall' not in names(low) and 'Hero Hall' in names(low)
    ok = export(13, [(rush.HERO_HALL, 7, 1)])
    assert 'Town Hall' in names(ok)
    assert names(ok).index('Laboratory') < names(ok).index('Town Hall')


def test_early_th_follows_offense():
    n = names(export(2))
    assert n[:3] == ('Laboratory', 'Army Camp', 'Clan Castle')
    assert n.index('Barracks') < n.index('Town Hall')


def test_shared_offense_order_at_every_supported_town_hall():
    order = ('Laboratory', 'Army Camp', 'Clan Castle', 'Barracks', 'Dark Barracks',
             'Spell Factory', 'Dark Spell Factory', 'Blacksmith', 'Hero Hall',
             'Workshop', 'Pet House')
    for th in range(2, 20):
        n = names(export(th))
        assert tuple(x for x in n if x in order) == order, th
        if 'Town Hall' in n:
            assert n.index('Town Hall') > max(n.index(x) for x in order), th
        assert rush.home_priorities(cfg(), export(th), {'Spell Factory', 'Town Hall'})[0] == 'Spell Factory'


def test_rules_cover_th1_to_th19():
    assert set(rush.HOME_RULES) == set(range(1, 20))
    for row in rush.HOME_RULES.values():
        assert set(row) == {'required', 'recommended', 'defer', 'notes'}


def test_cap_catchup_then_lowest_defense():
    v = export(19, [(rush.LAB, 10, 1), (rush.MONOLITH, 5, 1), (rush.REVENGE, 3, 1),
                    (rush.SCATTER, 3, 1), (rush.INFERNO, 4, 1), (rush.INFERNO, 2, 1)])
    n = names(v)
    assert 'Town Hall' not in n
    defenses = [x for x in n if x in ('Monolith', 'Revenge Tower', 'Scattershot', 'Inferno Tower')]
    assert defenses == ['Inferno Tower', 'Revenge Tower', 'Scattershot', 'Monolith']
    assert n.index('Laboratory') < n.index('Inferno Tower')
    assert not any(h in n for h in gamedata.HEROES.values())


def test_unavailable_names_are_filtered_not_assumed_done():
    v = export(5)
    assert rush.home_priorities(cfg(), v, {'Laboratory', 'Barracks'}) == ('Laboratory', 'Barracks')
    assert rush.home_priorities(cfg(), None, AVAIL) == ()


def test_only_and_toggles():
    v = export(2)
    assert names(v, only=('Laboratory',)) == ('Laboratory', 'Town Hall')
    assert names(v, buildings=False) == ()
    assert 'Town Hall' not in names(v, town_hall=False)


def test_no_config_mutation():
    c = cfg(only=('Laboratory',), research_only=['Barbarian'])
    before = copy.deepcopy(c)
    rush.home_priorities(c, export(5), AVAIL)
    rush.research_priorities(c, 5)
    assert c == before


def test_research_priorities_only_when_configured():
    assert rush.research_priorities(cfg(), 8)[:3] == ('Barbarian', 'Goblin', 'Balloon')
    assert rush.research_priorities(cfg(research_only=['Barbarian', 'Archer']), 8) == ('Barbarian', 'Archer')
    assert rush.research_priorities(cfg(research_only=['Barbarian']), 2) == ()
    assert 'heroes' in rush.HELD and 'auto_pet' in rush.HELD


def test_existing_parse_preserved_and_new_fields(tmp_path):
    data = raw(10, [(CANNON, 5, 2), (CANNON, 6, 1), (1000015, 3, 2)],
               buildings2=[{'data': 1000065, 'lvl': 1}, {'data': 1000034, 'lvl': 4}],
               units2=[{'data': 4000000, 'lvl': 3}], heroes2=[{'data': 28000003, 'lvl': 5}])
    v = t.parse(json.dumps(data))
    assert v.buildings[CANNON] == (6, 3)
    assert v.building_levels[CANNON] == {5: 2, 6: 1}
    assert v.builder_hall == 4
    assert v.builder_levels == {1000065: 1, 1000034: 4, 4000000: 3, 28000003: 5}
    assert v.builders == 2 and v.builder_base_builders == 1  # incomplete B.O.B Control is not a Home builder
    path = tmp_path / 'village.json'
    t.save(path, json.dumps(data), '2026-11-24')
    assert t.load_export(path) == (data, '2026-11-24')
    assert t.load(path).building_levels == v.building_levels
    d = t.Village(5)
    assert d.building_levels == {} and d.builder_hall == 0 and d.builder_levels == {}


def test_busy_camps_are_not_reselected_or_mistaken_for_completed():
    v = export(10,[(rush.CAMP,6,1,3600+i) for i in range(4)])
    assert 'Army Camp' not in names(v)
    assert 'Clan Castle' in names(v)
    assert rush.CAMP in v.upgrading
