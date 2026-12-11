"""Unit tests for ConversationTestsetLoader (008 contracts/conversation-testset.md "Loader rules")."""

import hashlib
import json
from pathlib import Path

import pytest

from testset_runner.conversation_loader import ConversationTestsetLoader
from testset_runner.exceptions import TestsetLoadError


def _write(tmp_path: Path, records) -> Path:
    path = tmp_path / "conversations.json"
    path.write_text(json.dumps(records, ensure_ascii=False))
    return path


def _conversation(conv_id: str = "c1", turns: list[dict] | None = None) -> dict:
    return {
        "id": conv_id,
        "category": "follow-up-year",
        "turns": turns
        or [
            {"message": "Quanto foi pago em 2015?", "expected": "10", "scored": False},
            {"message": "e em 2016?", "expected": "20"},
        ],
    }


def test_a_valid_file_loads_with_the_raw_bytes_hash(tmp_path: Path) -> None:
    path = _write(tmp_path, [_conversation("c1"), _conversation("c2")])

    testset = ConversationTestsetLoader().load(path)

    assert testset.path == str(path)
    assert testset.content_hash == hashlib.sha256(path.read_bytes()).hexdigest()
    assert [c.id for c in testset.conversations] == ["c1", "c2"]
    assert testset.conversations[0].description == ""


def test_a_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(TestsetLoadError):
        ConversationTestsetLoader().load(tmp_path / "missing.json")


def test_invalid_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    with pytest.raises(TestsetLoadError):
        ConversationTestsetLoader().load(path)


@pytest.mark.parametrize(
    "record",
    [
        {"id": "c", "category": "x", "turns": []},
        {"id": "c", "category": "x", "turns": [{"message": ""}]},
        {"id": "c", "category": "x", "turns": [{"message": "m", "expected_outcome": "maybe"}]},
        {"id": "", "category": "x", "turns": [{"message": "m"}]},
        {"id": "c", "category": "", "turns": [{"message": "m"}]},
    ],
    ids=["empty-turns", "empty-message", "bad-outcome", "empty-id", "empty-category"],
)
def test_an_invalid_record_raises(tmp_path: Path, record: dict) -> None:
    with pytest.raises(TestsetLoadError):
        ConversationTestsetLoader().load(_write(tmp_path, [record]))


def test_duplicate_ids_raise(tmp_path: Path) -> None:
    with pytest.raises(TestsetLoadError):
        ConversationTestsetLoader().load(_write(tmp_path, [_conversation("c"), _conversation("c")]))


def test_a_scored_turn_without_any_expectation_raises(tmp_path: Path) -> None:
    record = _conversation(turns=[{"message": "m", "scored": True}])
    with pytest.raises(TestsetLoadError):
        ConversationTestsetLoader().load(_write(tmp_path, [record]))


def test_scored_defaults(tmp_path: Path) -> None:
    record = _conversation(
        turns=[
            {"message": "a", "expected": "1"},
            {"message": "b", "expected_outcome": "none"},
            {"message": "c"},
            {"message": "d", "expected": "1", "scored": False},
            {"message": "e", "expected_outcome": "full", "scored": True},
        ]
    )

    turns = ConversationTestsetLoader().load(_write(tmp_path, [record])).conversations[0].turns

    assert [t.is_scored for t in turns] == [True, True, False, False, True]


# --- 011 conversation-clarification-prompt: the real AEB conversation test set ---

_AEB_CONVERSATIONS = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "testsets"
    / "conversations"
    / "orcamentos-aeb-csv-conversations.json"
)


@pytest.fixture(scope="module")
def aeb_conversations():
    return {c.id: c for c in ConversationTestsetLoader().load(_AEB_CONVERSATIONS).conversations}


def _turn(conversations, conv_id: str, number: int):
    """`number` is 1-based: turn 1 is the first turn."""
    assert conv_id in conversations, f"conversation {conv_id!r} not in the test set"
    return conversations[conv_id].turns[number - 1]


