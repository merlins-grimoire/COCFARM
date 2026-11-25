"""Guide priorities over verified village data; no input or configuration changes.

https://docs.google.com/document/d/1zP792qWKVN14hVX_RW4Mui65yRTqqtHaEaj_jwUY-us/edit
https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/
Promotion prerequisites are also checked by the game. Runtime qualification is separate
from these synthetic rules; unsupported observations hold their dependent work.
"""
from __future__ import annotations

from . import gamedata

GUIDE_URL = 'https://docs.google.com/document/d/1zP792qWKVN14hVX_RW4Mui65yRTqqtHaEaj_jwUY-us/edit'
RELEASE_URL = 'https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/'

MAX_AGE = 24 * 3600
SKEW = 300  # s a clock may run ahead before the timestamp is called invalid

CAMP, TOWN_HALL, BARRACKS, LAB, CC = 1000000, 1000001, 1000006, 1000007, 1000014
CANNON, ARCHER, WIZARD = 1000008, 1000009, 1000011
SPELL_F, DARK_SPELL_F, DARK_BARRACKS = 1000020, 1000029, 1000026
WORKSHOP, PET_HOUSE, BLACKSMITH, HERO_HALL = 1000059, 1000068, 1000070, 1000071
EAGLE, XBOW, INFERNO = 1000031, 1000021, 1000027
MONOLITH, REVENGE, SCATTER = 1000077, 1000086, 1000067
MULTI_GEAR, MULTI_ARCHER, RICOCHET, SUPER_WIZARD = 1000079, 1000084, 1000085, 1000102
RESOURCES = (1000004, 1000002, 1000023)  # gold mine, elixir collector, dark elixir drill

EAGLE_LEVEL = 7
# Hero Hall level needed to leave the current Town Hall (source-supported, native qualification pending).
HH_FLOORS = {4: 1, 8: 2, 9: 3, 11: 5, 13: 7, 15: 9}
# Merged defense -> (component id, component level, components per merge); None: components unknown.
MERGES = {RICOCHET: (CANNON, 21, 2), MULTI_ARCHER: (ARCHER, 21, 2),
          SUPER_WIZARD: (WIZARD, 17, 2), MULTI_GEAR: None}
# Finished merged defenses needed to leave each Town Hall.
GATES = {16: {RICOCHET: 2, MULTI_ARCHER: 2}, 17: {RICOCHET: 3, MULTI_ARCHER: 3, MULTI_GEAR: 1},
         18: {SUPER_WIZARD: 2}}
# Permanent defense order at Town Hall 19.
CORE = (MONOLITH, REVENGE, SCATTER, INFERNO, XBOW, RICOCHET, MULTI_ARCHER, SUPER_WIZARD)

# Policies that must stay held: no legacy fallback.
HELD = {'heroes': 'full 8-day base durations are unavailable: heroes are never auto-chosen, '
                  'and neither the remaining timer nor max-all-heroes replaces them',
        'auto_pet': 'individual pet preference/level verification is unavailable: held'}


def _r(required: str, recommended: str = '', defer: str = '', notes: str = 'guide adaptation') -> dict:
    return {'required': required, 'recommended': recommended, 'defer': defer, 'notes': notes}


