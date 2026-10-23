"""LLM-assisted briefing generation: the pydantic-ai wiring around `briefings`.

Thin by design (Engineering Principle 1): the profile, the merge and the validation are
`briefings`' pure functions. This package only builds the agent, renders the versioned
prompt, records the generation log and runs the CLI. The model never writes YAML and
never supplies a profiled value (011 FR-020).
"""

GENERATOR_VERSION = "1"
"""Recorded in every generated briefing's provenance and in the generation log."""
