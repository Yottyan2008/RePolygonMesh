#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Yottyan2008
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the installable extension zip without needing Blender.

Usage::

    python tools/build_zip.py [--output-dir dist]

The result is ``dist/repolygonmesh-<version>.zip`` with ``blender_manifest.toml``
at the root of the archive, which is what
``blender --command extension build`` produces as well.
"""

from __future__ import annotations

import argparse
import fnmatch
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "repolygonmesh"

EXCLUDE_DIRS = {"__pycache__", ".git", ".pytest_cache"}
EXCLUDE_FILES = ("*.pyc", "*.pyo", "*.zip", ".DS_Store")


def collect_files(source: Path):
    for path in sorted(source.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(source)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if any(fnmatch.fnmatch(path.name, pat) for pat in EXCLUDE_FILES):
            continue
        yield path, rel


def build(output_dir: Path) -> Path:
    manifest_path = SOURCE / "blender_manifest.toml"
    with manifest_path.open("rb") as fh:
        manifest = tomllib.load(fh)
    for key in ("schema_version", "id", "version", "name", "type", "blender_version_min", "license"):
        if key not in manifest:
            raise SystemExit(f"blender_manifest.toml: missing required key {key!r}")
    output_dir.mkdir(parents=True, exist_ok=True)
    out = output_dir / f"{manifest['id']}-{manifest['version']}.zip"
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, rel in collect_files(SOURCE):
            zf.write(path, rel.as_posix())
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", default=str(ROOT / "dist"), help="directory for the zip (default: dist)")
    args = parser.parse_args(argv)
    out = build(Path(args.output_dir))
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
