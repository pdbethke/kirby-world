"""Where a record came from: the reference that lets a later import find it again."""
import pytest

from kirby_world import SOURCE_STATUSES, SourceRef


def _ref(**overrides):
    fields = {"source": "fms", "world_id": "w-1", "kind": "person", "external_id": "2855"}
    fields.update(overrides)
    return SourceRef(**fields)


def test_a_source_ref_names_where_a_record_came_from():
    ref = _ref()
    assert str(ref) == "fms:w-1:person:2855"
    assert len({ref, _ref()}) == 1


@pytest.mark.parametrize("field", ["source", "world_id", "kind", "external_id"])
@pytest.mark.parametrize("blank", ["", "  "])
def test_every_part_is_required(field, blank):
    with pytest.raises(ValueError, match=field):
        _ref(**{field: blank})


def test_external_ids_are_strings():
    """Ids from different sources are not all integers; the importer converts."""
    with pytest.raises(TypeError, match="external_id"):
        _ref(external_id=2855)


def test_a_record_from_a_source_is_present_or_gone():
    assert SOURCE_STATUSES == ("present", "gone")
