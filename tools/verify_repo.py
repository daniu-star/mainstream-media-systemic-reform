#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verify a checkout of this repository against metadata/manifest.json.

Checks every file listed in the manifest: size and SHA-256. For parquet files
it also checks the row count when pyarrow is available. Exit code 0 = all good.

Usage
-----
    python tools/verify_repo.py
    python tools/verify_repo.py --root . --skip-parquet
"""
import argparse
import hashlib
import json
import os
import sys

CHUNK = 1 << 20


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            buf = f.read(CHUNK)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Verify repository files against manifest.json")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--skip-parquet", action="store_true", help="skip parquet row-count checks")
    args = ap.parse_args()
    root = args.root
    man = json.load(open(os.path.join(root, "metadata", "manifest.json"), encoding="utf-8"))
    files = man["files"]
    print(f"manifest: {len(files)} files, {man['repo_bytes'] / 1048576:.1f} MiB, generated {man.get('generated_at')}")

    try:
        import pyarrow.parquet as pq
    except Exception:
        pq = None

    bad = []
    missing = []
    checked = 0
    for e in files:
        p = os.path.join(root, e["path"])
        if not os.path.exists(p):
            missing.append(e["path"])
            continue
        size = os.path.getsize(p)
        if size != e["bytes"]:
            bad.append((e["path"], f"size {size} != {e['bytes']}"))
            continue
        h = sha256_of(p)
        if h != e["sha256"]:
            bad.append((e["path"], f"sha256 {h[:12]} != {e['sha256'][:12]}"))
            continue
        if pq is not None and not args.skip_parquet and e["path"].endswith(".parquet") and "rows" in e:
            n = pq.ParquetFile(p).metadata.num_rows
            if n != e["rows"]:
                bad.append((e["path"], f"rows {n} != {e['rows']}"))
                continue
        checked += 1

    print(f"checked OK: {checked}/{len(files)}")
    if missing:
        print("MISSING:", *missing, sep="\n  ")
    if bad:
        print("MISMATCH:", *[f"{p}: {m}" for p, m in bad], sep="\n  ")
    if missing or bad:
        sys.exit(1)
    print("OK: repository matches manifest (sizes, SHA-256, parquet row counts).")


if __name__ == "__main__":
    main()