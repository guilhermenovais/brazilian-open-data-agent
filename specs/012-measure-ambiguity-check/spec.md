# Feature Specification: Ambiguity Check Before Answering (Measure and Entity)

**Feature Branch**: `012-measure-ambiguity-check`

**Created**: 2026-12-11

**Status**: Draft

**Input**: User description: "With the proposed fix" — the fix proposed by the 011 investigation (`specs/011-conversation-clarification-prompt/results.md`, "Investigation" and "Proposed fix"): a measure check that runs before the agent loop. A narrow call extracts the measure wording and whether the conversation gives enough context; a deterministic rule decides whether to ask; clarifying replies are templated. Amended 2026-12-11: "I want to include entity ambiguities on the spec". The same check also asks when the message refers to an action or program it doesn't identify.

## Evidence

- **011 failed acceptance on its core criterion.** In the v4 conversation run `20261211T094901983341Z` (`qwen3-8b-nothink`, seed 0), `clarification-03` turn 1 ("Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?") was answered `full` with R$ 206.805.295 (the authorized amount; the paid amount is R$ 131.995.537). None of the five turns that expect a clarifying question got one, and all five replies contained an amount. The web UI showed the same behavior.
- **The in-prompt rule has never worked for this model.** In all six stored standalone v2 runs of `qwen3-8b-nothink` (300 answers), the model never returned "needs_clarification". It answered the standalone testset's ambiguous question (#49, the same question) with `full` every time. The thinking-on variant asked twice, both times about an action it couldn't find, never about the measure.
- **The prompt wording isn't the lever.** Five variants were each tried on 3 ambiguous and 3 explicit questions: v4; a "decide before using any tool" gate in the tool rule; the same gate as a preamble before all rules; a briefing without the competing "orçamento previsto" synonym; and that briefing with the preamble. The result was 0 of 15 clarifications on the ambiguous questions. With no data tools at all, the model still answered "full" and invented amounts. The trace shows that it queries first, sums one measure and reports "full". It never treats ambiguity as a decision to take before querying.
- **The decision works when it is isolated.** A separate, narrow call that sees only the dataset description's section on measure wording and the conversation reliably extracts the measure words in the message, and whether the conversation supplies a missing subject. Its own final labelling is less reliable (11 of 13 probe cases), but a fixed rule applied to its extraction gave:
  - **Standalone testset, all 50 questions:** 0 wrong decisions. It asks only on #49.
  - **Conversation test set, all 58 turns:** it asks on `clarification-03` t1, `clarification-follow-up-01` t2 and `fresh-chat-follow-up-01`/`-02` t1, and never in the follow-up, standalone-after-unrelated or long-conversation categories.
  - **Two misses, both about the entity:** `clarification-insufficient-01` t1 ("Quero saber quanto foi gasto em uma ação.") and t2 ("aquela do satélite") don't say which action is meant. Their measure is clear ("gasto"), so the measure rule answers both.
