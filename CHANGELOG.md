# Changelog

## 0.2.6 (unreleased)

Fixes to Flight and Leaping, and three facts added to a move's outcome.

- **Fixed: a flier no longer passes through walls and floors.** Flight was a
  range check, so a man flew through a brick wall 10m high and up through a
  deck. A wall stops him at the height he meets it; a floor stops him from above
  (he lands on it) and from below. When the straight line is blocked he takes
  the cheapest up-level-down route, and if he runs out of metres he is left part
  way along it. Water stops nobody.
- **Fixed: climbing uses 2m of Flight for each 1m gained, and a dive covers +1m
  for each 1m used** (6E2 p.25, p.28). RULING: a slope adds its rise, or gives
  back half its drop. The place's gravity scales both.
- **Fixed: a leap that falls short no longer lands at the target's height or
  beyond a wall it cannot clear.** He stops at the wall, or comes down at his
  own level.
- **Added: `first_solid`**, where a straight flight is stopped, and
  `MovementOutcome.via`, `.metres_used` and `.under_way`: the points he turned
  at, what the move counts against his movement, and whether the same move
  again takes him on. Also the function `metres_used`.

## 0.2.5

A new map and a fix, so a patch release (kirby-combat pins `kirby-world<0.3.0`).

- **Fixed: a tall wall takes the Climbing Skill again** (6E1 p.68).
  `WALLS_ONLY`, `WITH_COVER` and `CITY_STREET` gave every wall over 1.5 m a
  NEGATIVE `climb_difficulty`, which the engine reads as Ordinary: anybody
  climbed it, with no Skill and without a Difficult climb's penalties. It is
  now 1, 2 or 3 by height. A stored fight rebuilds its map from its seed, so
  this reaches one already under way: the same ground, a harder climb.
- **`ArenaGenerator.WAREHOUSE`**: a hall to fight inside, with loading doors, a
  side door, rows of stock and a conveyor line; a catwalk at 4 m reached by
  ladders; and a yard with freight containers, a truck and a tractor. Shares no
  draws with the other generators, whose maps change only as above (goldens).
  RULINGS: the hall has no roof, because a floor does not yet stop a flier; the
  Objects Table has no machine, conveyor or container, so each takes the metal
  fire door's row; a ladder is an Ordinary climb nothing breaks; the 8 m outside
  wall is a Difficult one at -3.

## 0.2.4

Additive, so a patch release (kirby-combat pins `kirby-world<0.3.0`).

- **`ArenaGenerator.CITY_STREET`**: a road with sidewalks, a row of buildings
  with alleys between them and roofs to stand on, and a car park; cars, taxis,
  vans, dumpsters and barriers to fight behind. Shares no draws with
  `WALLS_ONLY` or `WITH_COVER`, whose maps are unchanged (goldens).
  RULING: a building's four faces breach and the building itself is
  indestructible, because nothing takes the faces and roof of a fallen one
  off the board.
- **Cover is quicker to work out** on a map with a lot of furniture: a sight
  line no longer asks a footprint about points outside its bounding box. Same
  answers.
- Docs and comments only: book cites now name the PRINTED page of the book. Earlier released notes below used the codex's PDF page numbers (printed + 2 for 6E1/6E2, +1 for the Equipment Guide), so a page in an older entry may be two higher than the printed one.

## 0.2.3

Additive, so a patch release (kirby-combat pins `kirby-world<0.3.0`). Requires
**kirby-terrain >= 0.5.0**. 0.2.2 was never released; it ships with this.

- **A Construct knows how big it is.** `Construct.target_size` is its band of
  the 6E2 p.51 Target Size table (kirby-terrain's `TargetSize`), and
  `Construct.largest_dimension_m` the measure it is read from: a segment's
  length, a footprint's bounding-box sides, `height_m` and the elevation
  band. 6E2 p.172 makes it the measure of how easy an object is to hit
  (human-sized is DCV 3); kirby-combat reads it for its object Attack Roll.
- **Measured by kirby-terrain** (fix round 1, review M1): `largest_dimension_m`
  calls terrain's `largest_extent_m`, the one reading of which dimension
  counts, so terrain and world cannot measure differently. The scale is
  terrain's (RULING F13: the 6E2 p.189 Vehicle Size Table's). New
  `Construct.has_geometry`: a segment or a polygon.
