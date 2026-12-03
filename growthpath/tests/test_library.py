import json

from growthpath.config import DATA_DIR, LIBRARY_DIR
from growthpath.mockdata import library


def _templates():
    return json.loads((DATA_DIR / "sb_learningcoursetemplate.json").read_text(encoding="utf-8"))


def _front_matter(text):
    assert text.startswith("---\n")
    head = text.split("---\n", 2)[1]
    out = {}
    for line in head.splitlines():
        key, _, value = line.partition(":")
        out[key.strip()] = value.strip()
    return out


def test_one_doc_per_course_template():
    library.build()
    files = {p.stem for p in LIBRARY_DIR.glob("*.md")}
    assert files == {t["sb_learningcoursetemplateid"] for t in _templates()}


def test_doc_front_matter_ids_match():
    library.build()
    ids = {t["sb_learningcoursetemplateid"] for t in _templates()}
    for path in LIBRARY_DIR.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        fm = _front_matter(text)
        assert fm["course_template_id"] == path.stem
        assert fm["course_template_id"] in ids
        for key in ("name", "path", "skills", "duration"):
            assert fm[key]
        for section in ("## Why take it", "## Modules", "## Outcomes"):
            assert section in text
        assert 150 <= len(text.split()) <= 400, path.name
