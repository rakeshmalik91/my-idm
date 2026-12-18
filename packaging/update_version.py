"""Update __version__ in my_idm/__init__.py (and project version in pyproject.toml)
from a release date."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


def _update_init_py(file_path: Path, version: str) -> bool:
    content = file_path.read_text(encoding="utf-8")
    new_content = re.sub(
        r'^__version__\s*=\s*".*"',
        f'__version__ = "{version}"',
        content,
        flags=re.MULTILINE,
    )
    if new_content != content:
        file_path.write_text(new_content, encoding="utf-8")
        print(f"Updated {file_path} to version {version}")
        return True
    print(f"No change in {file_path}")
    return False


def _update_pyproject_toml(file_path: Path, version: str) -> bool:
    content = file_path.read_text(encoding="utf-8")
    new_content = re.sub(
        r'^version\s*=\s*".*"',
        f'version = "{version}"',
        content,
        flags=re.MULTILINE,
    )
    if new_content != content:
        file_path.write_text(new_content, encoding="utf-8")
        print(f"Updated {file_path} to version {version}")
        return True
    print(f"No change in {file_path}")
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="Release date, YYYY.MM.DD")
    parser.add_argument(
        "--init-file",
        default="my_idm/__init__.py",
        help="Path to __init__.py (default: my_idm/__init__.py)",
    )
    parser.add_argument(
        "--pyproject",
        default="pyproject.toml",
        help="Path to pyproject.toml (default: pyproject.toml)",
    )
    args = parser.parse_args(argv)

    parts = args.date.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        parser.error(f"--date must be YYYY.MM.DD, got {args.date!r}")

    version = args.date
    changed = False

    init_path = Path(args.init_file)
    if init_path.exists():
        if _update_init_py(init_path, version):
            changed = True
    else:
        print(f"Warning: {init_path} not found, skipping")

    pyproject_path = Path(args.pyproject)
    if pyproject_path.exists():
        if _update_pyproject_toml(pyproject_path, version):
            changed = True
    else:
        print(f"Warning: {pyproject_path} not found, skipping")

    if not changed:
        print("No files were updated.")

    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
