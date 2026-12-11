# Contract: Hyphen-Insensitive Text Matching (FR-017)

**Module**: `data_access.text_matching`. This amends 009 contracts/text-matching.md;
everything not mentioned here is unchanged.

## Config

`TextMatchingConfig.join_hyphens: bool = True`. `MatchRules.from_config` copies it to
`MatchRules.join_hyphens: bool` (dataclass field, default `False`, so a hand-built
`MatchRules(stopwords=...)` keeps 009's behavior).

## `dehyphen(text)`

This removes every `-` that has a word character on both sides, in the raw text, before
`normalize`:
- `"Infra-Estrutura"` → `"InfraEstrutura"`;
- `"Amazônia-1"` → `"Amazônia1"`;
- `"a - b"` → `"a - b"` (unchanged).

## Rules with `join_hyphens=True`

| Function | Result |
|---|---|
| `equals(stored, value)` | `std_equals(stored, value) or std_equals(dehyphen(stored), dehyphen(value))` |
| `contains(stored, value)` | `std_contains(stored, value) or std_contains(dehyphen(stored), dehyphen(value))` |
| `overlap(stored, value)` | `max(std_overlap(stored, value), std_overlap(dehyphen(stored), dehyphen(value)))` |
| `rank_candidates` | uses `overlap` as above, with order and limits unchanged |

With `join_hyphens=False`, every function is exactly the 009 rule.

Property, tested: for every pair, `std(x) ⇒ rules(x)`, because the rule only adds matches.

## Cases (`tests/unit/data_access/test_text_matching.py`)

| stored | value | 009 | 012 |
|---|---|---|---|
| "Manutenção e Atualização da Infra-estrutura Espacial" | "infraestrutura" | contains ✗ | contains ✓ |
| "Manutenção e Atualização da Infra-estrutura Espacial" | "infra estrutura" | contains ✓ | contains ✓ (std) |
| "Infra-Estrutura" | "infraestrutura" | equals ✗ | equals ✓ |
| "Auxílio-Transporte aos Servidores" | "auxílio-transporte" | contains ✓ | contains ✓ |
| "Satélite Amazônia-1" | "amazonia 1" | contains ✓ | contains ✓ (std) |

## Where it applies

The rule applies everywhere `MatchRules` is used:
- the query engine's `equals`/`contains` filters;
- value suggestions (`rank_candidates`);
- the check's reference resolution.

The `inspect_schema` value lists are unaffected because they aren't matching.

## Recording

- `_describe_text_matching` prints `join_hyphens=...`.
- Stored runs without the key load as `false` (see
  [paths-and-records.md](./paths-and-records.md#records)).
