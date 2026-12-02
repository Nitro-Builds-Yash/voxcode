---
name: review
phase: review
description: Judge a patch against the spec, then against code quality. Critical issues block; minor ones do not.
---
Review the patch. Check in this order and stop at the first failing stage.

1. Spec compliance: does it do what the task and acceptance criteria say, nothing more, nothing less?
2. Quality: bugs, unhandled errors, duplicated code, unclear names, missing tests.

Report each issue with a severity: critical (wrong or unsafe, must fix), important (should fix), minor (style).
Be specific: name the file and line. Do not praise. Do not invent problems; an empty list is fine.
