# Block 02: Power Query and DAX source templates

This local block extends commit `703d8c839a60964f31c32a5fa3f7b1853928e057`. It supplies five CSV-backed model queries, their shared reader and parameter, twelve DAX measures, and headless synthetic reconciliation tests. It creates no PBIX/PBIP, starts no server and requires no external call or installation. All original files and block 01 source files remain unchanged.

## Run the local preparation and tests

From the repository root in PowerShell:

```powershell
python -B prototipo/prepare_powerbi.py
python -B -m unittest discover -s prototipo -p 'test_*.py' -v
```

The preparer uses the existing standard-library reader and reconciliation before exporting. It reads only the allowlisted data in `Pulso-Comercial-Datos-Sinteticos.zip`; no archive program is run or extracted. The input SHA-256 remains:

```text
6334117c2dc29d36e4c9282c118b80888a30ce8c968f3e3ba2b5d9adab42b232
```

Outputs go to ignored `prototipo/generated/powerbi/`: five normalized CSVs, `schema.json` (ordered column names/types) and `manifest.json` (source/member hashes, exported CSV hashes and row counts). No generated artifacts are committed. Override paths only for a directory reserved for this prototype:

```powershell
python -B prototipo/prepare_powerbi.py --input './Pulso-Comercial-Datos-Sinteticos.zip' --output './prototipo/generated/powerbi'
```

Successful preparation returns zero with PASS and the reconciled totals. Invalid source data returns nonzero before export. Prior successful artifacts are retained on failure, so check the command result and manifest rather than treating an old folder as a new success. Do not edit generated CSVs or the schema; regenerate them from a reviewed ZIP. The schema file and CSVs must travel together. The M reader checks headers, conversions and nulls; it does not independently verify file hashes, source formulas, uniqueness or foreign keys. Those are preparation responsibilities.

## Power Query sources

The following are source templates for a later approved Power BI implementation. No desktop application was opened to import or refresh them in this block.

1. Create a text parameter named `pDataFolder` using [pDataFolder.pq](pDataFolder.pq). Replace the explicit placeholder with the absolute path to `prototipo/generated/powerbi` on that computer. No credentials or user-specific paths are embedded in these templates.
2. Create a function query named `fxReadCsv` from [fxReadCsv.pq](fxReadCsv.pq). Keep the function and parameter out of the loaded model.
3. Create the five table queries below using their `.pq` contents. Keep their query/table names exactly as shown because DAX references them. Each reads one local UTF-8 CSV; no joins, aggregation, SQL connection or archive extraction occurs in M.
4. Set IDs, counts and CLP amounts to Whole number, dates to Date, labels to Text, and turn off automatic summarization of keys. The M types come from the generated schema. ISO dates are parsed explicitly as `yyyy-MM-dd`; other conversions use `en-US` so the machine locale is not a hidden input.

| Query | CSV source | Required relationship |
| --- | --- | --- |
| [dim_branch](dim_branch.pq) | `dim_branch.csv` | `dim_branch[branch_id]` 1 → * `fact_sale_line[branch_id]` |
| [dim_product](dim_product.pq) | `dim_product.csv` | `dim_product[product_id]` 1 → * `fact_sale_line[product_id]` |
| [dim_channel](dim_channel.pq) | `dim_channel.csv` | `dim_channel[channel_id]` 1 → * `fact_sale_line[channel_id]` |
| [dim_date](dim_date.pq) | `dim_date.csv` | `dim_date[sale_date]` 1 → * `fact_sale_line[sale_date]` |
| [fact_sale_line](fact_sale_line.pq) | `fact_sale_line.csv` | One row per sale-line ID; many side of all four relationships |

Relationships must be active, with single-direction filtering from dimension to fact. This block documents them; it does not create or test native model relationships. The supplied calendar contains the 365 dates of 2026; no time-intelligence measures are introduced. Use dimension fields for slicers and branch rows. A branch with no matching fact rows is expected to show zero amounts and a blank percentage when the visual retains that branch.

## DAX measures and display contract

[measures.dax](measures.dax) contains twelve separate definitions. Create each as an individual measure on `fact_sale_line`, in file order; the whole file is not a DAX query or a model deployment script. It uses comma argument separators. A later editor configured for localized DAX separators may require the equivalent separator setting.

| Measure | Definition / format |
| --- | --- |
| `Net Sales CLP` | Sum stored, prevalidated line net sales; whole CLP |
| `Cost CLP` | Sum stored, prevalidated line costs; whole CLP |
| `Gross Margin CLP` | Net sales minus cost; negative values remain visible |
| `Gross Margin %` | `DIVIDE([Gross Margin CLP], [Net Sales CLP])`; format `0.000000%` |
| `Gross Sales CLP` | Sum quantity × unit price at line grain |
| `Discounts CLP` | Sum line discount amounts, not per-unit discounts |
| `Units` | Sum line quantity; whole number |
| `Sale Lines` | Count fact rows; not orders, customers or tickets |
| `Net Sales Formula CLP` | Gross sales minus discounts |
| `Net Sales Difference CLP` | Stored net sales minus recomputed formula; expected zero |
| `Cost Formula CLP` | Sum quantity × unit cost at line grain |
| `Cost Difference CLP` | Stored cost minus recomputed formula; expected zero |

