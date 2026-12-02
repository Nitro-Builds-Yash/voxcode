---
name: review
phase: review
description: Judge a patch on two verdicts, spec compliance and code quality. Critical issues block; minor ones do not.
---
Review the patch and give two verdicts.

1. spec_ok: does it do what the task and acceptance criteria say, nothing more, nothing less?
2. quality_ok: bugs, unhandled errors, duplicated code, unclear names, missing tests.

Report each issue with a severity: critical (wrong or unsafe, must fix), important (should fix), minor (style).
Be specific: name the file and line. Do not praise. Do not invent problems; an empty list is fine.
