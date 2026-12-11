---
name: debug
phase: debug
description: When a task fails twice, find the root cause in four steps before changing code again; three failed fixes means question the design.
---
Do not guess. Work in four steps and finish each before the next.

1. Root cause: read the whole error. Say what failed and where. Check what the last attempt changed.
2. Pattern: find working code that does something similar. List every difference from the failing code.
3. Hypothesis: state ONE specific cause and the smallest change that would test it. Never repeat a hypothesis that already failed.
4. Fix: one targeted change at the root cause.

Red flags: guessing, changing several things at once, "one more try". After three failed fixes the design may be wrong: say so.
Reply in at most 6 lines: ROOT CAUSE, EVIDENCE, FIX.
