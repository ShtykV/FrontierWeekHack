from growthpath import budget
from growthpath.ids import make_id


def cid(table, slug):
    return make_id(table, slug)


PATH = cid("sb_learningpathtemplate", "backend-architecture-path")  # 36 h
CHILD = cid("sb_learningcoursetemplate", "system-design-basics")  # 14 h, child of PATH
OTHER = cid("sb_learningcoursetemplate", "python-advanced")  # 16 h, no path


def test_item_hours_course_path_external_unknown():
    assert budget.item_hours(OTHER) == 16
    assert budget.item_hours(PATH) == 36
    assert budget.item_hours(make_id("x_external_catalog", "ext-system-design-2")) > 0
    assert budget.item_hours("00000000-0000-0000-0000-000000000000") == 0


def test_plan_hours_path_and_child_counted_once():
    assert budget.plan_hours([PATH, CHILD]) == 36
    assert budget.plan_hours([CHILD, PATH, OTHER]) == 52
    assert budget.plan_hours([OTHER, OTHER]) == 16
    assert budget.plan_hours([CHILD, OTHER]) == 30


def test_weekly_and_horizon_budget():
    assert budget.weekly_budget("maya-chen") == 4.0
    assert budget.horizon_budget("maya-chen") == 52.0


def test_weekly_budget_default_for_unknown():
    assert budget.weekly_budget("nobody-here") == 4.0
