#!/usr/bin/env python3
"""Generate Light & Dark SVG GitHub Stats + 52-week Commit Heatmap cards for FORMiND-Lab.

Zero external dependencies (Python 3.9+ stdlib only).
Intended to run daily via GitHub Actions using GITHUB_TOKEN.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

ORG = os.environ.get("STATS_ORG", "FORMiND-Lab")

# Repositories excluded from org stats & commit heatmap (meta/website repos & upstream mirrors)
EXCLUDED_REPOS = {
    ".github",
    "formind-lab",
    "circt-fork",
    "polygeist",
    "fpga25_sat_accel",
    "giputils",
}

# Collaborative repositories hosted as forks under the org that SHOULD still be counted
INCLUDED_FORKS = {
    "arisca",
    "multiplier-benchmark",
}

# Exclude automated bot accounts from contributor count
BOT_SUFFIXES = ("[bot]", "-bot")
EXCLUDED_LOGINS = {"web-flow", "dependabot", "github-actions"}

TZ_CN = dt.timezone(dt.timedelta(hours=8))

THEMES = {
    "light": {
        "card_bg": "#FAFBFD",
        "border": "#DCE3EA",
        "title": "#191E2B",
        "text": "#24292F",
        "muted": "#57606A",
        "accent": "#5794BA",
        "cell_stroke": "rgba(27,31,35,0.06)",
        "ramp": ["#EBEDF0", "#C5DFEE", "#8BBAD6", "#5794BA", "#2A5B7C"],
    },
    "dark": {
        "card_bg": "#131922",
        "border": "#2A3442",
        "title": "#F0F6FC",
        "text": "#E6EDF3",
        "muted": "#8B949E",
        "accent": "#6FAED4",
        "cell_stroke": "rgba(255,255,255,0.05)",
        "ramp": ["#1C232E", "#1E3D54", "#2E6082", "#4E8BB3", "#7EC0E6"],
    },
}


class GitHubClient:
    def __init__(self, token: Optional[str] = None) -> None:
        self.headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "FORMiND-Lab-Stats-Generator/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def get(self, url: str) -> Tuple[int, object, Dict[str, str]]:
        req = urllib.request.Request(url, headers=self.headers)
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, (json.loads(body) if body else None), hdrs
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            if e.code in (204, 404, 409):
                return e.code, None, {}
            raise RuntimeError(f"GitHub API HTTP {e.code} for {url}: {err_body[:300]}") from e

    def get_paginated(self, url: str, max_pages: int = 30) -> List[dict]:
        items: List[dict] = []
        next_url: Optional[str] = url
        pages = 0
        while next_url and pages < max_pages:
            status, data, hdrs = self.get(next_url)
            if status != 200 or not isinstance(data, list):
                break
            items.extend(data)
            pages += 1
            next_url = self._parse_next_link(hdrs.get("link", ""))
        return items

    @staticmethod
    def _parse_next_link(link_header: str) -> Optional[str]:
        m = re.search(r'<([^>]+)>;\s*rel="next"', link_header)
        return m.group(1) if m else None

    @staticmethod
    def _parse_last_page(link_header: str) -> Optional[int]:
        m = re.search(r'<[^>]*[?&]page=(\d+)[^>]*>;\s*rel="last"', link_header)
        return int(m.group(1)) if m else None

    def get_total_commits(self, owner: str, repo: str, branch: str) -> int:
        q = urllib.parse.urlencode({"sha": branch, "per_page": 1})
        url = f"https://api.github.com/repos/{owner}/{repo}/commits?{q}"
        status, data, hdrs = self.get(url)
        if status != 200 or not isinstance(data, list):
            return 0
        last_page = self._parse_last_page(hdrs.get("link", ""))
        return last_page if last_page is not None else len(data)


def should_include_repo(repo: dict) -> bool:
    name_low = repo.get("name", "").lower()
    if name_low in EXCLUDED_REPOS:
        return False
    if repo.get("archived") or repo.get("disabled"):
        return False
    if repo.get("fork") and name_low not in INCLUDED_FORKS:
        return False
    return True


def is_bot_login(login: str) -> bool:
    low = login.lower()
    if low in EXCLUDED_LOGINS:
        return True
    return any(low.endswith(sfx) for sfx in BOT_SUFFIXES)


def compute_grid_window(today: dt.date) -> Tuple[dt.date, List[List[Optional[dt.date]]]]:
    """Build a GitHub-style 52-week x 7-day grid (Sun=0 .. Sat=6) ending on today."""
    # Sunday of the current week
    days_since_sunday = (today.weekday() + 1) % 7
    current_sunday = today - dt.timedelta(days=days_since_sunday)
    start_sunday = current_sunday - dt.timedelta(weeks=51)

    grid: List[List[Optional[dt.date]]] = []
    for w in range(52):
        col: List[Optional[dt.date]] = []
        for d in range(7):
            day = start_sunday + dt.timedelta(days=w * 7 + d)
            col.append(day if day <= today else None)
        grid.append(col)
    return start_sunday, grid


def collect_org_stats(org: str, token: Optional[str]) -> dict:
    client = GitHubClient(token)
    raw_repos = client.get_paginated(
        f"https://api.github.com/orgs/{org}/repos?type=public&per_page=100"
    )
    repos = [r for r in raw_repos if should_include_repo(r)]
    repos.sort(key=lambda r: r["name"].lower())

    today = dt.datetime.now(TZ_CN).date()
    start_sunday, _ = compute_grid_window(today)
    # Query 1 extra day earlier in UTC to avoid timezone edge drops
    since_iso = (start_sunday - dt.timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")

    total_stars = 0
    total_forks = 0
    total_commits = 0
    contributors: Set[str] = set()
    daily_counts: Dict[str, int] = {}
    seen_shas: Set[str] = set()

    for repo in repos:
        name = repo["name"]
        branch = repo.get("default_branch") or "main"
        total_stars += int(repo.get("stargazers_count") or 0)
        total_forks += int(repo.get("forks_count") or 0)
        total_commits += client.get_total_commits(org, name, branch)

        # Contributors
        contrib_list = client.get_paginated(
            f"https://api.github.com/repos/{org}/{name}/contributors?per_page=100",
            max_pages=5,
        )
        for c in contrib_list:
            login = c.get("login")
            if login and not is_bot_login(login):
                contributors.add(login)

        # Commits in the past 52 weeks for daily heatmap
        q = urllib.parse.urlencode({"sha": branch, "since": since_iso, "per_page": 100})
        commits = client.get_paginated(
            f"https://api.github.com/repos/{org}/{name}/commits?{q}",
            max_pages=25,
        )
        for cm in commits:
            sha = cm.get("sha")
            if sha and sha in seen_shas:
                continue
            if sha:
                seen_shas.add(sha)
            date_str = (
                (cm.get("commit") or {}).get("author", {}).get("date")
                or (cm.get("commit") or {}).get("committer", {}).get("date")
            )
            if not date_str:
                continue
            try:
                ts = dt.datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                day_key = ts.astimezone(TZ_CN).date().isoformat()
                daily_counts[day_key] = daily_counts.get(day_key, 0) + 1
            except ValueError:
                continue

    return {
        "org": org,
        "generated_on": today.isoformat(),
        "repos": [r["name"] for r in repos],
        "repo_count": len(repos),
        "total_stars": total_stars,
        "total_commits": total_commits,
        "total_forks": total_forks,
        "contributors_count": len(contributors),
        "daily_counts": daily_counts,
    }


def format_number(n: int) -> str:
    if n >= 10000:
        return f"{n / 1000.0:.1f}k"
    return f"{n:,}"


def assign_levels(counts: Dict[str, int], grid: List[List[Optional[dt.date]]]) -> List[List[Optional[Tuple[dt.date, int, int]]]]:
    non_zero: List[int] = []
    for col in grid:
        for day in col:
            if day is not None:
                c = counts.get(day.isoformat(), 0)
                if c > 0:
                    non_zero.append(c)

    if not non_zero:
        thresholds = (1, 2, 4)
    else:
        s = sorted(non_zero)
        max_c = s[-1]
        if max_c <= 4:
            thresholds = (1, 2, 3)
        else:
            def pct(p: float) -> int:
                idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
                return s[idx]
            t1 = max(1, pct(0.35))
            t2 = max(t1 + 1, pct(0.68))
            t3 = max(t2 + 1, pct(0.88))
            thresholds = (t1, t2, t3)

    t1, t2, t3 = thresholds
    out: List[List[Optional[Tuple[dt.date, int, int]]]] = []
    for col in grid:
        out_col: List[Optional[Tuple[dt.date, int, int]]] = []
        for day in col:
            if day is None:
                out_col.append(None)
                continue
            c = counts.get(day.isoformat(), 0)
            if c <= 0:
                lv = 0
            elif c <= t1:
                lv = 1
            elif c <= t2:
                lv = 2
            elif c <= t3:
                lv = 3
            else:
                lv = 4
            out_col.append((day, c, lv))
        out.append(out_col)
    return out


def compute_month_labels(grid: List[List[Optional[dt.date]]]) -> List[Tuple[int, str]]:
    month_starts: List[Tuple[int, str]] = []
    last_month = None
    for w, col in enumerate(grid):
        first_day = next((d for d in col if d is not None), None)
        if first_day is None:
            continue
        m = first_day.month
        if m != last_month:
            month_starts.append((w, first_day.strftime("%b")))
            last_month = m

    # Drop a short (<3 weeks) leading partial month at col 0 so the first full month (e.g. Jan) is shown cleanly
    if len(month_starts) >= 2 and (month_starts[1][0] - month_starts[0][0]) < 3:
        month_starts.pop(0)

    labels: List[Tuple[int, str]] = []
    last_col = -99
    for w, name in month_starts:
        if w - last_col >= 3 and w <= 50:
            labels.append((w, name))
            last_col = w
    return labels


def render_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    today = dt.date.fromisoformat(stats["generated_on"])
    _, raw_grid = compute_grid_window(today)
    grid = assign_levels(stats.get("daily_counts", {}), raw_grid)
    month_labels = compute_month_labels(raw_grid)

    W = 900
    H = 204
    accent = t["accent"]
    muted = t["muted"]
    text_col = t["text"]
    title_col = t["title"]
    ramp = t["ramp"]

    metric_rows = [
        ("Total Stars", format_number(stats["total_stars"]), "star"),
        ("Total Commits", format_number(stats["total_commits"]), "commit"),
        ("Open-Source Repos", format_number(stats["repo_count"]), "repo"),
        ("Total Forks", format_number(stats["total_forks"]), "fork"),
        ("Contributors", format_number(stats["contributors_count"]), "users"),
    ]

    # Clean 14x14 stroke icons centered at (0,0)
    icon_paths = {
        "star": '<path d="M0 -6.2 L1.8 -2.1 L6.2 -1.7 L2.9 1.2 L3.9 5.5 L0 3.2 L-3.9 5.5 L-2.9 1.2 L-6.2 -1.7 L-1.8 -2.1 Z" fill="none" stroke="{c}" stroke-width="1.4" stroke-linejoin="round"/>',
        "commit": '<line x1="-6.6" y1="0" x2="-3.1" y2="0" stroke="{c}" stroke-width="1.45" stroke-linecap="round"/><line x1="3.1" y1="0" x2="6.6" y2="0" stroke="{c}" stroke-width="1.45" stroke-linecap="round"/><circle cx="0" cy="0" r="3.1" fill="none" stroke="{c}" stroke-width="1.45"/>',
        "repo": '<rect x="-4.8" y="-5.8" width="9.6" height="11.6" rx="1.8" fill="none" stroke="{c}" stroke-width="1.35"/><line x1="-2.2" y1="-5.8" x2="-2.2" y2="5.8" stroke="{c}" stroke-width="1.35"/>',
        "fork": '<circle cx="-3.6" cy="-4.3" r="1.85" fill="none" stroke="{c}" stroke-width="1.35"/><circle cx="3.6" cy="-4.3" r="1.85" fill="none" stroke="{c}" stroke-width="1.35"/><circle cx="0" cy="4.4" r="1.85" fill="none" stroke="{c}" stroke-width="1.35"/><path d="M-3.6 -2.4 C-3.6 0.8 0 0.4 0 2.5 M3.6 -2.4 C3.6 0.8 0 0.4 0 2.5" fill="none" stroke="{c}" stroke-width="1.35" stroke-linecap="round"/>',
        "users": '<circle cx="0" cy="-2.4" r="2.8" fill="none" stroke="{c}" stroke-width="1.35"/><path d="M-5.2 5.2 Q0 0.2 5.2 5.2" fill="none" stroke="{c}" stroke-width="1.35" stroke-linecap="round"/>',
    }

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(stats["org"])} GitHub Stats">',
        f'  <title>{html.escape(stats["org"])} GitHub Stats &amp; Daily Commit Activity</title>',
        "  <style>",
        "    .font { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }",
        f"    .title {{ font-size: 15.5px; font-weight: 700; fill: {title_col}; }}",
        f"    .subtitle {{ font-size: 13px; font-weight: 600; fill: {muted}; }}",
        f"    .label {{ font-size: 13px; font-weight: 500; fill: {muted}; }}",
        f"    .value {{ font-size: 13.5px; font-weight: 700; fill: {text_col}; }}",
        f"    .axis {{ font-size: 10px; font-weight: 400; fill: {muted}; }}",
        f"    .foot {{ font-size: 10px; font-weight: 400; fill: {muted}; }}",
        "  </style>",
        f'  <rect x="0.6" y="0.6" width="{W - 1.2:.1f}" height="{H - 1.2:.1f}" rx="10" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>',
        # Left Header
        f'  <rect x="20" y="20" width="4" height="17" rx="2" fill="{accent}"/>',
        f'  <text x="32" y="34" class="font title">{html.escape(stats["org"])} Stats</text>',
    ]

    # Left metric rows
    for idx, (lbl, val, icon_key) in enumerate(metric_rows):
        ry = 69 + idx * 28
        parts.append(f'  <g transform="translate(28, {ry - 4.5:.1f})">{icon_paths[icon_key].format(c=accent)}</g>')
        parts.append(f'  <text x="44" y="{ry}" class="font label">{html.escape(lbl)}</text>')
        parts.append(f'  <text x="244" y="{ry}" text-anchor="end" class="font value">{html.escape(val)}</text>')

    # Vertical divider
    div_x = 266
    parts.append(f'  <line x1="{div_x}" y1="20" x2="{div_x}" y2="{H - 20}" stroke="{t["border"]}" stroke-width="1"/>')

    # Right Heatmap Section
    rx = div_x + 22
    parts.append(f'  <text x="{rx}" y="34" class="font subtitle">Daily Commit Activity (Last 12 Months)</text>')

    cell = 8.6
    gap = 2.4
    step = cell + gap  # 11.0px -> 52 * 11 - 2.4 = 569.6px
    grid_x = rx + 26
    grid_y = 66

    # Month labels
    for wk, m_lbl in month_labels:
        mx = grid_x + wk * step
        parts.append(f'  <text x="{mx:.1f}" y="{grid_y - 9}" class="font axis">{m_lbl}</text>')

    # Day-of-week labels
    for d_idx, d_lbl in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        dy = grid_y + d_idx * step + 7.5
        parts.append(f'  <text x="{rx}" y="{dy:.1f}" class="font axis">{d_lbl}</text>')

    # 52 x 7 grid cells
    parts.append(f'  <g stroke="{t["cell_stroke"]}" stroke-width="0.6">')
    for w, col in enumerate(grid):
        cx = grid_x + w * step
        for d, item in enumerate(col):
            if item is None:
                continue
            day, cnt, lv = item
            cy = grid_y + d * step
            plural = "commit" if cnt == 1 else "commits"
            tip = f"{day.isoformat()}: {cnt} {plural}"
            parts.append(
                f'    <rect x="{cx:.1f}" y="{cy:.1f}" width="{cell}" height="{cell}" rx="2" fill="{ramp[lv]}"><title>{tip}</title></rect>'
            )
    parts.append("  </g>")

    # Footer caption & Less..More legend
    grid_right = grid_x + 52 * step - gap
    leg_y = grid_y + 7 * step + 15
    parts.append(
        f'  <text x="{grid_x:.1f}" y="{leg_y + 7.5:.1f}" class="font foot">Aggregated across {stats["repo_count"]} open-source repositories · Updated {today.isoformat()}</text>'
    )
    parts.append(
        f'  <text x="{grid_right:.1f}" y="{leg_y + 7.5:.1f}" text-anchor="end" class="font axis">More</text>'
    )
    box_start_x = grid_right - 30 - 5 * step
    for lv in range(5):
        bx = box_start_x + lv * step
        parts.append(
            f'  <rect x="{bx:.1f}" y="{leg_y:.1f}" width="{cell}" height="{cell}" rx="2" fill="{ramp[lv]}" stroke="{t["cell_stroke"]}" stroke-width="0.6"/>'
        )
    parts.append(
        f'  <text x="{box_start_x - 6:.1f}" y="{leg_y + 7.5:.1f}" text-anchor="end" class="font axis">Less</text>'
    )

    parts.append("</svg>\n")
    return "\n".join(parts)


def make_seed_stats() -> dict:
    """Fallback seed stats used only for offline local testing before the first Actions run."""
    today = dt.datetime.now(TZ_CN).date()
    return {
        "org": ORG,
        "generated_on": today.isoformat(),
        "repos": [
            "NetX", "arisca", "EquivFusion", "ReCAP",
            "BEAM", "SECL", "Multiplier-Benchmark", "CV-FPU-FORMAL",
        ],
        "repo_count": 8,
        "total_stars": 0,
        "total_commits": 637,
        "total_forks": 0,
        "contributors_count": 0,
        "daily_counts": {},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate FORMiND-Lab GitHub stats SVGs.")
    parser.add_argument("--org", default=ORG, help="GitHub organization login")
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parent.parent / "profile" / "assets"),
        help="Output directory for stats-light.svg and stats-dark.svg",
    )
    parser.add_argument(
        "--seed-only",
        action="store_true",
        help="Render valid placeholder SVGs offline without calling GitHub API",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.seed_only:
        stats = make_seed_stats()
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        stats = collect_org_stats(args.org, token)

    print(
        f"[{stats['org']}] repos={stats['repo_count']} stars={stats['total_stars']} "
        f"commits={stats['total_commits']} forks={stats['total_forks']} "
        f"contributors={stats['contributors_count']} active_days={len(stats['daily_counts'])}"
    )
    print("Included repos:", ", ".join(stats["repos"]))

    for theme in ("light", "dark"):
        svg = render_svg(stats, theme)
        out_path = out_dir / f"stats-{theme}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path} ({len(svg)} bytes)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
