# Contract: `system_v4.md`

**Covers**: FR-001–FR-007 · US1–US3 · research R1–R3

## Layout

The layout is the same as v3: a general rule list (1–8), the `Conversa:` section (rules
9–18), and then the briefing placeholder `{briefing}`. `render(briefing, "v4")` fills the
placeholder exactly as for v1–v3.

## Rule provenance (testable)

"Same text" means equal after whitespace normalization: the `_normalized_rules` helper in
`tests/unit/qa_agent/test_prompt_loader.py`.

| Rule | Must equal | Test name (suggested) |
|---|---|---|
| 1, 2, 3, 6, 7 | v3 rule with the same number | `test_v4_keeps_v3_general_rules` |
| 4, 5 | v2 rule with the same number | `test_v4_has_v2_clarification_and_no_substitute_rules` |
| 8 | v2 rule 8, except the `needs_clarification` item | `test_v4_outcome_rule_widens_only_needs_clarification` |
| 9–16 | v3 rule with the same number | `test_v4_keeps_every_v3_conversation_rule` |
| 17, 18 | new (below) | `test_v4_applies_clarification_to_the_completed_question`, `test_v4_asks_when_a_message_cannot_be_completed` |

Further checks:
- The v3 rule 4 sentence ("escolha a interpretação mais razoável…") does not appear in
  v4 rule 4.
- The intro sentence of the `Conversa:` section is v3's, unchanged.
- No dataset name, column name or file name appears in v4 (Principle V). The measure
  words in rule 4 ("valor autorizado", "empenhado", "liquidado", "pago") are v2's own
  generic example.

## New and widened text

The wording below is the contract's intent. The implementation may adjust Portuguese
phrasing, provided the tests above hold. Any later change after acceptance is a new
version, never an edit.

**Rule 8, `needs_clarification` item** (it replaces v2's item; the other three items are
v2's):

> - "needs_clarification": em vez de responder, a resposta pede ao usuário uma informação
>   que falta ou que é ambígua — a medida de valor (regra 4), o que ainda falta depois de
>   um pedido de esclarecimento (regra 11) ou o assunto de uma mensagem que não pode ser
>   completada com a conversa (regra 18). Essa resposta não contém nenhum valor obtido da
>   base de dados nem valores de respostas anteriores.

**Rule 17** (completed question; FR-004, US3):

> 17. Aplique a regra 4 à pergunta completa (regra 10), não apenas à mensagem atual. Se uma
>     continuação herdar uma medida já definida na conversa (por exemplo, "e em 2013?" depois
>     de uma pergunta sobre o valor pago), ela não é ambígua: responda com essa medida. Se a
>     própria continuação usar uma redação ambígua quanto à medida (por exemplo, "e o
>     orçamento de 2013?"), ela é ambígua mesmo que uma medida tenha sido definida antes:
>     peça esclarecimento conforme a regra 4.

**Rule 18** (cannot be completed; FR-006, US2 AC4):

> 18. Se a mensagem atual depender de um contexto que a conversa não oferece (por exemplo,
>     "e em 2016?" como primeira mensagem), não adivinhe o assunto: pergunte a que a
>     pergunta se refere, sem nenhum valor, e classifique o resultado como
>     "needs_clarification".

## Behavior the live run must show (not unit-testable)

| Scenario | Expected outcome | Verified by |
|---|---|---|
| `clarification-03` t1 (ambiguous, new chat) | `needs_clarification`, no amount | SC-001 |
| `clarification-03` t2 ("o valor pago") | `full`, 131995537 | SC-005 |
| `clarification-insufficient-01` t2 | `needs_clarification`, no amount | FR-012 turn |
| `fresh-chat-follow-up-01/02` | `needs_clarification`, no amount | FR-012 turns |
| `clarification-follow-up-01` t2 | `needs_clarification`, no amount | FR-012 turn |
| all `follow-up-*`, `standalone-after-unrelated`, `long-conversation` turns | never `needs_clarification` | SC-003 |
| any reply | no outcome label in the text | SC-006 |
