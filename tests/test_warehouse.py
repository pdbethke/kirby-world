"""WAREHOUSE: a hall to fight inside, a catwalk over it, and a yard outside."""
from __future__ import annotations

import functools
import json
import math
import random

import pytest

from kirby_world.falling import is_supported_at
from kirby_world.generate import ArenaGenerator, _polygons_overlap, generate_arena
from kirby_world.geometry import first_blocking_wall
from kirby_world.movement_legality import movement_reach
from kirby_world.occupancy import blocked_by_furnishing
from kirby_world.scene import Position

SEEDS = range(40)
CROWDS = (1, 2, 5, 8, 10, 31)


@functools.cache             # read only: nothing here changes an arena
def _warehouse(seed: int = 1, fighters: int = 8):
    return generate_arena(random.Random(seed), fighter_count=fighters,
                          generator=ArenaGenerator.WAREHOUSE)


def _box(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _floor(scene):
    return _box(next(s for s in scene.surfaces if s.id == "hall_floor").polygon_xy)


def _decks(scene):
    return [s for s in scene.surfaces if s.id.startswith("catwalk")]


def _ladders(scene):
    return [w for w in scene.walls if w.id.startswith("ladder")]


def _shell(scene):
    return [w for w in scene.walls if not w.id.startswith("ladder") and "#edge" not in w.id]


def _every():
    for seed in SEEDS:
        for n in CROWDS:
            yield seed, n, _warehouse(seed, n)


def test_the_golden_holds():
    from tests.arena_golden import build_all, golden_for

    golden = json.loads(golden_for(ArenaGenerator.WAREHOUSE).read_text())
    assert build_all(lambda rng, n: generate_arena(
        rng, fighter_count=n, generator=ArenaGenerator.WAREHOUSE)) == golden


def test_the_shell_stands_round_the_hall_and_every_piece_of_it_breaks():
    for seed, n, arena in _every():
        x0, y0, x1, y1 = _floor(arena.scene)
        b = arena.scene.bounds
        assert b.min_x < x0 and b.max_x > x1 and b.min_y < y0 and b.max_y > y1
        for w in _shell(arena.scene):
            (p, q) = w.segment
            assert (p.x == q.x and p.x in (x0, x1)) or (p.y == q.y and p.y in (y0, y1)), (seed, n)
            assert w.blocks_los and w.blocks_movement and w.def_value and w.body
            assert w.climb_difficulty > 0, "a sheer wall takes the Climbing Skill (6E1 p.68)"


def test_a_hole_in_one_piece_of_wall_is_not_the_loss_of_the_side():
    """A wall face that loses its BODY is breached; a side in one piece would be all one hole."""
    for _seed, _n, arena in _every():
        for w in _shell(arena.scene):
            p, q = w.segment
            assert math.dist((p.x, p.y), (q.x, q.y)) <= 5.0 + 1e-6
            assert (w.part_of == "hall") is not w.id.startswith("door"), "a door comes down whole"


def test_a_man_can_walk_out_of_two_loading_doors_and_a_side_door():
    for seed, n, arena in _every():
        scene = arena.scene
        x0, y0, x1, y1 = _floor(scene)

        def open_at(a, b, scene=scene):
            return movement_reach("running", Position(*a, 0.0), Position(*b, 0.0), 10.0,
                                  scene).reachable

        front = [i for i in range(round((x1 - x0) / 5))
                 if open_at((x0 + 5 * i + 2.5, y1 - 1), (x0 + 5 * i + 2.5, y1 + 1))]
        side = [y0 + 0.5 * i for i in range(1, round((y1 - y0) * 2))
                if open_at((x0 + 1, y0 + 0.5 * i), (x0 - 1, y0 + 0.5 * i))
                or open_at((x1 - 1, y0 + 0.5 * i), (x1 + 1, y0 + 0.5 * i))]
        assert len(front) >= 2, (seed, n)
        assert side, (seed, n)


def test_a_ladder_takes_a_man_with_no_skill_onto_the_catwalk():
    for seed, n, arena in _every():
        scene = arena.scene
        assert _decks(scene)
        for deck in _decks(scene):
            d = _box(deck.polygon_xy)
            mine = [w for w in _ladders(scene)
                    if d[0] <= w.segment[0].x <= d[2] and d[1] <= w.segment[0].y <= d[3]]
            assert mine, (seed, n, deck.id)
        for w in _ladders(scene):
            assert w.climb_difficulty == 0 and w.cover_level == 0
            assert not w.blocks_los and not w.blocks_movement
            p, q = w.segment
            x, y = (p.x + q.x) / 2, (p.y + q.y) / 2
            foot, top = Position(x, y, 0.0), Position(x, y, w.height_m)
            assert blocked_by_furnishing(scene, foot) is None, (seed, n, w.id)
            up = movement_reach("climbing", foot, top, w.height_m, scene)
            assert up.reachable and is_supported_at(up.landing, scene)


def test_everybody_starts_indoors_on_clear_floor_and_apart():
    for seed, n, arena in _every():
        assert len(arena.start_positions) == n
        x0, y0, x1, y1 = _floor(arena.scene)
        spots = [Position(*p) for p in arena.start_positions]
        for i, p in enumerate(spots):
            assert x0 + 1 < p.x < x1 - 1 and y0 + 1 < p.y < y1 - 1 and p.z == 0.0
            assert blocked_by_furnishing(arena.scene, p) is None
            assert all(math.dist((p.x, p.y), c) >= 2.0
                       for f in arena.scene.furnishings for c in f.polygon_xy), (seed, n)
            assert all(math.dist((p.x, p.y), (q.x, q.y)) >= 3.0 for q in spots[i + 1:]), (seed, n)


def test_a_fight_opens_with_somebody_to_shoot_at():
    """A map of walls nobody sees past is fought by breaching walls (see the module docstring)."""
    for seed, n, arena in _every():
        if n < 2:
            continue
        spots = [Position(*p) for p in arena.start_positions]
        walls = [*arena.scene.walls]
        for i, p in enumerate(spots):
            seen = [q for j, q in enumerate(spots) if j != i
                    and first_blocking_wall(p, q, walls) is None]
            assert seen, (seed, n, i)


def test_there_is_cover_indoors_and_out_and_nothing_overlaps():
    for seed, n, arena in _every():
        scene = arena.scene
        x0, y0, x1, y1 = _floor(scene)
        hall = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        inside = [f for f in scene.furnishings if _polygons_overlap(f.polygon_xy, hall)]
        assert len(inside) >= max(4, n // 2), (seed, n)
        assert len(scene.furnishings) - len(inside) >= 2, (seed, n)
        for f in inside:
            b = _box(f.polygon_xy)
            assert x0 < b[0] and y0 < b[1] and b[2] < x1 and b[3] < y1, (seed, n, f.name)
        b = scene.bounds
        polys = [f.polygon_xy for f in scene.furnishings]
        for i, p in enumerate(polys):
            q = _box(p)
            assert b.min_x <= q[0] and b.min_y <= q[1] and q[2] <= b.max_x and q[3] <= b.max_y
            assert not any(_polygons_overlap(p, r) for r in polys[i + 1:]), (seed, n)
        assert len({f.id for f in scene.furnishings}) == len(scene.furnishings)


def test_a_hall_grows_with_its_crowd():
    def area(n):
        x0, y0, x1, y1 = _floor(_warehouse(3, n).scene)
        return (x1 - x0) * (y1 - y0)
    assert area(31) > 2 * area(2)


def test_a_wrong_generator_is_told_of_it():
    with pytest.raises(TypeError, match="WAREHOUSE"):
        generate_arena(random.Random(1), fighter_count=2, generator="warehouse")  # type: ignore[arg-type]
