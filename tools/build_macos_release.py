"""Build a macOS app with embedded Python and the bundled NetEase API.

Run with Python 3.11+ on macOS, with Flutter and Xcode available on PATH.
The default build targets the current Mac's architecture.
"""

from __future__ import annotations

import argparse
import ast
import base64
import email.parser
import gzip
import hashlib
import http.client
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
CACHE = ROOT / ".build-cache"
PYTHON_VERSION = "3.13"
NUMPY_VERSION = "2.2.6"
# Node 20.19.5 is the newest tested LTS line whose official macOS binaries
# retain a Big Sur arm64 deployment target (and 10.15 for Intel).
NODE_VERSION = "20.19.5"
API_VERSION = "4.41.1"
API_INTEGRITY = "0QDKtLrSLfz4iP2M57nQTqRQuJkzJV2AUOjHSCSBgqOFQEoGkw4zSue8bbfkzz/lFRLvnIr9SjsrPj95BThxUQ=="
FFMPEG_VERSION = "7.1.3"
FFMPEG_SHA256 = "f0bf043299db9e3caacb435a712fc541fbb07df613c4b893e8b77e67baf3adbe"
LAME_VERSION = "3.100"
LAME_SHA256 = "ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e"
MACOS_DEPLOYMENT_TARGET = "11.0"
PRODUCT = "iPod Playlist Sync.app"
DIST = ROOT / "dist"
MACHO_MAGICS = {
    b"\xcf\xfa\xed\xfe",
    b"\xce\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
    b"\xbe\xba\xfe\xca",
}


def _python_at_least_311(executable: str) -> bool:
    try:
        result = subprocess.run(
            [executable, "-c", "import sys; print(sys.version_info[:2])"],
            capture_output=True,
            text=True,
            check=True,
        )
        major, minor = ast.literal_eval(result.stdout.strip())
        return (major, minor) >= (3, 11)
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError):
        return False


def run(cmd: list[str], env: dict[str, str], cwd: Path = ROOT) -> None:
    print("  $ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


def _prepare_compatible_macos_sdk(env: dict[str, str]) -> Path:
    sdk_path = Path(
        subprocess.run(
            ["xcrun", "--sdk", "macosx", "--show-sdk-path"],
            capture_output=True,
            text=True,
            check=True,
            env=env,
        ).stdout.strip()
    ).resolve()
    settings_path = sdk_path / "SDKSettings.plist"
    with settings_path.open("rb") as stream:
        settings = plistlib.load(stream)
    target = settings["SupportedTargets"]["macosx"]
    if tuple(map(int, target["MinimumDeploymentTarget"].split("."))) <= tuple(
        map(int, MACOS_DEPLOYMENT_TARGET.split("."))
    ):
        return sdk_path

    sdk_version = settings.get("Version", "unknown")
    compatible_sdk = CACHE / f"MacOSX{sdk_version}-min-{MACOS_DEPLOYMENT_TARGET}.sdk"
    if not compatible_sdk.is_dir():
        print(
            f"  Preparing local macOS {MACOS_DEPLOYMENT_TARGET} SDK metadata from {sdk_path}",
            flush=True,
        )
        run(["ditto", str(sdk_path), str(compatible_sdk)], env)

    for filename in ("SDKSettings.plist", "SDKSettings.json"):
        destination = compatible_sdk / filename
        if filename.endswith(".plist"):
            with destination.open("rb") as stream:
                data = plistlib.load(stream)
        else:
            data = json.loads(destination.read_text(encoding="utf-8"))
        macos = data["SupportedTargets"]["macosx"]
        macos["MinimumDeploymentTarget"] = MACOS_DEPLOYMENT_TARGET
        valid_targets = macos.get("ValidDeploymentTargets", [])
        macos["ValidDeploymentTargets"] = [
            MACOS_DEPLOYMENT_TARGET,
            *(value for value in valid_targets if value != MACOS_DEPLOYMENT_TARGET),
        ]
        if filename.endswith(".plist"):
            with destination.open("wb") as stream:
                plistlib.dump(data, stream)
        else:
            destination.write_text(
                json.dumps(data, ensure_ascii=True, separators=(",", ":")),
                encoding="utf-8",
            )
    return compatible_sdk


def _patch_flutter_lipo_verification(flutter: str, env: dict[str, str]) -> bool:
    """Make Flutter 3.35 compatible with Xcode's single-arch lipo check."""
    flutter_path = Path(flutter).resolve()
    flutter_root = flutter_path.parent.parent
    target = (
        flutter_root
        / "packages"
        / "flutter_tools"
        / "lib"
        / "src"
        / "build_system"
        / "targets"
        / "darwin.dart"
    )
    if not target.is_file():
        return False

    source = target.read_text(encoding="utf-8")
    old = """    final ProcessResult verifyResult = await environment.processManager.run(<String>[
      'lipo',
      frameworkBinaryPath,
      '-verify_arch',
      ...archList,
    ]);

    if (verifyResult.exitCode != 0) {
"""
    new = """    var missingArchitecture = false;
    for (final String arch in archList) {
      final ProcessResult verifyResult = await environment.processManager.run(<String>[
        'lipo',
        frameworkBinaryPath,
        '-verify_arch',
        arch,
      ]);
      if (verifyResult.exitCode != 0) {
        missingArchitecture = true;
        break;
      }
    }

    if (missingArchitecture) {
"""
    if old not in source:
        return False

    print("  Patching Flutter lipo verification for current Xcode", flush=True)
    target.write_text(source.replace(old, new, 1), encoding="utf-8")
    # Flutter rebuilds flutter_tools.snapshot when this package timestamp changes.
    pubspec = flutter_root / "packages" / "flutter_tools" / "pubspec.yaml"
    pubspec.touch()
    run([flutter, "--version"], env)
    return True


def download(url: str, target: Path) -> None:
    if target.is_file():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".download")
    # npm may return HTTP content-encoding gzip.  The integrity value is for the
    # published tarball bytes, so request the unencoded response explicitly.
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "ipod-macos-builder",
            "Accept-Encoding": "identity",
        },
    )
    for attempt in range(1, 4):
        print(f"  Downloading {url} (attempt {attempt}/3)", flush=True)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = response.read()
                if response.headers.get("Content-Encoding", "").lower() == "gzip":
                    payload = gzip.decompress(payload)
                temporary.write_bytes(payload)
            temporary.replace(target)
            return
        except (OSError, EOFError, http.client.IncompleteRead):
            temporary.unlink(missing_ok=True)
            if attempt == 3:
                raise


