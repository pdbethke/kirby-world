"""A Construct's Target Size (6E2 p.51), for kirby-combat's object Attack
Roll (6E2 p.170: a human-sized object is DCV 3, other sizes take the Target
Size modifiers).

DERIVED, not stated: kirby-terrain's `target_size_from_extent` over the
Construct's own geometry, so a wall's size travels with the segment and
height it is projected from (`construct_from_wall`), a furnishing's with its
footprint and height (`constructs_in`), and a spawned Barrier's with the
dimensions it was placed with. Nothing can state a size its shape denies.
"""
import pytest
from kirby_terrain import TargetSize, target_size_from_extent

from kirby_world import Construct, Furnishing, Position, Scene, SceneBounds, Wall
from kirby_world.construct import construct_from_spawn_spec, construct_from_wall, constructs_in
from kirby_world.scene import AmbientConditions


def _scene(**kw) -> Scene:
    base = {"id": "s", "name": "s",
                "bounds": SceneBounds(-50, -50, -5, 50, 50, 20),
                "surfaces": [], "walls": [], "hazards": [],
                "ambient": AmbientConditions()}
    base.update(kw)
    return Scene(**base)


def test_a_wall_is_sized_by_its_length_or_height():
    """A 10 m wall face, 3 m high: as long as 6E2 p.187's school bus, +4."""
    wall = Wall(id="w", name="w",
                segment=(Position(0, 0, 0), Position(10, 0, 0)),
                height_m=3.0, def_value=5, body=3)
    c = construct_from_wall(wall)
    assert c.largest_dimension_m == 10.0
    assert c.target_size == target_size_from_extent(10.0)
    assert c.target_size.ocv_modifier == 4


def test_a_furnishing_is_sized_by_its_footprint_and_height():
    """A barrel 0.6 m across and 1 m high: 1/2 human size, Small (-2)."""
    barrel = Furnishing(id="b", name="barrel",
                        polygon_xy=[(0, 0), (0.6, 0), (0.6, 0.6), (0, 0.6)],
                        height_m=1.0, pd=3, ed=3, body=3)
    (c,) = constructs_in(_scene(furnishings=[barrel]))
    assert c.largest_dimension_m == 1.0
    assert c.target_size.name == "Small"


def test_a_wagon_is_sized_by_its_length():
    wagon = Furnishing(id="wg", name="wagon",
                       polygon_xy=[(0, 0), (4, 0), (4, 1.8), (0, 1.8)],
                       height_m=1.5, pd=3, ed=3, body=8)
    (c,) = constructs_in(_scene(furnishings=[wagon]))
    # 4m long: 2x human size, +2, as 6E2 p.187's 4m sportscar.
    assert c.target_size.ocv_modifier == 2 and c.target_size.name == "Large"


def test_a_spawned_barrier_is_sized_by_the_dimensions_it_was_placed_with():
    c = construct_from_spawn_spec(
        obj_id="fw", kind="force_wall",
        segment=(Position(0, 0, 0), Position(6, 0, 0)), height_m=3.0,
        def_value=5, body=5)
    # 6m: past 4 x root 2 (5.66m), +3, as 6E2 p.187 puts its 6.4m limousine.
    assert c.target_size.ocv_modifier == 3


def test_human_sized():
    door = Wall(id="d", name="door",
                segment=(Position(0, 0, 0), Position(1, 0, 0)),
                height_m=2.0, def_value=4, body=3)
    assert construct_from_wall(door).target_size == TargetSize.HUMAN


def test_a_construct_with_no_geometry_has_no_size():
    """No default size: nothing to measure raises, naming what to pass."""
    bare = Construct(obj_id="x", kind="wall", def_value=3, body=3)
    with pytest.raises(ValueError, match="neither a segment nor a polygon"):
        _ = bare.target_size


def test_has_geometry():
    assert not Construct(obj_id="x", kind="wall", def_value=3, body=3).has_geometry
    assert construct_from_wall(Wall(
        id="d", name="door", segment=(Position(0, 0, 0), Position(1, 0, 0)),
        height_m=2.0, def_value=4, body=3)).has_geometry


# -- N3 (re-review): a target with no extent is refused where it is made --
# A destructible thing with geometry but no extent has no Target Size, so a
# shot at it cannot be rolled. Refused by name when it is built, so it can
# never reach a fight's menu and take the whole menu down.

def test_a_destructible_construct_with_no_extent_is_refused_by_name():
    with pytest.raises(ValueError, match="'speck'"):
        Construct(obj_id="speck", kind="wall",
                  segment=(Position(1, 1, 0), Position(1, 1, 0)),
                  height_m=0.0, def_value=2, body=3)


def test_a_destructible_wall_with_no_extent_is_refused_by_name():
    with pytest.raises(ValueError, match="'flat'"):
        Wall(id="flat", name="flat", segment=(Position(2, 2, 0), Position(2, 2, 0)),
             height_m=0.0, def_value=2, body=3)


def test_a_furnishing_with_no_extent_is_refused_by_name():
    with pytest.raises(ValueError, match="'dot'"):
        Furnishing(id="dot", name="dot", polygon_xy=[(1, 1), (1, 1), (1, 1)],
                   height_m=0.0, pd=1, ed=1, body=1)


def test_an_indestructible_marker_may_have_no_extent():
    """Nothing shoots it, so nothing needs its size."""
    Construct(obj_id="mark", kind="wall",
              segment=(Position(1, 1, 0), Position(1, 1, 0)), height_m=0.0)
    Wall(id="line", name="line", segment=(Position(2, 2, 0), Position(2, 2, 0)),
         height_m=0.0)
