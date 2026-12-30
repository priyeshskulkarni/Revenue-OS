#!/usr/bin/env python3
"""shipcheck — 30-second production & AI-code readiness audit.

Usage:
    python shipcheck.py [path]              # audit a local directory
    python shipcheck.py --repo <git-url>    # shallow-clone and audit a repo
    python shipcheck.py --help

Zero third-party dependencies. Requires Python 3.12+.
"""

from __future__ import annotations

import sys

from shipcheck_lib.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
