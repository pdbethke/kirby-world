"""kirby-world — places: a World of Scenes, and the geometry inside them.

Pure: no dice, no rulebook engine, no database. A house with five people in
it, and what is reachable from the kitchen, needs nothing else installed.
The fight that may happen in a place lives in kirby-combat, which depends
on this package and never the other way round.
"""
from kirby_world.construct import (
    Construct,
    ConstructEffect,
    construct_from_hazard,
    construct_from_spawn_spec,
    construct_from_wall,
    constructs_containing,
    constructs_in,
)
from kirby_world.generate import ArenaGenerator, generate_arena
from kirby_world.geography import LOCALE_KINDS, Atlas, Locale, Region, WorldMap
from kirby_world.movement_legality import mode_requires_support
from kirby_world.occupancy import blocked_by_furnishing, position_of
from kirby_world.scene import (
    AmbientConditions,
    Furnishing,
    Hazard,
    HazardEffect,
    Position,
    Scene,
    SceneBounds,
    Surface,
    Wall,
    is_climbable,
    wall_top_surface,
)
from kirby_world.source import SOURCE_STATUSES, SourceRef, check_source_status
from kirby_world.world import World

__all__ = [
    "LOCALE_KINDS",
    "SOURCE_STATUSES",
    "AmbientConditions",
    "ArenaGenerator",
    "Atlas",
    "Construct",
    "ConstructEffect",
    "Furnishing",
    "Hazard",
    "HazardEffect",
    "Locale",
    "Position",
    "Region",
    "Scene",
    "SceneBounds",
    "SourceRef",
    "Surface",
    "Wall",
    "World",
    "WorldMap",
    "blocked_by_furnishing",
    "check_source_status",
    "construct_from_hazard",
    "construct_from_spawn_spec",
    "construct_from_wall",
    "constructs_containing",
    "constructs_in",
    "generate_arena",
    "is_climbable",
    "mode_requires_support",
    "position_of",
    "wall_top_surface",
]
