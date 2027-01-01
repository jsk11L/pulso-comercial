# Verification

Observed locally on 2026-12-31 using the source-only distribution.

- Generated a small synthetic sample: four sale lines, net sales CLP 660, cost CLP 600, gross margin CLP 60.
- Sample reconciliation, offline dashboard build and Power BI source preparation passed.
- Python suite: 34 tests, 21 passed, 13 skipped (optional larger synthetic dataset not included in this source distribution).
- JavaScript sample checks: 2 passed. Run `node --test prototipo/demo/test_sample.cjs` after building the sample demo.
- Native Power BI engine validation, PostgreSQL execution against the full dataset, and live deployment were not performed for this distribution.

Generated logs and outputs are intentionally excluded. These are technical checks, not production readiness or human playtest evidence.
