import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "build_macos_release.py"
SPEC = importlib.util.spec_from_file_location("build_macos_release", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
build_macos_release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_macos_release)


def test_binary_macos_min_versions_reads_every_slice(monkeypatch: pytest.MonkeyPatch) -> None:
    output = """
file (architecture x86_64):
      cmd LC_BUILD_VERSION
 platform MACOS
    minos 10.15
file (architecture arm64):
      cmd LC_BUILD_VERSION
 platform MACOS
    minos 11.0
"""
    monkeypatch.setattr(
        build_macos_release.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=output),
    )

    assert build_macos_release._binary_macos_min_versions(Path("app"), {}) == [
        "10.15",
        "11.0",
    ]


def test_verify_bundle_deployment_target_rejects_newer_binary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    binary = tmp_path / "Contents" / "MacOS" / "app"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"binary")
    monkeypatch.setattr(build_macos_release, "_is_macho", lambda path: path == binary)
    monkeypatch.setattr(
        build_macos_release,
        "_binary_macos_min_versions",
        lambda path, env: ["11.0", "12.0"],
    )

    with pytest.raises(RuntimeError, match="newer than 11.0"):
        build_macos_release._verify_bundle_deployment_target(tmp_path, "11.0", {})


def test_verify_bundle_deployment_target_accepts_big_sur(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    binary = tmp_path / "Contents" / "MacOS" / "app"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"binary")
    monkeypatch.setattr(build_macos_release, "_is_macho", lambda path: path == binary)
    monkeypatch.setattr(
        build_macos_release,
        "_binary_macos_min_versions",
        lambda path, env: ["10.15", "11.0"],
    )

    build_macos_release._verify_bundle_deployment_target(tmp_path, "11.0", {})


def test_patch_flutter_lipo_verification(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    flutter = tmp_path / "flutter" / "bin" / "flutter"
    target = (
        tmp_path
        / "flutter"
        / "packages/flutter_tools/lib/src/build_system/targets/darwin.dart"
    )
    pubspec = tmp_path / "flutter" / "packages/flutter_tools/pubspec.yaml"
    flutter.parent.mkdir(parents=True)
    flutter.write_text("", encoding="utf-8")
    target.parent.mkdir(parents=True)
    pubspec.parent.mkdir(parents=True, exist_ok=True)
    pubspec.write_text("", encoding="utf-8")
    target.write_text(
        """    final ProcessResult verifyResult = await environment.processManager.run(<String>[
      'lipo',
      frameworkBinaryPath,
      '-verify_arch',
      ...archList,
    ]);

    if (verifyResult.exitCode != 0) {
""",
        encoding="utf-8",
    )
    commands: list[list[str]] = []
    monkeypatch.setattr(
        build_macos_release,
        "run",
        lambda command, env, cwd=build_macos_release.ROOT: commands.append(command),
    )

    assert build_macos_release._patch_flutter_lipo_verification(str(flutter), {})
    patched = target.read_text(encoding="utf-8")
    assert "for (final String arch in archList)" in patched
    assert "...archList" not in patched
    assert commands == [[str(flutter), "--version"]]
    assert not build_macos_release._patch_flutter_lipo_verification(str(flutter), {})
