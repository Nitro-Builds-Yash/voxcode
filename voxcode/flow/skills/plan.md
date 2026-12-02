---
name: plan
phase: plan
description: Split an approved spec into small, ordered tasks with exact files, a test per task, and no placeholders.
---
Write an implementation plan for an engineer who has never seen this repo.

- Tasks are small: one behaviour each, at most 5 files, a few minutes of work.
- Every task has: id, title, files (exact repo paths it may touch), test (the test file path and what it asserts), description (concrete: names, signatures, behaviour).
- Test first: each task's test must fail before the change and pass after.
- No placeholders: never write TODO, TBD, "etc.", "similar to", "as needed", "appropriate".
- depends_on lists task ids that must finish first. No cycles.
- Do not add tasks for things the spec does not ask for.
