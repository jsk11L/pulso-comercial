"""Read synthetic CSV data from a ZIP; never extract or execute its programs."""

import argparse
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile


ROOT = Path(__file__).resolve().parent
MAX_INT = 2**63 - 1
SCHEMAS = {
    "DimSucursal": ("branch", "SucursalID Sucursal", "branch_id branch"),
    "DimProducto": (
        "product", "ProductoID Categoria Producto PrecioListaCLP CostoUnitarioBaseCLP StockMinimo",
        "product_id category product list_price_clp base_unit_cost_clp minimum_stock",
    ),
    "DimCanal": ("channel", "CanalID Canal", "channel_id channel"),
    "DimFecha": ("calendar", "Fecha Ano Mes MesNombre Trimestre DiaSemana",
                 "sale_date year month month_name quarter weekday"),
    "FactVenta": (
        "sale_line", "VentaLineaID Fecha SucursalID ProductoID CanalID Cantidad PrecioUnitarioCLP "
        "CostoUnitarioCLP DescuentoCLP VentaNetaCLP CostoTotalCLP",
        "sale_line_id sale_date branch_id product_id channel_id quantity unit_price_clp "
        "unit_cost_clp discount_clp net_sales_clp cost_clp",
    ),
}
TEXT_FIELDS = {"Sucursal", "Categoria", "Producto", "Canal", "MesNombre", "Fecha"}
METRICS = ("net_sales_clp", "cost_clp", "units", "discounts_clp", "line_count")
REFERENCE_COLUMNS = "month branch_id category channel_id net_sales_clp cost_clp units discounts_clp line_count"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(rows, key, name):
    indexed = {r[key]: r for r in rows}
    require(len(indexed) == len(rows), f"{name}: duplicate {key}")
    require(bool(rows), f"{name}: empty table")
    return indexed


def read_source(path):
    """Allowlist only the five CSVs and summary; ignore all executable members."""
    members = [f"datos/{name}.csv" for name in SCHEMAS] + ["resumen.json"]
    tables, hashes = {}, {}
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        for member in members:
            require(names.count(member) == 1, f"Missing or duplicate ZIP member: {member}")
            require(archive.getinfo(member).file_size <= 8_000_000, f"Oversized member: {member}")
            content = archive.read(member)
            hashes[member] = hashlib.sha256(content).hexdigest()
            if member == "resumen.json":
                summary = json.loads(content.decode("utf-8-sig"))
                continue
            name = Path(member).stem
            reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")), strict=True)
            require(reader.fieldnames == SCHEMAS[name][1].split(), f"{member}: invalid columns")
            rows = []
            for line, row in enumerate(reader, 2):
                require(None not in row and all(v is not None and v.strip() and "\x00" not in v
                                               for v in row.values()), f"{member}:{line}: empty/extra field")
                for key, value in row.items():
                    if key == "Fecha":
                        parsed = date.fromisoformat(value)
                        require(parsed.isoformat() == value, f"{member}:{line}: invalid ISO date")
                    elif key not in TEXT_FIELDS:
                        require(re.fullmatch(r"0|[1-9][0-9]*", value) is not None,
                                f"{member}:{line}: {key} must be a nonnegative integer")
                        row[key] = int(value)
                        require(row[key] <= MAX_INT, f"{member}:{line}: {key} exceeds bigint")
                rows.append(row)
            tables[name] = rows
    return tables, summary, hashes


def add_metrics(target, values):
    for key, value in zip(METRICS, values):
        target[key] += value


def metrics(values):
    result = {key: values.get(key, 0) for key in METRICS}
    result["gross_sales_clp"] = result["net_sales_clp"] + result["discounts_clp"]
    result["gross_margin_clp"] = result["net_sales_clp"] - result["cost_clp"]
    net = result["net_sales_clp"]
    # Percentages are strings to preserve the exact six-decimal display contract.
    result["margin_pct"] = (str((Decimal(100) * result["gross_margin_clp"] / net)
                               .quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)) if net else None)
    return result


