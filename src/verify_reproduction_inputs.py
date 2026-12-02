"""Check the frozen input files against the committed manifest supplied on stdin."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sys


def verify_inputs(raw_directory, manifest):
    expected = {}
    for entry in manifest["files"]:
        relative = PurePosixPath(entry["path"]).relative_to("data/raw")
        if ".." in relative.parts:
            raise ValueError("Invalid manifest path")
        expected[relative.as_posix()] = entry
    actual = {p.relative_to(raw_directory).as_posix(): p
              for p in raw_directory.rglob("*")
              if p.is_file() and p.suffix in {".xml", ".json"}}
    missing, extra = expected.keys() - actual.keys(), actual.keys() - expected.keys()
    if missing or extra:
        raise ValueError(f"Input snapshot differs: {len(missing)} missing, {len(extra)} extra files; "
                         f"examples: {sorted(missing | extra)[:5]}")
    for name, entry in expected.items():
        content = actual[name].read_bytes()
        if len(content) != entry["size_bytes"] or hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError(f"Input checksum differs: {name}")
    print(f"Verified frozen input snapshot: {len(expected)} XML/JSON files, all checksums match")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path,
                        default=Path(os.environ.get("RAW_DATA_DIR", "/app/data/raw")))
    args = parser.parse_args()
    verify_inputs(args.raw_dir, json.load(sys.stdin))


if __name__ == "__main__":
    main()
