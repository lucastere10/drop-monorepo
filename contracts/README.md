# Contracts

The data formats shared by the parts of Drop that are built separately. Each one has a JSON
Schema (the rule) and an example made from the Vaga-lume dataset.

| Format | From | To |
|---|---|---|
| `protected-upload` | browser, after masking | API |
| `finding` | finding engine | AI, report, chart components |
| `report` | AI, after the check | report screen, PDF, public link |

`apps/web/lib/contracts.ts` holds the same formats as TypeScript types. Change the schema, the
example and the types together. `apps/api/tests/test_contracts.py` checks the examples.

## Rules

**protected-upload**

- The original file never leaves the browser. The request carries this manifest plus one CSV per
  table, already normalized: UTF-8, `,` between fields, `.` for decimals, ISO dates, empty for null.
- Masked values are tokens such as `Pessoa 0001` and `CPF 0001`. The same original value gets the
  same token in every table of one upload, so the tables still link. Compare CPF, CNPJ and phone
  by digits, email in lower case, names without accents and case.
- The map from token to original value stays in the browser. It is never in the manifest.
- Some columns are left out of the CSV and listed in `dropped_columns`, with the reason: `free_text`
  for sentences, `personal_data` for what is personal but has no token (an address, RG or CNH), and
  `empty`.

**finding**

- `facts` holds every number a person may read. Code computes them.
- `strength` goes from 0 to 1 and ranks findings of different kinds. `p_value` is already
  corrected for the number of tests.
- `chart.type` follows from `kind`. `chart.data` is ready to draw: components do no math.
- A `group_difference` shows more than the means: `low` and `high` hold the middle half of each
  group, so the reader sees how much the groups overlap.
- `requested` is a chart that a person asked for in the chat. It comes from a query, not from a
  test, so `p_value` is null.
- The caveat `incomplete_period` says that one of the periods of a `requested` chart has less data
  than the others, such as a year whose data starts in July.
- `scope` says that only part of the rows was used, such as one region. Show it next to the chart.

**report**

- The AI picks findings and writes text, but never types a number. It writes `{{finding_id#fact_id}}`, and
  code replaces it with the value from `facts`. A digit typed by the AI fails the check.
  Numbers in words (`dez dias`) need the same care: the schema cannot catch them.
- `blocks` is empty when nothing in the data was strong enough. The report then says so.
- `quality` lists problems found in the data, with counts computed by code. `effect` says what each
  one can do to the report, and `rows` says where it is. `rows` leaves the report in the public link.
- `health` says what was checked: the grade, what passed, and what could not be checked. The grade
  follows the worst problem, because an average hides it: 37 orders without payment in 4.000 is still
  99% right. An empty `passed` is never shown as good news.
- `overview` shows the size of things, always from all the rows, even after the chat gives the report a
  narrower focus.
- `health` and `overview` came later. A report without them is valid and still opens.

## Examples

The numbers in `facts`, `chart` and `quality` are measured on the Vaga-lume files. `strength` and
`p_value` are illustrative: the finding engine defines how to compute them.
