"""B.O.B. goals over verified village data; no input or configuration changes.
https://www.clash.ninja/guides/unlocking-the-6th-builder-b.o.b
https://supercell.com/en/games/clashofclans/blog/news/builder-base-2-0-layouts-troop-levels-and-bob/
"""
from __future__ import annotations

from . import gamedata

CTL, BH, HUT, LAB = 1000065, 1000034, 1000064, 1000046
DC, AT, MM, MACHINE_B, COPTER_B = 1000041, 1000048, 1000045, 1000053, 1000080
MACHINE, COPTER = 28000003, 28000005
# Known builder base defenses. Traps, Builder Hall, camps and storages are not defenses.
DEFENSES = frozenset({1000041, 1000043, 1000044, 1000045, 1000048, 1000050, 1000051, 1000052, 1000055,
                      1000056, 1000057, 1000054, 1000063, 1000081})
ECONOMY = (1000042, 1000035, 1000037, 1000036, 1000038)
NOTE = ("UNVERIFIED: unclaimed gear-up/task credit and Control claims have no qualified interaction yet; "
        "no ready credit or claim is assumed.")
# TODO: Add the Home gear-up button handler when an account reaches that step.
# TODO: Add the B.O.B. Control task/claim handler when an account reaches that step.
# Both are intentionally unimplemented. Use verified current panels or a reviewed
# current online implementation; pending steps must not be counted as completed.
STALE, FUTURE = 86400, 300


def _name(i: int) -> str:
    return gamedata.BUILDINGS.get(i) or gamedata.HEROES.get(i) or gamedata.TROOPS.get(i, f"#{i}")


def progress(v) -> dict:
    """Milestones from actual state. Empty builder_levels means unknown, never 0 or complete."""
    b = v.builder_levels
    known = bool(b)
    ctl = b.get(CTL, 0) if known else None
    hut = v.buildings.get(HUT, (0, 0))[0] >= 1 and v.buildings.get(HUT, (0, 0))[1] > 0 and HUT not in v.finishing
    machine, copter = b.get(MACHINE), b.get(COPTER)
    parts = [x for x in (machine, copter) if isinstance(x, int)]
    total = sum(parts) if parts else None
    return {
        "control": ctl,
        "gearups": True if ctl is not None and ctl >= 2 else None,
        "troop": any(4000000 <= i < 5000000 and lv >= 18 for i, lv in b.items()) if known else None,
        "defense": any(i in DEFENSES and lv >= 9 for i, lv in b.items()) if known else None,
        "heroes": (True if total is not None and total >= 45 else
                   (False if len(parts) == 2 else None)),
        "hero_total": total,
        "complete": None if ctl is None else bool(ctl >= 5 and hut),
        "note": NOTE,
    }


def block(v, now: float) -> str | None:
    """Reason to hold for a fresh export read, else None. Ignores the home Town Hall 1 tutorial guard."""
    if v is None:
        return "Builder village export is missing"
    ts = v.timestamp
    if not isinstance(ts, int) or isinstance(ts, bool) or ts <= 0:
        return "export timestamp missing"
    if now - ts > STALE:
        return "export stale (>24h)"
    if ts - now > FUTURE:
        return "export timestamp in the future"
    if v.builder_hall <= 0 or not v.builder_levels:
        return "Builder Hall unknown"
    if any(e <= now for ends in v.builder_finishing.values() for e in ends):
        return "builder timer expired: read a fresh export"
    return None


def _active(v):
    if v is None or not v.builder_levels:
        return None
    p = progress(v)
    return None if p["complete"] else p


def _pick(names, available) -> tuple[str, ...]:
    out: list[str] = []
    for n in names:
        if n not in out and (available is None or n in available):
            out.append(n)
    return tuple(out)


def building_priorities(cfg, v, available=None) -> tuple[str, ...]:
    p = _active(v)
    if p is None:
        return ()
    b = v.builder_levels
    bh = v.builder_hall or b.get(BH, 0)

    def need(i: int, t: int) -> list[str]:
        return [_name(i)] if b.get(i, 0) < t else []

    out: list[str] = []
    if cfg.builder.upgrade_buildings:  # B.O.B Control is not a paid target: never listed
        gear = [] if p["gearups"] else need(DC, 4) + need(AT, 6) + need(MM, 8)
        star = [] if p["troop"] or not cfg.builder.upgrade_lab else need(LAB, 9)
        if bh < 9:
            out += [_name(i) for i in ECONOMY if i in b]
            out += star + gear + need(BH, 9)
        else:
            out += star + ([] if p["defense"] else need(MM, 9)) + gear
    if cfg.builder.upgrade_buildings and cfg.builder.upgrade_heroes:
        if bh >= 8 and b.get(COPTER, 0) <= 0:
            out.append(_name(COPTER_B))
        if bh >= 5 and b.get(MACHINE, 0) <= 0:
            out.append(_name(MACHINE_B))
    if cfg.builder.upgrade_heroes and bh >= 9 and (p["hero_total"] or 0) < 45:
        out += [_name(h) for h in sorted((h for h in (MACHINE, COPTER) if h in b), key=lambda h: b[h])]
    busy_names = {_name(i) for i in v.builder_upgrading}
    return _pick((name for name in out if name not in busy_names), available)


def research_priorities(cfg, v, available=None) -> tuple[str, ...]:
    p = _active(v)
    if p is None or not cfg.builder.upgrade_lab or p["troop"]:
        return ()
    owned = [(lv, -i) for i, lv in v.builder_levels.items() if 4000000 <= i < 5000000]
    if not owned:
        return ()
    if -max(owned)[1] in v.builder_upgrading:
        return ()
    # Heuristic to finish the current investment; not a read of the battle army.
    return _pick([_name(-max(owned)[1])], available)


def home_priorities(cfg, v, available=None) -> tuple[str, ...]:
    p = _active(v)
    if p is None or not cfg.upgrade.buildings or p["gearups"]:
        return ()
    need = ((1000008, "Cannon", 7), (1000009, "Archer Tower", 10), (1000013, "Mortar", 8))
    # Any one instance at the level qualifies; do not max all.
    return _pick([n for i, n, t in need if max(v.building_levels.get(i, {0: 0})) < t and (not cfg.upgrade.only or n in cfg.upgrade.only)],
                 available)
