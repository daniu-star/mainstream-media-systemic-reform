#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Restore a full-text asset from GitHub Release split parts and verify it.

The full corpus (articles_full.parquet, 2.4 GiB) is published as byte-split
parts (<name>.part0000, .part0001, ...) in Release `v1.0-fulltext` so that
each asset stays well under GitHub's 2 GiB per-asset limit and the git
repository itself stays under 1 GB.

Usage
-----
    # 1) download parts (example)
    gh release download v1.0-fulltext \
        --repo daniu-star/mainstream-media-systemic-reform \
        --pattern 'articles_full.parquet.part*' --dir release_parts

    # 2) restore + verify (SHA-256 and row count)
    python tools/restore_fulltext.py --parts-dir release_parts --out articles_full.parquet

    # verify an existing file only
    python tools/restore_fulltext.py --verify-only articles_full.parquet

Other Release assets can be restored with --asset, e.g.
    --asset raw_index.jsonl.gz
    --asset media_crawl_2026-11-22.dump
    --asset media_crawl_research_2026-11-22.dump

The script uses only the Python standard library (row count is checked with
pyarrow when available; otherwise the file size + SHA-256 check still applies).
"""
import argparse
import hashlib
import json
import os
import sys

CHUNK = 4 << 20

ASSETS = {
    "articles_full.parquet": {
        "bytes": 2543965417,
        "sha256": "5e60c3a04ef03b9ed4956262556203bb7d67b8b26e880d0b518ecd2489d5ddea",
        "rows": 2220249,
        "parts": ["articles_full.parquet.part0000", "articles_full.parquet.part0001", "articles_full.parquet.part0002"],
    },
    "raw_index.jsonl.gz": {
        "bytes": 95524976,
        "sha256": "7de0b61de0612d7001d4b0753b97d143ab3e6108593fc409c01e2edc5e9af29f",
        "rows": None,
        "parts": ["raw_index.jsonl.gz"],
    },
    "media_crawl_research_2026-11-22.dump": {
        "bytes": 3102724893,
        "sha256": "1655a2ee08f89e28c32ffd1ac8d4a4e998cafdeab792859298e55df0c6dc6982",
        "rows": None,
        "parts": ["media_crawl_research_2026-11-22.dump.part0000", "media_crawl_research_2026-11-22.dump.part0001"],
    },
    "media_crawl_2026-11-22.dump": {
        "bytes": 3524423864,
        "sha256": "63f73e16469e04b7e0340b746a2f1cc260f3696b747a802f37d10139b8c9bddf",
        "rows": None,
        "parts": ["media_crawl_2026-11-22.dump.part0000", "media_crawl_2026-11-22.dump.part0001"],
    },
}


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def check_file(path, meta):
    size = os.path.getsize(path)
    if size != meta["bytes"]:
        return False, f"size mismatch: got {size}, expected {meta['bytes']}"
    digest = sha256_of(path)
    if digest != meta["sha256"]:
        return False, f"sha256 mismatch: got {digest}, expected {meta['sha256']}"
    msg = f"size OK ({size} bytes), sha256 OK ({digest[:16]}...)"
    if meta.get("rows") is not None:
        try:
            import pyarrow.parquet as pq
            n = pq.ParquetFile(path).metadata.num_rows
            if n != meta["rows"]:
                return False, f"row count mismatch: got {n}, expected {meta['rows']}"
            msg += f", rows OK ({n})"
        except ImportError:
            msg += " [pyarrow not installed: row count not checked]"
    return True, msg


def main():
    ap = argparse.ArgumentParser(description="Restore and verify a Release asset from split parts")
    ap.add_argument("--asset", default="articles_full.parquet", choices=list(ASSETS), help="asset name (default: articles_full.parquet)")
    ap.add_argument("--parts-dir", default="release_parts", help="directory containing downloaded .part files")
    ap.add_argument("--out", default=None, help="output file path (default: asset name in current directory)")
    ap.add_argument("--verify-only", metavar="FILE", default=None, help="verify an existing restored file instead of restoring")
    args = ap.parse_args()
    meta = ASSETS[args.asset]

    if args.verify_only:
        path = args.verify_only
        if not os.path.exists(path):
            print(f"ERROR: not found: {path}", file=sys.stderr)
            sys.exit(1)
        ok, msg = check_file(path, meta)
        print(("OK: " if ok else "FAIL: ") + msg)
        sys.exit(0 if ok else 1)

    out = args.out or args.asset
    missing = [p for p in meta["parts"] if not os.path.exists(os.path.join(args.parts_dir, p))]
    if missing:
        print("ERROR: missing part file(s):", file=sys.stderr)
        for p in missing:
            print("  " + os.path.join(args.parts_dir, p), file=sys.stderr)
        print("\nDownload with:\n  gh release download v1.0-fulltext --repo daniu-star/mainstream-media-systemic-reform "
              f"--pattern '{args.asset}.part*' --dir {args.parts_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"restoring {args.asset} from {len(meta['parts'])} part(s) ...")
    with open(out, "wb") as w:
        for p in meta["parts"]:
            src = os.path.join(args.parts_dir, p)
            print(f"  + {p} ({os.path.getsize(src)} bytes)")
            with open(src, "rb") as r:
                while True:
                    b = r.read(CHUNK)
                    if not b:
                        break
                    w.write(b)

    ok, msg = check_file(out, meta)
    print(("OK: " if ok else "FAIL: ") + msg)
    if ok:
        print(f"restored -> {os.path.abspath(out)}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()