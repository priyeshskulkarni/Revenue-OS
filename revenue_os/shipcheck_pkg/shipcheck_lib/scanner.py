"""File discovery, safe text reading, and repo cloning for shipcheck."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", ".envdir",
    "dist", "build", ".next", ".nuxt", "out", "__pycache__", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "coverage", "htmlcov", "vendor", "target",
    ".idea", ".vscode", ".tox", ".eggs", "site-packages", "Pods", ".gradle",
    "DerivedData", "migrations",
}

CODE_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".kt", ".kts",
    ".java", ".go", ".rb", ".php", ".cs", ".rs", ".swift", ".vue", ".svelte",
}
CONFIG_EXTS = {
    ".yml", ".yaml", ".json", ".toml", ".ini", ".cfg", ".conf", ".properties",
    ".xml", ".gradle", ".tf", ".hcl", ".env",
}
OTHER_TEXT_EXTS = {
    ".txt", ".md", ".rst", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd",
    ".sql", ".html", ".htm", ".css", ".scss", ".lock", ".dockerfile",
    ".example", ".sample", ".template",
}
TEXT_EXTS = CODE_EXTS | CONFIG_EXTS | OTHER_TEXT_EXTS

BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz",
    ".tar", ".7z", ".rar", ".exe", ".dll", ".so", ".dylib", ".class", ".jar",
    ".pyc", ".pyo", ".o", ".a", ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".mp3", ".mp4", ".mov", ".avi", ".wav", ".sqlite", ".db", ".bin", ".wasm",
}
MAX_FILE_BYTES = 1_500_000


def is_scannable_text(rel_path: str) -> bool:
    p = Path(rel_path)
    name = p.name.lower()
    ext = p.suffix.lower()
    if ext in BINARY_EXTS:
        return False
    if name in {"dockerfile", "containerfile", "makefile", "procfile", "jenkinsfile"}:
        return True
    if name.startswith("dockerfile.") or name.endswith(".dockerfile"):
        return True
    if name.startswith(".env"):
        return True
    return ext in TEXT_EXTS


def is_code_file(rel_path: str) -> bool:
    return Path(rel_path).suffix.lower() in CODE_EXTS


def is_dockerfile(rel_path: str) -> bool:
    name = Path(rel_path).name.lower()
    return name in {"dockerfile", "containerfile"} or name.startswith("dockerfile.") or name.endswith(".dockerfile")


def collect_files(root: Path) -> list[str]:
    """Return all files under root as posix-like relative paths, sorted."""
    root = Path(root).resolve()
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            full = Path(dirpath) / fn
            try:
                rel = full.relative_to(root).as_posix()
            except ValueError:
                continue
            found.append(rel)
    return found


def apply_excludes(files: list[str], excludes: list[str] | None) -> list[str]:
    if not excludes:
        return list(files)
    needles = [e.strip().lower().replace("\\", "/").strip("/") for e in excludes if e.strip()]
    result = []
    for rel in files:
        low = rel.lower()
        if any(n and (low == n or low.startswith(n + "/") or ("/" + n + "/") in "/" + low + "/" or n in low) for n in needles):
            continue
        result.append(rel)
    return result


class SourceReader:
    """Reads text files once, with size and binary guards."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._cache: dict[str, str | None] = {}

    def text(self, rel: str) -> str | None:
        if rel in self._cache:
            return self._cache[rel]
        p = self.root / rel
        try:
            if not p.is_file() or p.stat().st_size > MAX_FILE_BYTES:
                self._cache[rel] = None
                return None
            raw = p.read_bytes()
        except OSError:
            self._cache[rel] = None
            return None
        if b"\x00" in raw[:2048]:
            self._cache[rel] = None
            return None
        text = raw.decode("utf-8", errors="replace")
        self._cache[rel] = text
        return text


def clone_repo(url: str, timeout: int = 180) -> tuple[Path, str]:
    """Shallow-clone a git URL into a temp directory. Returns (path, name)."""
    url = url.strip()
    if not url:
        raise ValueError("empty repo URL")
    lower = url.lower()
    if not (lower.startswith("https://") or lower.startswith("http://")
            or lower.startswith("git@") or lower.startswith("ssh://")
            or lower.startswith("file://")):
        raise ValueError("--repo expects a git URL (https://..., git@..., ssh://..., file://...)")

    dest = Path(tempfile.mkdtemp(prefix="shipcheck-")) / "repo"
    import shutil as _shutil
    git_exe = _shutil.which("git")
    if not git_exe:
        for cand in (
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "cmd" / "git.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "git.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Git" / "cmd" / "git.exe",
        ):
            if cand.is_file():
                git_exe = str(cand)
                break
    git_exe = git_exe or "git"
    no_win = int(getattr(subprocess, "CREATE_NO_WINDOW", 0)) if os.name == "nt" else 0
    cmd = [git_exe, "clone", "--depth", "1", "--quiet", url, str(dest)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout,
                              creationflags=no_win)
    except FileNotFoundError as exc:
        raise RuntimeError("git is not installed or not on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"git clone timed out after {timeout}s") from exc
    if proc.returncode != 0 or not dest.exists():
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        msg = detail[-1] if detail else "unknown error"
        raise RuntimeError(f"git clone failed: {msg}")

    clean = url.rstrip("/")
    if clean.endswith(".git"):
        clean = clean[:-4]
    parts = [p for p in clean.replace(":", "/").split("/") if p]
    name = "/".join(parts[-2:]) if len(parts) >= 2 else (parts[-1] if parts else "repository")
    return dest, name
