"""Capture and exercise the local demo using the existing Edge in headless mode."""

import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import build_demo
import reconcile


def capture(edge, destination):
    result = build_demo.build(reconcile.ROOT.parent / "Pulso-Comercial-Datos-Sinteticos.zip",
                              reconcile.ROOT / "generated" / "demo")
    destination.mkdir(parents=True, exist_ok=True)
    checks = {}
    for label, width, height, filename in (("desktop", 1440, 1480, "vista.png"),
                                           ("narrow", 500, 1100, "mobile.png")):
        with tempfile.TemporaryDirectory(prefix="edge-profile-", dir=destination) as profile:
            command = [str(edge), "--headless=new", "--disable-gpu", "--no-first-run",
                       "--no-default-browser-check", "--disable-background-networking",
                       "--disable-component-update", "--disable-sync", "--disable-domain-reliability",
                       "--disable-crash-reporter", "--disable-breakpad", "--metrics-recording-only",
                       "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
                       "--hide-scrollbars", "--force-device-scale-factor=1",
                       f"--user-data-dir={profile}", f"--window-size={width},{height}",
                       "--virtual-time-budget=3000", "--dump-dom",
                       f"--screenshot={destination / filename}", Path(result["html"]).as_uri() + "#test"]
            process = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                     errors="replace", timeout=60,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            (destination / (label + ".log")).write_text(process.stderr, encoding="utf-8")
            (destination / (label + ".html")).write_text(process.stdout, encoding="utf-8")
            match = re.search(r'<pre[^>]*id="browser-test"[^>]*data-status="PASS"[^>]*>(.*?)</pre>',
                              process.stdout, re.DOTALL)
            if process.returncode or not match or not (destination / filename).is_file():
                raise RuntimeError(f"Edge {label} verification failed; inspect {destination / (label + '.log')}")
            checks[label] = json.loads(html.unescape(match[1]))
            if len(checks[label]) != 8 or not all(row["pass"] for row in checks[label]):
                raise RuntimeError(f"Incomplete browser checks: {label}")
            # Windows Edge reserves window chrome even in headless DOM dumps.
            if not width - 32 <= checks[label][-1]["viewport"] <= width:
                raise RuntimeError(f"Unexpected Edge viewport: {label}")
    evidence = {"status": "PASS", "input_sha256": result["input_sha256"],
                "html_sha256": result["html_sha256"],
                "screenshots": {name: hashlib.sha256((destination / name).read_bytes()).hexdigest()
                                for name in ("vista.png", "mobile.png")}, "checks": checks}
    (destination / "browser_checks.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidence


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edge", type=Path, default=Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"))
    parser.add_argument("--destination", type=Path,
                        default=Path(os.environ["LOCALAPPDATA"]) / "R4MB0" / "builds" / "Pulso" / "03")
    args = parser.parse_args()
    print(json.dumps(capture(args.edge, args.destination), ensure_ascii=True))
