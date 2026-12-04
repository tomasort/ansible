#!/usr/bin/env python3
"""Install an AnkiWeb add-on (by numeric id) into an addons21 directory.

AnkiWeb serves the package at /shared/download/<id>?v=2.1&p=<int>, which
redirects to /svc/shared/download-addon/<id>?t=..&minpt=..&maxpt=..&bidx=..
Anki writes those redirect values plus the manifest name into meta.json; this
script does the same. Idempotent: skips ids that already have meta.json.

usage: install_anki_addons.py <addons21-dir> <addon-id> [--disabled]
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

URL = "https://ankiweb.net/shared/download/{id}?v=2.1&p=2166"
UA = {"User-Agent": "Mozilla/5.0"}


def query_int(query: dict[str, list[str]], key: str, default: int = 0) -> int:
    try:
        return int(query[key][0])
    except (KeyError, IndexError, ValueError):
        return default


def install(addons_dir: str, addon_id: str, disabled: bool) -> bool:
    dest = os.path.join(addons_dir, addon_id)
    meta_path = os.path.join(dest, "meta.json")
    if os.path.isfile(meta_path):
        print(f"skipped {addon_id} (already installed)")
        return False

    req = urllib.request.Request(URL.format(id=addon_id), headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = resp.read()
            final_url = resp.geturl()
            disposition = resp.headers.get("Content-Disposition", "")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print(f"unavailable {addon_id} (404 on AnkiWeb)")
            return False
        raise

    if not data.startswith(b"PK"):
        raise RuntimeError(f"download for {addon_id} is not a zip archive")

    query = urllib.parse.parse_qs(urllib.parse.urlparse(final_url).query)

    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        zf.extractall(dest)

    # Name: manifest.json if present, else the AnkiWeb download filename.
    name = addon_id
    manifest_path = os.path.join(dest, "manifest.json")
    if os.path.isfile(manifest_path):
        try:
            name = json.load(open(manifest_path, encoding="utf8")).get("name") or name
        except Exception:
            pass
    if name == addon_id:
        match = re.search(r'filename="?([^";]+)', disposition)
        if match:
            name = os.path.splitext(match.group(1))[0].replace("_", " ")

    meta = {
        "name": name,
        "mod": query_int(query, "t", int(time.time())),
        "min_point_version": query_int(query, "minpt"),
        "max_point_version": query_int(query, "maxpt"),
        "branch_index": query_int(query, "bidx"),
        "disabled": disabled,
    }
    with open(meta_path, "w", encoding="utf8") as fh:
        json.dump(meta, fh, indent=4)
    print(f"installed {addon_id} ({name})")
    return True


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__.strip().splitlines()[-1])
        return 2
    addons_dir, addon_id = argv[1], argv[2]
    os.makedirs(addons_dir, exist_ok=True)
    install(addons_dir, addon_id, "--disabled" in argv[3:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
