"""Safe in-app browser exploration service + optional native pywebview window bridge."""
from __future__ import annotations

import json
import re
import subprocess
import urllib.error
import urllib.request
from html import unescape
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .config import NO_WINDOW, find_gh_exe
from .db import log_event
from .security import mask_secrets, sanitize_untrusted_text, validate_public_url

USER_AGENT = "RevenueOS-Explorer/1.0 (+https://github.com/priyeshskulkarni/shipcheck)"
EMAIL_FIND_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
IGNORED_EMAIL_DOMAINS = {"example.com", "example.org", "sentry.io", "github.com", "noreply.github.com", "w3.org"}

# Registry of native pywebview child windows when running in Desktop Mode
_DESKTOP_OPEN_FN = None


def register_desktop_browser_opener(fn) -> None:
    global _DESKTOP_OPEN_FN
    _DESKTOP_OPEN_FN = fn


def has_native_desktop_browser() -> bool:
    return _DESKTOP_OPEN_FN is not None


def open_native_browser_window(url: str, title: str = "Revenue_OS In-App Browser") -> dict[str, Any]:
    """Open a real native Edge WebView2 child window inside the Desktop App (supports Gmail/Upwork/LinkedIn!)."""
    if _DESKTOP_OPEN_FN is None:
        return {"opened": False, "mode": "web", "reason": "Running in web server mode; launch run_Revenue_OS.bat for native desktop WebView2 tabs."}
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http/https URLs allowed")
    _DESKTOP_OPEN_FN(url, title)
    log_event("email", "native_browser_open", f"Opened native in-app browser window: {url[:140]}")
    return {"opened": True, "mode": "pywebview", "url": url, "title": title}


def _extract_github_repo(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    if parsed.hostname not in {"github.com", "www.github.com"}:
        return None
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) >= 2:
        return parts[0], parts[1]
    return None


def _gh_json(args: list[str], timeout: int = 12) -> Any:
    proc = subprocess.run(
        [find_gh_exe(), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        creationflags=NO_WINDOW,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        return json.loads(proc.stdout)
    except Exception:
        return None


def explore_url(url: str) -> dict[str, Any]:
    """SSRF-safe public web & GitHub explorer returning structured readable data for the In-App Browser."""
    ok, result = validate_public_url(url)
    if not ok:
        raise ValueError(result)
    clean_url = result

    # Rich native GitHub inspection via official `gh` CLI (bypasses X-Frame-Options!)
    gh_pair = _extract_github_repo(clean_url)
    if gh_pair:
        owner, repo = gh_pair
        repo_data = _gh_json(["api", f"repos/{owner}/{repo}"])
        if isinstance(repo_data, dict) and repo_data.get("full_name"):
            issues = _gh_json(["api", f"repos/{owner}/{repo}/issues?state=open&per_page=8"]) or []
            user_data = _gh_json(["api", f"users/{owner}"]) or {}
            clean_issues = [
                {
                    "number": i.get("number"),
                    "title": sanitize_untrusted_text(i.get("title", ""), 180),
                    "comments": i.get("comments", 0),
                    "created_at": i.get("created_at", ""),
                    "url": i.get("html_url", ""),
                }
                for i in issues
                if isinstance(i, dict) and "pull_request" not in i
            ][:6]
            emails = []
            if isinstance(user_data, dict) and user_data.get("email"):
                emails.append(user_data["email"])
            return {
                "kind": "github_repo",
                "url": clean_url,
                "title": f"{repo_data.get('full_name')} — GitHub Repository",
                "description": sanitize_untrusted_text(repo_data.get("description") or "", 400),
                "stars": repo_data.get("stargazers_count", 0),
                "language": repo_data.get("language") or "Unknown",
                "homepage": repo_data.get("homepage") or "",
                "pushed_at": repo_data.get("pushed_at") or "",
                "owner_twitter": user_data.get("twitter_username") or "" if isinstance(user_data, dict) else "",
                "emails": emails,
                "issues": clean_issues,
                "links": [
                    {"label": "GitHub Repo", "url": repo_data.get("html_url", clean_url)},
                    {"label": "Open Issues", "url": f"https://github.com/{owner}/{repo}/issues"},
                ]
                + ([{"label": "Company Website", "url": repo_data["homepage"]}] if repo_data.get("homepage") else []),
                "excerpt": sanitize_untrusted_text(repo_data.get("description") or "Active public GitHub repository.", 600),
            }

    # Standard public HTTP GET reader (SSRF validated, 12s timeout, 300KB cap)
    req = urllib.request.Request(clean_url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read(300_000)
            final_url = resp.geturl()
            status = resp.status
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} fetching {clean_url}") from exc
    except Exception as exc:
        raise RuntimeError(f"Network error fetching {clean_url}: {exc}") from exc

    text_body = raw.decode("utf-8", errors="replace")
    if "html" not in ctype.lower():
        return {
            "kind": "text",
            "url": final_url,
            "status": status,
            "title": final_url,
            "description": "",
            "emails": [],
            "links": [],
            "excerpt": mask_secrets(text_body[:2400]),
        }

    soup = BeautifulSoup(text_body, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    title = sanitize_untrusted_text(soup.title.string if soup.title and soup.title.string else final_url, 180)
    meta_desc = ""
    md = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
    if md and md.get("content"):
        meta_desc = sanitize_untrusted_text(md["content"], 320)

    visible_text = unescape(soup.get_text(" ", strip=True))
    found_emails: list[str] = []
    for match in EMAIL_FIND_RE.findall(visible_text + " " + text_body):
        low = match.lower()
        domain = low.split("@")[-1]
        if domain not in IGNORED_EMAIL_DOMAINS and not low.endswith((".png", ".jpg", ".svg", ".webp")) and low not in found_emails:
            found_emails.append(low)

    important_links = []
    seen_hrefs = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        label = sanitize_untrusted_text(a.get_text(" ", strip=True), 60)
        if not href or href.startswith(("#", "javascript:")):
            continue
        if href.startswith("mailto:"):
            em = href[7:].split("?")[0].strip().lower()
            if em and em not in found_emails:
                found_emails.insert(0, em)
            continue
        if href.startswith("http") and href not in seen_hrefs and any(k in (href + " " + label).lower() for k in ("contact", "about", "github", "x.com", "twitter", "linkedin", "pricing", "docs", "careers", "jobs")):
            seen_hrefs.add(href)
            important_links.append({"label": label or href[:45], "url": href})
            if len(important_links) >= 12:
                break

    return {
        "kind": "webpage",
        "url": final_url,
        "status": status,
        "title": title,
        "description": meta_desc,
        "emails": found_emails[:10],
        "links": important_links,
        "excerpt": mask_secrets(re.sub(r"\s+", " ", visible_text)[:2600]),
    }
