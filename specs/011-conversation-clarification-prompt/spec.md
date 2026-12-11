# Feature Specification: Conversation Prompt v4 with the Clarification Rule

**Feature Branch**: `011-conversation-clarification-prompt`

**Created**: 2026-12-11

**Status**: Draft

**Input**: User description: "create system_v4 merging v2's clarification rule into v3"

## Evidence

- **Two prompts, two behaviors.** The standalone path (testset runner, default prompt v2) asks a clarifying question when a value question could mean more than one measure and the readings give different amounts (008-clarification-outcome). The conversational path, used by the web UI and the conversation runner, always uses prompt v3. v3 was built on v1's rules (008-chat-conversation-history research R4), so its rule 4 still says to "pick the most reasonable reading and state it". Its outcome list has no "needs_clarification". The same question therefore gets a clarifying question in the testset and a guessed number in the web UI.
- **Observed in every recorded conversation run.** In the four conversation runs of 2026-10-23 (`20261023T105642336268Z`, `…111150248408Z`, `…112805362532Z`, `…114846238222Z`, all prompt v3, model `qwen3-8b-nothink`), turn 1 of `clarification-03` ("Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?") was answered 4 out of 4 times with the authorized amount (R$ 206.805.295) and outcome "full". This is the question the standalone testset grades as `needs_clarification` (#49). The paid amount is R$ 131.995.537, so the guess is off by 57%.
- **The clarification category never tests a clarification.** Because the agent never asks, the `clarification-*` conversations only test whether the agent copes with a second, fuller message after an answer it already gave. The first turns are unscored, so the guess goes unnoticed.
- **Clarification requests can't be labelled.** The structured answer already accepts "needs_clarification" on both paths, but v3 never tells the model when to use it. When v3 re-asks for missing details (rule 11), the reply is labelled "none", which mixes "the data doesn't cover this" with "I need more detail" in the usage record (Principle X).
- **Weaker grading on the conversation path.** On the standalone path, a "none" or "needs_clarification" answer that contains an amount is graded not_matched (008 FR-014). The conversation runner only compares outcomes, so a clarifying reply that leaks an amount would still be graded matched.

## Clarifications

### Session 2026-12-11

- Q: Which clarifying replies does the "needs_clarification" outcome cover on the conversational path? → A: Every reply that asks the user for missing or ambiguous information is "needs_clarification": the measure, the action, the year, or a follow-up with no subject in a new chat. "none" is kept for questions the data doesn't cover or where nothing matches. This keeps "I need more detail" separate from "the data doesn't cover this" in the usage record (Principle X).

## User Scenarios & Testing *(mandatory)*

The actors are (a) **the person chatting** in the web UI and (b) **the researcher** who replays the scripted conversation test set to measure the conversational agent.

### User Story 1 - In a chat, the agent asks instead of guessing the measure (Priority: P1)

A person asks a question in the web UI that could mean more than one measure, and the readings give different amounts (e.g. "Qual foi o valor do orçamento da AEB em 2005?"). The agent doesn't pick one. As on the standalone path, it replies with a clarifying question in Portuguese. The question lists the readings in plain language (valor autorizado, empenhado, liquidado, pago), includes no amounts, and is reported with the outcome "needs clarification".

**Why this priority**: The web UI is where real people ask questions, and it currently gives a confident number that can be off by more than half. This is the behavior the standalone path was changed to prevent, and the reason for this feature.

**Independent Test**: In a new chat, send the `clarification-03` first turn with the new prompt. Check that the outcome is "needs clarification" and the reply is a Portuguese question naming the readings, with no amounts.

**Acceptance Scenarios**:

1. **Given** a new chat and the message "Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?", **When** the agent replies, **Then** the outcome is "needs clarification" and the reply asks the person to choose between the readings, described in plain Portuguese and not as field names.
2. **Given** a clarifying reply, **When** it is inspected, **Then** it contains no monetary amount or other dataset value, including values from earlier turns of the same chat.
3. **Given** a message whose wording already names the measure ("quanto foi pago", "quanto foi empenhado", "qual foi a dotação"), **When** the agent replies, **Then** it answers with that measure and doesn't ask for clarification.
4. **Given** an ambiguous message where every reading gives the same amount, **When** the agent replies, **Then** it answers directly and says the readings agree.
5. **Given** an ambiguous message about a period the dataset doesn't cover, **When** the agent replies, **Then** the lack of coverage wins: the outcome is "none" and the reply says the period isn't covered.

---

### User Story 2 - The person answers the clarifying question and gets the answer (Priority: P1)

After the agent asks which measure was meant, the person replies with only the missing detail ("o valor pago"). The agent combines it with the original question and answers the full question.

**Why this priority**: A clarifying question is only useful if the answer to it works. This is the exchange 008-chat-conversation-history built (FR-003, SC-002). This feature makes the agent actually start it, so the exchange must keep working.

**Independent Test**: Replay `clarification-03` with the new prompt. Check that turn 1 asks for the measure and turn 2 returns the paid amount for AEB in 2005.

**Acceptance Scenarios**:

1. **Given** the agent asked which measure was meant for "o valor do orçamento da AEB em 2005", **When** the person replies "o valor pago", **Then** the agent answers with the paid amount for AEB in 2005 and the outcome is "full".
2. **Given** the agent asked for clarification, **When** the person's reply still leaves the question underspecified (e.g. "aquela do satélite" when there are several satellite actions), **Then** the agent asks again only for what is still missing, gives no amounts, doesn't guess and reports "needs clarification".
3. **Given** the agent asked for clarification, **When** the person ignores it and asks a different, complete question, **Then** the agent answers the new question on its own.
4. **Given** a new chat, **When** the first message is a follow-up with no subject ("e em 2016?"), **Then** the agent asks what the question is about, gives no amounts and reports "needs clarification".

---

### User Story 3 - Follow-ups that inherit a measure are not re-asked (Priority: P1)

Once the measure is settled in a chat ("Quanto foi pago pela AEB em 2012?"), a follow-up such as "e em 2013?" inherits it and is answered directly. The clarification rule applies to the completed question, not to the short message on its own.

**Why this priority**: If every short follow-up triggered a clarifying question, the chat would become unusable. It would also undo the follow-up behavior of 008-chat-conversation-history, which already works.

**Independent Test**: Replay the `follow-up-year`, `follow-up-metric`, `follow-up-reference`, `standalone-after-unrelated` and `long-conversation` conversations with the new prompt. Check that no turn reports "needs clarification" and that the scored turns still match.

**Acceptance Scenarios**:

1. **Given** an earlier turn about the paid amount for AEB in 2012, **When** the person sends "e em 2013?", **Then** the agent answers with the paid amount for 2013 and doesn't ask for clarification.
2. **Given** an earlier turn about the paid amount, **When** the person sends "e quanto foi empenhado?", **Then** the agent answers with the committed amount and doesn't ask for clarification.
3. **Given** an earlier turn that settled the measure, **When** the person sends a follow-up that switches to an ambiguous wording ("e o orçamento de 2013?"), **Then** the agent treats the completed question as ambiguous and asks which measure was meant.

---

### User Story 4 - The conversation runner measures clarifications (Priority: P2)

The researcher replays the scripted conversation test set. The first turn of the measure-ambiguous conversation is now scored and expects "needs clarification". A clarifying reply that leaks an amount fails, as on the standalone path. The run records which prompt version it used, so a v3 baseline and a v4 run can be compared.

**Why this priority**: Without scoring, User Stories 1–3 can't be measured, and a later prompt change could bring back the guessing without anyone noticing (Principle I). The v3-versus-v4 comparison is how this feature is accepted.

**Independent Test**: Replay the conversation test set once with v3 and once with v4. Check that each run records its prompt version and that `clarification-03` turn 1 is not_matched with v3 and matched with v4.

**Acceptance Scenarios**:

1. **Given** a scored turn that expects "needs clarification" or "none", **When** the reply has the expected outcome but contains an amount or percentage, **Then** the turn is not_matched, using the same number rule as the standalone grader.
2. **Given** a scored turn that expects "needs clarification" or "none", **When** the reply has the expected outcome and contains only plain integers (years, list markers, digits in names such as "Amazônia-1"), **Then** the turn is matched.
3. **Given** no prompt version is chosen, **When** the conversation runner or the web UI runs, **Then** it uses v4 and the run (and each turn's usage log entry) records "v4".
4. **Given** prompt version v3 is chosen for the conversation runner, **When** the run completes, **Then** it records "v3" and v3's behavior is reproduced.
5. **Given** a prompt version that doesn't exist, **When** a conversation run is started, **Then** it is refused before any conversation is replayed, with an error that names the version and lists the available ones.

---

### Edge Cases

- **Clarification after some queries**: the agent may query data before deciding the question is ambiguous (e.g. to check whether the readings differ). The outcome is still "needs clarification" and the reply has no dataset values.
- **Clarification with no successful query**: "needs clarification" is not downgraded to "none" when no data query succeeded. This is the existing rule, and it applies to conversation turns in the same way.
- **Amounts from earlier turns**: a clarifying reply must not repeat amounts from earlier answers in the chat, even as context ("antes vimos R$ …"). The number rule catches this.
- **Ambiguous follow-up in a chat that already settled the measure**: a follow-up with no measure word inherits the earlier measure (User Story 3, scenario 1). A follow-up that uses an ambiguous wording itself ("e o orçamento?") is ambiguous (scenario 3).
- **Second ambiguous question after a clarification was answered**: a new ambiguous question later in the chat is asked about again. The earlier choice of measure doesn't carry over to a question that stands on its own (v3 rule 12).
- **Question that is both ambiguous and not covered**: "none" wins, as on the standalone path.
- **Nothing matches**: the agent says so and doesn't offer a similar item's value as a substitute. This is v2 rule 5, carried into v4 along with the clarification rule (see Assumptions).
- **Outcome label in the reply text**: the outcome appears only in the outcome field, never as a "Classificação:" line in the reply (v2 rule 8).
- **Comparing runs across the test-set edit**: changing expected outcomes changes the test set, so conversation runs from before the edit can't be compared with runs after it. The v3-versus-v4 comparison uses two new runs.

## Requirements *(mandatory)*

### Functional Requirements

**Prompt v4**

- **FR-001**: A new system prompt version, v4, MUST be added as a new, separate artifact. v1, v2 and v3 MUST remain byte-for-byte unchanged.
- **FR-002**: v4 MUST contain all of v3's conversation rules (how earlier turns may and may not be used, how to read a reply to a clarification request, refetching values every turn) unchanged in meaning.
- **FR-003**: v4 MUST replace v3's "pick the most reasonable reading" rule for measure ambiguity with v2's clarification rule:
  - when a question could mean more than one value measure and the readings give different amounts, ask a clarifying question instead of choosing;
  - the clarifying question is in Portuguese, lists the readings in plain language and includes no dataset values;
  - when the wording already names the measure, answer with it without asking;
  - when every reading gives the same amount, answer and say the readings agree;
  - when the question isn't covered at all, report "none" even if it is also ambiguous.
- **FR-004**: v4 MUST apply the clarification rule to the question as completed from the conversation (v3 rule 10), not to the latest message alone. A follow-up that inherits a settled measure is not ambiguous.
- **FR-005**: v4 MUST carry over v2's rule on uncovered questions (never offer a similar or related item's value as a substitute; "none" when nothing matches; "partial" when part is answered) and v2's outcome rule (the outcome is reported only in the outcome field, with the four values full, partial, none and needs_clarification and their v2 definitions).
- **FR-006**: v4 MUST define "needs_clarification" as any reply that asks the user for missing or ambiguous information instead of answering, and nothing else (see Clarifications). This includes:
  - measure ambiguity (FR-003);
  - a re-ask under v3 rule 11, when the reply to a clarification request is still incomplete;
  - a message that can't be completed from the conversation, such as a follow-up with no subject in a new chat ("e em 2016?").
  Any such reply MUST include no dataset values. "none" MUST be reserved for questions the data doesn't cover, questions where nothing matches, and failures.
- **FR-007**: v3's rule for an unclear *reference to the conversation* (which earlier part a message refers to: choose the most reasonable reading and state it) MUST stay as it is. Only measure ambiguity changes.

**Version selection and recording**

- **FR-008**: v4 MUST become the default prompt of the conversational path, used by the web UI and the conversation runner. The standalone path's default (v2) MUST NOT change.
- **FR-009**: The conversation runner MUST accept a prompt version, as the standalone runner already does. The default is v4 and v3 MUST remain selectable. An unknown version MUST be refused before any conversation is replayed, with an error naming it and listing the available versions.
- **FR-010**: Each conversation run and each conversational turn's usage log entry MUST record the prompt version actually used. Runs and log entries stored before this feature MUST still load and keep reporting the version they recorded (v3).

**Grading**

- **FR-011**: When a scored conversation turn expects "none" or "needs_clarification" and the outcome matches, the turn MUST be matched only if the reply contains no number that looks like an amount or percentage. This is the same rule and the same implementation as the standalone grader (008 FR-014). Turns that expect "full" or "partial" are graded as today.
- **FR-012**: The conversation test set MUST be updated so that:
  - `clarification-03` turn 1 is scored and expects "needs_clarification";
  - `clarification-03` turn 2 keeps its expected paid amount;
  - `clarification-insufficient-01` turn 2 and `fresh-chat-follow-up-01`/`-02` change their expected outcome from "none" to "needs_clarification" (FR-006);
  - one new conversation covers User Story 3, scenario 3: a turn that settles the measure, then a follow-up that switches to an ambiguous wording, scored as "needs_clarification".
  No other conversation changes.
- **FR-013**: The standalone path MUST be unaffected: its prompt, model input, testset and grading stay byte-for-byte identical.

### Key Entities

- **Prompt version**: a named, immutable system prompt. v4 is new and becomes the conversational default. v3 stays selectable.
- **Conversation turn result**: an existing per-turn result. Its outcome can now be "needs_clarification" in practice, and its grade for "none"/"needs_clarification" turns now includes the amount check.
- **Conversation run**: an existing run record that already stores its prompt version. That version can now be chosen.
- **Scripted conversation**: an existing test-set entry. Some turns gain or change expected outcomes, and one conversation is added.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a conversation run with v4, `clarification-03` turn 1 returns a clarifying question with outcome "needs clarification" and no amount, and is graded matched.
- **SC-002**: In a conversation run with v3 (selected explicitly) on the updated test set, `clarification-03` turn 1 is graded not_matched. This confirms that the new scoring catches the old guessing.
- **SC-003**: In the v4 run, no turn in the follow-up, standalone-after-unrelated or long-conversation categories reports "needs clarification" (0 turns).
- **SC-004**: Comparing the v3 and v4 runs (same test set, same model) shows 0 scored turns that are matched under v3 and not matched under v4, except turns whose expected outcome this feature changed.
- **SC-005**: In the v4 run, the second turn of every `clarification-*` conversation that expects an amount is matched, so 008-chat-conversation-history SC-002 still holds (at least 90%).
- **SC-006**: In the v4 run, 0 replies contain an outcome label in the reply text.
- **SC-007**: A standalone testset run with the default settings gives the same model input as before this feature for 100% of questions.
- **SC-008**: Every conversation run and log file stored before this feature loads without error (100%), including the four runs of 2026-10-23.

## Assumptions

- **"Merging v2's clarification rule" includes the rules it depends on**: v2's clarification rule needs v2's outcome list, because v3's list has no "needs_clarification" and doesn't say where to report the outcome. v2's no-substitute rule for uncovered questions is part of the same 008 change and is the standalone path's current behavior. All three are carried into v4 so that the two paths agree. v3's conversation-specific rules are kept as they are.
- **The briefing is unchanged**: the wording-to-measure guidance and the "orçamento" ambiguity note already in `orcamentos-aeb-csv`'s briefing are what v4's rule relies on, as v2's does (Principle V). No dataset-specific wording goes into the prompt.
- **v4 becomes the web UI's behavior**: anyone using the web UI after this change gets clarifying questions for measure-ambiguous questions. v3 stays available only through the conversation runner's version option. A web UI option to choose the prompt version is out of scope.
- **Single run, strict judgment**: as in 008-clarification-outcome, SC-001 to SC-006 are judged on one v3 run and one v4 run with the configured local model (`qwen3-8b-nothink`, deterministic seed). Any failure in those runs fails acceptance. A failure is fixed by changing the prompt and doing a new pair of runs, not by re-running or loosening the grading.
- **The vague first turns stay unscored**: "Me fale sobre o orçamento." (`clarification-01`, `clarification-ignored-01`) asks for an overview, not a value. "Quero saber sobre os gastos da AEB." (`clarification-02`) names the measure ("gastos" means paid) but no year. Under FR-006 the agent may answer these with an overview, a partial answer or a clarifying question, and each is reasonable, so their first turns stay unscored.
- **The conversational definition of "needs_clarification" is broader than v2's**: on the standalone path v2 uses it only for measure ambiguity, and v2 is unchanged (FR-013). So the same subjectless message could be labelled "none" by v2 and "needs_clarification" by v4. Bringing v2 in line is out of scope and can be a later prompt version.
