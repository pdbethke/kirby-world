"""The geography ladder: a world map, regions, and locales that nest down to
the place a battle map is drawn."""
import pytest

from kirby_world import Atlas, Locale, Region, SourceRef, WorldMap


def _locale(id, *, parent=None, kind="district", scenes=(), world_id="w-1",
            source_ref=None, source_status=None):
    return Locale(id=id, world_id=world_id, parent_locale_id=parent, name=id.title(),
                  kind=kind, center=None, terrain=None, scene_ids=tuple(scenes),
                  source_ref=source_ref, source_status=source_status)


def _atlas(locales=None, regions=None, world_map=None):
    if locales is None:
        locales = (
            _locale("riverside", kind="town", scenes=("s-docks",)),
            _locale("old-quarter", parent="riverside"),
            _locale("the-docks", parent="riverside"),
            _locale("bay", kind="sea"),
        )
    if regions is None:
        regions = (Region(id="the-coast", world_id="w-1", name="The Coast",
                          locale_ids=("riverside", "bay"), center_locale_id="riverside",
                          source_ref=None, source_status=None),)
    return Atlas(world_id="w-1", world_map=world_map, locales=locales, regions=regions)


def test_locales_nest():
    atlas = _atlas()
    assert tuple(loc.id for loc in atlas.children("riverside")) == ("old-quarter", "the-docks")
    assert tuple(loc.id for loc in atlas.ancestors("the-docks")) == ("riverside",)
    assert atlas.locale("bay").kind == "sea"


def test_an_unknown_locale_is_a_key_error_naming_it():
    with pytest.raises(KeyError, match="nowhere"):
        _atlas().locale("nowhere")


def test_a_scene_belongs_to_the_locale_that_holds_it():
    atlas = _atlas()
    assert atlas.locale_of_scene("s-docks").id == "riverside"
    assert atlas.locale_of_scene("s-elsewhere") is None


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError, match="castle.*land|land.*castle"):
        _locale("keep", kind="castle")


def test_a_locale_from_a_source_says_whether_it_is_still_there():
    ref = SourceRef(source="fms", world_id="w-1", kind="province", external_id="88")
    with pytest.raises(ValueError, match="source_status"):
        _locale("riverside", source_ref=ref, source_status=None)
    with pytest.raises(ValueError, match="source_status"):
        _locale("riverside", source_ref=None, source_status="present")
    assert _locale("riverside", source_ref=ref, source_status="gone").source_status == "gone"


def test_a_locale_cannot_be_its_own_parent():
    with pytest.raises(ValueError, match="riverside"):
        _locale("riverside", parent="riverside")


def test_a_parent_that_does_not_exist_is_refused():
    with pytest.raises(ValueError, match="atlantis"):
        _atlas(locales=(_locale("riverside", parent="atlantis"),), regions=())


def test_a_parent_cycle_is_refused():
    with pytest.raises(ValueError, match="north.*south|south.*north"):
        _atlas(locales=(_locale("north", parent="south"), _locale("south", parent="north")),
               regions=())


def test_a_locale_from_another_world_is_refused():
    with pytest.raises(ValueError, match="w-2.*w-1|w-1.*w-2"):
        _atlas(locales=(_locale("riverside", world_id="w-2"),), regions=())


def test_the_same_locale_id_twice_is_refused():
    with pytest.raises(ValueError, match="riverside"):
        _atlas(locales=(_locale("riverside"), _locale("riverside")), regions=())


def test_one_scene_in_two_locales_is_refused():
    with pytest.raises(ValueError, match="s-docks"):
        _atlas(locales=(_locale("a", scenes=("s-docks",)), _locale("b", scenes=("s-docks",))),
               regions=())


def test_a_region_centre_must_be_one_of_its_locales():
    with pytest.raises(ValueError, match="bay"):
        Region(id="r", world_id="w-1", name="R", locale_ids=("riverside",),
               center_locale_id="bay", source_ref=None, source_status=None)


def test_a_region_naming_an_unknown_locale_is_refused():
    region = Region(id="r", world_id="w-1", name="R", locale_ids=("atlantis",),
                    center_locale_id=None, source_ref=None, source_status=None)
    with pytest.raises(ValueError, match="atlantis"):
        _atlas(regions=(region,))


def test_world_map_needs_a_positive_size():
    with pytest.raises(ValueError, match="width"):
        WorldMap(width=0, height=10, units="map units", layer_refs={})
    m = WorldMap(width=4800, height=2699, units="map units", layer_refs={"height": "save:pixHeight"})
    with pytest.raises(TypeError):
        m.layer_refs["biome"] = "x"


def _ref(external_id, world_id="w-1"):
    return SourceRef(source="fms", world_id=world_id, kind="province", external_id=external_id)


def test_a_region_from_a_source_says_whether_it_is_still_there():
    with pytest.raises(ValueError, match="source_status"):
        Region(id="r", world_id="w-1", name="R", locale_ids=(), center_locale_id=None,
               source_ref=_ref("d-1"), source_status=None)


def test_two_locales_with_the_same_source_ref_are_refused():
    with pytest.raises(ValueError, match="fms:w-1:province:88"):
        _atlas(locales=(_locale("a", source_ref=_ref("88"), source_status="present"),
                        _locale("b", source_ref=_ref("88"), source_status="present")),
               regions=())


def test_a_source_ref_from_another_world_is_refused():
    with pytest.raises(ValueError, match="w-2"):
        _atlas(locales=(_locale("a", source_ref=_ref("88", "w-2"), source_status="present"),),
               regions=())
