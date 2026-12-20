"""Verify the submitted outputs without overwriting them."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import shutil

ROOT = Path(__file__).resolve().parents[1]


def verify(expected, actual):
    if expected.suffix == ".csv":
        def rows(path):
            with path.open(encoding="utf8", newline="") as fp:
                return list(csv.reader(fp))
        equal = rows(expected) == rows(actual)
    elif expected.suffix == ".json":
        def record(path):
            obj = json.loads(path.read_text(encoding="utf8"))
            obj.pop("generated_at_utc", None)
            return obj
        equal = record(expected) == record(actual)
    else:
        equal = expected.read_text(encoding="utf8") == actual.read_text(encoding="utf8")
    if not equal:
        raise ValueError(f"Mismatch in {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?", default=ROOT/"data")
    args = parser.parse_args()
    data = args.data.resolve()
    w3 = ROOT/"W3D"
    w4 = ROOT/"W4"
    info = json.loads((w3/"comparison.json").read_text())
    for name, digest in info["input_sha256"].items():
        path = data/name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            parser.error(f"Missing or different original input: {path}")
    tmp = ROOT / ("verify_" + uuid4().hex)
    tmp.mkdir()
    try:
        replay = Path(tmp)/"W3D"
        results = Path(tmp)/"results"
        subprocess.run([sys.executable, str(w3/"W3D_AAPL.py"),
                        "--trades", str(data/"20261103_trd.csv"),
                        "--book", str(data/"20261103_prl.csv"),
                        "--out", str(replay)], check=True)
        for path in sorted(w3.rglob("*")):
            if path.suffix in (".csv", ".json", ".py"):
                verify(path, replay/path.relative_to(w3))
        print("PASS: W3 replay, audit, strategy source and four sets of results.", flush=True)
        subprocess.run([sys.executable, str(w4/"benchmark.py"), str(data),
                        "--out", str(results)], check=True)
        for name in ("metrics", "fills", "markouts", "inventory", "depth"):
            verify(w4/"results"/(name+".csv"), results/(name+".csv"))
        with (results/"timings.csv").open() as fp:
            times = [float(r["total_s"]) for r in csv.DictReader(fp)]
        if len(times) != 5 or min(times) <= 0:
            raise ValueError("Expected five positive runtimes")
        print("PASS: six benchmark configurations and all deterministic CSV results.")
        print("Current median load + replay (seconds):", round(sorted(times)[2], 4))
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
