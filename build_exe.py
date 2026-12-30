"""Build standalone Windows desktop executable: dist/Revenue_OS.exe.

Generates a multi-size rounded Windows app icon from Nova's Cyber-Bot portrait,
bundles the complete UI (including Three.js + all 9 robot portraits), embedded
shipcheck_pkg, pywebview / Edge WebView2 runtime bindings, and default configs.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "revenue_os" / "ui" / "assets"
ICON_PATH = ASSETS / "revenue_os.ico"


def generate_icon() -> Path:
    src = ASSETS / "avatar_orchestrator.jpg"
    if not src.is_file():
        raise FileNotFoundError(f"Missing avatar source for icon: {src}")
    im = Image.open(src).convert("RGBA")
    side = min(im.size)
    left = (im.width - side) // 2
    top = (im.height - side) // 2
    im = im.crop((left, top, left + side, top + side)).resize((256, 256), Image.Resampling.LANCZOS)

    # Rounded squircle mask for sleek native Windows 11 taskbar icon
    mask = Image.new("L", (256, 256), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((6, 6, 250, 250), radius=54, fill=255)
    out = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    out.save(ICON_PATH, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"[build_exe] Generated multi-size Windows icon: {ICON_PATH}")
    return ICON_PATH


def build() -> int:
    icon = generate_icon()
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "Revenue_OS",
        "--icon",
        str(icon),
        "--add-data",
        f"{ROOT / 'revenue_os' / 'ui'};revenue_os/ui",
        "--add-data",
        f"{ROOT / 'revenue_os' / 'shipcheck_pkg'};revenue_os/shipcheck_pkg",
        "--add-data",
        f"{ROOT / 'settings.json'};.",
        "--add-data",
        f"{ROOT / 'profile.json'};.",
        "--add-data",
        f"{ROOT / 'reports'};reports",
        "--collect-all",
        "webview",
        "--collect-all",
        "pythonnet",
        "--collect-all",
        "clr_loader",
        "--hidden-import",
        "clr",
        "--hidden-import",
        "bs4",
        "--hidden-import",
        "webview.platforms.edgechromium",
        "--hidden-import",
        "webview.platforms.winforms",
        "--hidden-import",
        "revenue_os.shipcheck_pkg.shipcheck_lib.checks",
        "--hidden-import",
        "revenue_os.shipcheck_pkg.shipcheck_lib.checks_ai",
        "--hidden-import",
        "revenue_os.shipcheck_pkg.shipcheck_lib.checks_readiness",
        "--hidden-import",
        "revenue_os.shipcheck_pkg.shipcheck_lib.checks_secrets",
        "--hidden-import",
        "revenue_os.shipcheck_pkg.shipcheck_lib.checks_security",
        "--hidden-import",
        "revenue_os.shipcheck_pkg.shipcheck_lib.models",
        "--hidden-import",
        "revenue_os.shipcheck_pkg.shipcheck_lib.report",
        "--hidden-import",
        "revenue_os.shipcheck_pkg.shipcheck_lib.scanner",
        str(ROOT / "launcher_entry.py"),
    ]
    print("[build_exe] Running PyInstaller…")
    proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if proc.returncode != 0:
        print(f"[build_exe] PyInstaller failed with code {proc.returncode}")
        return proc.returncode

    exe_path = ROOT / "dist" / "Revenue_OS.exe"
    if not exe_path.is_file():
        print("[build_exe] Expected dist/Revenue_OS.exe not found!")
        return 1

    # Also copy Revenue_OS.exe cleanly into project root so user can launch it right next to live data/
    root_exe = ROOT / "Revenue_OS.exe"
    shutil.copy2(exe_path, root_exe)
    size_mb = root_exe.stat().st_size / (1024 * 1024)
    print(f"[build_exe] SUCCESS: {exe_path} ({size_mb:.1f} MB) + copied to {root_exe}")
    return 0


if __name__ == "__main__":
    raise SystemExit(build())
