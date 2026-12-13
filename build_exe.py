from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

EXCLUDED_MODULES = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DAnimation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtQuick3D",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPrintSupport",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtXml",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtWebSockets",
    "PySide6.QtWebChannel",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtRemoteObjects",
    "PySide6.QtStateMachine",
    "PySide6.QtSpatialAudio",
    "PySide6.QtScxml",
    "PySide6.QtTextToSpeech",
    "PySide6.QtVirtualKeyboard",
    "PySide6.QtWidgets",
    "tkinter",
    "unittest",
]


def main() -> int:
    dist_dir = ROOT / "dist" / "Unipus5-Studio"
    # Preserve existing config.json before wiping old dist
    saved_cfg = (dist_dir / "config.json").read_bytes() if (dist_dir / "config.json").is_file() else None
    if dist_dir.exists():
        shutil.rmtree(dist_dir, ignore_errors=True)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir",
        "--name", "Unipus5-Studio",
        "--icon", str(ROOT / "src" / "unipus5" / "ui" / "app_icon.ico"),
        "--paths", str(ROOT / "src"),
        "--add-data", f"{ROOT / 'src' / 'unipus5' / 'ui'};unipus5/ui",
        "--collect-data", "playwright",
        "--collect-submodules", "edge_tts",
        "--hidden-import", "PySide6.QtSvg",
    ]
    for mod in EXCLUDED_MODULES:
        cmd.extend(["--exclude-module", mod])
    cmd.append(str(ROOT / "app.py"))

    print("Running PyInstaller...")
    res = subprocess.run(cmd, cwd=str(ROOT))
    if res.returncode != 0:
        return res.returncode

    # Restore config.json (prefer preserved dist config, else project root config)
    if saved_cfg is not None:
        (dist_dir / "config.json").write_bytes(saved_cfg)
    elif (ROOT / "config.json").is_file():
        shutil.copy2(ROOT / "config.json", dist_dir / "config.json")

    # Clean up temporary PyInstaller build artifacts to save disk space
    build_dir = ROOT / "build"
    if build_dir.exists():
        shutil.rmtree(build_dir, ignore_errors=True)
    spec_file = ROOT / "Unipus5-Studio.spec"
    if spec_file.is_file():
        spec_file.unlink()

    print(f"\nBuild complete: {dist_dir / 'Unipus5-Studio.exe'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
