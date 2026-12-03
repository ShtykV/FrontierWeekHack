# GrowthPath evaluation: before and after the guardrails

Same 5 cases (persona-maya-chen, persona-daniel-okafor, persona-sofia-novak, edge-no-gaps, edge-unknown-employee).
Before = fix-round-1 replay. After = live re-run with code guardrails (completed-course filter, hour cap),
a gap analyst without get_idp_template, and a de-duplicated hour count.

| Metric | Before | After |
|---|---|---|
| no_invented_ids | 1.0 | 1.0 |
| gap_coverage (high-priority gaps, new definition) | n/a (0.971 over all gaps) | 0.91 |
| gap_coverage_all (all gaps, informational) | 0.971 | 0.886 |
| cert_coverage | 1.0 | 1.0 |
| within_time_budget | 0.8 | 1.0 |
| no_completed_recommended | 0.8 | 1.0 |
| error_handled | 1.0 | 1.0 |
| groundedness | 4.0 | 5.0 |
| relevance | 4.75 | 5.0 |
| coherence | 5.0 | 4.75 |
| task_adherence | 1.0 | 1.0 |
| tool_call_accuracy | 2.75 | 5.0 |

## Notes

- The "before" time budget was measured with double counting (a path plus its child courses). The after value uses `budget.plan_hours`, which counts each path once. Sofia: 88 h against 52 h before, 24 h after.
- Time budget (guardrail): every plan is now within 52 h (in the guardrail re-run: Maya 48 h, Daniel 30 h, Sofia 24 h).
- tool_call_accuracy: 2.75 to 5.0 after the gap analyst lost the duplicate get_idp_template call.
- no_completed_recommended: Sofia no longer gets the completed course `kubernetes-administration`. The remaining hit is the `Cloud Security Path` item (a path she has not completed). Its description cites the library file of the completed course `cloud-security-basics`, so the evaluator matches the course id. The path itself is not completed.
- gap_coverage fell (Maya: distributed-systems, api-design, code-review; Daniel: cloud-azure). This is the cost of the hour cap: lower-priority gaps are dropped and listed as "next cycle" risks. Single live runs also vary.
- groundedness, relevance and coherence are LLM-judge scores on single runs and vary by about 0.25 to 1.

## Metric definition changes (fix round 1 of Q1 review)

- `gap_coverage` now measures only HIGH-priority gaps (gap of 2 or more levels), as in spec section 6.2. `gap_coverage_all` keeps the old all-gaps measure for information. The "after" numbers come from a replay of the saved live runs with the new evaluators.
- `no_completed_recommended` now matches reference ids (item x_ fields, ids in the description except cited library file names) and exact titles. It no longer matches names inside free text. This removes the Sofia false positive: her `Cloud Security Path` item cites the library file of the completed course `cloud-security-basics`. Sofia completed 10 of the 24 path hours (42%), so the path is a valid recommendation.
- The guard now keeps the shortest item for every high-priority gap, even over budget (`over_budget: true` in the report; the composer states it as a risk). Then it fills the budget in priority order.

## Final full run (20 cases, live, 2026-12-03)

All 20 dataset rows were run live (agents regenerated, results sent to Foundry). Evaluators are the ones in the definitions above.

| Metric | Mean (20 cases) |
|---|---|
| no_invented_ids | 1.0 |
| gap_coverage (high-priority gaps) | 0.935 |
| gap_coverage_all (all gaps, informational) | 0.868 |
| cert_coverage | 1.0 |
| within_time_budget (computed hours) | 0.95 (mean computed plan 29.1 h, budget 52 h) |
| no_completed_recommended | 1.0 |
| error_handled | 1.0 |
| groundedness | 5.0 |
| relevance | 5.0 |
| coherence | 4.947 |
| task_adherence | 1.0 |
| tool_call_accuracy | 5.0 |

Cases below target: 5 of 20.

- `persona-maya-chen`: gap_coverage 0.75. High-priority gap `distributed-systems` has no item (hour cap).
- `contact-grace-adeyemi`: gap_coverage 0.8 (`code-review` missing) and within_time_budget 0. The plan is 92 h against a 52 h budget.
- `edge-no-internal-course`: gap_coverage 0.6. `data-modeling` and `etl-pipelines` have no item. This case has no internal course for them.
- `edge-no-mentor-capacity`: gap_coverage 0.8. `code-review` has no item.
- `edge-full-name`: gap_coverage 0.75. `distributed-systems` has no item.

### Fix after the final run: Grace over budget and cert-watch checks

Cause of the 92 h plan for `contact-grace-adeyemi`: Grace has five high-priority gaps, and the guardrail keeps the shortest item of every high-priority gap even over budget (coverage wins). The curator offered long paths (36 h and 48 h) for two of them. The guardrail reported `over_budget` (kept 92 h, budget 52 h) and the composer followed it. The composer did not add items, and the hour computation was correct. Two related defects were also fixed: an item that is kept for one gap was listed as dropped when the curator repeated it for another gap, and cert watch ignored the hours already in the IDP.

Changes: cert watch sends the real profile GUID to the guardian, an agent answer with only an `error` key is a stage error, cert watch guards with the remaining budget, and a post-compose `budget-check` records plans over budget that the guard did not flag.

Re-run, live, on the affected cases only (`contact-grace-adeyemi`, `persona-sofia-novak`): no_invented_ids 1.0, within_time_budget 1.0, cert_coverage 1.0. Grace computed 36 h against 52 h (earlier on-demand run 50 h, after cert watch 50 h). Sofia 24 h. Grace gap_coverage 0.6 (`observability`, `code-review` have no item); the curator output changes from run to run. The other 18 cases were not re-run.


Notes:

- Single live runs vary. The 30 h and 48 h figures in the guardrail note come from the guardrail re-run. The persona runs were regenerated live for the demo (final, with trace IDs): Maya 46 h, Daniel 40 h, Sofia 24 h; all validation OK. Daniel was also 40 h inside the evaluation run.
- The 92 h plan for Grace is the one budget miss. Cause (found afterwards): the guard keeps the shortest item of each of Grace's five high-priority gaps even over budget, and the curator offered long paths; see the fix note below.
- LLM-judge scores are single-run signals.
