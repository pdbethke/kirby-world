"""Where a record came from.

A world can be built by hand or filled from an outside source (a world
simulator's save, for one). A record that came from a source carries a
``SourceRef`` so a later import of the same world finds it again by the
source's own id, never by its name. This package knows no source: ``source``
is a label the importer chooses, and ``external_id`` is the source's id as
text, because sources do not agree on what an id is.
"""
from __future__ import annotations

from dataclasses import dataclass, fields

#: Whether the source still reports a record. A source may stop reporting
#: someone (a simulator that prunes the long dead); the record stays, marked
#: ``gone``, because a campaign may still care about them.
SOURCE_STATUSES = ("present", "gone")


@dataclass(frozen=True, kw_only=True)
class SourceRef:
    source: str
    world_id: str
    kind: str
    external_id: str

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if not isinstance(value, str):
                raise TypeError(f"SourceRef.{f.name} must be text, got {type(value).__name__}")
            if not value.strip():
                raise ValueError(f"SourceRef.{f.name} is required")

    def __str__(self) -> str:
        return f"{self.source}:{self.world_id}:{self.kind}:{self.external_id}"



def check_source_status(owner: str, has_source: bool, status: str | None) -> None:
    """A record from a source says whether the source still has it; a record
    built by hand says nothing. Every record that can carry a source uses this."""
    if has_source and status not in SOURCE_STATUSES:
        raise ValueError(
            f"{owner}: source_status must be one of {SOURCE_STATUSES}, got {status!r}"
        )
    if not has_source and status is not None:
        raise ValueError(f"{owner}: source_status is set but the record has no source")
