"""Offline data/arithmetic contracts, not native M or DAX engine execution."""

from collections import defaultdict
import csv
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unittest

import prepare_powerbi as export
import reconcile as source
from tests.test_reconcile import FIXTURE, write_fixture


POWERBI = source.ROOT / "powerbi"


def read_model(folder):
    """Materialize exported data using its schema; no M execution is claimed."""
    schema = json.loads((folder / "schema.json").read_text(encoding="utf-8"))
    converters = {"int64": int, "date": date.fromisoformat, "text": str}
    model = {}
    for name, definition in schema["tables"].items():
        with (folder / definition["file"]).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != [column["name"] for column in definition["columns"]]:
                raise ValueError("Exported columns differ from schema")
            model[name] = [{column["name"]: converters[column["type"]](row[column["name"]])
                            for column in definition["columns"]} for row in reader]
    return model


def measure_definitions(text=None):
    text = (POWERBI / "measures.dax").read_text(encoding="utf-8") if text is None else text
    definitions = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("//"):
            continue
        name, expression = line.split(" = ", 1)
        if name in definitions:
            raise ValueError("Duplicate measure")
        definitions[name] = expression
    return definitions


def evaluate_measures(rows, definitions=None):
    """Restricted arithmetic harness for the five forms in measures.dax, not a DAX interpreter."""
    definitions = measure_definitions() if definitions is None else definitions
    values, active = {}, set()

    def value(name):
        if name in values:
            return values[name]
        if name in active:
            raise ValueError("Cyclic measure")
        active.add(name)
        expression = definitions[name]
        if match := re.fullmatch(r"COALESCE\(SUM\(fact_sale_line\[([a-z_]+)\]\), 0\)", expression):
            result = sum(row[match[1]] for row in rows)
        elif match := re.fullmatch(r"COALESCE\(SUMX\(fact_sale_line, fact_sale_line\[([a-z_]+)\] \* "
                                  r"fact_sale_line\[([a-z_]+)\]\), 0\)", expression):
            result = sum(row[match[1]] * row[match[2]] for row in rows)
        elif expression == "COALESCE(COUNTROWS(fact_sale_line), 0)":
            result = len(rows)
        elif match := re.fullmatch(r"\[([^]]+)\] - \[([^]]+)\]", expression):
            result = value(match[1]) - value(match[2])
        elif match := re.fullmatch(r"DIVIDE\(\[([^]]+)\], \[([^]]+)\]\)", expression):
            numerator, denominator = value(match[1]), value(match[2])
            result = Decimal(numerator) / denominator if denominator else None
        else:
            raise ValueError(f"Unsupported arithmetic form: {expression}")
        values[name] = result
        active.remove(name)
        return result

    for name in definitions:
        value(name)
    return values


