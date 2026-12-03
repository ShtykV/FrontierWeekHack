# GrowthPath evaluation: before and after the guardrails

Same 5 cases (persona-maya-chen, persona-daniel-okafor, persona-sofia-novak, edge-no-gaps, edge-unknown-employee).
Before = fix-round-1 replay. After = live re-run with code guardrails (completed-course filter, hour cap),
a gap analyst without get_idp_template, and a de-duplicated hour count.

| Metric | Before | After |
|---|---|---|
| no_invented_ids | 1.0 | 1.0 |
| gap_coverage | 0.971 | 0.886 |
| cert_coverage | 1.0 | 1.0 |
| within_time_budget | 0.8 | 1.0 |
| no_completed_recommended | 0.8 | 0.8 |
| error_handled | 1.0 | 1.0 |
| groundedness | 4.0 | 5.0 |
| relevance | 4.75 | 5.0 |
| coherence | 5.0 | 4.75 |
| task_adherence | 1.0 | 1.0 |
| tool_call_accuracy | 2.75 | 5.0 |

## Notes

- The "before" time budget was measured with double counting (a path plus its child courses). The after value uses `budget.plan_hours`, which counts each path once. Sofia: 88 h against 52 h before, 24 h after.
- Time budget (guardrail): every plan is now within 52 h (Maya 48 h, Daniel 30 h, Sofia 24 h).
- tool_call_accuracy: 2.75 to 5.0 after the gap analyst lost the duplicate get_idp_template call.
- no_completed_recommended: Sofia no longer gets the completed course `kubernetes-administration`. The remaining hit is the `Cloud Security Path` item (a path she has not completed). Its description cites the library file of the completed course `cloud-security-basics`, so the evaluator matches the course id. The path itself is not completed.
- gap_coverage fell (Maya: distributed-systems, api-design, code-review; Daniel: cloud-azure). This is the cost of the hour cap: lower-priority gaps are dropped and listed as "next cycle" risks. Single live runs also vary.
- groundedness, relevance and coherence are LLM-judge scores on single runs and vary by about 0.25 to 1.
