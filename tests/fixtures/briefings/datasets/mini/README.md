# Fixture dataset `mini`

Small enough that every count can be checked by hand. UTF-8, `,` delimiter, `"` quote.

| File | Rows | Notes |
|---|---|---|
| `dimensoes/unidades.csv` | 2 | `id_unidade` 1–2; `nome_unidade` `Agência Alfa`, `Ministério Beta` |
| `normalizados/fatos.csv` | 20 | fact table: `id_fato` 1–20 (PK), `fk_unidade` → `unidades.id_unidade` |
| `geral/geral.csv` | 20 | `fatos` joined with `unidades` (`nome_unidade` instead of `fk_unidade`), rows in **reverse** order |
| `metadados/metadados.csv` | 3 | `;`-delimited, no header: a metadata hint, not data |

Hand-computed facts (same for `fatos` and `geral` unless noted):

- `ano`: Integer, 2010–2014, 5 distinct values, 4 rows per year.
- `codigo`: text codes with leading zeros, 3 distinct (`001`, `012`, `020`) → String.
- `fk_unidade` (fatos): 2 distinct (1, 2); `nome_unidade` (geral): 2 distinct.
- `valor_empenhado`: Decimal (`1500.50`, `2750.25`), 18 distinct (`1000` appears 3 times),
  no zeros, no negatives.
- `valor_pago`: Decimal (`1500.50`), 18 distinct (`0` and `1000` twice each), **2 rows equal
  to 0** (`id_fato` 4 and 13), no negatives.
- `valor_empenhado ≥ valor_pago` fails in exactly **1 of 20** rows (`id_fato` 10:
  5000 < 5200).
- Primary-key candidates: `id_fato` only in `fatos` and `geral`; `id_unidade` and
  `nome_unidade` in `unidades`.
- `fatos` is the `same_as` candidate of `geral` (alignment column `id_fato`).
