"""The sight line only asks a footprint about points that could be in it.

Seven seconds in ten of a street fight went on asking parked cars about
points nowhere near them. The answer must not change; only the asking."""
from __future__ import annotations

import random

from kirby_world import cover
from kirby_world.generate import ArenaGenerator, generate_arena
from kirby_world.scene import Position


def _every_sample(f, a, b):
    """The walk with nothing skipped: what the answer has always been."""
    span = cover.distance_3d(a, b)
    if span <= 0:
        return False
    steps = max(2, int(span / cover.FOOTPRINT_SAMPLE_M))
    return any(f.occupies(a.x + (b.x - a.x) * i / steps, a.y + (b.y - a.y) * i / steps)
               for i in range(steps + 1))


def _lines(rng, scene, n):
    b = scene.bounds
    def spot():
        return Position(rng.uniform(b.min_x, b.max_x), rng.uniform(b.min_y, b.max_y), 0.0)
    return [(spot(), spot()) for _ in range(n)]


def test_the_answer_is_the_same_on_every_kind_of_map():
    hits = 0
    for generator in (ArenaGenerator.WITH_COVER, ArenaGenerator.CITY_STREET):
        for seed in range(6):
            rng = random.Random(seed)
            scene = generate_arena(random.Random(seed), fighter_count=8, generator=generator).scene
            for a, b in _lines(rng, scene, 60):
                for f in scene.furnishings:
                    said = cover._footprint_between(f, a, b)
                    assert said == _every_sample(f, a, b), (generator, seed, f.id, a, b)
                    hits += said
    assert hits > 100


def test_a_line_along_an_edge_still_counts():
    scene = generate_arena(random.Random(1), fighter_count=8,
                           generator=ArenaGenerator.CITY_STREET).scene
    for f in scene.furnishings:
        (x0, y0), (x1, y1) = f.polygon_xy[0], f.polygon_xy[1]
        a, b = Position(x0, y0, 0.0), Position(x1, y1, 0.0)
        assert cover._footprint_between(f, a, b) == _every_sample(f, a, b) is True


def test_a_car_nowhere_near_the_line_is_never_asked(monkeypatch):
    scene = generate_arena(random.Random(1), fighter_count=8,
                           generator=ArenaGenerator.CITY_STREET).scene
    f = scene.furnishings[0]
    asked = []
    monkeypatch.setattr(type(f), "occupies", lambda self, x, y: asked.append((x, y)) or False)
    far = max(y for _, y in f.polygon_xy) + 5.0
    assert not cover._footprint_between(f, Position(-20, far, 0.0), Position(20, far, 0.0))
    assert asked == []
