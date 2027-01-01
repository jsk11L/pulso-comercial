"""Verify PostgreSQL in temporary single-user clusters, with no network listener."""

import argparse
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import reconcile as app


def execute(binary, cluster, script):
    # -j permits multiline SQL and DO blocks; send one complete batch, then EOF.
    batch = "\n".join(line for line in script.splitlines() if line.strip()) + "\n\n"
    return subprocess.run(
        [str(binary), "--single", "-D", str(cluster), "-j", "-c", "exit_on_error=on",
         "-c", "standard_conforming_strings=on", "postgres"],
        input=batch, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=120,
    )


def verify_dataset(bin_dir, source, directory):
    report = app.run(source, directory)
    exported = directory / "postgres_branches.csv"
    with tempfile.TemporaryDirectory(prefix="postgres-", dir=directory) as temporary:
        cluster = Path(temporary) / "cluster"
        init = subprocess.run(
            [str(bin_dir / "initdb.exe"), "-D", str(cluster), "--auth=reject", "--encoding=UTF8",
             "--locale=C", "--username=prototype", "--no-instructions", "--no-sync"],
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=120,
        )
        (directory / "initdb.log").write_text(init.stdout + init.stderr, encoding="utf-8")
        app.require(init.returncode == 0, f"initdb failed; see {directory / 'initdb.log'}")
        schema = (app.ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8")
        load = (directory / "load.sql").read_text(encoding="utf-8")
        model = (app.ROOT / "sql" / "02_model.sql").read_text(encoding="utf-8")
        checks = (app.ROOT / "sql" / "03_checks.sql").read_text(encoding="utf-8")
        query = ("SELECT m.*, r.net_sales_clp_difference, r.cost_clp_difference, r.gross_margin_clp_difference "
                 "FROM pulso_proto.v_branch_metrics m JOIN pulso_proto.v_reconciliation r USING (branch_id) "
                 "ORDER BY m.branch_id")
        script = ("BEGIN;\n" + schema + load + model + checks + "\nCOPY (" + query + ") TO " +
                  app.sql_literal(exported.resolve().as_posix()) + " WITH (FORMAT CSV, HEADER);\nCOMMIT;")
        result = execute(bin_dir / "postgres.exe", cluster, script)
        (directory / "postgres.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        app.require(result.returncode == 0, f"PostgreSQL load/check failed; see {directory / 'postgres.log'}")
        with exported.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        expected = [{key: "" if value is None else str(value) for key, value in row.items()}
                    for row in report["branches"]]
        app.require(rows == expected, "PostgreSQL/Python branch metrics differ")

        failures = {
            "duplicate_sale": ("INSERT INTO pulso_proto.fact_sale_line "
                               "SELECT * FROM pulso_proto.fact_sale_line LIMIT 1;", "duplicate key"),
            "duplicate_dimension": ("INSERT INTO pulso_proto.dim_branch "
                                    "SELECT * FROM pulso_proto.dim_branch LIMIT 1;", "duplicate key"),
            "orphan_branch": (
                "INSERT INTO pulso_proto.fact_sale_line SELECT 999999999, sale_date, 999999999, "
                "product_id, channel_id, quantity, unit_price_clp, unit_cost_clp, discount_clp, "
                "net_sales_clp, cost_clp FROM pulso_proto.fact_sale_line LIMIT 1;", "foreign key"),
            "invalid_formula": (
                "INSERT INTO pulso_proto.fact_sale_line SELECT 999999999, sale_date, branch_id, "
                "product_id, channel_id, quantity, unit_price_clp, unit_cost_clp, discount_clp, "
                "net_sales_clp + 1, cost_clp FROM pulso_proto.fact_sale_line LIMIT 1;", "check constraint"),
            "summary_mismatch": (
                "UPDATE pulso_proto_stage.reference_sales SET net_sales_clp = (net_sales_clp::bigint + 1)::text "
                "WHERE ctid = (SELECT ctid FROM pulso_proto_stage.reference_sales LIMIT 1);\n" + checks,
                "CSV/summary grain mismatch"),
            "existing_schema": (schema, "already exists"),
        }
        for name, (statement, message) in failures.items():
            result = execute(bin_dir / "postgres.exe", cluster, "BEGIN;\n" + statement + "\nCOMMIT;")
            (directory / f"negative_{name}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
            app.require(result.returncode != 0 and message in result.stderr,
                        f"Expected PostgreSQL rejection missing: {name}")
        # Failed transactions must not change any previously committed branch values.
        result = execute(bin_dir / "postgres.exe", cluster,
                         "COPY (" + query + ") TO " + app.sql_literal(exported.resolve().as_posix()) +
                         " WITH (FORMAT CSV, HEADER);")
        app.require(result.returncode == 0, "Post-failure export failed")
        with exported.open(encoding="utf-8", newline="") as stream:
            app.require(list(csv.DictReader(stream)) == expected, "Failed transaction changed data")
    return {"status": "PASS", "branches_matched": len(expected), "expected_rejections": list(failures)}


def make_fixture(path):
    fixture = json.loads((app.ROOT / "tests" / "fixtures" / "edge_cases.json").read_text(encoding="utf-8"))
    with zipfile.ZipFile(path, "w") as archive:
        for name, (_, headers, _) in app.SCHEMAS.items():
            stream = io.StringIO(newline="")
            writer = csv.DictWriter(stream, fieldnames=headers.split())
            writer.writeheader()
            writer.writerows(fixture["tables"][name])
            archive.writestr(f"datos/{name}.csv", stream.getvalue().encode("utf-8-sig"))
        archive.writestr("resumen.json", json.dumps(fixture["summary"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, required=True, help="Existing PostgreSQL Windows bin directory")
    args = parser.parse_args()
    output = app.ROOT / "generated" / "postgres"
    try:
        output.mkdir(parents=True, exist_ok=True)
        version = subprocess.run([str(args.bin_dir / "postgres.exe"), "--version"], check=True,
                                 capture_output=True, text=True, timeout=15).stdout.strip()
        fixture_zip = output / "edge_cases.zip"
        make_fixture(fixture_zip)
        result = {"postgresql": version, "mode": "single-user; no network listener", "datasets": {
            "supplied_zip": verify_dataset(args.bin_dir, app.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip",
                                           output / "supplied_zip"),
            "edge_cases": verify_dataset(args.bin_dir, fixture_zip, output / "edge_cases"),
        }}
        (output / "verification.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
