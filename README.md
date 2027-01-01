# Pulso Comercial

A synthetic retail analytics prototype for sales and gross-margin reconciliation.

## Overview

A fictitious portfolio project that validates line-level sales, reconciles branch metrics, provides a star schema, and generates an offline dashboard. All examples are synthetic; this is not a live business or client deployment. Power BI files are source templates, not a native PBIX.

## Features

- Validated CSV inputs, branch rollups and weighted gross margin.
- PostgreSQL star schema and consistency assertions.
- Power Query and DAX templates.
- Self-contained HTML dashboard with offline JavaScript filters.

## Tech stack

| Layer | Technologies |
| --- | --- |
| Runtime | Python, PostgreSQL |
| Supporting tools | JavaScript, HTML, CSS; Power Query and DAX |

## Getting started

- Run `python -B prototipo/create_sample.py` to generate the small synthetic sample locally.
- Run `python -B prototipo/reconcile.py --input prototipo/generated/sample.zip`.
- Run `python -B prototipo/build_demo.py --input prototipo/generated/sample.zip` and open the generated demo in a browser.
- Run `python -B prototipo/prepare_powerbi.py --input prototipo/generated/sample.zip` and `node --test prototipo/demo/test_sample.cjs` for sample export and dashboard checks.
- Run `python -B -m unittest discover -s prototipo -p 'test_*.py' -v`. Optional full dataset checks skip unless a separately supplied, validated synthetic dataset ZIP is present in the repository root.

## Project structure

- `prototipo/reconcile.py` — validation and reconciliation.
- `prototipo/sql/` — schema and SQL checks.
- `prototipo/powerbi/` — Power BI source templates.
- `prototipo/demo/` — local presentation source.
- `prototipo/tests/` — synthetic fixtures and tests.

## Verification

See [VERIFICATION.md](VERIFICATION.md). This source checkpoint is derived from local commit `b53bd5e48072b41d8ec1f7e9f041b7a718ee0f30`. Private planning records, personal paths, uncommitted work and generated binaries are not included. No release or live deployment is implied.

## Languages

Spanish interface and English documentation.

---

A project in [Javier Sepúlveda's portfolio](https://github.com/jsk11L).
