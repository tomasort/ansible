#!/usr/bin/env python3
"""Install missing Obsidian community-plugin binaries from GitHub releases.

The vault's own git repo is the source of truth for which plugins exist: it
tracks .obsidian/plugins/<id>/manifest.json (id + version) but not main.js.
This script reads those manifests, resolves each id to its GitHub repo via the
official community registry, and downloads main.js (plus styles.css when the
release has it) into the plugin folder.

Adding a plugin in Obsidian + committing with obsidian-git is therefore enough
for every machine -- no per-plugin Ansible. Idempotent: a plugin that already
has main.js is skipped, so Obsidian's own updater owns upgrades.

usage: install_obsidian_plugins.py <vault-path> [--force]
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

REGISTRY = (
    "https://raw.githubusercontent.com/obsidianmd/obsidian-releases/"
    "master/community-plugins.json"
)
UA = {"User-Agent": "ansible-obsidian-plugin-installer"}


def fetch(url: str, method: str = "GET", timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, method=method, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def exists(url: str) -> bool:
    try:
        fetch(url, method="HEAD")
        return True
    except urllib.error.HTTPError:
        return False
    except Exception:
        return False


def release_bases(repo: str, version: str) -> list[str]:
    tags = [t for t in (version, f"v{version}") if t]
    bases = [f"https://github.com/{repo}/releases/download/{t}" for t in tags]
    bases.append(f"https://github.com/{repo}/releases/latest/download")
    return bases


def install(vault: Path, force: bool) -> int:
    plugins_dir = vault / ".obsidian" / "plugins"
    if not plugins_dir.is_dir():
        print(f"no plugins directory: {plugins_dir}")
        return 0

    try:
        registry = json.loads(fetch(REGISTRY))
    except Exception as exc:  # noqa: BLE001 - report and stop
        print(f"could not fetch community registry: {exc}")
        return 1
    repos = {r["id"]: r.get("repo") for r in registry if r.get("repo")}

    installed = skipped = missing = 0
    for manifest in sorted(plugins_dir.glob("*/manifest.json")):
        plugin_dir = manifest.parent
        plugin_id = plugin_dir.name
        if (plugin_dir / "main.js").exists() and not force:
            skipped += 1
            continue

        try:
            version = str(json.loads(manifest.read_text()).get("version", ""))
        except Exception:
            version = ""
        repo = repos.get(plugin_id)
        if not repo:
            print(f"  ! {plugin_id}: not in community registry, skipped")
            missing += 1
            continue

        for base in release_bases(repo, version):
            if not exists(f"{base}/main.js"):
                continue
            (plugin_dir / "main.js").write_bytes(fetch(f"{base}/main.js"))
            if not (plugin_dir / "styles.css").exists() and exists(
                f"{base}/styles.css"
            ):
                (plugin_dir / "styles.css").write_bytes(fetch(f"{base}/styles.css"))
            print(f"  + {plugin_id} {version}")
            installed += 1
            break
        else:
            print(f"  ! {plugin_id} {version}: no release asset found")
            missing += 1

    print(f"summary: installed={installed} skipped={skipped} missing={missing}")
    return 0


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__.strip().splitlines()[-1])
        return 2
    return install(Path(args[0]).expanduser(), force="--force" in argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
