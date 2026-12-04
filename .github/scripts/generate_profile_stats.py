#!/usr/bin/env python3
"""Generate self-hosted GitHub profile statistics SVGs using the public GitHub API."""

from collections import Counter
from html import escape
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request

USERNAME = "MisterSane4ek"
API_ROOT = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
OUTPUT = Path(__file__).resolve().parents[2]
LANGUAGE_EXCLUDES = {USERNAME, f"{USERNAME}.github.io"}
LANGUAGE_COLORS = {
    "C": "#555555", "C++": "#f34b7d", "C#": "#178600", "CSS": "#663399",
    "Dart": "#00B4AB", "Go": "#00ADD8", "HTML": "#e34c26", "Java": "#b07219",
    "JavaScript": "#f1e05a", "Kotlin": "#A97BFF", "Lua": "#000080", "Luau": "#00A2FF",
    "PHP": "#4F5D95", "PowerShell": "#012456", "Python": "#3572A5", "Ruby": "#701516",
    "Rust": "#dea584", "Shell": "#89e051", "TypeScript": "#3178c6", "Vue": "#41b883",
}


def api(url):
    if url.startswith("/"):
        url = API_ROOT + url
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": f"{USERNAME}-profile-stats",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(url, headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:500]
            if error.code in (403, 429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"GitHub API returned HTTP {error.code}: {detail}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"GitHub API request failed: {error}") from error
    raise RuntimeError("GitHub API request failed after retries")


def fetch_public_repositories():
    repositories = []
    for page in range(1, 11):
        batch = api(f"/users/{USERNAME}/repos?type=owner&sort=updated&per_page=100&page={page}")
        if not isinstance(batch, list):
            raise RuntimeError("Unexpected response while listing repositories")
        repositories.extend(batch)
        if len(batch) < 100:
            break
    return [
        repo for repo in repositories
        if not repo.get("private") and not repo.get("fork")
    ]


def fetch_language_totals(repositories):
    totals = Counter()
    for repo in repositories:
        if repo.get("name") in LANGUAGE_EXCLUDES:
            continue
        languages_url = repo.get("languages_url")
        if not languages_url:
            continue
        languages = api(languages_url)
        if not isinstance(languages, dict):
            continue
        for language, byte_count in languages.items():
            if isinstance(byte_count, int):
                totals[language] += byte_count
    return totals


def svg_header(title, width, height):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">',
        '<rect x="0.5" y="0.5" width="99%" height="99%" rx="12" fill="#0d1117" stroke="#30363d"/>',
        '<style>text{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}</style>',
        f'<text x="24" y="34" fill="#e6edf3" font-size="17" font-weight="650">{escape(title)}</text>',
        '<line x1="24" y1="48" x2="471" y2="48" stroke="#30363d"/>',
    ]


def make_stats_svg(profile, repositories):
    # Match the language card dimensions so both profile cards align.
    width, height = 495, 236
    total_stars = sum(int(repo.get("stargazers_count") or 0) for repo in repositories)
    total_forks = sum(int(repo.get("forks_count") or 0) for repo in repositories)
    values = [
        ("PUBLIC REPOS", str(len(repositories))),
        ("TOTAL STARS", str(total_stars)),
        ("TOTAL FORKS", str(total_forks)),
        ("FOLLOWERS", str(int(profile.get("followers") or 0))),
    ]
    parts = svg_header("GitHub Statistics", width, height)
    for index, (label, value) in enumerate(values):
        x = 24 + index * 116
        parts.extend([
            f'<text x="{x}" y="104" fill="#8b949e" font-size="10" font-weight="650" letter-spacing="0.7">{escape(label)}</text>',
            f'<text x="{x}" y="145" fill="#58a6ff" font-size="29" font-weight="700">{escape(value)}</text>',
        ])
    parts.append('<text x="24" y="215" fill="#6e7681" font-size="10">Public repositories · refreshed daily by GitHub Actions</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def make_languages_svg(language_totals):
    width, height = 495, 236
    total_bytes = sum(language_totals.values())
    top = language_totals.most_common(6)
    parts = svg_header("Most Used Languages", width, height)
    if not top or total_bytes <= 0:
        parts.append('<text x="24" y="88" fill="#8b949e" font-size="13">No public language data available yet</text>')
    else:
        for index, (language, byte_count) in enumerate(top):
            y = 73 + index * 24
            percentage = byte_count / total_bytes * 100
            bar_width = max(2, 270 * percentage / 100)
            color = LANGUAGE_COLORS.get(language, "#8b949e")
            parts.extend([
                f'<text x="24" y="{y + 4}" fill="#c9d1d9" font-size="12">{escape(language)}</text>',
                f'<rect x="145" y="{y - 7}" width="270" height="9" rx="4.5" fill="#21262d"/>',
                f'<rect x="145" y="{y - 7}" width="{bar_width:.2f}" height="9" rx="4.5" fill="{color}"/>',
                f'<text x="468" y="{y + 4}" text-anchor="end" fill="#8b949e" font-size="11">{percentage:.1f}%</text>',
            ])
    parts.append('<text x="24" y="225" fill="#6e7681" font-size="10">Based on source bytes in public non-fork repositories</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    profile = api(f"/users/{USERNAME}")
    repositories = fetch_public_repositories()
    language_totals = fetch_language_totals(repositories)
    (OUTPUT / "github-stats.svg").write_text(make_stats_svg(profile, repositories), encoding="utf-8")
    (OUTPUT / "top-languages.svg").write_text(make_languages_svg(language_totals), encoding="utf-8")
    print(f"Generated cards for {len(repositories)} public repositories and {len(language_totals)} languages.")


if __name__ == "__main__":
    main()
