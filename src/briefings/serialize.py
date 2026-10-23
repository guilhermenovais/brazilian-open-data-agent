"""to_yaml: the canonical text form of a briefing (011 research.md R3).

One function decides the form, so "canonical" is a property of code, not of whoever last
edited the file: keys in schema declaration order (Ossie order at the top), `from` for the
`from_` attribute, Unicode kept as is, no flow style, no line wrapping, `None` values and
empty lists/mappings omitted (they load back as the same defaults). One exception:
`provenance.reviewed_by` is always written, `null` until someone reviews the file, so the
field a reviewer must fill in is visible (FR-028). Number-like and
date-like strings (`"001"`, `"2012"`) are quoted by `yaml.safe_dump`, so
`load → to_yaml → load` round-trips.
"""

from typing import Any

import yaml

from briefings.schema import Briefing


def to_yaml(briefing: Briefing, include_provenance: bool = True) -> str:
    data = _prune_empty(briefing.model_dump(mode="json", by_alias=True, exclude_none=True))
    if include_provenance:
        data["provenance"]["reviewed_by"] = briefing.provenance.reviewed_by
    else:
        data.pop("provenance", None)
    return yaml.safe_dump(
        data,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=10_000,
    )


def _prune_empty(value: Any) -> Any:
    if isinstance(value, dict):
        pruned = {k: _prune_empty(v) for k, v in value.items()}
        return {k: v for k, v in pruned.items() if v != [] and v != {}}
    if isinstance(value, list):
        return [_prune_empty(v) for v in value]
    return value
