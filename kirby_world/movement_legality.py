"""movement_reach — per-mode movement legality + vertical physics + fall.

Pure resolver (Scene + Positions in, MovementOutcome out) for the movement
spec §2. Given a movement `mode`, a `from_pos`/`to_pos`, and the mode's
`distance_m` capacity, decides whether `to_pos` is reachable, what the actual
landing position is (clamped to what the mode/distance achieves toward the
target), and whether the landing triggers a fall.

Per-mode rules (spec §2 / Decisions §3):
  - running       same-elevation only; blocked by impermeable walls crossing the
                  path; lands short at the wall; falls off an unsupported ledge.
  - leaping       horizontal up to distance_m, vertical up to distance_m/2;
                  clears a wall whose top (relative to the start) is within the
                  leap's vertical capacity; falls if the landing is unsupported.
  - flight        free 3D within range, up to the scene ceiling, through no wall
                  or floor; over one by the cheapest up-level-down route;
                  climbing uses double and a dive half (`metres_used`, 6E2
                  p.25); no fall (sustained).
  - teleportation any *supported* destination within range; ignores walls (no
                  path); no fall.
  - swimming      only toward/within a water surface; otherwise unavailable.
  - tunneling     v1 simple — same/ground elevation within range (material-DEF
                  deferred).
  - climbing      legal only ALONG a climbable face (6E1 p68): both endpoints
                  must lie within reach of the same climbable wall's segment,
                  and the move must not cross through the wall's own plane —
                  a lateral half-move at ground level is not a climb, it's a
                  hole. Never falls from geometry (see `_climbing`).

Reuses `scene/falling.py` (`is_supported_at`, `resolve_fall`) and the wall
geometry helpers from `scene/geometry.py` (`segment_intersection_xy`,
`wall_height_blocks`).
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

from kirby_world.falling import FallingResult, is_supported_at, resolve_fall
from kirby_world.geometry import (
    WALL_FACE_CLEARANCE_M,
    distance_3d,
    first_blocking_surface,
    point_in_polygon_xy,
    segment_intersection_xy,
    segments_intersect_xy,
    short_of_the_wall,
    wall_height_blocks,
)
from kirby_world.scene import Position, Scene, Surface, Wall, is_climbable

_EPS = 1e-6
_FALL_COMBATANT_ID = "mover"   # default; overridden by movement_reach(combatant_id=)

# How close (xy, metres) a destination must be to a wall's segment to count as
# "on that face". A climber hugs the wall; this is not a reach radius.
CLIMB_FACE_REACH_M = 1.0

# Modes that do not need a FLOOR under their destination. `_flight` hovers —
# it sustains itself in mid-air with nothing underneath. `_climbing` holds a
# face instead of a floor — a climber 2 m up a wall has nothing under them
# either, and `_climbing` deliberately grants that. In both cases this flag
# is only a cheap pre-filter for candidate search (e.g. `nearest_visible_point`);
# `movement_reach` (`_flight`/`_climbing`) remains the real authority and does
# its own, stricter check (a face for climbing, the ceiling for flight).
_NO_FLOOR_REQUIRED_MODES = frozenset({"flight", "climbing"})


def mode_requires_support(mode: str) -> bool:
    """Does `mode` need a supporting surface under its destination?

    False for ``"flight"`` and ``"climbing"`` — flight hovers, climbing
    holds a face — since neither needs a floor under the destination point.
    True for running, leaping, teleportation, tunneling and swimming —
    swimming additionally keeps its own ``_point_in_water`` gate. An unknown
    mode conservatively requires support: we never propose a mid-air
    destination for a mode we do not model.

    This is a pre-filter, not the gate: for climbing in particular, a
    candidate search with `require_support=False` may still hand `_climbing`
    a mid-air point, and `_climbing` will reject anything not on a
    climbable face. `movement_reach` is always the real authority.
    """
    return mode not in _NO_FLOOR_REQUIRED_MODES


@dataclass
class MovementOutcome:
    """Where a move ends. ``via`` is the points he turned at on the way, in
    order and without the ends: empty for a straight line, which only Flight
    leaves. ``metres_used`` is what the move counts against his movement
    (`metres_used`), up to ``landing``; a fall after it is gravity's. ``under_way``
    is True when he ran out of metres part way along a clear route in Flight, so
    the same move again takes him on, even where a climb brought him no
    nearer in a straight line."""
    reachable: bool
    landing: Position
    fall: FallingResult | None
    via: tuple[Position, ...]
    metres_used: float
    under_way: bool


def _direct(*, from_pos: Position, reachable: bool, landing: Position,
            fall: FallingResult | None) -> MovementOutcome:
    """A move in one straight line that uses the metres it covers: every mode
    but Flight."""
    return MovementOutcome(reachable=reachable, landing=landing, fall=fall,
                           via=(), metres_used=distance_3d(from_pos, landing),
                           under_way=False)


def _xy_distance(a: Position, b: Position) -> float:
    return math.hypot(b.x - a.x, b.y - a.y)


def _clamp_xy_toward(from_pos: Position, to_pos: Position, max_d: float) -> Position:
    """Point along the from→to xy ray clamped to `max_d` (xy distance), keeping
    to_pos.z. If already within `max_d`, returns `to_pos`."""
    d = _xy_distance(from_pos, to_pos)
    if d <= max_d + _EPS or d < _EPS:
        return to_pos
    frac = max_d / d
    return Position(
        x=from_pos.x + (to_pos.x - from_pos.x) * frac,
        y=from_pos.y + (to_pos.y - from_pos.y) * frac,
        z=to_pos.z,
        facing=to_pos.facing,
    )


def _first_blocking_wall_xy(
    from_pos: Position, to_pos: Position, scene: Scene, target_z: float,
) -> tuple[Wall, Position] | None:
    """Nearest movement-blocking wall whose vertical extent covers `target_z`
    and whose segment crosses the from→to xy path. Returns (wall, impact_pos)
    where impact_pos is the xy intersection at `target_z`, or None."""
    closest: tuple[Wall, Position] | None = None
    closest_dist = math.inf
    for wall in scene.walls:
        if not wall.blocks_movement:
            continue
        if not wall_height_blocks(target_z, wall):
            continue
        wa = (wall.segment[0].x, wall.segment[0].y)
        wb = (wall.segment[1].x, wall.segment[1].y)
        if not segments_intersect_xy(
            (from_pos.x, from_pos.y), (to_pos.x, to_pos.y), wa, wb
        ):
            continue
        impact = segment_intersection_xy(
            (from_pos.x, from_pos.y), (to_pos.x, to_pos.y), wa, wb
        )
        if impact is None:
            continue
        d = math.hypot(impact[0] - from_pos.x, impact[1] - from_pos.y)
        if d < closest_dist:
            closest_dist = d
            impact_pos = Position(
                x=impact[0], y=impact[1], z=target_z, facing=from_pos.facing
            )
            closest = (wall, impact_pos)
    return closest


def _maybe_fall(
    landing: Position, scene: Scene, combatant_id: str = _FALL_COMBATANT_ID
) -> FallingResult | None:
    if is_supported_at(landing, scene):
        return None
    return resolve_fall(
        combatant_id=combatant_id,
        from_pos=landing,
        scene=scene,
        gravity_scale=scene.ambient.gravity_scale,
    )


def _point_in_water(pos: Position, scene: Scene) -> bool:
    for surf in scene.surfaces:
        if surf.surface_type != "water":
            continue
        if abs(surf.elevation_m - pos.z) > _EPS:
            continue
        if point_in_polygon_xy((pos.x, pos.y), surf.polygon_xy):
            return True
    return False


def movement_reach(
    mode: str,
    from_pos: Position,
    to_pos: Position,
    distance_m: float,
    scene: Scene,
    combatant_id: str = "mover",
    mover_can_move: bool = True,
    teleport_ap_levels: int = 0,
) -> MovementOutcome:
    """Resolve whether `to_pos` is reachable from `from_pos` via `mode` with
    `distance_m` of movement capacity. Returns a MovementOutcome with the actual
    landing position and any resulting fall.

    `combatant_id` is threaded to `resolve_fall` so that callers consuming
    `MovementOutcome.fall` can treat `fall.combatant_id` as the mover's id.
    Defaults to ``"mover"`` so existing call sites without the argument are
    unaffected.

    `mover_can_move` defaults to True. Whether the mover may move AT ALL is
    a question about the mover, not the place --- a Stunned man (6E2 p.104)
    cannot, and asking that is the combat engine's job, done before it
    calls here. When False the move is refused the same way every other
    "can't get there" case in this function is: an unreachable
    `MovementOutcome` whose `landing` is `from_pos` and no `fall`, because
    nobody moved. No exception: this module never raises for a legality
    failure.
    """
    if not mover_can_move:
        return _direct(from_pos=from_pos, reachable=False, landing=from_pos, fall=None)

    if mode == "running":
        return _running(from_pos, to_pos, distance_m, scene, combatant_id)
    if mode == "leaping":
        return _leaping(from_pos, to_pos, distance_m, scene, combatant_id)
    if mode == "flight":
        return _flight(from_pos, to_pos, distance_m, scene)
    if mode == "teleportation":
        return _teleportation(from_pos, to_pos, distance_m, scene,
                              ap_levels=teleport_ap_levels)
    if mode == "swimming":
        return _swimming(from_pos, to_pos, distance_m, scene)
    if mode == "tunneling":
        return _tunneling(from_pos, to_pos, distance_m, scene)
    if mode == "climbing":
        return _climbing(from_pos, to_pos, distance_m, scene)
    return _direct(from_pos=from_pos, reachable=False, landing=from_pos, fall=None)


def _running(
    from_pos: Position, to_pos: Position, distance_m: float, scene: Scene,
    combatant_id: str = _FALL_COMBATANT_ID,
) -> MovementOutcome:
    same_z = abs(to_pos.z - from_pos.z) <= _EPS

    # A blocking wall crossing the path stops the run at the wall — regardless of
    # elevation legality (you physically can't reach across it).
    blocker = _first_blocking_wall_xy(from_pos, to_pos, scene, from_pos.z)
    if blocker is not None:
        _wall, impact = blocker
        dist_to_wall = _xy_distance(from_pos, impact)
        if dist_to_wall <= distance_m + _EPS:
            # Stop just before the wall (clamp to within reach if the wall is
            # farther than we can run anyway).
            # On HIS side of the face, not on its line (see
            # `geometry.short_of_the_wall`).
            if dist_to_wall <= distance_m:
                sx, sy = short_of_the_wall((from_pos.x, from_pos.y),
                                           (impact.x, impact.y))
                landing = Position(sx, sy, impact.z, impact.facing)
            else:
                landing = _clamp_xy_toward(from_pos, impact, distance_m)
            return _direct(
                from_pos=from_pos, reachable=False, landing=landing,
                fall=_maybe_fall(landing, scene, combatant_id),
            )
        # Wall is beyond our reach; fall through to the clamp-to-distance path.

    if not same_z:
        # Running can't change elevation. Clamp toward the target in xy (at the
        # start's z) and report unreachable.
        landing = _clamp_xy_toward(from_pos, to_pos, distance_m)
        landing = Position(landing.x, landing.y, from_pos.z, landing.facing)
        return _direct(
            from_pos=from_pos, reachable=False, landing=landing,
            fall=_maybe_fall(landing, scene, combatant_id),
        )

    # Same elevation, unblocked: reach if within distance, else clamp short.
    d3 = distance_3d(from_pos, to_pos)
    if d3 <= distance_m + _EPS:
        landing = to_pos
        reachable = True
    else:
        landing = _clamp_xy_toward(from_pos, to_pos, distance_m)
        reachable = False
    return _direct(
        from_pos=from_pos, reachable=reachable, landing=landing,
        fall=_maybe_fall(landing, scene, combatant_id),
    )


def _leaping(
    from_pos: Position, to_pos: Position, distance_m: float, scene: Scene,
    combatant_id: str = _FALL_COMBATANT_ID,
) -> MovementOutcome:
    horizontal_cap = distance_m
    vertical_cap = distance_m / 2.0

    horiz = _xy_distance(from_pos, to_pos)
    rise = to_pos.z - from_pos.z

    # A wall blocks the leap only if (wall_base_z + wall.height_m - from_pos.z),
    # i.e. the wall top's height above the leaper's start, exceeds vertical_cap.
    # If it does not, the leap arc clears it.
    wall_clears = True
    for wall in scene.walls:
        if not wall.blocks_movement:
            continue
        wa = (wall.segment[0].x, wall.segment[0].y)
        wb = (wall.segment[1].x, wall.segment[1].y)
        if not segments_intersect_xy(
            (from_pos.x, from_pos.y), (to_pos.x, to_pos.y), wa, wb
        ):
            continue
        wall_base_z = min(wall.segment[0].z, wall.segment[1].z)
        wall_top_z = wall_base_z + wall.height_m
        if (wall_top_z - from_pos.z) > vertical_cap + _EPS:
            wall_clears = False
            break

    reachable = (
        horiz <= horizontal_cap + _EPS
        and rise <= vertical_cap + _EPS
        and wall_clears
    )

    if reachable:
        landing = to_pos
    else:
        # As far toward it as he gets: up to a wall too tall for him, and down
        # again at his own level when the target is higher than he can leap.
        landing = _clamp_xy_toward(from_pos, to_pos, horizontal_cap)
        if rise > vertical_cap + _EPS or not wall_clears:
            landing = Position(landing.x, landing.y, from_pos.z, landing.facing)
        if not wall_clears:
            stopped = first_solid(from_pos, landing, scene)
            landing = stopped if stopped is not None else landing

    return _direct(
        from_pos=from_pos, reachable=reachable, landing=landing,
        fall=_maybe_fall(landing, scene, combatant_id),
    )


def metres_used(mode: str, a: Position, b: Position, scene: Scene) -> float:
    """What the straight line from ``a`` to ``b`` counts against a mover's
    metres of ``mode``.

    THE ONE COPY of what a move costs in distance: the reach question and the
    END a move is charged both ask here. Every mode but Flight uses the metres
    it covers. In Flight, against gravity, 2m are used for each 1m gained, and
    a dive covers +1m for each 1m used (6E2 p.25, p.28).

    RULING, a slope: the book states straight up and straight down. A climb
    adds its rise to the length of the line and a dive gives back half its
    drop, which are the book's figures at the vertical and nothing at the
    level. The place's own gravity scales both.
    """
    covered = distance_3d(a, b)
    if mode != "flight":
        return covered
    gravity = scene.ambient.gravity_scale
    rise = b.z - a.z
    if rise >= 0.0:
        return covered + gravity * rise
    return covered + rise * gravity / (1.0 + gravity)


def _along(a: Position, b: Position, t: float) -> Position:
    return Position(x=a.x + (b.x - a.x) * t, y=a.y + (b.y - a.y) * t,
                    z=a.z + (b.z - a.z) * t, facing=b.facing)


def _solid_floors(scene: Scene) -> list[Surface]:
    return [s for s in scene.surfaces
            if s.is_supporting and s.surface_type != "water"]


def first_solid(a: Position, b: Position, scene: Scene) -> Position | None:
    """Where the first solid thing on the straight line from ``a`` to ``b``
    stops a flier, on the side he came from; None when the line is clear.

    A wall stops him at the height he meets it, so he passes over its top and
    under its foot. A floor stops him from above and from below: he lands on
    it or ends just under it.
    """
    stops: list[tuple[float, Position]] = []
    level = _xy_distance(a, b)
    for wall in scene.walls:
        if not wall.blocks_movement:
            continue
        w1, w2 = wall.segment
        if level < _EPS:
            # Straight up or down: only a wall he is on the line of.
            near = _nearest_point_on_segment_xy(a.x, a.y, w1.x, w1.y, w2.x, w2.y)
            base = min(w1.z, w2.z)
            top = base + wall.height_m
            if (math.hypot(near[0] - a.x, near[1] - a.y) < _EPS
                    and min(a.z, b.z) < top - _EPS and max(a.z, b.z) > base + _EPS):
                face = max(a.z, base) if b.z > a.z else min(a.z, top)
                t = (face - a.z) / (b.z - a.z)
                stops.append((t, _along(a, b, t)))
            continue
        hit = segment_intersection_xy((a.x, a.y), (b.x, b.y), (w1.x, w1.y), (w2.x, w2.y))
        if hit is None:
            continue
        d = math.hypot(hit[0] - a.x, hit[1] - a.y)
        t = d / level
        if not wall_height_blocks(_along(a, b, t).z, wall):
            continue
        sx, sy = short_of_the_wall((a.x, a.y), hit)
        stops.append((t, _along(a, b, math.hypot(sx - a.x, sy - a.y) / level)))
    floor = first_blocking_surface(a, b, sorted(
        _solid_floors(scene), key=lambda s: abs(s.elevation_m - a.z)))
    if floor is not None:
        rise = b.z - a.z
        t = (floor.elevation_m - a.z) / rise
        if rise > 0.0:
            t_stop = max(0.0, t - WALL_FACE_CLEARANCE_M / rise)
            stops.append((t, _along(a, b, t_stop)))
        else:
            on_it = _along(a, b, t)
            stops.append((t, Position(on_it.x, on_it.y, floor.elevation_m, on_it.facing)))
    return min(stops, key=lambda s: s[0])[1] if stops else None


def _route(a: Position, b: Position, scene: Scene) -> list[Position] | None:
    """The points of a clear flight from ``a`` to ``b``, ends included: the
    straight line, or failing that the cheapest of up (or down), level, and
    down (or up). None when neither is clear.

    One simple detour, not pathfinding: it does not go round the end of a wall
    too high to clear.
    """
    if first_solid(a, b, scene) is None:
        return [a, b]
    heights = {a.z, b.z} | {s.elevation_m for s in _solid_floors(scene)}
    for wall in scene.walls:
        if wall.blocks_movement:
            heights.add(min(p.z for p in wall.segment) + wall.height_m)
    best: tuple[float, list[Position]] | None = None
    for h in sorted(heights):
        if not (scene.bounds.min_z - _EPS <= h <= scene.bounds.max_z + _EPS):
            continue
        points = [a]
        for p in (Position(a.x, a.y, h, b.facing), Position(b.x, b.y, h, b.facing), b):
            if distance_3d(points[-1], p) > _EPS:
                points.append(p)
        legs = list(itertools.pairwise(points))
        cost = sum(metres_used("flight", p, q, scene) for p, q in legs)
        if best is not None and cost >= best[0]:
            continue
        if all(first_solid(p, q, scene) is None for p, q in legs):
            best = (cost, points)
    return best[1] if best is not None else None


def _flight(
    from_pos: Position, to_pos: Position, distance_m: float, scene: Scene
) -> MovementOutcome:
    """Free movement in three dimensions, through nothing solid.

    Flight is sustained, so it never falls. Out of metres, he is left as far
    along his route as they take him; with no route, where the solid thing in
    his way stopped him.
    """
    target = to_pos
    if to_pos.z > scene.bounds.max_z + _EPS:
        # The ceiling: he goes toward the point and stops under it.
        rise = to_pos.z - from_pos.z
        target = _along(from_pos, to_pos,
                        max(0.0, (scene.bounds.max_z - from_pos.z) / rise) if rise > 0 else 0.0)
    route = _route(from_pos, target, scene)
    whole = route is not None
    if route is None:
        route = [from_pos, first_solid(from_pos, target, scene)]
    left, at, used, via = distance_m, from_pos, 0.0, []
    for i, point in enumerate(route[1:], start=1):
        cost = metres_used("flight", at, point, scene)
        if cost > left + _EPS:
            at = _along(at, point, left / cost)
            return MovementOutcome(reachable=False, landing=at, fall=None,
                                   via=tuple(via), metres_used=used + left,
                                   under_way=whole)
        used, left, at = used + cost, left - cost, point
        if i < len(route) - 1:
            via.append(point)
    return MovementOutcome(reachable=whole and target is to_pos, landing=at,
                           fall=None, via=tuple(via), metres_used=used, under_way=False)


def _noteleport_blocked(
    from_pos: Position, to_pos: Position, scene: Scene, ap_levels: int,
) -> bool:
    """True when the straight blink path crosses a Construct carrying more
    levels of Cannot Be Escaped With Teleportation than the mover's
    Teleportation has Armor Piercing (6E1 p173 — AP cancels the advantage
    level for level; both sides stack).

    Segment barriers block when the path's interpolated z at the crossing
    point lies within the barrier's vertical extent (same over-the-top
    semantics as wall LoS/movement). Polygon zones block a transit of their
    boundary within their elevation range — the "englobing" case: teleporting
    from inside to outside (or across) is refused."""
    import math as _math

    from kirby_world.geometry import (
        path_crosses_polygon,
        point_in_polygon_xy,
        segment_intersection_xy,
    )
    for c in (getattr(scene, "constructs", None) or []):
        lv = int(getattr(c, "no_teleport_levels", 0) or 0)
        if lv <= 0 or lv <= ap_levels:
            continue
        seg = getattr(c, "segment", None)
        if seg is not None:
            hit = segment_intersection_xy(
                (from_pos.x, from_pos.y), (to_pos.x, to_pos.y),
                (seg[0].x, seg[0].y), (seg[1].x, seg[1].y))
            if hit is None:
                continue
            total = _math.hypot(to_pos.x - from_pos.x, to_pos.y - from_pos.y)
            t = (_math.hypot(hit[0] - from_pos.x, hit[1] - from_pos.y) / total
                 if total > _EPS else 0.0)
            z_at = from_pos.z + t * (to_pos.z - from_pos.z)
            base = min(seg[0].z, seg[1].z)
            top = base + (getattr(c, "height_m", 0.0) or 0.0)
            if base <= z_at < top:
                return True
        else:
            poly = getattr(c, "polygon_xy", None) or []
            if not poly:
                continue
            lo, hi = getattr(c, "elevation_range_m", (0.0, 0.0))
            a_in = (lo <= from_pos.z <= hi) and point_in_polygon_xy(
                (from_pos.x, from_pos.y), poly)
            b_in = (lo <= to_pos.z <= hi) and point_in_polygon_xy(
                (to_pos.x, to_pos.y), poly)
            if a_in != b_in:
                return True
            if (a_in or b_in) and path_crosses_polygon(
                    (from_pos.x, from_pos.y), (to_pos.x, to_pos.y), poly):
                return True
    return False


def _teleportation(
    from_pos: Position, to_pos: Position, distance_m: float, scene: Scene,
    ap_levels: int = 0,
) -> MovementOutcome:
    d3 = distance_3d(from_pos, to_pos)
    reachable = d3 <= distance_m + _EPS and is_supported_at(to_pos, scene)
    # No path → ignores walls; either lands at the supported target or doesn't go.
    # EXCEPT a Barrier with Cannot Be Escaped With Teleportation (6E1 p173):
    # the blink may not pass it unless the Teleportation's Armor Piercing
    # levels meet the Barrier's NOTELEPORT levels.
    if reachable and _noteleport_blocked(from_pos, to_pos, scene, ap_levels):
        reachable = False
    landing = to_pos if reachable else from_pos
    return _direct(from_pos=from_pos, reachable=reachable, landing=landing, fall=None)


def _swimming(
    from_pos: Position, to_pos: Position, distance_m: float, scene: Scene
) -> MovementOutcome:
    d3 = distance_3d(from_pos, to_pos)
    reachable = d3 <= distance_m + _EPS and _point_in_water(to_pos, scene)
    landing = to_pos if reachable else from_pos
    return _direct(from_pos=from_pos, reachable=reachable, landing=landing, fall=None)


def _tunneling(
    from_pos: Position, to_pos: Position, distance_m: float, scene: Scene
) -> MovementOutcome:
    # v1 simple ground gate: same elevation, within range. Material-DEF deferred.
    same_z = abs(to_pos.z - from_pos.z) <= _EPS
    d3 = distance_3d(from_pos, to_pos)
    reachable = same_z and d3 <= distance_m + _EPS
    landing = to_pos if reachable else from_pos
    return _direct(from_pos=from_pos, reachable=reachable, landing=landing, fall=None)


def _climbing(
    from_pos: Position, to_pos: Position, distance_m: float, scene: Scene
) -> MovementOutcome:
    """Climbing (6E1 p68). Legal only ALONG a climbable face, never THROUGH
    one:

      - both `to_pos` AND `from_pos` must lie within ``CLIMB_FACE_REACH_M``
        (xy) of the same climbable wall's segment — a destination on the
        face is not enough; the mover must already be on it. A move whose
        `from_pos` is nowhere near any climbable face is not a climb, it's
        a jump-start.
      - `to_pos.z` must sit between that wall's base and its top INCLUSIVE
        — the top is where the walkable strip is, and reaching it is the
        point.
      - the straight xy path from `from_pos` to `to_pos` must not cross a
        blocking wall — including this same climbable wall. Without this,
        a lateral half-move at ground level (both endpoints incidentally
        within face-reach, on opposite sides of the wall) reads as a legal
        climb and is really a 2 m hole through the stone.

    Deliberately never calls ``_maybe_fall``. A climber partway up a face is
    over open air by the support model; whether they fall is governed by the
    consumer's ``climbing:`` status (a failed roll, a Stun, knockback), not by
    geometry. Falling here would drop every climber on their first metre.
    """
    d3 = distance_3d(from_pos, to_pos)
    if d3 > distance_m + _EPS:
        return _direct(from_pos=from_pos, reachable=False, landing=from_pos, fall=None)

    for wall in scene.walls:
        if not is_climbable(wall):
            continue
        a, b = wall.segment
        near_to = _nearest_point_on_segment_xy(
            to_pos.x, to_pos.y, a.x, a.y, b.x, b.y,
        )
        if math.hypot(near_to[0] - to_pos.x, near_to[1] - to_pos.y) > CLIMB_FACE_REACH_M:
            continue
        near_from = _nearest_point_on_segment_xy(
            from_pos.x, from_pos.y, a.x, a.y, b.x, b.y,
        )
        if math.hypot(near_from[0] - from_pos.x, near_from[1] - from_pos.y) > CLIMB_FACE_REACH_M:
            continue
        base = min(a.z, b.z)
        if not (base - _EPS <= to_pos.z <= base + wall.height_m + _EPS):
            continue
        # A move along a face never crosses through a blocking wall — including
        # this one. This is what catches the lateral-through-the-wall case:
        # both endpoints can be within face-reach while the straight path
        # between them still punches through the wall's own segment.
        if _first_blocking_wall_xy(from_pos, to_pos, scene, to_pos.z) is not None:
            continue
        return _direct(from_pos=from_pos, reachable=True, landing=to_pos, fall=None)

    return _direct(from_pos=from_pos, reachable=False, landing=from_pos, fall=None)


def _nearest_point_on_segment_xy(
    px: float, py: float, ax: float, ay: float, bx: float, by: float,
) -> tuple[float, float]:
    """Closest point to (px, py) on segment ab, in xy."""
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-12:
        return (ax, ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    return (ax + t * dx, ay + t * dy)
