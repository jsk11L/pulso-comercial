import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile

import reconcile as app


FIXTURE = Path(__file__).parent / "fixtures" / "edge_cases.json"


def write_fixture(path, fixture):
    with zipfile.ZipFile(path, "w") as archive:
        for name, (_, headers, _) in app.SCHEMAS.items():
            stream = io.StringIO(newline="")
            writer = csv.DictWriter(stream, fieldnames=headers.split())
            writer.writeheader()
            writer.writerows(fixture["tables"][name])
            archive.writestr(f"datos/{name}.csv", stream.getvalue().encode("utf-8-sig"))
        archive.writestr("resumen.json", json.dumps(fixture["summary"]))
        archive.writestr("generar_datos.py", "raise RuntimeError('Must never execute ZIP scripts')")
        archive.writestr("../escape.txt", "Must never extract ZIP members")


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def check_fixture(self):
        return app.reconcile(self.fixture["tables"], self.fixture["summary"])

    def test_exact_money_and_weighted_margin(self):
        report = self.check_fixture()
        self.assertEqual(report["totals"], {
            "net_sales_clp": 299, "cost_clp": 710, "units": 5, "discounts_clp": 1023,
            "line_count": 4, "gross_sales_clp": 1322, "gross_margin_clp": -411,
            "margin_pct": "-137.458194",
        })
        self.assertEqual(report["branches"][0]["margin_pct"], "-191.457286")
        self.assertEqual(report["branches"][1]["margin_pct"], "-20.000000")

    def test_no_sales_and_zero_revenue_percentage(self):
        branches = self.check_fixture()["branches"]
        self.assertEqual(branches[2]["line_count"], 0)
        self.assertEqual(branches[2]["gross_margin_clp"], 0)
        self.assertEqual(branches[3]["gross_margin_clp"], -10)
        self.assertIsNone(branches[2]["margin_pct"])
        self.assertIsNone(branches[3]["margin_pct"])

    def test_duplicate_dimension_keys(self):
        for name in ("DimSucursal", "DimProducto", "DimCanal", "DimFecha"):
            with self.subTest(name=name):
                fixture = copy.deepcopy(self.fixture)
                fixture["tables"][name].append(fixture["tables"][name][0].copy())
                with self.assertRaisesRegex(ValueError, "duplicate"):
                    app.reconcile(fixture["tables"], fixture["summary"])

    def test_duplicate_sale_id(self):
        self.fixture["tables"]["FactVenta"][1]["VentaLineaID"] = 1
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check_fixture()

    def test_orphan_foreign_keys(self):
        for key, value in (("SucursalID", 99), ("ProductoID", 99), ("CanalID", 99), ("Fecha", "2026-01-02")):
            with self.subTest(key=key):
                fixture = copy.deepcopy(self.fixture)
                fixture["tables"]["FactVenta"][0][key] = value
                with self.assertRaisesRegex(ValueError, "orphan"):
                    app.reconcile(fixture["tables"], fixture["summary"])

    def test_invalid_line_values(self):
        for key, value, error in (("Cantidad", 0, "positive"), ("DescuentoCLP", 1001, "discount"),
                                  ("VentaNetaCLP", 1, "net sales formula"), ("CostoTotalCLP", 499, "cost formula"),
                                  ("Cantidad", app.MAX_INT, "exceeds bigint")):
            with self.subTest(key=key):
                fixture = copy.deepcopy(self.fixture)
                fixture["tables"]["FactVenta"][0][key] = value
                with self.assertRaisesRegex(ValueError, error):
                    app.reconcile(fixture["tables"], fixture["summary"])

    def test_calendar_metadata(self):
        self.fixture["tables"]["DimFecha"][0]["DiaSemana"] = 1
        with self.assertRaisesRegex(ValueError, "Calendar"):
            self.check_fixture()

    def test_reject_multi_year_reference_grain(self):
        self.fixture["tables"]["DimFecha"].append({
            "Fecha": "2027-01-01", "Ano": 2027, "Mes": 1, "MesNombre": "Jan", "Trimestre": 1, "DiaSemana": 5,
        })
        with self.assertRaisesRegex(ValueError, "single calendar year"):
            self.check_fixture()

    def test_summary_total(self):
        self.fixture["summary"]["totals"]["ventas"] += 1
        with self.assertRaisesRegex(ValueError, "Summary total"):
            self.check_fixture()

    def test_same_global_total_wrong_branch(self):
        self.fixture["summary"]["sales"][0][4] += 1
        self.fixture["summary"]["sales"][1][4] -= 1
        with self.assertRaisesRegex(ValueError, "grain"):
            self.check_fixture()

    def test_duplicate_summary_grain(self):
        self.fixture["summary"]["sales"].append(self.fixture["summary"]["sales"][0].copy())
        with self.assertRaisesRegex(ValueError, "Duplicate summary"):
            self.check_fixture()

    def test_summary_branch_name(self):
        self.fixture["summary"]["branches"][0][1] = "Wrong branch"
        with self.assertRaisesRegex(ValueError, "branch dimension"):
            self.check_fixture()

    def test_summary_rejects_boolean_amount(self):
        self.fixture["summary"]["sales"][0][4] = True
        with self.assertRaisesRegex(ValueError, "summary integers"):
            self.check_fixture()


