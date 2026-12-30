"""Top-level PyInstaller entry point for Revenue_OS.exe."""
from __future__ import annotations

import multiprocessing

from revenue_os.desktop import launch_desktop


if __name__ == "__main__":
    multiprocessing.freeze_support()
    launch_desktop()
