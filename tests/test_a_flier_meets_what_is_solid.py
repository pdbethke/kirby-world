"""Flight over a real place: walls and floors stop it, climbing costs double,
diving carries further (6E2 p.25, p.28)."""
import itertools

import pytest

from kirby_world.movement_legality import metres_used, movement_reach
from kirby_world.scene import (
    AmbientConditions,
    Position,
    Scene,
    SceneBounds,
    Surface,
    Wall,
)


def _wall(x, height, base=0.0):
    return Wall(id=f"w{x}", name="wall", segment=(Position(x, -20, base), Position(x, 20, base)),
                height_m=height, blocks_los=True, blocks_movement=True,
                cover_level=4, body=6)


def _floor(z, lo, hi, kind="floor"):
    return Surface(id=f"f{z}", name="floor", polygon_xy=[(lo, lo), (hi, lo), (hi, hi), (lo, hi)],
                   elevation_m=z, surface_type=kind, cover_level=0,
                   is_supporting=True)


def _scene(walls=(), surfaces=(), gravity=1.0, top=100.0):
    return Scene(
        id="s", name="s",
        bounds=SceneBounds(-50, -50, 0, 50, 50, top),
        surfaces=[_floor(0.0, -50, 50), *surfaces], walls=list(walls), hazards=[],
        ambient=AmbientConditions(gravity_scale=gravity), combatant_positions={},
    )


def fly(a, b, metres, scene):
    return movement_reach("flight", Position(*a), Position(*b), metres, scene)


def test_climbing_uses_two_metres_for_each_one_gained():
    place = _scene()
    out = fly((0, 0, 0), (0, 0, 20), 20, place)
    assert not out.reachable
    assert out.landing.z == pytest.approx(10)
    assert out.metres_used == pytest.approx(20)
    assert fly((0, 0, 0), (0, 0, 10), 20, place).reachable


def test_a_dive_covers_two_metres_for_each_one_used():
    out = fly((0, 0, 80), (0, 0, 0), 40, _scene())
    assert out.reachable
    assert out.metres_used == pytest.approx(40)
    assert not fly((0, 0, 82), (0, 0, 0), 40, _scene()).reachable


def test_level_flight_costs_what_it_covers():
    out = fly((0, 0, 3), (12, 0, 3), 12, _scene())
    assert out.reachable and out.metres_used == pytest.approx(12)
    assert out.via == ()


def test_without_gravity_up_and_down_cost_the_same_as_level():
    place = _scene(gravity=0.0)
    for a, b in (((0, 0, 0), (0, 0, 20)), ((0, 0, 20), (0, 0, 0))):
        assert metres_used("flight", Position(*a), Position(*b), place) == pytest.approx(20)


def test_he_does_not_fly_through_a_wall():
    out = fly((-5, 0, 1), (5, 0, 1), 20, _scene([_wall(0, 10)], top=9.0))
    assert not out.under_way
    assert not out.reachable
    assert out.landing.x < 0


def test_he_climbs_a_tall_wall_over_several_moves():
    place, at = _scene([_wall(0, 10)]), (-5, 0, 0)
    for _ in range(6):
        out = fly(at, (5, 0, 0), 10, place)
        if out.reachable:
            break
        assert out.under_way
        at = (out.landing.x, out.landing.y, out.landing.z)
    assert out.reachable


def test_he_goes_over_a_wall_he_can_afford_to_clear():
    # Up 2 (4m used), across 10, down 2 (1m used): 15.
    out = fly((-5, 0, 1), (5, 0, 1), 20, _scene([_wall(0, 3)]))
    assert out.reachable
    assert out.landing == Position(5, 0, 1)
    assert out.metres_used == pytest.approx(15)
    assert [(p.x, p.z) for p in out.via] == [(-5, 3), (5, 3)]


def test_a_route_over_he_cannot_finish_leaves_him_part_way_along_it():
    out = fly((-5, 0, 1), (5, 0, 1), 10, _scene([_wall(0, 3)]))
    assert not out.reachable
    assert out.landing.z == pytest.approx(3)
    assert out.landing.x == pytest.approx(1)      # 4 used climbing, 6 across
    assert out.metres_used == pytest.approx(10)
    assert [(p.x, p.z) for p in out.via] == [(-5, 3)]
    assert out.under_way


def test_above_the_wall_is_a_straight_line():
    out = fly((-5, 0, 11), (5, 0, 11), 10, _scene([_wall(0, 10)]))
    assert out.reachable and out.via == ()


def test_a_raised_wall_is_flown_under():
    out = fly((-5, 0, 1), (5, 0, 1), 10, _scene([_wall(0, 4, base=6)]))
    assert out.reachable and out.via == ()


def test_he_does_not_rise_through_a_floor():
    out = fly((0, 0, 0), (0, 0, 6), 60, _scene(surfaces=[_floor(4, -50, 50)]))
    assert not out.reachable
    assert out.landing.z < 4


