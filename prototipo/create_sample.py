"""Generate a small synthetic CSV-only sample from the checked-in fixture."""
import csv
import io
import json
from pathlib import Path
import zipfile

import reconcile as app

def main():
    fixture = json.loads((app.ROOT / "tests" / "fixtures" / "filter_cases.json").read_text(encoding="utf-8"))
    path = app.ROOT / "generated" / "sample.zip"
    path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, (_, headers, _) in app.SCHEMAS.items():
            stream = io.StringIO(newline="")
            writer = csv.DictWriter(stream, fieldnames=headers.split())
            writer.writeheader()
            writer.writerows(fixture["tables"][name])
            archive.writestr(f"datos/{name}.csv", stream.getvalue().encode("utf-8-sig"))
        archive.writestr("resumen.json", json.dumps(fixture["summary"]))
    print("Synthetic sample generated.")

if __name__ == "__main__":
    main()
