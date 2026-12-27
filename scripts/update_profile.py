#!/usr/bin/env python3
"""Refresh this profile from public GitHub REST API data. Stdlib only."""
import html
import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
USER = "At0m1c0utlaw"
PROFILE = f"{USER}/{USER}".lower()
START = "<!-- ATOMIC_ACTIVITY_START -->"
END = "<!-- ATOMIC_ACTIVITY_END -->"
NAME = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
METRICS = [
    ("PUBLIC REPOS", "Builder", "repos", "#22d3ee"),
    ("STARS RECEIVED", "Stargazer", "stars", "#73e2d2"),
    ("FOLLOWERS", "Community", "followers", "#93b4fc"),
    ("FORKS RECEIVED", "Collaborator", "forks", "#b8aafa"),
]
MILESTONES = (1, 5, 10, 25, 50, 100, 250, 500, 1000, 5000, 10000)


def api(path, token=None):
    # The host is fixed; no user-controlled network destinations or secrets in output.
    url = "https://api.github.com" + path
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "At0m1c0utlaw-profile-refresh",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urlopen(Request(url, headers=headers), timeout=20) as response:
            return json.load(response)
    except HTTPError as exc:
        # Public endpoints may reject a repository-scoped token; retry anonymously.
        if token and exc.code in (401, 403):
            return api(path, None)
        raise RuntimeError(f"GitHub API returned HTTP {exc.code} for {path}") from None