@unittest.skipUnless((source.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip").is_file(), "optional full synthetic dataset not provided")
class PowerBIContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (source.ROOT / "generated").mkdir(exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(prefix="powerbi-test-", dir=source.ROOT / "generated")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.directory = Path(cls.temporary.name)
        cls.source_zip = source.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip"
        cls.output = cls.directory / "supplied"
        cls.result = export.prepare(cls.source_zip, cls.output)
        cls.model = read_model(cls.output)
        fixture_zip = cls.directory / "edge.zip"
        write_fixture(fixture_zip, json.loads(FIXTURE.read_text(encoding="utf-8")))
        cls.edge_output = cls.directory / "edge"
        export.prepare(fixture_zip, cls.edge_output)
        cls.edge = read_model(cls.edge_output)
        filter_zip = cls.directory / "filters.zip"
        write_fixture(filter_zip, json.loads((FIXTURE.parent / "filter_cases.json").read_text(encoding="utf-8")))
        cls.filter_output = cls.directory / "filters"
        export.prepare(filter_zip, cls.filter_output)
        cls.filters = read_model(cls.filter_output)

    def assert_metrics(self, rows, expected):
        actual = evaluate_measures(rows)
        names = {"Net Sales CLP": "net_sales_clp", "Cost CLP": "cost_clp", "Units": "units",
                 "Discounts CLP": "discounts_clp", "Sale Lines": "line_count",
                 "Gross Sales CLP": "gross_sales_clp", "Gross Margin CLP": "gross_margin_clp"}
        for measure, key in names.items():
            self.assertEqual(actual[measure], expected[key], measure)
        fraction = actual["Gross Margin %"]
        percentage = (str((fraction * 100).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))
                      if fraction is not None else None)
        self.assertEqual(percentage, expected["margin_pct"])
        self.assertEqual(actual["Net Sales Difference CLP"], 0)
        self.assertEqual(actual["Cost Difference CLP"], 0)

    def test_input_hash_totals_and_all_branches(self):
        expected = json.loads((source.ROOT / "expected.json").read_text(encoding="utf-8"))
        self.assertEqual(self.result["input_sha256"], expected["input_sha256"])
        self.assert_metrics(self.model["fact_sale_line"], expected["totals"])
        for branch in expected["branches"]:
            with self.subTest(branch=branch["branch_id"]):
                self.assert_metrics([row for row in self.model["fact_sale_line"]
                                     if row["branch_id"] == branch["branch_id"]], branch)

    def test_all_862_dimension_filter_groups(self):
        products = {row["product_id"]: row for row in self.model["dim_product"]}
        groups = defaultdict(list)
        for row in self.model["fact_sale_line"]:
            key = (row["sale_date"].month, row["branch_id"], products[row["product_id"]]["category"], row["channel_id"])
            groups[key].append(row)
        _, summary, _ = source.read_source(self.source_zip)
        self.assertEqual(len(groups), 862)
        for control in summary["sales"]:
            with self.subTest(grain=control[:4]):
                expected = source.metrics(dict(zip(source.METRICS, control[4:])))
                self.assert_metrics(groups[tuple(control[:4])], expected)

    def test_daily_and_sku_filter_intersection(self):
        # The fixture includes two dates, branches, categories, SKUs and channels.
        rows = [row for row in self.filters["fact_sale_line"] if row["sale_date"] == date(2026, 1, 1)
                and row["branch_id"] == 1 and row["product_id"] == 1 and row["channel_id"] == 1
                ]
        self.assert_metrics(rows, {"net_sales_clp": 190, "cost_clp": 80, "units": 2, "discounts_clp": 10,
                                   "line_count": 1, "gross_sales_clp": 200, "gross_margin_clp": 110,
                                   "margin_pct": "57.894737"})
        second_day = [row for row in self.filters["fact_sale_line"] if row["sale_date"] == date(2026, 1, 2)]
        self.assert_metrics(second_day, {"net_sales_clp": 270, "cost_clp": 370, "units": 4, "discounts_clp": 230,
                                        "line_count": 2, "gross_sales_clp": 500, "gross_margin_clp": -100,
                                        "margin_pct": "-37.037037"})

    def test_empty_context_is_zero_with_blank_percentage(self):
        self.assert_metrics([], {"net_sales_clp": 0, "cost_clp": 0, "units": 0, "discounts_clp": 0,
                                 "line_count": 0, "gross_sales_clp": 0, "gross_margin_clp": 0, "margin_pct": None})

    def test_full_discount_negative_margin_and_weighted_total(self):
        rows = self.edge["fact_sale_line"]
        actual = evaluate_measures(rows)
        self.assertEqual(actual["Gross Margin CLP"], -411)
        self.assertEqual(actual["Net Sales CLP"], 299)
        for branch_id, margin, percent in ((1, -381, Decimal(-381) / 199),
                                           (2, -20, Decimal("-0.2")), (3, 0, None), (4, -10, None)):
            filtered = [row for row in rows if row["branch_id"] == branch_id]
            values = evaluate_measures(filtered)
            self.assertEqual(values["Gross Margin CLP"], margin)
            self.assertEqual(values["Gross Margin %"], percent)
        self.assertEqual(actual["Gross Margin %"], Decimal(-411) / 299)

    def test_schema_types_joins_and_unicode_survive_export(self):
        schema = json.loads((self.output / "schema.json").read_text(encoding="utf-8"))
        for original, model in export.MODEL_TABLES.items():
            self.assertEqual(schema["tables"][model]["file"], model + ".csv")
            self.assertEqual([column["name"] for column in schema["tables"][model]["columns"]],
                             source.SCHEMAS[original][2].split())
        self.assertEqual(self.model["dim_branch"][0]["branch"], "Valparaíso")
        self.assertEqual(self.edge["dim_branch"][0]["branch"], "O'Brien")
        self.assertIsInstance(self.model["fact_sale_line"][0]["sale_date"], date)
        for dimension, key in (("dim_branch", "branch_id"), ("dim_product", "product_id"),
                               ("dim_channel", "channel_id"), ("dim_date", "sale_date")):
            keys = {row[key] for row in self.model[dimension]}
            self.assertEqual(len(keys), len(self.model[dimension]))
            self.assertTrue(all(row[key] in keys for row in self.model["fact_sale_line"]))

    def test_power_query_wrappers_match_exported_tables(self):
        for table in export.MODEL_TABLES.values():
            text = (POWERBI / (table + ".pq")).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r'fxReadCsv\("([a-z_]+)"\)', text), [table])
        # This is a source check only; native M validation is still required.
        function = (POWERBI / "fxReadCsv.pq").read_text(encoding="utf-8")
        self.assertNotIn("Web.Contents", function)
        self.assertNotIn("PostgreSQL.Database", function)

    def test_manifest_hashes_and_repeatable_artifacts(self):
        manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        second = self.directory / "second"
        export.prepare(self.source_zip, second)
        for path in self.output.iterdir():
            self.assertEqual(path.read_bytes(), (second / path.name).read_bytes())
        for table, metadata in manifest["tables"].items():
            self.assertEqual(hashlib.sha256((self.output / (table + ".csv")).read_bytes()).hexdigest(),
                             metadata["sha256"])
            self.assertEqual(len(self.model[table]), metadata["rows"])

    def test_formula_mutation_is_detected(self):
        definitions = measure_definitions()
        definitions["Gross Sales CLP"] = definitions["Gross Sales CLP"].replace("unit_price_clp", "unit_cost_clp")
        self.assertNotEqual(evaluate_measures(self.edge["fact_sale_line"], definitions)["Net Sales Difference CLP"], 0)
        definitions["Gross Margin %"] = "AVERAGE(fact_sale_line[net_sales_clp])"
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            evaluate_measures(self.edge["fact_sale_line"], definitions)

    def test_invalid_source_creates_no_export(self):
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        fixture["tables"]["FactVenta"][0]["VentaNetaCLP"] = 1
        path, output = self.directory / "invalid.zip", self.directory / "invalid-output"
        write_fixture(path, fixture)
        with self.assertRaisesRegex(ValueError, "formula mismatch"):
            export.prepare(path, output)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
