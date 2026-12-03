from datetime import date, timedelta
from uuid import uuid4

import pytest

from growthpath import config
from growthpath.ids import lookup, make_id
from growthpath.validation import find_unknown_ids, known_ids, validate_idp_draft


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    def w(name, rows):
        import json
        (tmp_path / name).write_text(json.dumps(rows), encoding="utf-8")

    jp = make_id("sb_jobprofile", "dev")
    tpl = make_id("sb_individualdevelopmentplantemplate", "dev")
    w("contact.json", [{"contactid": make_id("contact", "maya"), "sb_jobprofileid": lookup("sb_jobprofile", "dev", "Dev")}])
    w("sb_jobprofile.json", [{"sb_jobprofileid": jp}])
    w("sb_individualdevelopmentplantemplate.json", [
        {"sb_individualdevelopmentplantemplateid": tpl, "sb_jobprofileid": lookup("sb_jobprofile", "dev", "Dev")}])
    w("sb_individualdevelopmentplanitemtemplate.json", [
        {"sb_individualdevelopmentplanitemtemplateid": make_id("it", "req"), "sb_isrequired": True,
         "sb_idptemplateid": lookup("sb_individualdevelopmentplantemplate", "dev", "T")},
        {"sb_individualdevelopmentplanitemtemplateid": make_id("it", "opt"), "sb_isrequired": False,
         "sb_idptemplateid": lookup("sb_individualdevelopmentplantemplate", "dev", "T")},
    ])
    w("x_external_catalog.json", [{"x_externalcourseid": make_id("x", "course")}])
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    return tmp_path


CONTACT = make_id("contact", "maya")
REQ = make_id("it", "req")


def good_draft():
    start = date(2026, 12, 3)
    return {
        "sb_individualdevelopmentplan": {
            "sb_individualdevelopmentplanid": str(uuid4()),
            "statuscode": 1,
            "sb_contactid": {"id": CONTACT, "logicalname": "contact", "name": "Maya"},
            "sb_startdate": start.isoformat(),
            "sb_enddate": (start + timedelta(days=90)).isoformat(),
        },
        "items": [{"sb_individualdevelopmentplanitemid": str(uuid4()), "statuscode": 1, "x_itemtemplateid": REQ}],
    }


def test_known_ids(data_dir):
    ids = known_ids()
    assert CONTACT in ids and make_id("x", "course") in ids and REQ in ids


def test_find_unknown_ids(data_dir):
    assert find_unknown_ids({"a": [CONTACT]}) == []
    bad = str(uuid4())
    assert find_unknown_ids({"a": {"b": [bad]}, "c": CONTACT}) == [bad]


def test_own_ids_excluded(data_dir):
    assert find_unknown_ids(good_draft()) == []


def test_valid_draft(data_dir):
    assert validate_idp_draft(good_draft(), CONTACT) == []


def _plan(d):
    return d["sb_individualdevelopmentplan"]


@pytest.mark.parametrize("mutate,fragment", [
    (lambda d: _plan(d).update(statuscode=2), "statuscode"),
    (lambda d: d.update(items=[]), "items"),
    (lambda d: _plan(d).update(sb_enddate="2027-01-01"), "90"),
    (lambda d: d["items"][0].update(statuscode=2), "item"),
    (lambda d: d["items"][0].update(x_itemtemplateid=make_id("it", "opt")), "required"),
    (lambda d: _plan(d)["sb_contactid"].update(id=str(uuid4())), "sb_contactid"),
    (lambda d: d["items"][0].update(sb_description=str(uuid4())), "unknown"),
])
def test_validate_idp_draft_rules(data_dir, mutate, fragment):
    d = good_draft()
    mutate(d)
    errors = validate_idp_draft(d, CONTACT)
    assert any(fragment in e for e in errors), errors