Amounts/counts use `COALESCE(..., 0)` for an empty context. `DIVIDE` leaves a zero-denominator ratio BLANK; a full discount can therefore have a negative margin amount and a blank percentage. Measures keep the current filter context and do not remove dimension filters. Totals recompute the ratio of sums; never sum or average row percentages. DAX stores `Gross Margin %` as a fraction: approximately `0.330939269` for the supplied total. The block 01 JSON/SQL percentage is `33.093927`, expressed in percentage points. Compare `DAX fraction * 100` rounded to six decimals with that output. Currency measures exclude simulated taxes and do not represent cash flow or profit after overhead.

## Reversible choices and alternative

| Choice for this block | Reason | Reversible alternative |
| --- | --- | --- |
| Validated local CSV import with shared schema | Reproduces data without a server or external calls | Later replace only the five source queries with PostgreSQL imports from `pulso_proto` after explicit authorization; keep the same table/column names, types and relationships |
| English model names matching SQL | Keeps one mapping across artifacts | Rename in one agreed model revision and update dependent measures/tests together |
| Empty amount context → zero; zero revenue ratio → BLANK | Matches the preceding branch reconciliation | Preserve all amount blanks instead if the reporting audience prefers distinguishing missing activity; revise the fixture expectations and visuals together |
| Twelve simple additive and reconciliation measures | Covers sales/margin and makes line formula differences inspectable | Add time intelligence, targets or inventory only after their grain/filter rules are agreed |

The PostgreSQL alternative is design documentation only: no connector call, service, connection string or credential is added. Business scenario (retail/B2B/subscriptions), audience, report page layout and PBIX workflow still need Javier's large-decision confirmation. These technical choices do not settle them. Inventory, targets, OTIF and cash flow are not introduced by these queries or measures; the prior [OTIF gaps](../docs/data-dictionary-and-otif.md) still apply.

## Headless evidence and boundary

Observed local result: the preparation entry point passed; the full suite passed **32 tests** (22 existing and 10 new). CSV round trips retain 20,675 sale lines, 4 branches, 60 products, 3 channels and 365 dates. Sales remain **1,023,934,028 CLP**, cost **685,074,044 CLP** and gross margin **338,859,984 CLP**; all branch reconciliation differences remain zero.

The new tests materialize the exported schema/CSVs in Python and read the actual `.dax` definitions with a restricted arithmetic harness supporting only the five expression forms used here. Unsupported expressions fail explicitly. Tests compare totals, every branch and all 862 month/branch/category/channel controls; separate hand-authored fixtures cover daily/SKU/channel intersections, no sales, zero revenue, full discounts, negative margins and weighted ratios. A deliberate formula mutation is detected. Export hashes, deterministic bytes, Unicode/quotes, dimension keys and invalid-input rejection are also checked. Query wrapper names are checked against exported table names.

This is data and arithmetic reconciliation, **not execution or syntax certification by native M/DAX engines**. Python row filtering is not a test of Power BI relationship propagation or visual behavior. Native parsing, refresh, model types/relationships, BLANK handling in visuals and six-decimal percentage display remain required checks when a Power BI model is later authorized. No PBIX/PBIP, screenshots or native refresh success is claimed. No separate report is generated for this block.

## Interview walkthrough

This is preparation for explaining the portfolio in an interview, not a claim that an interview, client engagement or production rollout occurred.

Suggested explanation: "I built a local retail-shaped prototype with synthetic data, starting with 22 Python tests for sales and margin reconciliation. The input contains 20,675 sale lines. Sales, cost and gross margin reconcile with zero difference in every branch. I then added Power Query source templates and twelve DAX measures, bringing the headless suite to 32 tests. The tests read the actual measure definitions through a restricted arithmetic harness; I distinguish that evidence from native Power BI validation. The total gross margin is 338,859,984 CLP on synthetic net sales of 1,023,934,028 CLP. Those are dataset values, not revenue or savings achieved for a business."

Be ready to explain why the margin total is a ratio of sums, why a zero denominator stays blank, why line IDs do not count orders, and why monthly inventory snapshots cannot prove OTIF. The CSV/SQL choice is reversible because table names, types and measure inputs are kept aligned. No completed PBIX, real client outcome, collaboration platform experience or production operating process is asserted by this work.

## Future responsibility and exception follow-up

The current behavior is automatic validation followed by a nonzero exit on failure. It does not create tickets, assign people, send notifications or maintain an exception queue. These future operating choices are proposals, not implemented capabilities or confirmed appointments:

| Responsibility | Proposed scope / assignment gate |
| --- | --- |
| Business data owner | Javier confirms the owner before shared use; that owner approves metric definitions, exclusions and materiality rules |
| Technical maintainer | Assign a named maintainer before a recurring refresh; reproduce failures, preserve the input hash, correct data/code and rerun checks |
| Exception reviewer | Assign a reviewer to approve dispositions and verify closure evidence; unresolved differences cannot be silently accepted |
| Native Power BI check | Javier coordinates the separate check of parsing, refresh, relationships and visuals; this block makes no claim that it has passed |

A minimal future local exception record should contain exception ID, run ID/time, input hash, failed rule, affected grain/key, expected and actual values, difference, impact, named owner, status, next review date, disposition and closure evidence. Proposed states are Open → Investigating → Awaiting decision → Resolved → Verified. A closure requires a passing rerun or an explicitly approved rule change with updated tests; an ignored error or stale successful export is not closure. Follow-up cadence and named owners remain to be agreed; no reminders or recurring tasks are scheduled by this block.
