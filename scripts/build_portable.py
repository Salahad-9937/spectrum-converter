#!/usr/bin/env python3
"""Build a self-contained CLI engine package for the current OS/architecture."""

from __future__ import annotations

import hashlib
import json
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DIST = ROOT / "dist"
BUILD = ROOT / "build" / "pyinstaller"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    from spectrum_tool import __version__

    executable_name = "spectrum-tool.exe" if platform.system() == "Windows" else "spectrum-tool"
    binary_dir = DIST / "bin"
    package_dir = DIST / "package"
    shutil.rmtree(binary_dir, ignore_errors=True)
    shutil.rmtree(package_dir, ignore_errors=True)
    binary_dir.mkdir(parents=True, exist_ok=True)
    package_dir.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "--onefile", "--console",
        "--name", "spectrum-tool", "--paths", str(ROOT / "src"),
        "--distpath", str(binary_dir), "--workpath", str(BUILD),
        "--specpath", str(ROOT / "build"), str(ROOT / "src" / "spectrum_tool" / "__main__.py"),
    ]
    subprocess.run(command, cwd=ROOT, check=True)
    binary = binary_dir / executable_name
    if not binary.is_file():
        raise FileNotFoundError(f"PyInstaller не создал ожидаемый файл: {binary}")

    shutil.copy2(binary, package_dir / executable_name)
    readme = ROOT / "README-PORTABLE.md"
    shutil.copy2(readme, package_dir / readme.name)
    manifest = {
        "application": "spectrum-tool",
        "version": __version__,
        "platform": platform.system().lower(),
        "architecture": platform.machine().lower(),
        "executable": executable_name,
        "sha256": sha256(binary),
        "distribution": "standalone-onefile",
    }
    (package_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    archive_name = f"spectrum-tool-{__version__}-{manifest['platform']}-{manifest['architecture']}.zip"
    archive_path = DIST / archive_name
    archive_path.unlink(missing_ok=True)
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(package_dir.iterdir()):
            archive.write(path, arcname=path.name)
    print(f"Portable package: {archive_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
