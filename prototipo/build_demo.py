"""Build the offline retail demo from the reconciled synthetic ZIP."""

import argparse
import hashlib
import json
from pathlib import Path

import reconcile


SOURCE = reconcile.ROOT / "demo"


def build(input_path, output):
    tables, summary, _ = reconcile.read_source(input_path)
    report = reconcile.reconcile(tables, summary)
    payload = {"branches": summary["branches"], "categories": sorted({r["Categoria"] for r in tables["DimProducto"]}),
               "channels": [[r["CanalID"], r["Canal"]] for r in tables["DimCanal"]],
               "sales": summary["sales"], "year": tables["DimFecha"][0]["Ano"],
               "sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(), "checks": report["checks"]}
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    encoded = encoded.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = (SOURCE / "index.template.html").read_text(encoding="utf-8")
    for marker, text in (("/*__CSS__*/", (SOURCE / "style.css").read_text(encoding="utf-8")),
                         ("__DATA__", encoded),
                         ("/*__MODEL__*/", (SOURCE / "model.js").read_text(encoding="utf-8")),
                         ("/*__APP__*/", (SOURCE / "app.js").read_text(encoding="utf-8"))):
        html = html.replace(marker, text)
    output.mkdir(parents=True, exist_ok=True)
    (output / "index.html").write_text(html, encoding="utf-8")
    (output / "data.json").write_text(encoded, encoding="utf-8")
    return {"status": "PASS", "input_sha256": payload["sha256"], "html_sha256": hashlib.sha256(html.encode()).hexdigest(),
            "html": str((output / "index.html").resolve()), "totals": report["totals"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=reconcile.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip")
    parser.add_argument("--output", type=Path, default=reconcile.ROOT / "generated" / "demo")
    args = parser.parse_args()
    print(json.dumps(build(args.input, args.output), ensure_ascii=True))
