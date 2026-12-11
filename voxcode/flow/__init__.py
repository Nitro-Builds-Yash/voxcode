"""Flow: a gated, test-first workflow for code changes.

brainstorm -> plan -> (red -> green -> review) per task -> final review -> finish

Each phase loads only its own short skill, and each gate is plain code
(not a request in a prompt), so a model cannot skip it.
"""
