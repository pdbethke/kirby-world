"""The geography ladder, from a continent down to the place a battle map is drawn.

    World      a setting (``kirby_world.world.World``), unchanged
      Atlas    its geography: a map, regions and locales, keyed by the world's id
        Region   a named grouping of locales ("the Midwest", a simulator's district)
        Locale   a named place at campaign scale ("Detroit"); locales nest, so a
                 neighbourhood sits inside a city, and a locale lists the Scenes
                 (battle maps) drawn inside it

Who holds a place is not here: ownership is a fact about polities and lives
with them. This module is "what is there and what is inside what".
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from kirby_world.source import SourceRef, check_source_status

#: What kind of place a locale is. Closed and validated: a new kind is a
#: decision, made here, not a string that drifts in from an importer.
LOCALE_KINDS = ("land", "sea", "town", "district", "site")


def _require_text(owner: str, field: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{owner}: {field} is required")


@dataclass(frozen=True, kw_only=True)
class WorldMap:
    """The world's map frame, and where its per-cell layers can be fetched.

    The layers themselves (a large world carries rasters of millions of
    cells) are not held here; ``layer_refs`` says where a consumer finds
    each one, by layer name.
    """

    width: float
    height: float
    units: str
    layer_refs: Mapping[str, str]

    def __post_init__(self) -> None:
        for field in ("width", "height"):
            if not getattr(self, field) > 0:
                raise ValueError(f"WorldMap.{field} must be positive, got {getattr(self, field)!r}")
        _require_text("WorldMap", "units", self.units)
        object.__setattr__(self, "layer_refs", MappingProxyType(dict(self.layer_refs)))


@dataclass(frozen=True, kw_only=True)
class Locale:
    id: str
    world_id: str
    parent_locale_id: str | None
    name: str
    kind: str
    center: tuple[float, float] | None
    terrain: str | None
    scene_ids: tuple[str, ...]
    source_ref: SourceRef | None
    source_status: str | None

    def __post_init__(self) -> None:
        owner = f"locale {self.id!r}"
        for field in ("id", "world_id", "name"):
            _require_text(owner, field, getattr(self, field))
        if self.kind not in LOCALE_KINDS:
            raise ValueError(f"{owner}: kind {self.kind!r} is not one of {LOCALE_KINDS}")
        if self.parent_locale_id == self.id:
            raise ValueError(f"{owner} cannot be its own parent")
        check_source_status(owner, self.source_ref is not None, self.source_status)


@dataclass(frozen=True, kw_only=True)
class Region:
    id: str
    world_id: str
    name: str
    locale_ids: tuple[str, ...]
    center_locale_id: str | None
    source_ref: SourceRef | None
    source_status: str | None

    def __post_init__(self) -> None:
        owner = f"region {self.id!r}"
        for field in ("id", "world_id", "name"):
            _require_text(owner, field, getattr(self, field))
        if self.center_locale_id is not None and self.center_locale_id not in self.locale_ids:
            raise ValueError(
                f"{owner}: centre {self.center_locale_id!r} is not one of its locales"
            )
        check_source_status(owner, self.source_ref is not None, self.source_status)


@dataclass(frozen=True, kw_only=True)
class Atlas:
    """One world's geography, checked as a whole when it is built."""

    world_id: str
    world_map: WorldMap | None
    locales: tuple[Locale, ...]
    regions: tuple[Region, ...]

    def __post_init__(self) -> None:
        by_id: dict[str, Locale] = {}
        for loc in self.locales:
            self._same_world(f"locale {loc.id!r}", loc.world_id)
            if loc.id in by_id:
                raise ValueError(f"locale id {loc.id!r} is used twice")
            by_id[loc.id] = loc
        scene_home: dict[str, str] = {}
        for loc in self.locales:
            if loc.parent_locale_id is not None and loc.parent_locale_id not in by_id:
                raise ValueError(
                    f"locale {loc.id!r}: parent {loc.parent_locale_id!r} is not in the atlas"
                )
            for scene_id in loc.scene_ids:
                if scene_id in scene_home:
                    raise ValueError(
                        f"scene {scene_id!r} is in both {scene_home[scene_id]!r} and {loc.id!r}"
                    )
                scene_home[scene_id] = loc.id
        for loc in self.locales:
            path = [loc.id]
            parent = loc.parent_locale_id
            while parent is not None:
                if parent in path:
                    raise ValueError(f"locales form a cycle: {' -> '.join([*path, parent])}")
                path.append(parent)
                parent = by_id[parent].parent_locale_id
        seen_regions: set[str] = set()
        for region in self.regions:
            self._same_world(f"region {region.id!r}", region.world_id)
            if region.id in seen_regions:
                raise ValueError(f"region id {region.id!r} is used twice")
            seen_regions.add(region.id)
            for locale_id in region.locale_ids:
                if locale_id not in by_id:
                    raise ValueError(f"region {region.id!r}: locale {locale_id!r} is not in the atlas")
        source_owner: dict[SourceRef, str] = {}
        for kind, records in (("locale", self.locales), ("region", self.regions)):
            for record in records:
                ref = record.source_ref
                if ref is None:
                    continue
                owner = f"{kind} {record.id!r}"
                if ref.world_id != self.world_id:
                    raise ValueError(
                        f"{owner}: source ref {ref} names world {ref.world_id!r}, not {self.world_id!r}"
                    )
                if ref in source_owner:
                    raise ValueError(f"source ref {ref} is claimed by {source_owner[ref]} and {owner}")
                source_owner[ref] = owner
        object.__setattr__(self, "_by_id", by_id)
        object.__setattr__(self, "_scene_home", scene_home)

    def _same_world(self, owner: str, world_id: str) -> None:
        if world_id != self.world_id:
            raise ValueError(f"{owner} belongs to world {world_id!r}, not {self.world_id!r}")

    def locale(self, locale_id: str) -> Locale:
        try:
            return self._by_id[locale_id]
        except KeyError:
            raise KeyError(f"the atlas has no locale {locale_id!r}") from None

    def children(self, locale_id: str) -> tuple[Locale, ...]:
        self.locale(locale_id)
        return tuple(loc for loc in self.locales if loc.parent_locale_id == locale_id)

    def ancestors(self, locale_id: str) -> tuple[Locale, ...]:
        """Nearest first."""
        out = []
        parent = self.locale(locale_id).parent_locale_id
        while parent is not None:
            loc = self._by_id[parent]
            out.append(loc)
            parent = loc.parent_locale_id
        return tuple(out)

    def locale_of_scene(self, scene_id: str) -> Locale | None:
        home = self._scene_home.get(scene_id)
        return None if home is None else self._by_id[home]
