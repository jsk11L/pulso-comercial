"""Prepare validated local CSVs and a schema for the documented Power Query queries."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import reconcile as source


MODEL_TABLES = {
    "DimSucursal": "dim_branch", "DimProducto": "dim_product", "DimCanal": "dim_channel",
    "DimFecha": "dim_date", "FactVenta": "fact_sale_line",
}


def prepare(input_path, output_path):
    tables, summary, member_hashes = source.read_source(input_path)
    report = source.reconcile(tables, summary)
    schema = {"version": 1, "tables": {}}
    # Finish validation before writing; read only allowlisted data from the ZIP.
    output_path.mkdir(parents=True, exist_ok=True)
    manifest = {"input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
                "member_sha256": member_hashes, "tables": {}}
    for original, model in MODEL_TABLES.items():
        _, headers, columns = source.SCHEMAS[original]
        headers, columns = headers.split(), columns.split()
        filename = model + ".csv"
        schema["tables"][model] = {
            "file": filename,
            "columns": [{"name": column, "type": "date" if header == "Fecha" else
                         "text" if header in source.TEXT_FIELDS else "int64"}
                        for header, column in zip(headers, columns)],
        }
        path = output_path / filename
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(columns)
            writer.writerows([row[header] for header in headers] for row in tables[original])
        manifest["tables"][model] = {"rows": len(tables[original]),
                                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    for filename, value in (("schema.json", schema), ("manifest.json", manifest)):
        (output_path / filename).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"status": "PASS", "input_sha256": manifest["input_sha256"], "totals": report["totals"],
            "table_rows": {name: value["rows"] for name, value in manifest["tables"].items()},
            "output": str(output_path.resolve())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=source.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip")
    parser.add_argument("--output", type=Path, default=source.ROOT / "generated" / "powerbi")
    args = parser.parse_args()
    try:
        result = prepare(args.input, args.output)
    except (ValueError, KeyError, TypeError, OverflowError, OSError, zipfile.BadZipFile, csv.Error) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