def reconcile(tables, summary):
    branches = unique(tables["DimSucursal"], "SucursalID", "DimSucursal")
    products = unique(tables["DimProducto"], "ProductoID", "DimProducto")
    channels = unique(tables["DimCanal"], "CanalID", "DimCanal")
    dates = unique(tables["DimFecha"], "Fecha", "DimFecha")
    require(len({row["Ano"] for row in dates.values()}) == 1,
            "Reference grain supports a single calendar year")
    sales = tables["FactVenta"]
    unique(sales, "VentaLineaID", "FactVenta")
    for dimension in (branches, products, channels):
        require(all(k > 0 for k in dimension), "Dimension IDs must be positive")
    for row in dates.values():
        day = date.fromisoformat(row["Fecha"])
        require((row["Ano"], row["Mes"], row["Trimestre"], row["DiaSemana"]) ==
                (day.year, day.month, (day.month - 1) // 3 + 1, day.isoweekday()), "Calendar mismatch")

    by_branch = {key: defaultdict(int) for key in branches}
    cube = defaultdict(lambda: defaultdict(int))
    total = defaultdict(int)
    for row in sales:
        prefix = f"Sale {row['VentaLineaID']}"
        require(row["VentaLineaID"] > 0 and row["Cantidad"] > 0, f"{prefix}: IDs/quantity must be positive")
        for field, dimension in (("SucursalID", branches), ("ProductoID", products),
                                 ("CanalID", channels), ("Fecha", dates)):
            require(row[field] in dimension, f"{prefix}: orphan {field}")
        gross = row["Cantidad"] * row["PrecioUnitarioCLP"]
        cost = row["Cantidad"] * row["CostoUnitarioCLP"]
        require(max(gross, cost) <= MAX_INT, f"{prefix}: multiplication exceeds bigint")
        require(row["DescuentoCLP"] <= gross, f"{prefix}: discount exceeds gross sales")
        require(row["VentaNetaCLP"] == gross - row["DescuentoCLP"], f"{prefix}: net sales formula mismatch")
        require(row["CostoTotalCLP"] == cost, f"{prefix}: cost formula mismatch")
        values = (row["VentaNetaCLP"], row["CostoTotalCLP"], row["Cantidad"], row["DescuentoCLP"], 1)
        key = (date.fromisoformat(row["Fecha"]).month, row["SucursalID"],
               products[row["ProductoID"]]["Categoria"], row["CanalID"])
        add_metrics(cube[key], values)
        add_metrics(by_branch[row["SucursalID"]], values)
        add_metrics(total, values)

    require(isinstance(summary, dict) and isinstance(summary.get("sales"), list) and
            isinstance(summary.get("totals"), dict), "Invalid summary structure")
    reference = {}
    for row in summary["sales"]:
        require(isinstance(row, list) and len(row) == 9, "Invalid summary sales row")
        require(isinstance(row[2], str) and row[2].strip(), "Invalid summary category")
        require(all(type(row[i]) is int and 0 <= row[i] <= MAX_INT for i in (0, 1, 3, 4, 5, 6, 7, 8)),
                "Invalid summary integers")
        key = tuple(row[:4])
        require(key not in reference, f"Duplicate summary grain: {key}")
        reference[key] = dict(zip(METRICS, row[4:]))
    require(dict(cube) == reference, "CSV/summary reconciliation mismatch at month/branch/category/channel grain")
    for source, target in zip(("ventas", "costos", "unidades", "descuentos", "lineas"), METRICS):
        value = summary["totals"].get(source)
        require(type(value) is int and value == total[target], f"Summary total mismatch: {source}")
    require(summary.get("branches") == [[k, v["Sucursal"]] for k, v in sorted(branches.items())],
            "Summary branch dimension mismatch")
    result = []
    for branch_id, row in sorted(branches.items()):
        controls = defaultdict(int)
        for key, value in reference.items():
            if key[1] == branch_id:
                add_metrics(controls, (value[m] for m in METRICS))
        actual, expected = metrics(by_branch[branch_id]), metrics(controls)
        result.append({"branch_id": branch_id, "branch": row["Sucursal"], **actual,
                       **{f"{m}_difference": actual[m] - expected[m]
                          for m in ("net_sales_clp", "cost_clp", "gross_margin_clp")}})
    require(all(sum(row[key] for row in result) == total[key] for key in METRICS),
            "Branch rollup mismatch")
    return {"status": "PASS", "totals": metrics(total), "branches": result,
            "checks": {"line_formulas": len(sales), "reference_groups": len(reference),
                       "unique_keys": True, "foreign_keys": True, "branch_rollup": True,
                       "summary_totals": True}}


def sql_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def write_load(path, tables, summary):
    with path.open("w", encoding="utf-8", newline="\n") as output:
        output.write("-- Generated from validated CSV/JSON data. Run only inside the documented transaction.\n")
        sources = []
        for name, (table, headers, columns) in SCHEMAS.items():
            sources.append((table, columns, [[row[h] for h in headers.split()] for row in tables[name]]))
        sources.append(("reference_sales", REFERENCE_COLUMNS, summary["sales"]))
        for table, columns, rows in sources:
            for start in range(0, len(rows), 500):
                output.write(f"INSERT INTO pulso_proto_stage.{table} ({', '.join(columns.split())}) VALUES\n")
                output.write(",\n".join("(" + ", ".join(map(sql_literal, row)) + ")"
                                        for row in rows[start:start + 500]) + ";\n")


def run(input_path, output_path):
    tables, summary, hashes = read_source(input_path)
    report = reconcile(tables, summary)
    report["input"] = {"file": input_path.name, "sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
                       "member_sha256": hashes, "rows": {k: len(v) for k, v in tables.items()}}
    # Validate the complete input before creating any deliverable.
    output_path.mkdir(parents=True, exist_ok=True)
    (output_path / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (output_path / "branches.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=report["branches"][0].keys())
        writer.writeheader()
        writer.writerows(report["branches"])
    write_load(output_path / "load.sql", tables, summary)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip")
    parser.add_argument("--output", type=Path, default=ROOT / "generated")
    args = parser.parse_args()
    try:
        report = run(args.input, args.output)
    except (ValueError, KeyError, TypeError, OverflowError, OSError, zipfile.BadZipFile, csv.Error) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"status": report["status"], "sha256": report["input"]["sha256"],
                      "totals": report["totals"], "output": str(args.output.resolve())}, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