def _validate_tar_members(bundle: tarfile.TarFile, target: Path) -> None:
    """Backport the path checks from Python 3.12's tar data filter."""
    target_root = target.resolve()
    symlink_paths: set[PurePosixPath] = set()
    members = bundle.getmembers()

    for member in members:
        member_path = PurePosixPath(member.name)
        if member_path.is_absolute() or ".." in member_path.parts:
            raise RuntimeError(f"Unsafe path in archive: {member.name}")
        if member.ischr() or member.isblk() or member.isfifo():
            raise RuntimeError(f"Unsupported special file in archive: {member.name}")
        if any(parent in symlink_paths for parent in member_path.parents):
            raise RuntimeError(f"Archive path traverses a symlink: {member.name}")

        destination = (target_root / Path(*member_path.parts)).resolve()
        if os.path.commonpath((target_root, destination)) != str(target_root):
            raise RuntimeError(f"Unsafe path in archive: {member.name}")

        if member.issym() or member.islnk():
            link_path = PurePosixPath(member.linkname)
            if link_path.is_absolute():
                raise RuntimeError(f"Unsafe link in archive: {member.name}")
            link_base = member_path.parent if member.issym() else PurePosixPath()
            link_parts = (link_base / link_path).parts
            depth = 0
            for part in link_parts:
                if part == "..":
                    depth -= 1
                elif part not in ("", "."):
                    depth += 1
                if depth < 0:
                    raise RuntimeError(f"Unsafe link in archive: {member.name}")
            if member.issym():
                symlink_paths.add(member_path)