def test_he_does_not_drop_through_a_floor():
    out = fly((0, 0, 6), (0, 0, 0), 60, _scene(surfaces=[_floor(4, -50, 50)]))
    assert not out.reachable
    assert out.landing.z == pytest.approx(4)


def test_he_lands_on_a_roof_from_above_and_leaves_it():
    place = _scene(surfaces=[_floor(4, -5, 5)])
    assert fly((0, 0, 10), (0, 0, 4), 20, place).reachable
    assert fly((0, 0, 4), (0, 0, 10), 20, place).reachable


def test_he_goes_round_the_edge_of_a_deck_to_land_on_it():
    place = _scene(surfaces=[_floor(4, -5, 5)])
    out = fly((-10, 0, 0), (0, 0, 4), 40, place)
    assert out.reachable
    assert [(p.x, p.z) for p in out.via] == [(-10, 4)]


def test_water_is_not_a_floor():
    place = _scene(surfaces=[_floor(4, -50, 50, "water")])
    assert fly((0, 0, 6), (0, 0, 2), 20, place).reachable


def test_the_ceiling_still_holds():
    out = fly((0, 0, 0), (0, 0, 30), 200, _scene(top=20.0))
    assert not out.reachable
    assert out.landing.z == pytest.approx(20)


def test_no_route_over_goes_above_the_ceiling():
    out = fly((-5, 0, 1), (5, 0, 1), 200, _scene([_wall(0, 30)], top=20.0))
    assert not out.reachable
    assert out.landing.x < 0


def test_other_modes_state_what_they_used():
    out = movement_reach("running", Position(0, 0, 0), Position(8, 0, 0), 12, _scene())
    assert out.metres_used == pytest.approx(8) and out.via == ()


def _crosses_something_solid(a, b, scene, steps=400):
    """An independent look at one leg: walk it in small steps and ask, at each,
    whether a wall was crossed below its top or a floor's height was passed
    inside its outline."""
    from kirby_world.geometry import point_in_polygon_xy, segments_intersect_xy

    def at(i):
        t = i / steps
        return (a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t)

    for i in range(steps):
        p, q = at(i), at(i + 1)
        for w in scene.walls:
            base = min(e.z for e in w.segment)
            if (w.blocks_movement and (p[0], p[1]) != (q[0], q[1])
                    and base + 1e-3 < min(p[2], q[2])
                    and max(p[2], q[2]) < base + w.height_m - 1e-3
                    and segments_intersect_xy(p[:2], q[:2],
                                              (w.segment[0].x, w.segment[0].y),
                                              (w.segment[1].x, w.segment[1].y))):
                return w.id
        for s in scene.surfaces:
            if (s.is_supporting and s.surface_type != "water"
                    and min(p[2], q[2]) < s.elevation_m - 1e-6
                    and max(p[2], q[2]) > s.elevation_m + 1e-6
                    and point_in_polygon_xy(p[:2], s.polygon_xy)
                    and point_in_polygon_xy(q[:2], s.polygon_xy)):
                return s.id
    return None


def test_no_flight_on_any_generated_map_crosses_anything_solid():
    import random

    from kirby_world.generate import ArenaGenerator, generate_arena

    detours = blocked = 0
    for generator in ArenaGenerator:
        for seed in range(4):
            scene = generate_arena(random.Random(seed), fighter_count=4,
                                   generator=generator).scene
            rng = random.Random(1000 + seed)
            b = scene.bounds
            for _ in range(60):
                a, c = (Position(rng.uniform(b.min_x, b.max_x), rng.uniform(b.min_y, b.max_y),
                                 rng.choice((0.0, rng.uniform(0, b.max_z)))) for _ in range(2))
                metres = rng.choice((6.0, 20.0, 60.0))
                out = movement_reach("flight", a, c, metres, scene)
                points = [a, *out.via, out.landing]
                for p, q in itertools.pairwise(points):
                    assert _crosses_something_solid(p, q, scene) is None, (generator, seed, a, c)
                assert out.metres_used <= metres + 1e-6
                assert out.metres_used == pytest.approx(
                    sum(metres_used("flight", p, q, scene) for p, q in itertools.pairwise(points)))
                detours += bool(out.via)
                blocked += not out.reachable
    assert detours > 50 and blocked > 50


def test_a_leap_too_high_for_him_comes_down_at_his_own_level():
    """Leaping 4m rises 2m. A roof 6m up is out of reach, and he was put in the
    air at its height."""
    place = _scene(surfaces=[_floor(6, 2, 20)])
    out = movement_reach("leaping", Position(0, 3, 0), Position(3, 3, 6), 4, place)
    assert not out.reachable
    assert out.landing.z == 0 and out.fall is None


def test_a_leap_that_cannot_clear_a_wall_stops_at_it():
    out = movement_reach("leaping", Position(-2, 0, 0), Position(2, 0, 0), 4,
                         _scene([_wall(0, 10)]))
    assert not out.reachable
    assert -0.1 < out.landing.x < 0
