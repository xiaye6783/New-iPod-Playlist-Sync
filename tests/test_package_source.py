import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "package_source.py"
SPEC = importlib.util.spec_from_file_location("package_source", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
package_source = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package_source)
ignored = package_source.ignored
copy_release_artifacts = package_source.copy_release_artifacts


def test_source_archive_ignores_local_environments_and_release_outputs(tmp_path):
    excluded = (
        ".venv",
        ".venv-macos-stale",
        ".venv-x64-partial",
        "build",
        "dist",
        "outputs",
        ".home",
        "Pods",
    )

    for name in excluded:
        path = tmp_path / name
        path.mkdir()
        assert ignored(path), name


def test_source_archive_keeps_regular_source_directories(tmp_path):
    paths = (tmp_path / "src", tmp_path / "release")
    for path in paths:
        path.mkdir()
        assert not ignored(path)


def test_source_archive_ignores_built_zip_files(tmp_path):
    path = tmp_path / "release.zip"
    path.touch()

    assert ignored(path)


def test_full_source_archive_copies_current_platform_packages(tmp_path, monkeypatch):
    root = tmp_path / "root"
    target = tmp_path / "target"
    macos = root / "dist" / "iPod-Playlist-Sync-macOS-0.4.1-Universal.zip"
    windows = root / "release" / "iPod-Playlist-Sync-v0.4.1-windows-x64.zip"
    macos.parent.mkdir(parents=True)
    windows.parent.mkdir(parents=True)
    macos.write_bytes(b"macos")
    windows.write_bytes(b"windows")
    monkeypatch.setattr(package_source, "ROOT", root)

    assert copy_release_artifacts(target, "0.4.1") == 2
    assert (target / "dist" / macos.name).read_bytes() == b"macos"
    assert (target / "release" / windows.name).read_bytes() == b"windows"