HOME_RULES: dict[int, dict] = {
    1: _r('Tutorial state must be verified', 'Camps/Clan Castle, then advance; useful offense while waiting', 'Optional defenses, walls, unrelated research', 'Tutorial execution unsupported; hold'),
    2: _r('Game-required placements; sufficient gold/capacity and builder', 'Camps/Clan Castle, then advance; useful offense while waiting', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    3: _r('Game-required placements; sufficient gold/capacity and builder', 'Camps/Clan Castle, then advance; useful offense while waiting', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    4: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 1', 'Camps/Clan Castle, then advance; useful offense while waiting', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    5: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 1', 'Camps/Clan Castle, then advance; useful offense while waiting', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    6: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 1', 'Camps/Clan Castle, then advance; useful offense while waiting', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    7: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 1', 'Camps/Clan Castle, then advance; useful offense while waiting', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    8: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 2', 'Camps/Clan Castle, then advance; useful offense while waiting; Blacksmith', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    9: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 3', 'Camps/Clan Castle, then advance; useful offense while waiting; Blacksmith', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    10: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 3', 'Camps/Clan Castle, then advance; useful offense while waiting; Blacksmith', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    11: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 5', 'Camps/Clan Castle, then advance; useful offense while waiting; Blacksmith', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    12: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 5', 'Camps/Clan Castle, then advance; useful offense while waiting; Blacksmith', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    13: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 7', 'Attack capacity, useful unlocks and required promotion work; Blacksmith', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    14: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 7', 'Attack capacity, useful unlocks and required promotion work; Blacksmith; Pet House', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    15: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 9', 'Attack capacity, useful unlocks and required promotion work; Blacksmith; Pet House', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    16: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 9; two Ricochet/two Multi-Archer; Eagle 7', 'Attack capacity, useful unlocks and required promotion work; Blacksmith; Pet House', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    17: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 9; three Ricochet/three Multi-Archer; one Multi-Gear', 'Attack capacity, useful unlocks and required promotion work; Blacksmith; Pet House', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    18: _r('Game-required placements; sufficient gold/capacity and builder; Hero Hall 9; two Super Wizard Towers', 'Attack capacity, useful unlocks and required promotion work; Blacksmith; Pet House', 'Optional defenses, walls, unrelated research', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
    19: _r('Current cap; no next Town Hall', 'Offense and permitted heroes/pets, then low-level permanent defense catch-up and core defenses', 'Temporary content and unverified new-defense ranks', 'Synthetic rules; actual placement/merge eligibility checked in game; hero duration/pet choice held when unknown'),
}


def _name(i: int) -> str:
    return gamedata.BUILDINGS.get(i, f'Building #{i - 1000000}')


def _finished(v, building: int, level: int = 1) -> int:
    '''Finished instances at ``level`` or more, minus every instance under way (conservative).'''
    have = sum(c for lvl, c in v.building_levels.get(building, {}).items() if lvl >= level)
    return max(0, have - len(v.finishing.get(building, ())))


def home_block(village, now: float) -> str | None:
    '''Why nothing may be spent now (hold), or None. ``now`` is given by the caller.'''
    if village is None:
        return 'no village export: hold'
    ts = village.timestamp
    if not isinstance(ts, int) or isinstance(ts, bool) or ts <= 0:
        return 'export timestamp missing or invalid: hold'
    if ts > now + SKEW:
        return 'export timestamp is in the future: hold'
    if now - ts > MAX_AGE:
        return 'export is older than 24 h: refresh it'
    th = village.town_hall
    if th == 1:
        return 'Town Hall 1 (tutorial) is unsupported'
    if not 2 <= th <= 19:
        return f'Town Hall {th} is outside the supported 2..19'
    ends = [e for v in village.finishing.values() for e in v]
    if village.town_hall_until:
        ends.append(village.town_hall_until)
    if any(e <= now for e in ends):
        return 'an upgrade timer has expired: refresh the export before spending (completion is never inferred)'
    return None


def hero_hall_floor(th: int) -> int:
    return max((level for unlocked, level in HH_FLOORS.items() if unlocked <= th), default=0)


def _hh_short(v) -> bool:
    floor = hero_hall_floor(v.town_hall)
    return bool(floor) and _finished(v, HERO_HALL, floor) < 1


def _short(v) -> list[tuple[int, int]]:
    '''(merged id, how many more finished ones) this Town Hall's gate still needs.'''
    return [(m, n - _finished(v, m)) for m, n in GATES.get(v.town_hall, {}).items() if n - _finished(v, m) > 0]


def town_hall_block(village) -> str | None:
    '''Why the Town Hall must not be upgraded yet, or None.'''
    th = village.town_hall
    if th >= 19:
        return 'Town Hall 19 is the cap'
    if _hh_short(village):
        return (f'Hero Hall level {hero_hall_floor(th)} needed (source-supported; native qualification pending)')
    if th == 16 and _finished(village, EAGLE, EAGLE_LEVEL) < 1:
        return f'Eagle Artillery level {EAGLE_LEVEL} needed'
    for merged, miss in _short(village):
        return f'{miss} more finished {_name(merged)} needed (an upgrade under way is not finished)'
    return None


def _prereq_ids(v) -> list[int]:
    '''Components until the needed count is reached, then the merged defense itself.'''
    ids = [EAGLE] if v.town_hall == 16 and _finished(v, EAGLE, EAGLE_LEVEL) < 1 else []
    for merged, miss in _short(v):
        parts = MERGES.get(merged)
        if parts and _finished(v, parts[0], parts[1]) < parts[2] * miss:
            ids.append(parts[0])
        else:
            ids.append(merged)  # components ready (or unknown): the merge is the game UI's to validate
    return ids


def _offense(v) -> list[int]:
    th = v.town_hall
    ids = [CAMP, CC]
    if th >= 8:
        ids.append(BLACKSMITH)
    if th < 13 or th == 19 or _hh_short(v):
        ids.append(HERO_HALL)
    ids += [LAB, BARRACKS, DARK_BARRACKS, SPELL_F, DARK_SPELL_F, WORKSHOP]
    if th >= 14:
        ids.append(PET_HOUSE)
    return ids


def _defense_order(v) -> list[int]:
    '''Permanent defenses, lowest per-instance level first, ties by the core order.'''
    live = [i for i in CORE if v.building_levels.get(i)
            and len(v.finishing.get(i, ())) < sum(v.building_levels[i].values())]
    return sorted(live, key=lambda i: (min(v.building_levels[i]), CORE.index(i)))


def home_priorities(cfg, village, available: set[str]) -> tuple[str, ...]:
    '''Builder-list names in upgrade order (names only). Empty when the village is unknown;
    freshness is home_block's job. Heroes are never chosen (see HELD).'''
    if village is None or not 2 <= village.town_hall <= 19:
        return ()
    th = village.town_hall
    offense = _offense(village)
    tail = [TOWN_HALL] if town_hall_block(village) is None else []
    if th <= 12:
        ids = offense[:2] + ([HERO_HALL] if _hh_short(village) else []) + tail + offense[2:]
    elif th < 19:
        ids = offense[:2] + ([BLACKSMITH] if th >= 8 else []) + _prereq_ids(village) + tail + offense[2:]
    else:
        ids = offense + _defense_order(village)
    names: list[str] = []
    for i in ids:
        n = _name(i)
        if village.finishing.get(i) and len(village.finishing[i]) >= sum(village.building_levels.get(i, {}).values()):
            continue  # under way, not completed; another independent target can proceed
        if n in available and n not in names:
            names.append(n)
    up = getattr(cfg, 'upgrade', None)
    hall = _name(TOWN_HALL)
    if not getattr(up, 'buildings', True):
        names = []
    if not getattr(up, 'town_hall', True):
        names = [n for n in names if n != hall]
    only = getattr(up, 'only', None)
    if only:
        allowed = {only} if isinstance(only, str) else set(only)
        names = [n for n in names if n == hall or n in allowed]
    return tuple(names)


def research_priorities(cfg, th: int) -> tuple[str, ...]:
    '''Configured targets, or the guide's basic farming/donation priorities.
    Research never changes the attack army or enables the laboratory switch.'''
    up = getattr(cfg, 'upgrade', None)
    raw = getattr(up, 'research_only', None) or getattr(cfg, 'research_only', None) or ()
    if th < 3:
        return ()
    if isinstance(raw, str):
        raw = (raw,)
    if raw:
        return tuple(str(x) for x in raw if x)
    # Empty means unrestricted in existing settings, not disabled research.
    return ('Barbarian', 'Goblin', 'Balloon') if th <= 6 else ('Barbarian', 'Goblin', 'Balloon', 'Wall Breaker', 'Archer')
