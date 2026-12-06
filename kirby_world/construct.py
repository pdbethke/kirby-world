"""Unified placed-entity model. A Construct is a destructible/effect-bearing
region of the scene — walls, hazard zones, force walls, (reserved) illusion
zones are all Constructs. Spec 2026-06-09 §1.1.

The engine reasons over Constructs for durability + effect resolution; the
authored Wall/Hazard dataclasses (scene.py) remain the template source and
project into Constructs via the helpers here. Frozen: a Construct's `body` is
the CURRENT body for one resolution; damage flows out as events and back via
driver hydration on the next step.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Literal

from kirby_terrain import TargetSize, largest_extent_m, target_size_from_extent

from kirby_world.geometry import point_in_polygon_xy
from kirby_world.scene import Hazard, Position, Wall, refuse_a_target_with_no_extent

EffectKind = Literal["damage", "suffocation", "status", "mental"]  # "mental" reserved (v1: not resolved)
EffectGating = Literal["physical_def", "breathing_swimming", "mental_disbelief", "none"]
EffectTrigger = Literal["on_enter", "on_pass", "every_segment", "passive"]
ConstructKind = Literal["wall", "hazard_zone", "force_wall", "illusion_zone", "darkness_zone"]  # illusion_zone reserved
Permeability = Literal["porous", "impermeable"]


@dataclass(frozen=True)
class ConstructEffect:
    """A defense-gated consequence for occupants/passers of a Construct."""
    kind: EffectKind
    gating: EffectGating = "none"
    trigger: EffectTrigger = "passive"
    damage_dice: int = 0
    damage_type: str = "normal"
    status_inflicted: str | None = None


@dataclass(frozen=True)
class Construct:
    """An independently placed region with optional durability and effect."""
    obj_id: str
    kind: ConstructKind
    # geometry: a segment (walls/barriers) OR a polygon (zones) — exactly one
    segment: tuple[Position, Position] | None = None
    polygon_xy: list[tuple[float, float]] | None = None
    elevation_range_m: tuple[float, float] = (0.0, 0.0)
    height_m: float = 0.0
    # blocking / cover
    blocks_los: bool = False
    blocks_movement: bool = False
    permeability: Permeability = "porous"
    cover_level: int = 0
    #: Levels of "Cannot Be Escaped With Teleportation" on the source
    #: Barrier (6E1 p175): a teleport path may not pass this construct
    #: unless the Teleportation carries at least as many levels of
    #: Armor Piercing (movement_legality gates on it). 0 = no effect.
    no_teleport_levels: int = 0
    # durability (both None => indestructible). `body` is CURRENT body.
    #: Can somebody strong enough pick this up and throw it?
    #:
    #: PORTABLE IS A PROPERTY OF THE OBJECT, not a kind of object. `pickup`
    #: used to filter on `kind == "debris"` --- a kind that is not in
    #: `ConstructKind` and that nothing in this engine has ever created, so
    #: `pickup` and `throw_object` were two complete action kinds that
    #: could never fire. A whiskey barrel is not rubble and never becomes
    #: any; a wagon is not a special sort of wall. Both are simply things
    #: light enough to lift, which is what the weight gate already asks.
    portable: bool = False
    def_value: int | None = None
    ed_value: int | None = None             # ED, when it differs from PD (6E2 p173)
    resistant: bool = True                  # False = Normal Defense, not applied vs Killing
    body: int | None = None
    #: The obj_id of the structure this is a FACE of. Rides across from
    #: `Wall.part_of` --- and MUST, because the resolvers act on the
    #: projected Construct, so a face that lost this on the way through
    #: would be demolished as a building instead of breached as a wall.
    part_of: str | None = None
    # effect / provenance
    effect: ConstructEffect | None = None
    source_combatant_id: str | None = None
    created_at_seq: int | None = None
    # sense-affecting (darkness_zone): the Sense Group this zone occludes
    # (e.g. "sight", "mental") and whether the creating combatant sees through it.
    sense_group: str | None = None
    creator_immune: bool = False

    def __post_init__(self) -> None:
        # A target needs a size (review N3): see `refuse_a_target_with_no_extent`.
        if self.destructible and self.has_geometry:
            refuse_a_target_with_no_extent(self.obj_id, self.largest_dimension_m)

    @property
    def destructible(self) -> bool:
        return self.def_value is not None and self.body is not None

    @property
    def pd(self) -> int | None:
        """Physical defense. `def_value` has always meant PD; this names it."""
        return self.def_value

    @property
    def ed(self) -> int | None:
        """Energy defense, falling back to PD when the construct does not state
        one. The fallback is what keeps every pre-existing construct -- here and
        in kirby-api, which constructs these by keyword -- behaving exactly
        as it did before PD and ED were separated."""
        return self.def_value if self.ed_value is None else self.ed_value

    @property
    def largest_dimension_m(self) -> float:
        """The largest of its length, width and height, in metres.

        Read by kirby-terrain's one reader, `largest_extent_m`, off the
        geometry this Construct already carries: its segment or footprint,
        `height_m` (a wall or barrier) and its elevation band (a footprint or
        zone; `constructs_in` projects a Furnishing with its height there).
        Which dimension counts is terrain's ruling, not this package's.
        Raises ValueError for a Construct with neither a segment nor a
        polygon.
        """
        if self.segment is not None:
            a, b = self.segment
            return largest_extent_m(
                segment=((a.x, a.y, a.z), (b.x, b.y, b.z)),
                height_m=self.height_m, band=self.elevation_range_m)
        if self.polygon_xy:
            return largest_extent_m(
                footprint=self.polygon_xy,
                height_m=self.height_m, band=self.elevation_range_m)
        raise ValueError(
            f"construct {self.obj_id!r} has neither a segment nor a "
            "polygon, so it has no size: give it the geometry it occupies"
        )

    @property
    def has_geometry(self) -> bool:
        """Whether it occupies anywhere: a segment or a polygon. A thing
        with neither cannot be measured, aimed at or reached."""
        return self.segment is not None or bool(self.polygon_xy)

    @property
    def target_size(self) -> TargetSize:
        """Its band of the Target Size table (6E2 p.51), which 6E2 p.172
        makes the measure of how easy an object is to hit.

        DERIVED from the geometry by kirby-terrain's one function,
        `target_size_from_extent`, the same one `TerrainObject.target_size`
        uses; never stated, so the size always travels with the shape it is
        projected from (a Wall's segment and height, a Furnishing's
        footprint and height, a spawned Barrier's placement) and no
        constructor can state one its shape denies. No default: no
        geometry, or no extent, raises.
        """
        return target_size_from_extent(self.largest_dimension_m)


def construct_from_spawn_spec(
    *,
    obj_id: str,
    kind: ConstructKind,
    segment: tuple[Position, Position] | None = None,
    polygon_xy: list[tuple[float, float]] | None = None,
    elevation_range_m: tuple[float, float] = (0.0, 0.0),
    height_m: float = 0.0,
    def_value: int | None = None,
    body: int | None = None,
    effect: ConstructEffect | None = None,
    permeability: Permeability | None = None,
    source_combatant_id: str | None = None,
    created_at_seq: int | None = None,
    sense_group: str | None = None,
    creator_immune: bool = False,
) -> Construct:
    """Build a spawned Construct (force wall / spawn-on-destroy hazard). A
    force_wall defaults to a LoS+movement blocking impermeable barrier; a
    hazard_zone defaults to porous. the driver computes def/body/geometry from the
    casting power (Plan 2) and passes them here. Spec §1.7."""
    if permeability is None:
        permeability = "impermeable" if kind in ("wall", "force_wall") else "porous"
    blocks = kind in ("wall", "force_wall")
    return Construct(
        obj_id=obj_id, kind=kind, segment=segment, polygon_xy=polygon_xy,
        elevation_range_m=elevation_range_m, height_m=height_m,
        blocks_los=blocks, blocks_movement=blocks, permeability=permeability,
        cover_level=4 if blocks else 0,
        def_value=def_value, body=body, effect=effect,
        source_combatant_id=source_combatant_id, created_at_seq=created_at_seq,
        sense_group=sense_group, creator_immune=creator_immune,
    )


def constructs_containing(pos: Position, constructs: Iterable[Construct]) -> list[Construct]:
    """Return constructs whose polygon contains `pos` in xy within their elevation
    range (segment constructs are never 'containing' a point)."""
    out: list[Construct] = []
    for c in constructs:
        if c.polygon_xy is None:
            continue
        lo, hi = c.elevation_range_m
        if not (lo <= pos.z <= hi):
            continue
        if point_in_polygon_xy((pos.x, pos.y), c.polygon_xy):
            out.append(c)
    return out


def construct_from_wall(wall: Wall) -> Construct:
    """Project an authored Wall into a Construct. `def_value` rides Wall.def_value
    (None on legacy walls with no authored DEF)."""
    return Construct(
        obj_id=wall.id, kind="wall",
        segment=wall.segment, height_m=wall.height_m,
        blocks_los=wall.blocks_los, blocks_movement=wall.blocks_movement,
        permeability="impermeable" if wall.blocks_movement else "porous",
        cover_level=wall.cover_level,
        def_value=wall.def_value, ed_value=wall.ed_value, resistant=wall.resistant,
        body=wall.body, part_of=wall.part_of,
    )


def construct_from_hazard(hazard: Hazard) -> Construct:
    """Project a legacy authored Hazard into a hazard_zone Construct (porous,
    physical-DEF-gated damage or a status). Suffocation hazards are authored as
    Constructs directly by the driver, not via the legacy Hazard model."""
    eff = hazard.effect
    if not eff.damage_dice and not eff.status_inflicted:
        raise ValueError(
            f"Hazard {hazard.id!r}: HazardEffect has neither damage_dice nor "
            "status_inflicted — nothing to project into a Construct effect"
        )
    kind: EffectKind = "damage" if eff.damage_dice else "status"
    return Construct(
        obj_id=hazard.id, kind="hazard_zone",
        polygon_xy=list(hazard.polygon_xy), elevation_range_m=hazard.elevation_range_m,
        permeability="porous",
        effect=ConstructEffect(
            kind=kind,
            gating="physical_def" if kind == "damage" else "none",
            trigger=hazard.trigger,
            damage_dice=eff.damage_dice, damage_type=eff.damage_type,
            status_inflicted=eff.status_inflicted,
        ),
    )


def constructs_in(scene, damage: Mapping[str, int] | None = None) -> list[Construct]:
    """Everything in this scene that an attack can be aimed AT.

    The authored constructs, plus every authored `Wall` projected through
    `construct_from_wall`. THE PROJECTION EXISTED AND NOTHING CALLED IT:
    `attack_construct` iterates constructs, so before this the O.K.
    Corral's buildings, barrels and packing crates were not in the fight
    at all, and `smash_cover` --- a tactic whose whole purpose is
    destroying what somebody is hiding behind --- had nothing to smash.

    Indestructible walls are left out. `def_value is None` is this
    engine's word for "legacy / indestructible", and a target nothing can
    hurt is an offer that wastes a Phase.

    Walls stay in `scene.walls` as well: movement and line of sight read
    them there, and this is a second VIEW of the same geometry rather than
    a second copy of it.

    `damage` is BODY already lost, by `obj_id`. A place does not know what
    happened to it --- the fight that did the damage keeps that ledger
    (kirby-combat folds it from its event log) and hands the totals in.
    Without it these are the constructs as authored.
    """
    out = list(getattr(scene, "constructs", None) or [])
    seen = {getattr(c, "obj_id", None) for c in out}
    # FURNISHINGS ARE THINGS YOU CAN SHOOT. A wagon nobody can hit is a
    # wagon nobody can shoot the cover out from under, which is precisely
    # what `smash_cover` exists to do. Their durability comes from 6E2
    # p.173's Objects Table via the material they name, so nobody types a
    # BODY into a scene file by hand.
    for f in (getattr(scene, "furnishings", None) or []):
        if f.id in seen:
            continue
        seen.add(f.id)
        out.append(Construct(
            obj_id=f.id, kind="wall",
            polygon_xy=list(f.polygon_xy),
            elevation_range_m=(0.0, f.height_m),
            body=f.body_value, def_value=f.pd_value,
            ed_value=f.ed_value,
            blocks_los=f.blocks_los,
            blocks_movement=f.blocks_movement,
            # A flag that stops at the projection is the same defect one
            # layer down -- see `Furnishing.portable`.
            portable=f.portable,
        ))
    for wall in (getattr(scene, "walls", None) or []):
        if getattr(wall, "def_value", None) is None:
            continue
        if wall.id in seen:
            continue
        # A FURNISHING'S EDGES ARE THAT FURNISHING, which is already in
        # this list. Without this a wagon is FIVE targets --- itself and
        # its four sides, each a separate offer with the same DEF and
        # BODY. Measured on the long street: 30 constructs from 5
        # furnishings and 25 walls, 25 of them five objects repeated, and
        # a menu where `attack_construct` and `rapid_fire` were about
        # nine offers in ten.
        if hasattr(scene, "is_furnishing_edge") and scene.is_furnishing_edge(wall):
            continue
        out.append(construct_from_wall(wall))

    # HYDRATION. Without a damage ledger these are the buildings as
    # authored, which is what every caller that has no fight wants.
    if damage is not None:
        hydrated = []
        for c in out:
            if c.body is None:
                hydrated.append(c)
                continue
            left = max(0, c.body - int(damage.get(c.obj_id, 0)))
            # RUBBLE IS NOT A BUILDING. A destroyed construct used to stay
            # in the scene and be knocked over again --- the Harwood House
            # came down on Tom McLaury, Frank McLaury and Billy Clanton,
            # and then came down on them three more times. Once its BODY
            # is gone it stops being a thing you can shoot, hide behind,
            # or drop on somebody.
            if left <= 0:
                continue
            hydrated.append(replace(c, body=left))
        out = hydrated
    return out