- **A target with no extent is refused where it is built** (fix round 2,
  review N3): a destructible `Construct`, a `Wall` with a `def_value`, or a
  `Furnishing` whose largest extent is 0 raises ValueError naming it
  (`scene.refuse_a_target_with_no_extent`). It has no Target Size, and
  reading one inside a fight's menu took the whole menu down. An
  indestructible marker may still have no extent.
- **Derived, not stated** (RULING): computed by kirby-terrain's one function,
  `target_size_from_extent`, the one `TerrainObject.target_size` uses, so the
  size travels with the geometry every projection already carries
  (`construct_from_wall`, a Furnishing through `constructs_in`,
  `construct_from_spawn_spec`) and no constructor changes or can state a size
  its shape denies. No default: a Construct with neither a segment nor a
  polygon raises when asked its size. Cost if wrong: a GM who wants an
  object to count as bigger or smaller than its shape must reshape it.

## 0.2.2

Purely additive, so a patch release: kirby-combat 0.39.0 pins `kirby-world<0.3.0`,
and nothing here changes what it uses.

- **The geography ladder above the Scene.** New `Atlas` (one world's
  geography, checked as a whole), `Region`, `Locale` and `WorldMap`. Locales
  nest (a neighbourhood inside a city), and a locale lists the Scenes drawn
  inside it, which joins campaign scale to tactical scale. `World` is
  unchanged; an `Atlas` belongs to the `World` whose id it carries. Design:
  kirby `docs/superpowers/specs/2026-11-21-living-world-design.md` §6.3.
- **`SourceRef`**: where a record came from, so a later import of the same
  world finds it again by the source's own id. `SOURCE_STATUSES` and
  `check_source_status` (a record a source stopped reporting stays, `gone`).

## 0.2.1

- **A runner stopped by a wall ends on his side of it, not on its line.** A
  man is a point here, and a point on a wall's line is on neither side: every
  sight line to him crossed the wall, so nobody could see him. He now stops
  `WALL_FACE_CLEARANCE_M` (1 cm, a numerical clearance, not a rule) back along
  his own path, never behind where he started.
- New `geometry.short_of_the_wall(start, impact)` and `WALL_FACE_CLEARANCE_M`,
  so kirby-combat's Knockback stops the same way.

## 0.2.0

**BREAKING: `generator` is required on `generate_arena` and `arena_for`.** It is
a keyword-only `ArenaGenerator` with no default; a missing value is a
`TypeError`, and so is a plain string. Every caller must name one.

- `ArenaGenerator.WALLS_ONLY` is the 0.1.1 generator unchanged, held to a golden
  (seeds 1-5, 4 and 31 fighters): a stored `scene_seed` rebuilds the same map.
  A consumer that rebuilds maps from seeds must store the generator beside the
  seed and pass `WALLS_ONLY` for every existing row.
- `ArenaGenerator.WITH_COVER` makes the same draws, then places one furnishing
  per two fighters (at least four): crates, cars, armored cars, concrete
  barriers and trees, off the starts, hazards and tiers. Same seed, a different
  map from `WALLS_ONLY`.
- Needs `kirby-terrain>=0.4.0` for the new Objects Table rows (6E2 p.173).
- The `Furnishing` error for a missing material no longer says the table
  "covers walls, doors and glass".

## 0.1.1

**Long falls take the velocity at impact (6E2 p.142).** `compute_falling_damage`
charged 1d6 per 2m for every fall and capped it at 20d6. A Short Fall (20m or
less) is still 1d6 per full 2m. A Long Fall is now 1d6 per 2m/Segment of velocity
when the faller hits the ground, read off the Falling Table: +10m each Segment, to
60m/Segment, so 30d6 at most. A 50m fall drops from 25d6 to 15d6, a
150m fall is the book's own 25d6, and a fall from orbit is 30d6. New:
`impact_velocity`.

## 0.1.0

Split out of kirby-combat 0.19.0's `kirby_combat/scene/` and
`kirby_combat/world.py`, the files moved unchanged apart from import paths
and three seams where a place had been reaching into a fight:

- `movement_reach` takes `mover_can_move: bool = True` instead of a
  `session`; the caller asks whether the mover is Stunned.
- `constructs_in` takes `damage: Mapping[str, int]` (BODY lost, by object)
  instead of a `session`; the fight folds that from its own event log.
- `Scene.encounter` is typed `object | None`; nothing here reads it.

`position_of` and `blocked_by_furnishing` moved here from combat's
placement module, as `kirby_world.occupancy`; committing a move stays in
the fight. `effects.py` (a hazard's effect on the person in it --- drowning,
Life Support) stayed in kirby-combat: it is a rule about the occupant.
