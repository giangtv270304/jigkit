---
name: work
description: Take one code task from goal to handover, with its state in TASK.md. Use when I run /work, give you a bug or a feature that needs several steps, or want to continue an unfinished task.
---

# /work

If the task fits in one sentence and does not touch money, auth or schema: just do it and check it. Skip the steps below.

Otherwise write everything in `work/<slug>/TASK.md`, because agents and later sessions cannot see this chat. With no argument, list the unfinished tasks in `work/`.

## TASK.md

    # <name>
    Date: <date> | Type: code | App: <repo> | Status: <plan, code, review or done>
    Request: <what I want>
    Result: <how far it got>
    Decision: <what was settled, and why>
    Next: <the next step, and who does it>
    ## Goal         problem, acceptance criteria, what must not change
    ## Plan         - [ ] 1. <repo>: <outcome>, files to edit
    ## Evidence     commands run and their results, review findings

## Steps

1. **Plan.** For a bug, or work in fewer than 3 files, plan it yourself; a bug needs evidence of its root cause. Otherwise give it to `architect` and copy the plan into TASK.md. If the plan changes a schema, migration or backfill, ask `reviewer` to check the plan, data only. Draw a diagram for a new flow or API.
2. **STOP.** Wait for me to approve the plan.
3. **Code.** Create a branch. For each step, `tester` writes the tests, then `developer` writes the code. Pass only the TASK.md path and the step number, plus the test files for `developer`. Skip `tester` when the step does not change behaviour. On `NEEDS_REPLAN`, fix the plan, and ask me if the scope changes. Read the diff and run the tests yourself, then record it in Evidence.
4. **Review.** Give `reviewer` the TASK.md path and the branch, not the developer's report. Run it once more for security only if money or auth is touched, and once more for data only if data is touched. Open the `file:line` of each serious finding before you fix it. At most 2 rounds.
5. **STOP.** Give me the conclusion, the findings still open and what was not checked.

Each time you stop, update the top of TASK.md and the task's line in `knowledge/history.md`. Set `done` once I accept the work.