def test_011_t013_clarification_turns_expect_needs_clarification(aeb_conversations) -> None:
    assert _turn(aeb_conversations, "clarification-insufficient-01", 2).expected_outcome == "needs_clarification"
    assert _turn(aeb_conversations, "fresh-chat-follow-up-01", 1).expected_outcome == "needs_clarification"
    assert _turn(aeb_conversations, "fresh-chat-follow-up-02", 1).expected_outcome == "needs_clarification"
    assert _turn(aeb_conversations, "clarification-03", 2).expected == "131995537"


def test_011_t016_clarification_follow_up_conversation_is_added(aeb_conversations) -> None:
    assert len(aeb_conversations) == 20
    conversation = aeb_conversations.get("clarification-follow-up-01")
    assert conversation is not None
    assert conversation.category == "clarification-follow-up"

    first = _turn(aeb_conversations, "clarification-follow-up-01", 1)
    assert first.message == "Quanto foi pago pela AEB em 2012?"
    assert first.expected == "135986119"
    assert first.is_scored is False

    second = _turn(aeb_conversations, "clarification-follow-up-01", 2)
    assert second.message == "e o orçamento de 2013?"
    assert second.expected_outcome == "needs_clarification"
    assert second.is_scored is True


def test_011_t022_clarification_03_first_turn_is_scored_as_needs_clarification(
    aeb_conversations,
) -> None:
    first = _turn(aeb_conversations, "clarification-03", 1)
    assert first.is_scored is True
    assert first.expected_outcome == "needs_clarification"


# --- 012 measure-ambiguity-check: FR-015 edits ---

_EDITED_BY_012 = {"clarification-01", "clarification-ignored-01", "clarification-insufficient-01"}
# sha256 of the other conversations (sorted-key JSON), as they were before 012.
_OTHERS_BEFORE_012 = "361c2cda7ea6f5dd4b06e81ced711c822ab95ca568cdf74d58cf9df9408e2d46"
# sha256 of the standalone test sets' bytes, which 012 must not change (FR-015).
_STANDALONE_SETS = {
    "orcamentos-aeb-csv.json": "fa66647eac5339a655da3964b8dcf5060d802d662948ed2d78c51ae4ee6f466f",
    "orcamentos-aeb-csv-10.json": "3a83ff0e4dccf896eeee1a7bd3ca28770c25bb5c44a8448ff0cb0ca126473588",
}


@pytest.mark.parametrize(
    "conv_id", ["clarification-01", "clarification-ignored-01", "clarification-insufficient-01"]
)
def test_012_vague_first_turns_are_scored_as_needs_clarification(aeb_conversations, conv_id) -> None:
    first = _turn(aeb_conversations, conv_id, 1)
    assert first.is_scored is True
    assert first.expected_outcome == "needs_clarification"
    assert first.expected is None


def test_012_clarification_insufficient_second_turn_still_asks(aeb_conversations) -> None:
    second = _turn(aeb_conversations, "clarification-insufficient-01", 2)
    assert second.message == "aquela do satélite"
    assert second.expected_outcome == "needs_clarification"


def test_012_clarification_02_first_turn_stays_unscored(aeb_conversations) -> None:
    first = _turn(aeb_conversations, "clarification-02", 1)
    assert first.is_scored is False
    assert first.expected_outcome is None


def test_012_other_conversations_are_unchanged() -> None:
    records = json.loads(_AEB_CONVERSATIONS.read_text(encoding="utf-8"))
    others = [c for c in records if c["id"] not in _EDITED_BY_012]
    encoded = json.dumps(others, ensure_ascii=False, sort_keys=True).encode()
    assert hashlib.sha256(encoded).hexdigest() == _OTHERS_BEFORE_012


@pytest.mark.parametrize("name", sorted(_STANDALONE_SETS))
def test_012_standalone_test_sets_are_unchanged(name: str) -> None:
    path = _AEB_CONVERSATIONS.parents[1] / name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == _STANDALONE_SETS[name]