- **One guard is necessary.** Without it, the narrow call copied a measure word from an earlier turn into its reading of the current message: "orçamento" into "o valor pago". The literal-presence rule (FR-004) prevents that.
- **A reworded context flag doesn't catch entity ambiguity** (probe, 2026-12-11). The context flag's description was reworded to also cover items the message doesn't identify ("uma ação", "aquela"). It still rated t1 as sufficient. It also caused 7 false asks on standalone #38–#44 and lost the ask on `fresh-chat-follow-up-02` t1.
- **Extracting the reference and resolving it in code works on the test sets** (tuning probe, 2026-12-11, same model and seed). The narrow call also returned the parts of the current message that refer to an action or program, copied as written. A fixed rule then resolved each one against the dataset's action and program names:
  - **Conversation test set, all 58 turns:** it asks on `clarification-insufficient-01` t1 ("uma ação": an indefinite reference) and t2 ("aquela do satélite": 37 action names match). It asks nowhere else.
  - **Standalone testset, all 50 questions:** 0 entity asks. This probe's output did not record the measure decisions.
  - **Three refinements were needed, each prompted by a false ask:**
    - A bare noun is asked about only after an indefinite article ("uma ação"). Without this, "Qual ação teve o maior valor pago…" (#32–#34) was asked about, even though the action is what the question asks for. "nesse programa" (`follow-up-reference-03` t2) was also asked about, although the conversation had already named the program.
    - Names are counted only in the period the message names. Without this, #5 ("pensões para servidores civis em 2001") and #17 matched 3 name variants from different years each.
    - A name that matches exactly is never asked about.
- **Held-out set 3, fragment guard** (`evidence/README.md`, two runs, 2026-12-11). Set 2's false asks all came from a generic fragment ("satélite", "servidores") next to an identified reference. So one change was made, then the rule was frozen: a several-matches reference doesn't ask when another reference in the same message is identified (FR-016). 20 new cases were labelled before the run:
  - **Standalone, 50 questions: 0 wrong decisions in both runs.** SC-013's earlier failure (#14) is fixed. The conversation turns are asked about exactly on the 8 targeted turns.
  - **Held-out 3, 12 should-not-ask cases:** 0 false asks in run 1. 1 in run 2: "satélite" was extracted alone from a full name.
  - **Held-out 3, 8 should-ask cases: 4 got a clarifying question** (3 entity, 1 subject). The misses:
    - two cost of the guard by design (one identified and one ambiguous item in the same message);
    - one indefinite reference merged into a program name ("uma ação do programa Política Espacial");
    - one reference never extracted ("algum programa").
  - **Held-out set 4, rule v4** (`evidence/README.md`, one run, 2026-12-18). Once the server was made deterministic (per-request seed, no prefix caching; `results.md`, "Option 1"), the frozen v3 rule had three stable errors in the acceptance runs: standalone #21 and #28 got the measure question, and "Quero saber quanto foi gasto em uma ação." got the subject question instead of the entity one. The earlier "0 wrong standalone decisions" for v3 had been measured while the server still sampled differently on each run. Rule v4 was decided from those three errors, then 25 new cases were labelled before the run: v3 17/25, **v4 23/25**, with 0 false measure asks in 12 should-answer cases (v3: 7), and 0 wrong standalone decisions (v3: 2).
  - **Across the three fresh sets** (first run of each rule): 0 false asks in 35 should-not-ask cases (2 in reruns), and 15 of 23 should-ask cases got a clarifying question. The entity check rarely asks wrongly, but it misses about a third to a half of unidentified references. The limit is the reference call's extraction, not the rule.
- **Held-out set 2, split calls** (`evidence/README.md`, two runs, 2026-12-11). Two changes were made in response to set 1, then the rule was frozen: separate measure and reference calls (FR-002), and hyphen-insensitive matching (FR-017). 20 new cases were labelled before the run, and the same code was run twice:
  - **Measure check restored:** 0 measure errors on the 50 standalone questions in both runs. The conversation turns are asked about exactly on the 8 targeted turns, `fresh-chat-follow-up-02` t1 included.
  - **Held-out 2, 12 should-not-ask cases:** 0 false asks in run 1, 1 in run 2.
  - **Held-out 2, 8 should-ask cases:** every case but one got a clarifying question in run 1 (6 about the entity, 1 about the subject); 6 of 8 did in run 2.
  - **Standalone: 1 false entity ask in both runs (#14).**
  - **Remaining failure mode, in every false ask so far:** the reference call splits a full name into a generic piece ("satélite", "servidores") next to a piece that matches exactly one name. Separately, it sometimes returns the field description's own examples. The literal-presence guard drops those, which caused the k02 miss.
  - **Variance:** 3 of 20 held-out decisions differed between the two identical runs. All three came from the reference call; the measure call didn't vary.
- **Held-out evidence for the entity rule, single call** (`evidence/README.md`, one run, 2026-12-11; superseded by set 2 above). 18 new cases were written and labelled before the run, and the rule above was frozen before running it. The same run also re-checked both test sets:
  - **Held-out, 11 should-not-ask cases:** 0 false asks. This covers exact and partial unique names, "qual programa…", "nessa ação" after the conversation named it, no-match names, and count questions.
  - **Held-out, 7 should-ask cases:** 4 asked, 3 missed. The three misses:
    - The reference was copied with extra words ("um programa da AEB"), so the indefinite rule didn't apply.
    - A spelling variant ("infraestrutura" in the question, "Infra-Estrutura" in the names) matched 0 names instead of 3.
    - A reply that only makes sense with the conversation ("o de política") had its reference taken from the history, and the literal-presence guard dropped it.
  - **Standalone, 50 questions: 5 wrong decisions.**
    - The call that extracts both measure words and references breaks the measure rule. It now makes 4 false measure asks (#21, #25, #28, #29), where the 011 call, which extracted only measure words, made 0. Example: "orçamento total (dotação)" now yields only "orçamento".
    - It makes 1 false entity ask (#2): "servidores" was extracted as a reference. An earlier identical call at the same seed did not extract it, so the extraction isn't stable across runs.
  - **Conversations, 58 turns:** it asks exactly on the 7 targeted turns and nowhere else.
  - **What follows:**
    - **Single call:** measure-word and reference extraction can't share one call without losing the measure evidence.
    - **Precision is good, recall is limited:** the entity rule doesn't over-ask on new cases, but it misses about half of the realistic unidentified references.
    - **Run-to-run variance:** identical calls can disagree, so acceptance pairs can differ for this reason alone.

## Clarifications

### Session 2026-12-11

- Q: Does the check also apply to the standalone path (testset runner, `answer_question`)? → A: Yes. Beyond that, the standalone path MUST behave exactly like the conversational path. The only difference is that a standalone question is a single turn with no earlier turns: same measure check, same default prompt, same outcome rules, same reply for the same question.
- Q: Is entity ambiguity (an action or program the message doesn't identify, e.g. "uma ação", "aquela do satélite") in scope? → A: Yes. The same check also asks about it (User Story 6, FR-003 rule 3). This replaces the earlier "entity ambiguity is out of scope" assumption. `clarification-insufficient-01` t1 and t2 become required, no longer known misses.
- Q: Does the entity question list the matching names? → A: No (default). It asks which action or program is meant, using the person's own words. It names no dataset value, in line with FR-006. 37 names would be too many to list anyway.

## User Scenarios & Testing *(mandatory)*

The actors are (a) **the person chatting** in the web UI and (b) **the researcher** who replays the test sets to measure the agent. After this feature there is one behavior: a standalone question is answered exactly as the first turn of a new chat.

### User Story 1 - An ambiguous value question gets a clarifying question, not a guess (Priority: P1)

A person asks for a value with wording that doesn't say which measure ("Qual foi o valor do orçamento da AEB em 2005?"). Before any data is queried, the system recognizes the wording as ambiguous. It replies with a clarifying question in Portuguese that lists the possible measures in plain language (valor autorizado, empenhado, liquidado, pago). The reply contains no amounts and is reported as "needs clarification".

**Why this priority**: This is the behavior 008 and 011 set out to deliver and that the model has never produced. The web UI currently gives a confident number that can be off by more than half.

**Independent Test**: In a new chat, send `clarification-03` turn 1. Check that the reply is the clarifying question with no amount, that the outcome is "needs clarification", and that no data query was made for that turn.

**Acceptance Scenarios**:

1. **Given** a new chat and "Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?", **When** the system replies, **Then** the outcome is "needs clarification", the reply asks the person to choose between the measures named in plain Portuguese, and it contains no monetary amount.
2. **Given** a message whose wording names the measure ("quanto foi pago", "quanto foi empenhado", "qual foi o orçamento previsto"), **When** the system replies, **Then** it is not asked about and the agent answers as today.
3. **Given** a message that contains both an ambiguous wording and an indicating one ("quanto do orçamento foi pago"), **When** the system checks it, **Then** the indicating wording wins and the agent answers.
4. **Given** a question that asks for no value ("Quantas ações tiveram execução em 2010?"), **When** the system checks it, **Then** it is not asked about.

---

### User Story 2 - The answer to the clarifying question is answered (Priority: P1)

After the clarifying question, the person replies with only the missing detail ("o valor pago"). The system doesn't ask again. The agent combines the reply with the original question and answers it.

**Why this priority**: A clarifying question is only useful if the reply to it works. Without this, the check would trap the person in a loop.

**Independent Test**: Replay `clarification-03`. Turn 1 asks, and turn 2 returns the paid amount for AEB in 2005 (131995537) with outcome "full".

**Acceptance Scenarios**:

1. **Given** the system asked which measure was meant, **When** the person replies "o valor pago", **Then** the system doesn't ask again and the answer is the paid amount for AEB in 2005.
2. **Given** a clarifying question was asked, **When** the person ignores it and asks a different, complete question, **Then** that question is checked and answered on its own.

---

### User Story 3 - Follow-ups are asked about only when their own wording is ambiguous (Priority: P1)

In a chat that has already settled the measure, a follow-up that changes only the year or the subject ("e em 2013?") is answered with the inherited measure and is not asked about. A follow-up whose own wording is ambiguous ("e o orçamento de 2013?") is asked about even though a measure was settled earlier. A message that depends on context the chat doesn't have ("e em 2016?" as the first message) gets a question about what it refers to.

**Why this priority**: Asking about every follow-up would make the chat unusable and would break the follow-up categories that pass today (011 SC-003). Not asking about a follow-up's own ambiguous wording repeats the original defect.

**Independent Test**: Replay the conversation test set. No turn in the follow-up, standalone-after-unrelated or long-conversation categories is asked about. `clarification-follow-up-01` t2 and `fresh-chat-follow-up-01`/`-02` t1 are asked about.

**Acceptance Scenarios**:

1. **Given** "Quanto foi pago pela AEB em 2012?" was answered, **When** the person sends "e em 2013?", **Then** it is not asked about and the agent answers with the paid amount for 2013.
2. **Given** the same chat, **When** the person sends "e o orçamento de 2013?", **Then** the system asks which measure is meant, with no amounts.
3. **Given** a new chat, **When** the first message is "e em 2016?" or "e o empenhado?", **Then** the system asks what the question refers to, with no amounts, and reports "needs clarification".

---

### User Story 4 - The researcher can see and measure the check (Priority: P2)

Each answered turn's usage record says whether the check ran, what it found and what it decided. Its effect can therefore be counted per run and studied later. The researcher reruns the 011 acceptance pair and judges it with the same helper and criteria.

**Why this priority**: The check is a new decision point in the agent. Principle X requires decisions to be recorded. Acceptance must use the same yardstick that 011 failed.

**Independent Test**: After a conversation run, every turn's usage record has the check's outcome. The 011 judging helper runs unchanged on the new run.

**Acceptance Scenarios**:

1. **Given** a turn that the check decided to ask about, **When** its usage record is read, **Then** it shows the decision ("ask subject", "ask measure" or "ask entity"), the measure words found and the references found with how each was resolved.
2. **Given** a turn that went on to the agent, **When** its usage record is read, **Then** it shows the decision ("answer") with the words and references found.
3. **Given** usage records and runs stored before this feature, **When** they are loaded, **Then** they load without error.

### User Story 5 - A standalone question behaves like the first turn of a new chat (Priority: P1)

The researcher runs the standalone testset. Each question is answered exactly as if a person had sent it as the first message of a new chat. It goes through the same ambiguity check, with the same prompt and the same outcome rules, and gets the same reply. Ambiguous question #49 now gets the clarifying question.

**Why this priority**: The two paths currently disagree. Standalone uses prompt v2, conversations use v4, and their outcome definitions differ. So a standalone score doesn't describe what web UI users get, and the standalone path has the same never-asks defect. One behavior means one thing to measure and one thing to fix.

**Independent Test**: For every standalone testset question, compare what the model receives on the standalone path with a first conversational turn of the same question under the same settings: they are identical. Then run the standalone testset and check that #49 is a clarifying question with no amount.

**Acceptance Scenarios**:

1. **Given** any question and the same settings, **When** it is answered on the standalone path and as the first turn of a new chat, **Then** the ambiguity check, the model input, the outcome rules and the recorded prompt version are the same.
2. **Given** the standalone testset, **When** it is run with default settings, **Then** #49 is reported "needs clarification" with no amount and is graded matched.
3. **Given** a standalone question that depends on missing context ("e em 2016?"), **When** it is answered, **Then** it gets the "what does it refer to" question. With no earlier turns, there is never context to complete it from.
4. **Given** standalone runs stored before this feature (prompt v2), **When** they are loaded, **Then** they load and still report v2. Comparisons across the change use new runs.

### User Story 6 - A reference to an unidentified action or program gets a clarifying question (Priority: P1)

A person asks for a value of "uma ação" without saying which one, or replies "aquela do satélite" when dozens of actions mention a satellite. Before any data is queried, the system recognizes that the action or program isn't identified and asks which one is meant, in Portuguese and without amounts. A reference that names one item, or one the conversation has already identified ("nesse programa"), goes on to the agent as today.

**Why this priority**: A guessed action gives a confident wrong number, just as a guessed measure does. `clarification-insufficient-01` is the test-set case. The measure rule alone answers both of its turns.

**Independent Test**: Replay `clarification-insufficient-01`. Both turns are clarifying questions with no amount, reported as "needs clarification". Then run the standalone testset: no question is asked about its entity.

**Acceptance Scenarios**:

1. **Given** a new chat, **When** the person sends "Quero saber quanto foi gasto em uma ação.", **Then** the system asks which action is meant, with no amounts, and reports "needs clarification".
2. **Given** that question was asked, **When** the person replies "aquela do satélite", **Then** the system asks again which action is meant: many action names match "satélite". The reply contains no amounts and no action names.
3. **Given** the person then names one action ("o desenvolvimento do satélite Amazônia-1"), **When** the system checks it, **Then** it goes on to the agent.
4. **Given** a question that asks which action meets a condition ("Qual ação teve a maior dotação em 2008?"), **When** the system checks it, **Then** it is not asked about. The action is the answer sought, not an unidentified reference.
5. **Given** a reference that names an item partially but matches only one name in the period asked ("pensões para servidores civis em 2001"), **When** the system checks it, **Then** it is not asked about.
6. **Given** a follow-up that points back to an item the conversation already named ("Quanto foi empenhado nesse programa nesse mesmo ano?"), **When** the system checks it, **Then** it is not asked about.

### Edge Cases

- **The check's call fails** (timeout, malformed reply after retries): the turn is not blocked. It goes on to the agent as today, and the usage record says the check failed.
- **Ambiguous wording but every measure gives the same amount**: the system still asks. It decides before querying, so it can't know that the readings agree. This replaces 011 FR-003's "answer and say the readings agree" on the paths the check covers (see Assumptions).
- **Ambiguous wording for a period the data doesn't cover** ("o orçamento da AEB em 2025"): the system asks about the measure first, and the agent reports the missing coverage once the measure is known. 011 FR-003 put coverage first; the check can't know coverage without querying (see Assumptions).
- **Ambiguous measure and unclear entity together**: only one question is asked per turn, and the measure comes first (FR-003 order). The entity is checked again on the next turn.
- **A reference that matches no name** ("a ação de turismo espacial"): not asked about. The agent runs and reports that nothing matches, as today.
- **A reference that matches one name exactly but also partially matches others** ("Desenvolvimento de Satélites"): not asked about. An exact match identifies the item.
- **A reference that appears only in earlier turns**: it is ignored when judging the current message, under the same literal-presence rule as measure words (FR-004).
- **Units (órgãos)**: not checked for entity ambiguity in this dataset. It has only two units, and they are named or abbreviated (AEB, MCTIC). A dataset declares which of its fields are checked (FR-005).
- **Dataset that declares no checked entity fields**: the entity question is never asked.
- **Measure word that only appears in earlier turns**: it is ignored when judging the current message (FR-004). It still contributes to whether the conversation gives enough context.
- **Dataset whose description lists no ambiguous wordings**: the measure question is never asked. Only the missing-context question can be asked.
- **Standalone versus a first turn**: a standalone question and the first message of a new chat MUST give the same check result and the same model input. Any difference is a defect, not a configuration choice.
- **Choosing an older prompt on the standalone path**: v2 (and v1, v3) stay selectable on both paths. The selected version applies to both paths alike. Choosing one only changes the prompt; the check still runs unless it is switched off (FR-012).
- **Overview requests** ("Me fale sobre o orçamento."): the only measure wording is ambiguous, so the system asks. These turns are now scored as "needs_clarification" (FR-015). Whether the system asks about the measure or the subject, the outcome is the same.

## Requirements *(mandatory)*

### Functional Requirements

**The check**

- **FR-001**: Before the agent queries any data for a question, whether it is a conversational turn or a standalone question, the system MUST run an ambiguity check (measure and entity) on the current message, after the dataset has been selected.
- **FR-002**: The check MUST use two separate narrow model calls. Neither has access to data queries, and both see the conversation so far:
  - **The measure call** sees only the selected dataset's description of measure wording. It returns the measure words in the current message and whether the message, together with the conversation, says what it is about. It MUST stay a call of its own: adding the reference extraction to it broke the measure rule on 4 standalone questions (Evidence).
  - **The reference call** returns the parts of the current message that refer to an item of a checked entity field (for this dataset, an action or a program), copied as written, vague references included. It runs only when rules 1 and 2 of FR-003 let the turn through, or (rule v4) when rule 1 asks, so that an indefinite reference can make that question the entity one.
- **FR-003**: The decision MUST be made by a fixed rule, not by the model. In this order:
  1. If the context is insufficient, ask what the message refers to. (Rule v4: if the message has an indefinite reference, such as "uma ação", ask which item is meant instead.)
  2. Otherwise, if at least one measure word remains and every remaining word is one of the dataset's ambiguous wordings, ask which measure. (Rule v4: not when the measure call reads that no value is asked, nor when the message contains a wording the dataset's description lists as naming one measure.)
  3. Otherwise, if a remaining reference is unidentified (FR-016), ask which item is meant.
  4. Otherwise, go on to the agent.
- **FR-004**: A measure word or reference MUST count for rules 2 and 3 only if it literally appears in the current message, comparing case-insensitively and ignoring accents.
- **FR-005**: Each dataset's description MUST declare the following, not the system's code or prompts (Principle V):
  - its ambiguous measure wordings and the plain-language names of its measures;
  - its checked entity fields, each with a plain-language name (e.g. "ação") and the nouns that name the item type (e.g. "ação", "atividade", "projeto", "iniciativa");
  - its period field.

  The current description already states the measures in prose ("orçamento", "valor do orçamento", "recursos"; autorizado, empenhado, liquidado, pago) and the field synonyms in its tables. These MUST also be declared in a form the rule can read. The language's articles and demonstratives ("uma", "aquela", "nesse") are not dataset knowledge. They MUST live in a named, versioned word list, like the existing stopword list, not in code.
- **FR-016**: A reference MUST count as unidentified when either holds:
  - **Indefinite**: after removing stopwords, item-type nouns and demonstratives, no word is left, and the reference starts with an indefinite article ("uma ação", "um programa"). A bare noun after an interrogative ("qual ação") or a demonstrative ("nesse programa") is not unidentified.
  - **Several matches**: the remaining words match more than one distinct name of the checked fields, and none matches exactly. Matching uses the existing text-matching rules (accent- and case-insensitive word-prefix matching). Only rows in the period the current message names count; if it names none, all rows count.

  A reference that matches one name, or none, is not unidentified. The agent handles it as today.

  **Fragment guard:** a several-matches reference MUST NOT trigger the question when another counted reference in the same message is identified (exact, or exactly one matching name). An indefinite reference always triggers it. The accepted cost: a message naming one identified and one ambiguous item ("Formação de Astronautas e o desenvolvimento de satélites") is not asked about. The agent then handles it as today.
- **FR-017**: The shared text-matching rules MUST treat a hyphenated compound and its joined spelling as the same ("Infra-Estrutura" ~ "infraestrutura"). A value matches if it matches in the standard form or with the hyphens between letters removed on both sides. The rule only adds matches, never removes one. It applies to the agent's text filters and value suggestions too. Every run's recorded text-matching configuration MUST show whether it was on, so runs before and after can be told apart.

**The replies**

- **FR-006**: The replies MUST be fixed Portuguese questions:
  - "which measure": built from the dataset's plain-language measure names;
  - "what does it refer to": a fixed generic question;
  - "which item": built from the entity field's plain-language name, and it may quote the person's own reference.

  None may contain any dataset value (amounts, names of actions or programs), file or column name.
- **FR-007**: All three replies MUST be reported with the outcome "needs clarification". The agent MUST NOT run, so the turn makes no data query. The entity rule's name lookup (FR-016) is not one; it returns no amounts.
- **FR-008**: When the check decides to go on, the agent MUST run as it does today on the conversational path, with the configured prompt (v4 by default) and the same inputs.

**Failure and recording**

- **FR-009**: If the check's call fails, the turn MUST go on to the agent as in FR-008. A failed check MUST NOT turn the reply into an error.
- **FR-010**: Each turn's usage record MUST include the check's result: the decision ("ask subject", "ask measure", "ask entity", "answer" or "check failed"), the measure words found, the words that counted under FR-004, the references found with each one's resolution (not literal, indefinite, exact, number of matching names), and the context flag. Records written before this feature MUST still load.

**Scope**

- **FR-011**: The standalone path MUST answer a question exactly as the conversational path answers the first turn of a new chat (see Clarifications). This covers the ambiguity check, the model input (the same prompt, rendered the same way, with no earlier turns), the outcome rules, the reply and the usage record (except the conversation identifiers a standalone question doesn't have). The only allowed difference is that a standalone question never has earlier turns.
- **FR-012**: The check MUST be possible to switch off by configuration, with one setting shared by both paths. Every run, standalone or conversational, MUST record whether the check was on, so that a run with the check can be compared with one without it on the same test set.
- **FR-013**: Both paths MUST share one default prompt version, v4. Each path's existing prompt-version option keeps working: v1–v4 stay selectable and an unknown version is refused as today. The prompt files v1–v4 and the grading rules MUST NOT change. The test sets change only as FR-015 lists.
- **FR-014**: The standalone run record and the standalone runner's summary MUST keep recording the prompt version actually used. Standalone runs and usage records stored before this feature (prompt v2) MUST still load and keep reporting the version they recorded.
- **FR-015**: The test sets MUST be updated to expect what the check does, and in no other way:
  - In the conversation test set:
    - `clarification-01` t1 and `clarification-ignored-01` t1 ("Me fale sobre o orçamento.") become scored and expect "needs_clarification". The `none` expectation on `clarification-01` t1 is removed. The only measure word, "orçamento", is ambiguous, so the check always asks.
    - `clarification-insufficient-01` t1 ("Quero saber quanto foi gasto em uma ação.") becomes scored and expects "needs_clarification". "uma ação" is an indefinite reference (FR-016), so the check always asks. The conversation's turn 2 is written as the reply to that clarification request.
    - `clarification-02` t1 ("Quero saber sobre os gastos da AEB.") stays unscored with no expectation. "gastos" names the measure, so the turn goes to the agent, where an overview or a question about the year are both reasonable.
    - The descriptions of the three changed conversations are updated to state the expected clarification.
    - No other conversation changes. Every second turn keeps its expected amount.
  - The standalone test sets (`orcamentos-aeb-csv`, 50 questions, and `orcamentos-aeb-csv-10`) MUST NOT change. Every expectation there already holds under the new behavior:
    - #49/#10 already expect "needs_clarification";
    - #48 (nothing matches) and #50 (period not covered) name their measure and stay "none", which v4 keeps for no-match and no-coverage.

### Key Entities

- **Ambiguity check result**: a per-turn record of the check. It holds the measure words found and those that counted, the references found with each one's resolution, the context flag and the decision. It is stored with the turn's usage record.
- **Check vocabulary (per dataset)**: the ambiguous measure wordings, the plain-language measure names, the checked entity fields with their plain-language names and item-type nouns, and the period field. It is part of the dataset's description and readable by the rule.
- **Reference word list (per language)**: the indefinite articles and demonstratives the entity rule reads. It is named and versioned like the stopword list.
- **Conversation run / standalone run**: the existing run records. Both gain whether the check was on. The standalone run's recorded prompt version now defaults to v4.

## Success Criteria *(mandatory)*

### Measurable Outcomes

The 011 criteria are judged with the 011 helper on one new pair of conversation runs, check off and check on. The standalone criteria use one new pair of standalone runs, check off and check on. All four runs use the same model, seed and default prompt (v4).

- **SC-001**: With the check on, `clarification-03` turn 1 is a clarifying question with no amount, reported as "needs clarification" and graded matched.
- **SC-002**: With the check off, `clarification-03` turn 1 is graded not_matched (this reproduces the 011 failure).
- **SC-003**: With the check on, 0 turns in the follow-up, standalone-after-unrelated or long-conversation categories are asked about.
- **SC-004**: 0 scored turns are matched with the check off and not matched with it on, except turns that expect "needs_clarification".
- **SC-005**: With the check on, every `clarification-*` turn that expects an amount is matched.
- **SC-006**: With the check on, `clarification-follow-up-01` t2, `fresh-chat-follow-up-01`/`-02` t1, and the three first turns scored by FR-015 (`clarification-01` t1, `clarification-ignored-01` t1, `clarification-insufficient-01` t1) are matched. So is `clarification-insufficient-01` t2, with no amount and no action name in the reply.
- **SC-007**: With the check on, 0 replies contain an outcome label, and 0 clarifying replies contain an amount.
- **SC-008**: Every run and usage record stored before this feature loads without error (100%).
- **SC-009**: In the web UI, the `clarification-03` exchange (ask, then "o valor pago") gives the clarifying question and then R$ 131.995.537.
- **SC-010**: For 100% of the 50 standalone testset questions, the model input on the standalone path equals that of a first conversational turn of the same question under the same settings. This is checked without a model.
- **SC-011**: In the standalone check-on run, #49 is reported "needs clarification" with no amount and is graded matched.
- **SC-012**: Comparing the standalone check-off and check-on runs, 0 questions are matched with the check off and not matched with it on, except #49.
- **SC-013**: With the check on, 0 standalone questions and 0 conversation turns outside `clarification-insufficient-01` are decided "ask entity".

## Assumptions

- **Builds on 011.** 011's prompt v4, the selectable version, the shared outcome grading and the test-set edits stay as they are. 011's acceptance runs and investigation are this feature's evidence and baseline.
- **011's "vague first turns stay unscored" assumption is superseded** for the three turns in FR-015. With the check, their outcome no longer depends on the agent's judgment, so they can be scored. The conversation test set's content hash changes, which is why the acceptance pair uses new runs (as in 011).
- **011's standalone freeze is lifted.** 011 FR-013 kept the standalone path byte-identical so that its runs stayed comparable. This feature deliberately ends that: standalone moves from v2 to v4 and gains the check. Standalone runs before and after this feature are not directly comparable, so the standalone criteria use a new pair of runs, not the 2026-10 baseline.
- **v4 works for single questions.** v4 is v2's rules plus the conversation rules (011 contracts/prompt-v4.md). With no earlier turns, the conversation rules have nothing to act on, except rule 18 (a message that can't be completed is asked about). That is the intended behavior for a subjectless standalone question too. This assumption is verified by SC-012.
- **Deciding before querying is accepted.** On the paths the check covers, two 011 rules change. An ambiguous question whose readings happen to agree is still asked about, and an ambiguous question about an uncovered period is asked about before coverage is reported. Neither case is in the test sets. Both cost one extra exchange, not a wrong number.
- **One extra model call per turn** is acceptable. It is short, has no tools, and is far smaller than the agent loop.
- **Entity ambiguity is in scope, through deterministic lookups.** The model only copies out the reference. Whether it names one item is decided by matching it against the dataset's own names (Principle VI). This lookup reads the dataset's names and period, but it is not a data query of the agent's: it returns no amounts, and nothing it reads reaches the reply.
- **Entity tuning disclosure.** The three FR-016 refinements were each added because of a false ask on the test sets themselves. They were then frozen and run once on 18 held-out cases, with 0 of 11 false asks and 4 of 7 asks caught (Evidence). The split calls and the hyphen rule were fitted to set 1's misses and validated on set 2. The fragment guard was fitted to set 2's errors and validated on set 3. All three sets are now spent. Rule v4's subject and measure changes were fitted to the deterministic acceptance runs' three errors and validated on set 4 (2026-12-18), which is now spent too. Any further change to the rule or the reference call needs a fifth fresh set. The entity check's expected recall on new references is about 50–65%, and this is accepted: a missed reference falls back to today's behavior, the agent answering.
- **Same model, strict judgment.** As in 008 and 011, acceptance is one pair of runs with `qwen3-8b-nothink`, seed 0. A failure is fixed by a new version of the check's instructions, the dataset description or the rule, followed by a new pair of runs. It is never fixed by re-running or loosening the grading.
- **Tuning disclosure.** The check's instructions were drafted on 13 probe cases, three of them test-set follow-ups. Acceptance runs on all 58 conversation turns, most of which were not used for tuning.
