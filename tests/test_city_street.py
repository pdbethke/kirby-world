"""CITY_STREET: a road, a row of buildings, a car park, and cover to fight from."""
from __future__ import annotations

import itertools
import json
import math
import random

import pytest

from kirby_world.construct import constructs_in
from kirby_world.falling import is_supported_at
from kirby_world.generate import ArenaGenerator, _polygons_overlap, generate_arena
from kirby_world.occupancy import blocked_by_furnishing
from kirby_world.scene import Position

SEEDS = range(40)


def _street(seed: int = 1, fighters: int = 8):
    return generate_arena(random.Random(seed), fighter_count=fighters,
                          generator=ArenaGenerator.CITY_STREET)


def _buildings(scene):
    return [c for c in scene.constructs if c.polygon_xy]


def _box(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def test_the_golden_holds():
    from tests.arena_golden import build_all, golden_for

    golden = json.loads(golden_for(ArenaGenerator.CITY_STREET).read_text())
    rebuilt = build_all(lambda rng, n: generate_arena(
        rng, fighter_count=n, generator=ArenaGenerator.CITY_STREET))
    assert rebuilt == golden


def test_there_is_a_road_between_the_buildings_and_the_car_park():
    for seed in SEEDS:
        scene = _street(seed).scene
        road, park = [s for s in scene.surfaces if s.surface_type == "road"]
        assert _box(park.polygon_xy)[1] > _box(road.polygon_xy)[3], "a sidewalk between them"
        _, road_lo, _, road_hi = _box(road.polygon_xy)
        assert _buildings(scene)
        for b in _buildings(scene):
            assert _box(b.polygon_xy)[3] < road_lo
        assert scene.bounds.max_y - road_hi > 10.0


def test_buildings_stand_inside_the_map_and_apart():
    for seed in SEEDS:
        for n in (2, 8, 31):
            scene = _street(seed, n).scene
            b = scene.bounds
            boxes = sorted(_box(c.polygon_xy) for c in _buildings(scene))
            for x0, y0, x1, y1 in boxes:
                assert b.min_x <= x0 < x1 <= b.max_x and b.min_y <= y0 < y1 <= b.max_y
            for left, right in itertools.pairwise(boxes):
                assert right[0] - left[2] >= 3.0, "an alley a man can use"


def test_a_building_is_four_faces_that_breach_and_a_whole_that_stands():
    scene = _street().scene
    offered = {c.obj_id: c for c in constructs_in(scene)}
    for b in _buildings(scene):
        faces = [w for w in scene.walls if w.part_of == b.obj_id]
        assert len(faces) == 4
        assert all(w.blocks_los and w.blocks_movement and w.def_value for w in faces)
        assert all(w.height_m == b.height_m for w in faces)
        assert not offered[b.obj_id].destructible


def test_every_roof_holds_a_man_and_the_sky_is_above_it():
    for seed in SEEDS:
        scene = _street(seed).scene
        for b in _buildings(scene):
            x0, y0, x1, y1 = _box(b.polygon_xy)
            on_top = Position((x0 + x1) / 2, (y0 + y1) / 2, b.height_m)
            assert is_supported_at(on_top, scene)
            assert scene.bounds.max_z >= b.height_m + 10.0


def test_nobody_starts_inside_anything_or_on_top_of_anybody():
    for seed in SEEDS:
        for n in (1, 2, 5, 10, 31):
            arena = _street(seed, n)
            assert len(arena.start_positions) == n
            spots = [Position(*p) for p in arena.start_positions]
            for p in spots:
                assert blocked_by_furnishing(arena.scene, p) is None
                assert is_supported_at(p, arena.scene)
                assert all(math.dist((p.x, p.y), c) >= 2.0
                           for f in arena.scene.furnishings for c in f.polygon_xy)
                for b in _buildings(arena.scene):
                    x0, y0, x1, y1 = _box(b.polygon_xy)
                    assert not (x0 <= p.x <= x1 and y0 <= p.y <= y1)
            for i, p in enumerate(spots):
                assert all(math.dist((p.x, p.y), (q.x, q.y)) >= 3.0 for q in spots[i + 1:])


def test_there_is_always_something_to_get_behind_and_nothing_overlaps():
    for seed in SEEDS:
        for n in (2, 10, 31):
            scene = _street(seed, n).scene
            polys = [f.polygon_xy for f in scene.furnishings]
            assert len(polys) >= max(6, n // 2), (seed, n)
            polys += [b.polygon_xy for b in _buildings(scene)]
            for i, a in enumerate(polys):
                assert not any(_polygons_overlap(a, c) for c in polys[i + 1:])
            assert len({f.id for f in scene.furnishings}) == len(scene.furnishings)


def test_a_street_grows_with_its_crowd():
    small, big = _street(3, 2).scene.bounds, _street(3, 31).scene.bounds
    assert big.max_x - big.min_x > small.max_x - small.min_x


def test_a_wrong_generator_is_told_every_name():
    with pytest.raises(TypeError, match="CITY_STREET"):
        generate_arena(random.Random(1), fighter_count=2, generator="city_street")  # type: ignore[arg-type]
