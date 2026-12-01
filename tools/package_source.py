"""Create a clean source archive without local builds, credentials, or caches."""

from __future__ import annotations

import argparse
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VERSION = "0.4.0"

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    ".build-cache",
    ".dart_tool",
    ".pytest_cache",
    ".ruff_cache",
    ".pycache-check",
    "__pycache__",
    "build",
    "dist",
    "outputs",
    ".home",
    "Pods",
    "ephemeral",
}
EXCLUDED_NAMES = {".DS_Store", ".flutter-plugins-dependencies"}
EXCLUDED_FILES = {
    ".ncm",
    ".qqmusic",
    ".kugou",
}


def ignored(path: Path) -> bool:
    if path.name in EXCLUDED_NAMES or path.name in EXCLUDED_FILES:
        return True
    if path.is_file() and path.suffix.lower() == ".zip":
        return True
    if path.is_dir() and path.name.startswith(".venv"):
        return True
    if path.is_dir() and path.name in EXCLUDED_DIRS:
        return True
    return False


def copy_clean(source: Path, target: Path) -> int:
    files = 0
    for item in source.iterdir():
        if ignored(item):
            continue
        dest = target / item.name
        if item.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            files += copy_clean(item, dest)
        elif item.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)
            files += 1
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="打包干净的 iPod-Playlist-Sync 源码")
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    folder = args.output / f"iPod-Playlist-Sync-Source-{args.version}"
    archive = args.output / f"{folder.name}.zip"
    if folder.exists():
        shutil.rmtree(folder)
    archive.unlink(missing_ok=True)

    folder.mkdir()
    files = copy_clean(ROOT, folder)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for item in sorted(folder.rglob("*")):
            if item.is_file():
                zf.write(item, item.relative_to(args.output))

    # Fail closed if a user profile or generated build directory slipped in.
    bad_fragments = (
        "/.ncm/",
        "/.qqmusic/",
        "/.kugou/",
        "/.venv",
        "/build/",
        "/dist/",
        "/outputs/",
        "/.home/",
    )
    names = zipfile.ZipFile(archive).namelist()
    bad = [name for name in names if any(fragment in f"/{name}" for fragment in bad_fragments)]
    if bad:
        raise SystemExit(f"源码包包含被禁止的路径：{bad[:3]}")

    print(f"源码目录：{folder}")
    print(f"源码 ZIP：{archive}")
    print(f"文件数：{files}，大小：{archive.stat().st_size / 1024 / 1024:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