def extract(archive: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as bundle:
        try:
            bundle.extractall(target, filter="data")
        except TypeError:
            _validate_tar_members(bundle, target)
            bundle.extractall(target)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checked_download(url: str, target: Path, expected: str) -> None:
    download(url, target)
    if sha256(target) != expected:
        target.unlink(missing_ok=True)
        raise RuntimeError(f"Checksum mismatch for {target.name}; download it again.")


def _download_pillow_intel_wheel(version: str, target_dir: Path) -> Path:
    metadata_url = f"https://pypi.org/pypi/pillow/{version}/json"
    request = urllib.request.Request(
        metadata_url, headers={"User-Agent": "ipod-macos-builder"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        metadata = json.load(response)
    candidates = [
        item
        for item in metadata.get("urls", [])
        if item.get("packagetype") == "bdist_wheel"
        and item.get("filename", "").startswith(f"pillow-{version}-cp313-cp313-")
        and item.get("filename", "").endswith("_x86_64.whl")
        and "-macosx_" in item.get("filename", "")
    ]
    if len(candidates) != 1:
        raise RuntimeError(
            f"Expected one Pillow {version} CPython 3.13 Intel macOS wheel, "
            f"found {len(candidates)}."
        )
    candidate = candidates[0]
    target = target_dir / candidate["filename"]
    checked_download(candidate["url"], target, candidate["digests"]["sha256"])
    return target


def _download_numpy_wheel(arch: str, target_dir: Path) -> Path:
    platform_suffix = {
        "arm64": "macosx_11_0_arm64.whl",
        "x86_64": "macosx_10_13_x86_64.whl",
    }[arch]
    metadata_url = f"https://pypi.org/pypi/numpy/{NUMPY_VERSION}/json"
    request = urllib.request.Request(
        metadata_url, headers={"User-Agent": "ipod-macos-builder"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        metadata = json.load(response)
    candidates = [
        item
        for item in metadata.get("urls", [])
        if item.get("packagetype") == "bdist_wheel"
        and item.get("filename", "").startswith(
            f"numpy-{NUMPY_VERSION}-cp313-cp313-"
        )
        and item.get("filename", "").endswith(platform_suffix)
    ]
    if len(candidates) != 1:
        raise RuntimeError(
            f"Expected one NumPy {NUMPY_VERSION} CPython 3.13 {arch} wheel, "
            f"found {len(candidates)}."
        )
    candidate = candidates[0]
    target = target_dir / candidate["filename"]
    checked_download(candidate["url"], target, candidate["digests"]["sha256"])
    return target


def extract_source(archive: Path, target: Path, top_level: str) -> None:
    if target.is_dir():
        return
    staging = target.with_name(target.name + "-extracting")
    shutil.rmtree(staging, ignore_errors=True)
    extract(archive, staging)
    extracted = staging / top_level
    if not extracted.is_dir():
        raise RuntimeError(f"Unexpected source archive layout: {archive}")
    extracted.replace(target)
    shutil.rmtree(staging, ignore_errors=True)


def _binary_arches(path: Path, env: dict[str, str]) -> set[str]:
    result = subprocess.run(
        ["lipo", "-archs", str(path)], env=env, check=True,
        capture_output=True, text=True,
    )
    return set(result.stdout.split())


def _version_tuple(value: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in value.split("."))
    except ValueError as exc:
        raise RuntimeError(f"Invalid macOS deployment version: {value}") from exc


def _binary_macos_min_versions(path: Path, env: dict[str, str]) -> list[str]:
    result = subprocess.run(
        ["xcrun", "vtool", "-show-build", str(path)],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    versions = [
        line.split()[1]
        for line in result.stdout.splitlines()
        if line.strip().startswith("minos ")
    ]
    if not versions:
        raise RuntimeError(f"No macOS deployment target found in {path}.")
    return versions


def _is_macho(path: Path) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    with path.open("rb") as stream:
        return stream.read(4) in MACHO_MAGICS


def _pillow_version(site_packages: Path) -> str:
    metadata_files = sorted(site_packages.glob("pillow-*.dist-info/METADATA"))
    if len(metadata_files) != 1:
        raise RuntimeError(
            "Expected exactly one Pillow metadata file in the embedded Python bundle."
        )
    metadata = email.parser.Parser().parsestr(metadata_files[0].read_text(errors="strict"))
    version = (metadata.get("Version") or "").strip()
    if not version:
        raise RuntimeError("The embedded Pillow metadata does not contain a version.")
    return version


def _merge_python_private_dylibs(bundle: Path, env: dict[str, str]) -> None:
    site_packages = (
        bundle
        / "Contents/Resources/python.bundle/Contents/Resources/site-packages"
    )
    private_dylibs = site_packages / "PIL" / ".dylibs"
    targets = sorted(private_dylibs.glob("*.dylib"))
    if not targets:
        raise RuntimeError("No embedded Pillow private libraries were found.")

    version = _pillow_version(site_packages)
    wheel_cache = CACHE / "pillow-wheels" / version
    wheel_cache.mkdir(parents=True, exist_ok=True)
    wheels = sorted(wheel_cache.glob(f"pillow-{version}-cp313-*-macosx_*_x86_64.whl"))
    if not wheels:
        wheels = [_download_pillow_intel_wheel(version, wheel_cache)]
    if len(wheels) != 1:
        raise RuntimeError(f"Expected one Pillow {version} Intel wheel, found {len(wheels)}.")

    extracted = wheel_cache / "x86_64"
    marker = extracted / ".complete"
    if not marker.is_file():
        shutil.rmtree(extracted, ignore_errors=True)
        extracted.mkdir(parents=True)
        with zipfile.ZipFile(wheels[0]) as archive:
            archive.extractall(extracted)
        marker.touch()

    for target in targets:
        intel = extracted / "PIL" / ".dylibs" / target.name
        alias: Path | None = None
        if not intel.is_file() and target.name == "libz.1.3.1.zlib-ng.dylib":
            # Pillow's ARM wheel uses zlib-ng while its Intel wheel uses zlib.
            # Both filenames must exist because each _imaging slice retains its
            # architecture-specific loader path after Serious Python merges it.
            intel = extracted / "PIL" / ".dylibs" / "libz.1.3.1.dylib"
            alias = private_dylibs / intel.name
        if not intel.is_file():
            raise RuntimeError(f"Pillow Intel wheel is missing {target.name}.")
        target_arches = _binary_arches(target, env)
        if target_arches == {"arm64", "x86_64"}:
            continue
        if target_arches != {"arm64"}:
            raise RuntimeError(f"Unexpected architecture for {target}: {target_arches}")
        intel_arches = _binary_arches(intel, env)
        if intel_arches != {"x86_64"}:
            raise RuntimeError(f"Unexpected architecture for {intel}: {intel_arches}")
        merged = target.with_suffix(target.suffix + ".universal")
        run(["lipo", "-create", str(target), str(intel), "-output", str(merged)], env)
        merged.replace(target)
        if _binary_arches(target, env) != {"arm64", "x86_64"}:
            raise RuntimeError(f"Pillow library merge failed for {target.name}.")
        if alias is not None:
            shutil.copy2(target, alias)


def _extract_numpy_wheel(arch: str) -> Path:
    wheel_cache = CACHE / "numpy-wheels" / NUMPY_VERSION
    wheel_cache.mkdir(parents=True, exist_ok=True)
    platform_suffix = {
        "arm64": "macosx_11_0_arm64.whl",
        "x86_64": "macosx_10_13_x86_64.whl",
    }[arch]
    wheels = sorted(
        wheel_cache.glob(
            f"numpy-{NUMPY_VERSION}-cp313-cp313-{platform_suffix}"
        )
    )
    if not wheels:
        wheels = [_download_numpy_wheel(arch, wheel_cache)]
    if len(wheels) != 1:
        raise RuntimeError(
            f"Expected one NumPy {NUMPY_VERSION} {arch} wheel, found {len(wheels)}."
        )

    extracted = wheel_cache / arch
    marker = extracted / ".complete"
    if not marker.is_file() or marker.read_text().strip() != sha256(wheels[0]):
        shutil.rmtree(extracted, ignore_errors=True)
        extracted.mkdir(parents=True)
        with zipfile.ZipFile(wheels[0]) as archive:
            archive.extractall(extracted)
        marker.write_text(sha256(wheels[0]) + "\n")
    return extracted


def _install_compatible_numpy(
    site_packages: Path, arch: str, env: dict[str, str]
) -> None:
    slices = [arch] if arch != "universal" else ["arm64", "x86_64"]
    extracted = {item: _extract_numpy_wheel(item) for item in slices}
    base_arch = slices[0]

    for existing in site_packages.glob("numpy*"):
        if existing.is_dir() and not existing.is_symlink():
            shutil.rmtree(existing)
        else:
            existing.unlink(missing_ok=True)
    shutil.copytree(extracted[base_arch] / "numpy", site_packages / "numpy")
    shutil.copytree(
        extracted[base_arch] / f"numpy-{NUMPY_VERSION}.dist-info",
        site_packages / f"numpy-{NUMPY_VERSION}.dist-info",
    )

    native_files = sorted(
        item
        for item in (site_packages / "numpy").rglob("*")
        if _is_macho(item)
    )
    if not native_files:
        raise RuntimeError("The compatible NumPy wheel contains no Mach-O files.")

    for target in native_files:
        relative = target.relative_to(site_packages)
        if arch == "universal":
            intel = extracted["x86_64"] / relative
            if not intel.is_file() or not _is_macho(intel):
                raise RuntimeError(f"NumPy Intel wheel is missing {relative}.")
            merged = target.with_suffix(target.suffix + ".universal")
            run(
                ["lipo", "-create", str(target), str(intel), "-output", str(merged)],
                env,
            )
            merged.replace(target)
        expected = set(slices)
        actual = _binary_arches(target, env)
        if actual != expected:
            raise RuntimeError(
                f"NumPy architecture verification failed for {relative}: "
                f"expected {sorted(expected)}, found {sorted(actual)}."
            )
        too_new = [
            version
            for version in _binary_macos_min_versions(target, env)
            if _version_tuple(version) > _version_tuple(MACOS_DEPLOYMENT_TARGET)
        ]
        if too_new:
            raise RuntimeError(
                f"NumPy file {relative} requires macOS {', '.join(too_new)}."
            )
    print(
        f"  Installed NumPy {NUMPY_VERSION} for {' '.join(slices)} "
        f"({len(native_files)} Mach-O files).",
        flush=True,
    )


def _restage_serious_python_darwin(site_packages: Path, env: dict[str, str]) -> str:
    plugin_dir = site_packages / ".pod"
    if not plugin_dir.is_dir():
        package_config = APP / ".dart_tool" / "package_config.json"
        config = json.loads(package_config.read_text(encoding="utf-8"))
        package = next(
            (
                item
                for item in config.get("packages", [])
                if item.get("name") == "serious_python_darwin"
            ),
            None,
        )
        if package is None:
            raise RuntimeError(
                "serious_python_darwin is missing from Dart package config."
            )
        root_uri = package.get("rootUri", "")
        if root_uri.startswith("file:"):
            plugin_root = Path(urllib.request.url2pathname(
                urllib.parse.urlparse(root_uri).path
            ))
        else:
            plugin_root = (package_config.parent / root_uri).resolve()
        plugin_dir = plugin_root / "darwin"
    script = plugin_dir / "prepare_spm.sh"
    if not script.is_file():
        raise RuntimeError(
            "Could not locate the Serious Python Darwin staging script."
        )
    print("  Restaging Serious Python resources after NumPy replacement.", flush=True)
    result = subprocess.run(
        ["/bin/sh", str(script), "macos"],
        cwd=plugin_dir.resolve(),
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("Serious Python Darwin staging did not return a cache key.")
    key = lines[-1]
    (APP / "build" / ".serious_python_spm_key").write_text(key + "\n")
    return key


def _verify_bundle_architectures(
    bundle: Path, expected: set[str], env: dict[str, str]
) -> None:
    checked = 0
    invalid: list[str] = []
    for item in sorted(bundle.rglob("*")):
        if not _is_macho(item):
            continue
        checked += 1
        arches = _binary_arches(item, env)
        if arches != expected:
            invalid.append(f"{item.relative_to(bundle)} ({' '.join(sorted(arches))})")
    if checked == 0:
        raise RuntimeError("No Mach-O files were found in the application bundle.")
    if invalid:
        details = "\n  ".join(invalid[:30])
        suffix = f"\n  ... and {len(invalid) - 30} more" if len(invalid) > 30 else ""
        raise RuntimeError(
            f"Application bundle contains {len(invalid)} files with unexpected architectures; "
            f"expected {' '.join(sorted(expected))}:\n  {details}{suffix}"
        )
    print(
        f"  Verified {checked} Mach-O files for {' '.join(sorted(expected))}.",
        flush=True,
    )


def _verify_bundle_deployment_target(
    bundle: Path, maximum: str, env: dict[str, str]
) -> None:
    checked = 0
    maximum_tuple = _version_tuple(maximum)
    invalid: list[str] = []
    for item in sorted(bundle.rglob("*")):
        if not _is_macho(item):
            continue
        checked += 1
        versions = _binary_macos_min_versions(item, env)
        too_new = sorted(
            {version for version in versions if _version_tuple(version) > maximum_tuple},
            key=_version_tuple,
        )
        if too_new:
            invalid.append(
                f"{item.relative_to(bundle)} ({', '.join(too_new)})"
            )
    if checked == 0:
        raise RuntimeError("No Mach-O files were found in the application bundle.")
    if invalid:
        details = "\n  ".join(invalid[:30])
        suffix = f"\n  ... and {len(invalid) - 30} more" if len(invalid) > 30 else ""
        raise RuntimeError(
            f"Application bundle contains {len(invalid)} files requiring a macOS "
            f"version newer than {maximum}:\n  {details}{suffix}"
        )
    print(
        f"  Verified {checked} Mach-O files support macOS {maximum} or earlier.",
        flush=True,
    )


def _verify_system_dependencies(path: Path, env: dict[str, str]) -> None:
    result = subprocess.run(
        ["otool", "-L", str(path)], env=env, check=True,
        capture_output=True, text=True,
    )
    dependencies = [
        line.strip().rsplit(" (", 1)[0]
        for line in result.stdout.splitlines()
        if line.startswith("\t")
    ]
    invalid = [item for item in dependencies if not item.startswith(("/System/Library/", "/usr/lib/"))]
    if invalid:
        raise RuntimeError(f"FFmpeg contains non-system dynamic dependencies: {', '.join(invalid)}")


def _prepare_media_sources() -> tuple[Path, Path, Path, Path]:
    source_cache = CACHE / "ffmpeg-source"
    ffmpeg_archive = source_cache / f"ffmpeg-{FFMPEG_VERSION}.tar.xz"
    lame_archive = source_cache / f"lame-{LAME_VERSION}.tar.gz"
    checked_download(
        f"https://ffmpeg.org/releases/{ffmpeg_archive.name}", ffmpeg_archive, FFMPEG_SHA256,
    )
    checked_download(
        f"https://downloads.sourceforge.net/project/lame/lame/{LAME_VERSION}/{lame_archive.name}",
        lame_archive,
        LAME_SHA256,
    )
    ffmpeg_source = source_cache / "ffmpeg-src"
    lame_source = source_cache / "lame-src"
    extract_source(ffmpeg_archive, ffmpeg_source, f"ffmpeg-{FFMPEG_VERSION}")
    extract_source(lame_archive, lame_source, f"lame-{LAME_VERSION}")
    return ffmpeg_archive, lame_archive, ffmpeg_source, lame_source


def _build_ffmpeg_slice(
    arch: str, ffmpeg_source: Path, lame_source: Path, env: dict[str, str]
) -> Path:
    # Deployment target is part of the cache identity. Reusing a binary built
    # for a newer target would make Info.plist claim support the bundle lacks.
    build_root = CACHE / "ffmpeg-build" / f"macos-{MACOS_DEPLOYMENT_TARGET}" / arch
    lame_build = build_root / "lame"
    lame_install = lame_build / "install"
    lame_library = lame_install / "lib" / "libmp3lame.a"
    if not lame_library.is_file() or _binary_arches(lame_library, env) != {arch}:
        shutil.rmtree(lame_build, ignore_errors=True)
        lame_build.mkdir(parents=True)
        host = "arm-apple-darwin" if arch == "arm64" else "x86_64-apple-darwin"
        flags = f"-arch {arch} -mmacosx-version-min={MACOS_DEPLOYMENT_TARGET}"
        run([
            str(lame_source / "configure"), f"--prefix={lame_install}", f"--host={host}",
            "--disable-shared", "--enable-static", "--disable-frontend",
            f"CFLAGS={flags} -O2", f"LDFLAGS={flags}",
        ], env, lame_build)
        run(["make", f"-j{os.cpu_count() or 4}"], env, lame_build)
        run(["make", "install"], env, lame_build)

    ffmpeg_build = build_root / "ffmpeg"
    ffmpeg_install = ffmpeg_build / "install"
    binary = ffmpeg_install / "bin" / "ffmpeg"
    config = ffmpeg_build / "ffbuild" / "config.mak"
    reusable = binary.is_file() and config.is_file() and "--disable-sdl2" in config.read_text(errors="replace")
    if not reusable or _binary_arches(binary, env) != {arch}:
        shutil.rmtree(ffmpeg_build, ignore_errors=True)
        ffmpeg_build.mkdir(parents=True)
        compile_flags = (
            f"-arch {arch} -mmacosx-version-min={MACOS_DEPLOYMENT_TARGET} "
            f"-I{lame_install / 'include'}"
        )
        link_flags = (
            f"-arch {arch} -mmacosx-version-min={MACOS_DEPLOYMENT_TARGET} "
            f"-L{lame_install / 'lib'}"
        )
        configure = [
            str(ffmpeg_source / "configure"), f"--prefix={ffmpeg_install}",
            "--target-os=darwin", f"--arch={arch}", "--cc=clang",
            f"--extra-cflags={compile_flags}", f"--extra-ldflags={link_flags}",
            "--extra-libs=-lmp3lame", "--enable-libmp3lame", "--disable-sdl2",
            "--disable-shared", "--enable-static", "--disable-debug", "--disable-doc",
            "--disable-ffplay", "--disable-ffprobe",
        ]
        if arch == "x86_64":
            # NASM is not part of Xcode. The C fallback preserves compatibility.
            configure.append("--disable-x86asm")
        run(configure, env, ffmpeg_build)
        run(["make", f"-j{os.cpu_count() or 4}"], env, ffmpeg_build)
        run(["make", "install"], env, ffmpeg_build)
    _verify_system_dependencies(binary, env)
    buildconf = subprocess.run(
        [str(binary), "-hide_banner", "-buildconf"], env=env, check=True,
        capture_output=True, text=True,
    ).stdout
    if any(flag in buildconf for flag in ("--enable-gpl", "--enable-version3", "--enable-nonfree")):
        raise RuntimeError("FFmpeg was built with a distribution-incompatible license mode.")
    return binary


def bundle_ffmpeg(arch: str, resources: Path, env: dict[str, str]) -> None:
    ffmpeg_archive, lame_archive, ffmpeg_source, lame_source = _prepare_media_sources()
    slices = [arch] if arch != "universal" else ["arm64", "x86_64"]
    binaries = [_build_ffmpeg_slice(item, ffmpeg_source, lame_source, env) for item in slices]
    destination = resources / "bin" / "ffmpeg"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if arch == "universal":
        run(["lipo", "-create", *(str(item) for item in binaries), "-output", str(destination)], env)
    else:
        shutil.copy2(binaries[0], destination)
    if _binary_arches(destination, env) != set(slices):
        raise RuntimeError("Bundled FFmpeg architecture verification failed.")
    _verify_system_dependencies(destination, env)

    licenses = resources / "licenses"
    sources = resources / "sources"
    licenses.mkdir(parents=True, exist_ok=True)
    sources.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ffmpeg_source / "COPYING.LGPLv2.1", licenses / "FFMPEG-LGPL-2.1.txt")
    shutil.copy2(ffmpeg_source / "LICENSE.md", licenses / "FFMPEG-LICENSE.md")
    shutil.copy2(lame_source / "COPYING", licenses / "LAME-LGPL.txt")
    shutil.copy2(lame_source / "LICENSE", licenses / "LAME-LICENSE.txt")
    shutil.copy2(ffmpeg_archive, sources / ffmpeg_archive.name)
    shutil.copy2(lame_archive, sources / lame_archive.name)


def bundle_node(arch: str, env: dict[str, str]) -> Path:
    node_arch = "arm64" if arch == "arm64" else "x64"
    node_name = f"node-v{NODE_VERSION}-darwin-{node_arch}"
    archive = CACHE / f"{node_name}.tar.gz"
    sums = CACHE / f"node-v{NODE_VERSION}-SHASUMS256.txt"
    base_url = f"https://nodejs.org/dist/v{NODE_VERSION}"
    download(f"{base_url}/SHASUMS256.txt", sums)
    download(f"{base_url}/{archive.name}", archive)
    expected = next(line.split()[0] for line in sums.read_text().splitlines() if line.split()[-1] == archive.name)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        archive.unlink()
        raise RuntimeError("Node.js archive checksum mismatch; run the build again to download it afresh.")
    node_root = CACHE / node_name
    if not (node_root / "bin" / "npm").is_file():
        extract(archive, CACHE)

    api_root = CACHE / f"api-enhanced-{API_VERSION}"
    api_archive = CACHE / f"api-enhanced-{API_VERSION}.tgz"
    download(f"https://registry.npmjs.org/@neteasecloudmusicapienhanced/api/-/api-{API_VERSION}.tgz", api_archive)
    digest = base64.b64encode(hashlib.sha512(api_archive.read_bytes()).digest()).decode()
    if digest != API_INTEGRITY:
        api_archive.unlink()
        raise RuntimeError("NetEase API archive checksum mismatch.")
    if not (api_root / "package" / "package.json").is_file():
        extract(api_archive, api_root)
    api = api_root / "package"
    node_env = dict(env, PATH=str(node_root / "bin") + os.pathsep + env.get("PATH", ""))
    node_env["npm_config_cache"] = str(CACHE / "npm")
    if (api / "package-lock.json").is_file():
        install = "ci"
    else:
        install = "install"
    run([str(node_root / "bin" / "npm"), install, "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"], node_env, api)

    output = APP / "build" / ("node_api" if arch == "universal" else f"node_api-{arch}")
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    node_binary = output / "node"
    if arch == "universal":
        arm_root = bundle_node("arm64", env)
        x64_root = bundle_node("x86_64", env)
        run(["lipo", "-create", str(arm_root / "node"), str(x64_root / "node"),
             "-output", str(node_binary)], env)
    else:
        shutil.copy2(node_root / "bin" / "node", node_binary)
    shutil.copy2(node_root / "LICENSE", output / "NODE-LICENSE")
    shutil.copy2(APP / "node" / "launcher.js", output / "launcher.js")
    from bundle_node_api import copy_api

    copy_api(api, output / "api")
    manifest = {
        "node": NODE_VERSION,
        "api": API_VERSION,
        "architecture": arch,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return output


def sign_bundle(bundle: Path, env: dict[str, str]) -> None:
    # File Provider metadata can be restored under Documents during signing.
    # Sign a clean copy in /tmp, then publish that exact verified bundle.
    staging = Path(tempfile.mkdtemp(prefix="ipod-playlist-sign-"))
    clean_bundle = staging / PRODUCT
    run(["ditto", "--norsrc", str(bundle), str(clean_bundle)], env)
    signed_bundle = clean_bundle
    for signature in signed_bundle.rglob("_CodeSignature"):
        if signature.is_dir():
            shutil.rmtree(signature)
    run(["xattr", "-cr", str(signed_bundle)], env)
    # Framework directories can retain FinderInfo through symlinked bundles.
    # Remove the two metadata classes that codesign explicitly rejects.
    for path in (signed_bundle, *signed_bundle.rglob("*")):
        for attribute in ("com.apple.FinderInfo", "com.apple.ResourceFork"):
            subprocess.run(["xattr", "-d", attribute, str(path)],
                           env=env, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=False)
    # Python extension modules are Mach-O files inside a resources bundle.
    # Sign them before the enclosing app, after all resources have been copied.
    for item in sorted(signed_bundle.rglob("*")):
        if not item.is_file() or item.is_symlink():
            continue
        with item.open("rb") as stream:
            magic = stream.read(4)
        if magic in MACHO_MAGICS:
            subprocess.run(["codesign", "--force", "--sign", "-", str(item)], env=env, check=True, capture_output=True)
    run(["codesign", "--force", "--deep", "--sign", "-", "--entitlements", str(APP / "macos" / "Runner" / "Release.entitlements"), str(signed_bundle)], env)
    run(["codesign", "--verify", "--deep", "--strict", str(signed_bundle)], env)
    shutil.rmtree(bundle)
    signed_bundle.replace(bundle)
    shutil.rmtree(staging)


def package_zip(bundle: Path, arch: str, env: dict[str, str]) -> Path:
    """Create a Finder-compatible archive containing the complete app bundle."""
    DIST.mkdir(parents=True, exist_ok=True)
    archive = DIST / f"iPod-Playlist-Sync-macOS-{arch.capitalize()}.zip"
    staging = Path(tempfile.mkdtemp(prefix="ipod-playlist-zip-"))
    clean_bundle = staging / PRODUCT
    try:
        # Documents/File Provider can restore metadata on the build directory
        # after signing. Archive a fresh clean copy so Finder never puts
        # resource forks into the signed release bundle.
        run(["ditto", "--norsrc", str(bundle), str(clean_bundle)], env)
        run(["xattr", "-cr", str(clean_bundle)], env)
        for item in (clean_bundle, *clean_bundle.rglob("*")):
            for attribute in (
                "com.apple.FinderInfo",
                "com.apple.ResourceFork",
                "com.apple.provenance",
                "com.apple.macl",
                "com.apple.fileprovider.fpfs#P",
            ):
                subprocess.run(
                    ["xattr", "-d", attribute, str(item)],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
        run(["codesign", "--verify", "--deep", "--strict", str(clean_bundle)], env)
        archive.unlink(missing_ok=True)
        run([
            "ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
            str(clean_bundle), str(archive),
        ], env)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    if not archive.is_file() or archive.stat().st_size == 0:
        raise RuntimeError(f"ZIP package was not created: {archive}")
    return archive


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-clean", action="store_true", help="Reuse Flutter intermediates (keep Python version unchanged).")
    parser.add_argument("--arch", choices=("arm64", "x86_64", "universal"),
                        default="universal", help="目标架构，默认生成 Universal App。")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("This build must run on macOS.")
    arch = args.arch
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    # Flutter 3.35 calls `lipo -verify_arch` with all requested architectures,
    # while current Xcode accepts exactly one architecture per invocation.
    env["PATH"] = f"{ROOT / 'tools' / 'macos-bin'}:{env.get('PATH', '')}"
    env.update({
        "SERIOUS_PYTHON_VERSION": PYTHON_VERSION,
        "SERIOUS_PYTHON_SITE_PACKAGES": str(APP / "build" / "site-packages"),
        "SERIOUS_PYTHON_APP": str(APP / "build" / "python_app_flutter"),
        "FLET_CACHE_DIR": str(CACHE / "flet"),
        # Xcode may otherwise place Swift/Clang module caches beneath a
        # restricted per-process temp directory in the desktop sandbox.
        "CLANG_MODULE_CACHE_PATH": str(CACHE / "clang-module-cache"),
        "SWIFT_MODULECACHE_PATH": str(CACHE / "swift-module-cache"),
        "ARCHS": "arm64 x86_64" if arch == "universal" else arch,
        "ONLY_ACTIVE_ARCH": "NO",
    })
    (CACHE / "clang-module-cache").mkdir(parents=True, exist_ok=True)
    (CACHE / "swift-module-cache").mkdir(parents=True, exist_ok=True)
    flutter = shutil.which("flutter")
    dart = shutil.which("dart")
    if not flutter or not dart:
        parser.error("Flutter and Dart must be on PATH.")
    _patch_flutter_lipo_verification(flutter, env)
    # Xcode ships a Python 3.9 that lacks tomllib, while the source assembly
    # step requires Python 3.11+. Prefer an explicit modern interpreter even
    # when the caller's PATH resolves to Apple's system Python.
    build_python = next(
        (candidate for candidate in (shutil.which("python3.11"), sys.executable)
         if candidate and _python_at_least_311(candidate)),
        None,
    )
    if build_python is None:
        parser.error("Python 3.11 or newer is required to build the macOS release.")
    compatible_sdk = _prepare_compatible_macos_sdk(env)
    xcode_config = CACHE / "macos-release.xcconfig"
    xcode_config.write_text(
        f"SDKROOT = {compatible_sdk}\n"
        f"MACOSX_DEPLOYMENT_TARGET = {MACOS_DEPLOYMENT_TARGET}\n"
        "__DIAGNOSE_INVALID_DEPLOYMENT_TARGET_AS_ERROR = NO\n",
        encoding="utf-8",
    )
    env["XCODE_XCCONFIG_FILE"] = str(xcode_config)
    if not args.no_clean:
        run([flutter, "clean"], env, APP)
    run([flutter, "pub", "get"], env, APP)
    run([build_python, str(ROOT / "tools" / "assemble_python_app.py")], env)
    python_app = APP / "build" / "python_app"
    package_cmd = [dart, "run", "serious_python:main", "package", str(python_app),
                   "-p", "Darwin"]
    if arch != "universal":
        package_cmd.extend(["--arch", arch])
    package_cmd.extend(["-r", "-r", "-r", str(python_app / "requirements.txt")])
    run(package_cmd, env, APP)
    site_packages = APP / "build" / "site-packages"
    _install_compatible_numpy(site_packages, arch, env)
    env["SP_NATIVE_SET"] = _restage_serious_python_darwin(site_packages, env)
    node = bundle_node(arch, env)
    run([flutter, "build", "macos", "--release"], env, APP)
    bundle = APP / "build" / "macos" / "Build" / "Products" / "Release" / PRODUCT
    resources = bundle / "Contents" / "Resources"
    target = resources / "node_api"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(node, target)
    bundle_ffmpeg(arch, resources, env)
    if arch == "universal":
        _merge_python_private_dylibs(bundle, env)
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT / name, resources / name)
    license_dir = resources / "licenses"
    license_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        ROOT / "licenses" / "QQMusicApi-GPL-3.0.txt",
        license_dir / "QQMusicApi-GPL-3.0.txt",
    )
    expected_arches = {"arm64", "x86_64"} if arch == "universal" else {arch}
    _verify_bundle_architectures(bundle, expected_arches, env)
    _verify_bundle_deployment_target(bundle, MACOS_DEPLOYMENT_TARGET, env)
    sign_bundle(bundle, env)
    archive = package_zip(bundle, arch, env)
    print(f"\nBuilt for {arch}: {bundle}", flush=True)
    print(f"ZIP package: {archive}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
