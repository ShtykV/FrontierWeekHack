from growthpath.ids import GUID_RE, lookup, make_id


def test_make_id_is_deterministic():
    a = make_id("contact", "maya-chen")
    assert a == make_id("contact", "maya-chen")
    assert GUID_RE.fullmatch(a)


def test_make_id_differs_by_table():
    assert make_id("contact", "x") != make_id("sb_skill", "x")


def test_lookup_shape():
    ref = lookup("contact", "maya-chen", "Maya Chen")
    assert set(ref) == {"id", "logicalname", "name"}
    assert ref["id"] == make_id("contact", "maya-chen")
    assert ref["logicalname"] == "contact"
