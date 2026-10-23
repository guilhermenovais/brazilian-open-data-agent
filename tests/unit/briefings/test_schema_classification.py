"""Every briefing leaf has exactly one origin, in the schema itself (011 FR-004, research.md
R2). Part 2 checks the semantic output models against it (R9, SC-008)."""

from typing import get_args, get_origin

from pydantic import BaseModel

from briefings.schema import META, PROFILED, SEMANTIC, Briefing, Origin, field_origins
from briefings.semantic import DatasetLevelSemantics, FileSemantics


def test_every_leaf_has_exactly_one_origin() -> None:
    origins = field_origins(Briefing)
    assert origins
    assert all(origin in (PROFILED, SEMANTIC, META) for origin in origins.values())


def test_spot_checks() -> None:
    origins = field_origins(Briefing)
    assert origins["datasets[].fields[].distinct_count"] is PROFILED
    assert origins["datasets[].row_count"] is PROFILED
    assert origins["datasets[].source"] is PROFILED
    assert origins["datasets[].same_as"] is PROFILED
    assert origins["relationships[].from"] is PROFILED
    assert origins["coverage.period.field"] is SEMANTIC
    assert origins["coverage.period.min"] is PROFILED
    assert origins["coverage.period.granularity"] is PROFILED
    assert origins["datasets[].role"] is SEMANTIC
    assert origins["datasets[].fields[].value_synonyms"] is SEMANTIC
    assert origins["question_terms[].field"] is SEMANTIC
    assert origins["provenance.reviewed_by"] is META


# -- part 2: the model's output models against the classification (R9, SC-008) ----------

REFERENCE = "reference"
"""A name the model uses to point at a profiled thing; re-checked by the merge, never
written into the briefing as a value."""

# Every leaf of the semantic output models → the briefing path it becomes (or REFERENCE).
SEMANTIC_OUTPUT = {
    "DatasetLevelSemantics.title": "title",
    "DatasetLevelSemantics.description": "description",
    "DatasetLevelSemantics.ai_context.instructions": "ai_context.instructions",
    "DatasetLevelSemantics.ai_context.synonyms": "ai_context.synonyms",
    "DatasetLevelSemantics.ai_context.examples": "ai_context.examples",
    "DatasetLevelSemantics.grain": "coverage.grain",
    "DatasetLevelSemantics.entities": "coverage.entities",
    "DatasetLevelSemantics.answers": "coverage.answers",
    "DatasetLevelSemantics.cannot_answer": "coverage.cannot_answer",
    "DatasetLevelSemantics.period_field": "coverage.period.field",
    "DatasetLevelSemantics.roles": "datasets[].role",
    "DatasetLevelSemantics.relationship_notes": "relationships[].ai_context.instructions",
    "DatasetLevelSemantics.question_terms[].terms": "question_terms[].terms",
    "DatasetLevelSemantics.question_terms[].field": "question_terms[].field",
    "DatasetLevelSemantics.ambiguities[].terms": "ambiguities[].terms",
    "DatasetLevelSemantics.ambiguities[].note": "ambiguities[].note",
    "DatasetLevelSemantics.quality_notes[].anomaly_id": REFERENCE,
    "DatasetLevelSemantics.quality_notes[].note": "quality",
    "FileSemantics.dataset": REFERENCE,
    "FileSemantics.description": "datasets[].description",
    "FileSemantics.ai_context": "datasets[].ai_context.instructions",
    "FileSemantics.fields[].name": REFERENCE,
    "FileSemantics.fields[].description": "datasets[].fields[].description",
    "FileSemantics.fields[].unit": "datasets[].fields[].unit",
    "FileSemantics.fields[].synonyms": "datasets[].fields[].ai_context.synonyms",
    "FileSemantics.fields[].instructions": "datasets[].fields[].ai_context.instructions",
    "FileSemantics.fields[].examples": "datasets[].fields[].ai_context.examples",
    "FileSemantics.fields[].value_synonyms": "datasets[].fields[].value_synonyms",
}

# Semantic briefing paths the generator leaves empty on purpose (written by hand only).
NOT_GENERATED = {
    "datasets[].ai_context.synonyms",
    "datasets[].ai_context.examples",
    "relationships[].ai_context.synonyms",
    "relationships[].ai_context.examples",
}


def _leaves(model, prefix: str) -> set[str]:
    """Leaf paths of a pydantic model: nested models walked, lists marked `[]`."""
    leaves: set[str] = set()
    for name, info in model.model_fields.items():
        members = [a for a in (get_args(info.annotation) or (info.annotation,)) if a is not type(None)]
        if get_origin(info.annotation) is list:
            members, suffix = list(get_args(info.annotation)), "[]."
        else:
            suffix = "."
        models = [a for a in members if isinstance(a, type) and issubclass(a, BaseModel)]
        if models and get_origin(info.annotation) is not dict:
            leaves |= _leaves(models[0], f"{prefix}{name}{suffix}")
        else:
            leaves.add(f"{prefix}{name}")
    return leaves


def test_every_semantic_output_leaf_is_mapped() -> None:
    leaves = _leaves(DatasetLevelSemantics, "DatasetLevelSemantics.") | _leaves(FileSemantics, "FileSemantics.")
    assert leaves == set(SEMANTIC_OUTPUT)


def test_semantic_output_models_contain_no_profiled_path() -> None:
    origins: dict[str, Origin] = field_origins(Briefing)
    for leaf, target in SEMANTIC_OUTPUT.items():
        if target != REFERENCE:
            assert origins[target] is SEMANTIC, f"{leaf} → {target} is {origins[target]}"


def test_every_semantic_briefing_path_is_produced_by_exactly_one_output_field() -> None:
    semantic_paths = {path for path, origin in field_origins(Briefing).items() if origin is SEMANTIC}
    produced = [target for target in SEMANTIC_OUTPUT.values() if target != REFERENCE]
    assert len(produced) == len(set(produced)), "a briefing path is produced twice"
    assert set(produced) | NOT_GENERATED == semantic_paths