def nonneg(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid GitHub metric")
    return value


def get_data(token=None):
    user = quote(USER, safe="")
    profile = api(f"/users/{user}", token)
    events = api(f"/users/{user}/events/public?per_page=100", token)
    if not isinstance(profile, dict) or not isinstance(events, list):
        raise ValueError("Unexpected GitHub response")
    if str(profile.get("login", "")).lower() != USER.lower():
        raise ValueError("Unexpected profile")
    repos = []
    for n in range(1, 101):
        page = api(f"/users/{user}/repos?type=owner&per_page=100&page={n}", token)
        if not isinstance(page, list):
            raise ValueError("Unexpected repository response")
        repos.extend(page)
        if len(page) < 100:
            break
    else:
        raise RuntimeError("Repository pagination limit reached; update aborted")
    public = [
        r for r in repos
        if isinstance(r, dict) and r.get("private") is False
        and str((r.get("owner") or {}).get("login", "")).lower() == USER.lower()
    ]
    metrics = {
        "repos": nonneg(profile["public_repos"]),
        "stars": sum(nonneg(r["stargazers_count"]) for r in public),
        "followers": nonneg(profile["followers"]),
        "forks": sum(nonneg(r["forks_count"]) for r in public),
    }
    return events, metrics


def activity_lines(events, now=None):
    now = now or datetime.now(timezone.utc)
    results, seen = [], set()
    verbs = {
        "PushEvent": "Pushed code to",
        "CreateEvent": "Created a branch, tag or repository in",
        "IssuesEvent": "Worked on an issue in",
        "IssueCommentEvent": "Commented on an issue in",
        "PullRequestEvent": "Worked on a pull request in",
        "PullRequestReviewEvent": "Reviewed a pull request in",
        "PullRequestReviewCommentEvent": "Commented on a pull request in",
        "WatchEvent": "Starred",
        "ForkEvent": "Forked",
        "ReleaseEvent": "Published or updated a release in",
        "PublicEvent": "Made a repository public:",
    }
    for event in events:
        if not isinstance(event, dict) or event.get("public") is not True:
            continue
        typ = event.get("type")
        repo = (event.get("repo") or {}).get("name")
        actor = (event.get("actor") or {}).get("login")
        if not isinstance(repo, str) or not NAME.fullmatch(repo):
            continue
        if not isinstance(actor, str) or actor.lower() != USER.lower():
            continue
        if typ not in verbs:
            continue
        # Do not let automated or routine profile README pushes dominate the feed.
        if repo.lower() == PROFILE and typ == "PushEvent":
            continue
        try:
            when = datetime.fromisoformat(event["created_at"].replace("Z", "+00:00"))
            if when.tzinfo is None or when < now - timedelta(days=30):
                continue
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        day = when.date().isoformat()
        key = (day, typ, repo.lower())
        if key in seen:
            continue
        seen.add(key)
        # Repo names validated above; quote for URL and escape Markdown-sensitive dots.
        display = repo.replace("_", "\\_")
        link = "https://github.com/" + quote(repo, safe="/")
        results.append(f"- **{day}** · {verbs[typ]} [{display}]({link})")
        if len(results) == 5:
            break
    if not results:
        return "*No eligible public activity in the latest 30 days.*"
    return "\n".join(results)


def next_goal(n):
    return next((x for x in MILESTONES if x > n), None)


def trophy_svg(metrics=None):
    # Original, self-hosted visual; no scripts, external assets, or fake awards.
    width, height = 1200, 202
    chunks = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Public GitHub achievement tracker">',
        '<title>Public GitHub achievement tracker</title>',
        '<defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#111d28"/><stop offset="1" stop-color="#071119"/></linearGradient></defs>',
        '<rect width="1200" height="202" rx="14" fill="#0b131b"/>',
    ]
    for i, (label, nickname, key, accent) in enumerate(METRICS):
        x = 12 + i * 297
        n = metrics[key] if metrics is not None else None
        count = f"{n:,}" if n is not None else "—"
        goal = next_goal(n) if n is not None else None
        sub = ("Awaiting first update" if n is None else
               (f"Next milestone: {goal:,}" if goal else "Milestone reached"))
        esc = html.escape
        chunks += [
            f'<g transform="translate({x} 12)">',
            f'<rect width="285" height="178" rx="10" fill="url(#bg)" stroke="#304451"/>',
            f'<rect x="14" y="14" width="3" height="22" rx="1.5" fill="{accent}"/>',
            f'<text x="27" y="31" font-family="Arial,sans-serif" font-size="14" font-weight="700" letter-spacing=".8" fill="{accent}">{esc(label)}</text>',
            # Simple trophy emblem.
            f'<g transform="translate(217 51)" fill="none" stroke="{accent}" stroke-width="2" stroke-linejoin="round" opacity=".78">',
            '<path d="M7 3h38v13C45 29 37 36 26 36S7 29 7 16V3zM7 8H1v5c0 9 5 14 10 14M45 8h6v5c0 9-5 14-10 14M26 36v9M15 45h22v6H15z"/>',
            '</g>',
            f'<text x="18" y="87" font-family="Arial,sans-serif" font-size="41" font-weight="700" fill="#f0f8ff">{esc(count)}</text>',
            f'<text x="19" y="113" font-family="Arial,sans-serif" font-size="18" font-weight="600" fill="#d1e2f1">{esc(nickname)}</text>',
            '<path d="M18 131H267" stroke="#2c3e4e"/>',
            f'<text x="19" y="154" font-family="Arial,sans-serif" font-size="14" fill="#9db5cb">{esc(sub)}</text>',
            '</g>',
        ]
    chunks.append('</svg>')
    return "\n".join(chunks) + "\n"


def refresh(events, metrics):
    path = ROOT / "README.md"
    old = path.read_text(encoding="utf-8")
    if old.count(START) != 1 or old.count(END) != 1 or old.index(START) > old.index(END):
        raise ValueError("README markers are missing, duplicated or out of order")
    before, rest = old.split(START, 1)
    _, after = rest.split(END, 1)
    updated = before + START + "\n" + activity_lines(events) + "\n" + END + after
    image = trophy_svg(metrics)
    # Build and validate both products before writing either file.
    path.write_text(updated, encoding="utf-8")
    (ROOT / "assets" / "atomic-trophies.svg").write_text(image, encoding="utf-8")


if __name__ == "__main__":
    try:
        events, metrics = get_data(os.environ.get("GH_TOKEN"))
        refresh(events, metrics)
        print("Public profile data refreshed.")
    except Exception as exc:
        print(f"Profile refresh failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