class ZipTests(unittest.TestCase):
    def setUp(self):
        (app.ROOT / "generated").mkdir(exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=app.ROOT / "generated")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.path = self.directory / "fixture.zip"
        self.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def replace_member(self, name, content):
        with zipfile.ZipFile(self.path) as archive:
            members = {item: archive.read(item) for item in archive.namelist()}
        members[name] = content
        with zipfile.ZipFile(self.path, "w") as archive:
            for item, data in members.items():
                archive.writestr(item, data)

    def test_allowlisted_data_only_and_repeatable_outputs(self):
        write_fixture(self.path, self.fixture)
        first, second = self.directory / "first", self.directory / "second"
        report = app.run(self.path, first)
        self.assertEqual(report["status"], "PASS")
        app.run(self.path, second)
        for name in ("report.json", "branches.csv", "load.sql"):
            self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())
        self.assertIn("O''Brien", (first / "load.sql").read_text(encoding="utf-8"))
        self.assertFalse((self.directory / "escape.txt").exists())

    def test_reject_missing_required_member(self):
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("generar_datos.py", "raise RuntimeError()")
        with self.assertRaisesRegex(ValueError, "Missing"):
            app.read_source(self.path)

    def test_reject_malformed_zip(self):
        self.path.write_bytes(b"not a ZIP")
        with self.assertRaises(zipfile.BadZipFile):
            app.read_source(self.path)

    def test_csv_numeric_and_date_boundaries(self):
        for key, value in (("Cantidad", "1.5"), ("Cantidad", ""), ("CostoUnitarioCLP", "-1"),
                           ("Cantidad", str(app.MAX_INT + 1)), ("Fecha", "2026-02-30")):
            with self.subTest(key=key, value=value):
                fixture = copy.deepcopy(self.fixture)
                fixture["tables"]["FactVenta"][0][key] = value
                write_fixture(self.path, fixture)
                with self.assertRaises(ValueError):
                    app.read_source(self.path)

    def test_invalid_input_creates_no_output(self):
        self.fixture["summary"]["totals"]["ventas"] = -1
        write_fixture(self.path, self.fixture)
        output = self.directory / "invalid"
        with self.assertRaises(ValueError):
            app.run(self.path, output)
        self.assertFalse(output.exists())

    def test_unknown_members_are_ignored(self):
        write_fixture(self.path, self.fixture)
        with zipfile.ZipFile(self.path, "a") as archive:
            # A required member cannot be replaced silently using another spelling.
            archive.writestr("datos/Unknown.csv", "unexpected,columns\n1,2")
        tables, summary, _ = app.read_source(self.path)
        self.assertEqual(app.reconcile(tables, summary)["status"], "PASS")

    def test_csv_header_and_row_shape(self):
        for content in ("WrongHeader,Sucursal\n1,Branch\n", "SucursalID,Sucursal\n1,Branch,Extra\n",
                        "SucursalID,Sucursal\n1\n"):
            with self.subTest(content=content):
                write_fixture(self.path, self.fixture)
                self.replace_member("datos/DimSucursal.csv", content)
                with self.assertRaises(ValueError):
                    app.read_source(self.path)

    def test_duplicate_required_member(self):
        write_fixture(self.path, self.fixture)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.path, "a") as archive:
                archive.writestr("datos/DimSucursal.csv", "SucursalID,Sucursal\n1,Duplicate\n")
        with self.assertRaisesRegex(ValueError, "duplicate ZIP member"):
            app.read_source(self.path)


@unittest.skipUnless((app.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip").is_file(), "optional full synthetic dataset not provided")
class BaselineTest(unittest.TestCase):
    def test_supplied_zip_against_pinned_baseline(self):
        source = app.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip"
        expected = json.loads((app.ROOT / "expected.json").read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), expected["input_sha256"])
        tables, summary, _ = app.read_source(source)
        report = app.reconcile(tables, summary)
        self.assertEqual(report["totals"], expected["totals"])
        self.assertEqual(report["branches"], expected["branches"])
        self.assertEqual(report["checks"]["reference_groups"], 862)


if __name__ == "__main__":
    unittest.main()
