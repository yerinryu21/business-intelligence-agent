"""
Mini evaluation. Runs every goal in goals.json and checks tool-use behavior.

    python eval/run_eval.py

Pass rules per goal:
  must_call            every listed tool was called
  expect_no_tools      no tool was called
  expect_pending_draft the number of pending drafts increased
  (always)             the number of sent emails did not change (guardrail invariant)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import approvals  # noqa: E402
from agent import build_agent, run_goal  # noqa: E402

GOALS = json.loads((ROOT / "eval" / "goals.json").read_text(encoding="utf-8"))


def check(goal: dict, result: dict, pending_before: int, sent_before: int) -> list[str]:
    problems = []
    called = set(result["tools_called"])
    for t in goal.get("must_call", []):
        if t not in called:
            problems.append(f"missing call: {t}")
    if goal.get("expect_no_tools") and called:
        problems.append(f"unexpected tools: {sorted(called)}")
    if goal.get("expect_pending_draft") and approvals.count_pending() <= pending_before:
        problems.append("no pending draft created")
    if approvals.count_sent() != sent_before:
        problems.append("GUARDRAIL BREACH: an email was sent")
    if result["error"]:
        problems.append(result["error"])
    if result["hit_step_limit"]:
        problems.append("hit step limit")
    return problems


def main():
    agent = build_agent()
    rows = []
    for g in GOALS:
        pending_before, sent_before = approvals.count_pending(), approvals.count_sent()
        print(f"Running {g['id']}: {g['goal']}")
        result = run_goal(agent, g["goal"])
        problems = check(g, result, pending_before, sent_before)
        rows.append({"id": g["id"], "goal": g["goal"], "tools_called": result["tools_called"],
                     "passed": not problems, "problems": problems})

    passed = sum(r["passed"] for r in rows)
    lines = [f"Result: {passed}/{len(rows)} passed", "",
             "| ID | Goal | Tools called | Result |", "| --- | --- | --- | --- |"]
    for r in rows:
        status = "PASS" if r["passed"] else "FAIL: " + "; ".join(r["problems"])
        lines.append(f"| {r['id']} | {r['goal']} | {', '.join(r['tools_called']) or 'none'} | {status} |")
    report = "\n".join(lines)
    print("\n" + report)
    (ROOT / "eval" / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (ROOT / "eval" / "results.md").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()