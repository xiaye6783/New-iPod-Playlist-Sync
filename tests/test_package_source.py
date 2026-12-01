import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "package_source.py"
SPEC = importlib.util.spec_from_file_location("package_source", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
package_source = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package_source)
ignored = package_source.ignored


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
