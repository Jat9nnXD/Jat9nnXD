"""Fetch real GitHub profile, repository, language, fork, and contribution stats."""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def _get_token() -> str | None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token.strip()
    try:
        res = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except OSError:
        pass
    return None


def _http_get_json(url: str, token: str | None = None) -> Any:
    headers = {
        "User-Agent": "github-profile-makeover-builder",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_post_graphql(query: str, variables: dict[str, Any], token: str) -> Any:
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "User-Agent": "github-profile-makeover-builder",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if "errors" in data:
            raise RuntimeError(f"GraphQL error: {data['errors']}")
        return data["data"]


def _scrape_public_contributions(username: str) -> tuple[int, dict[str, int]]:
    """Parse exact daily contribution counts and 1Y total from GitHub's public calendar."""
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode("utf-8", "ignore")

    total = 0
    m_total = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", html)
    if m_total:
        total = int(m_total.group(1).replace(",", ""))

    # Map element id -> YYYY-MM-DD
    id_to_date: dict[str, str] = {}
    for m in re.finditer(r'id="(contribution-day-component-[^"]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"', html):
        id_to_date[m.group(1)] = m.group(2)
    # Handle reverse attribute order just in case
    if not id_to_date:
        for m in re.finditer(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"', html):
            id_to_date[m.group(2)] = m.group(1)

    daily: dict[str, int] = {}
    for m in re.finditer(r'for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)</tool-tip>', html):
        comp_id, text = m.group(1), m.group(2).strip()
        date_str = id_to_date.get(comp_id)
        if not date_str:
            continue
        if text.startswith("No "):
            daily[date_str] = 0
        else:
            cnt_m = re.match(r"(\d+)\s+contribution", text)
            daily[date_str] = int(cnt_m.group(1)) if cnt_m else 0

    if not daily:
        # Fallback if GitHub markup changes: use data-level only
        for m in re.finditer(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"', html):
            daily[m.group(1)] = int(m.group(2))

    return total, daily


def _compute_30d_series(
    daily_contrib: dict[str, int],
    fork_dates: list[str],
    total_forks_now: int,
    today: datetime,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    days = [(today - timedelta(days=29 - i)).strftime("%Y-%m-%d") for i in range(30)]
    contrib_30d = [{"date": d, "count": int(daily_contrib.get(d, 0))} for d in days]

    # Cumulative forks over the 30-day window
    window_start = days[0]
    forks_before = sum(1 for fd in fork_dates if fd < window_start)
    # If API returned fewer fork records than total_forks_now (e.g. deleted forks), align baseline
    missing = max(0, total_forks_now - len(fork_dates))
    running = forks_before + missing
    daily_fork_counts: dict[str, int] = {}
    for fd in fork_dates:
        if fd >= window_start:
            daily_fork_counts[fd] = daily_fork_counts.get(fd, 0) + 1

    forks_30d: list[dict[str, Any]] = []
    for d in days:
        running += daily_fork_counts.get(d, 0)
        forks_30d.append({"date": d, "count": running})

    return contrib_30d, forks_30d


def fetch_github_data(
    username: str,
    repo_descriptions: dict[str, str] | None = None,
    cache_path: Path | None = None,
) -> dict[str, Any]:
    """Fetch real GitHub stats and repo metadata via GraphQL (if token) or public REST."""
    repo_descriptions = repo_descriptions or {}
    token = _get_token()
    today = datetime.now(timezone.utc)

    raw_repos: list[dict[str, Any]] = []
    followers = 0
    public_repos_count = 0
    contributions_1y = 0
    daily_contrib: dict[str, int] = {}
    languages_bytes: dict[str, int] = {}

    if token:
        gql = """
        query($login: String!) {
          user(login: $login) {
            followers { totalCount }
            contributionsCollection {
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    date
                    contributionCount
                  }
                }
              }
            }
            repositories(
              first: 100,
              ownerAffiliations: OWNER,
              isFork: false,
              privacy: PUBLIC,
              orderBy: {field: STARGAZERS, direction: DESC}
            ) {
              totalCount
              nodes {
                name
                description
                stargazerCount
                forkCount
                updatedAt
                pushedAt
                url
                primaryLanguage { name }
                languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
                  edges {
                    size
                    node { name }
                  }
                }
              }
            }
          }
        }
        """
        data = _http_post_graphql(gql, {"login": username}, token)
        u = data["user"]
        followers = int(u["followers"]["totalCount"])
        cal = u["contributionsCollection"]["contributionCalendar"]
        contributions_1y = int(cal["totalContributions"])
        for week in cal["weeks"]:
            for day in week["contributionDays"]:
                daily_contrib[day["date"]] = int(day["contributionCount"])

        repo_conn = u["repositories"]
        public_repos_count = int(repo_conn["totalCount"])
        for n in repo_conn["nodes"]:
            for edge in n.get("languages", {}).get("edges", []):
                lname = edge["node"]["name"]
                languages_bytes[lname] = languages_bytes.get(lname, 0) + int(edge["size"])
            raw_repos.append(
                {
                    "name": n["name"],
                    "description": n.get("description") or "",
                    "stars": int(n["stargazerCount"]),
                    "forks": int(n["forkCount"]),
                    "language": (n.get("primaryLanguage") or {}).get("name") or "None",
                    "updated_at": (n.get("pushedAt") or n.get("updatedAt") or "")[:10],
                    "url": n["url"],
                }
            )
    else:
        user_info = _http_get_json(f"https://api.github.com/users/{username}")
        followers = int(user_info.get("followers", 0))
        public_repos_count = int(user_info.get("public_repos", 0))

        repos_json = _http_get_json(
            f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&sort=updated"
        )
        for r in repos_json:
            if r.get("fork") or r.get("private"):
                continue
            rname = r["name"]
            try:
                langs = _http_get_json(f"https://api.github.com/repos/{username}/{rname}/languages")
                for lname, bcount in langs.items():
                    languages_bytes[lname] = languages_bytes.get(lname, 0) + int(bcount)
            except urllib.error.HTTPError:
                pass
            raw_repos.append(
                {
                    "name": rname,
                    "description": r.get("description") or "",
                    "stars": int(r.get("stargazers_count", 0)),
                    "forks": int(r.get("forks_count", 0)),
                    "language": r.get("language") or "None",
                    "updated_at": (r.get("pushed_at") or r.get("updated_at") or "")[:10],
                    "url": r["html_url"],
                }
            )

        contributions_1y, daily_contrib = _scrape_public_contributions(username)

    # Sort own public non-fork repos: most-starred first, then forks, then recent update
    raw_repos.sort(key=lambda r: (-r["stars"], -r["forks"], r["updated_at"]), reverse=False)

    # Apply fallback factual descriptions where repo description is missing
    for r in raw_repos:
        if not r["description"].strip():
            r["description"] = repo_descriptions.get(
                r["name"],
                f"Public {r['language']} repository by {username}."
                if r["language"] != "None"
                else f"Public GitHub repository by {username}.",
            )

    # Collect fork creation dates for the 30-day cumulative forks chart
    fork_dates: list[str] = []
    for r in raw_repos:
        if r["forks"] > 0:
            try:
                forks_list = _http_get_json(
                    f"https://api.github.com/repos/{username}/{r['name']}/forks?per_page=100",
                    token=token,
                )
                for fk in forks_list:
                    if fk.get("created_at"):
                        fork_dates.append(fk["created_at"][:10])
            except urllib.error.HTTPError:
                pass

    total_stars = sum(r["stars"] for r in raw_repos)
    total_forks = sum(r["forks"] for r in raw_repos)

    contrib_30d, forks_30d = _compute_30d_series(daily_contrib, fork_dates, total_forks, today)

    stars_by_repo = [
        {"name": r["name"], "stars": r["stars"]}
        for r in sorted(raw_repos, key=lambda x: (-x["stars"], x["name"]))
        if r["stars"] > 0
    ]

    result = {
        "username": username,
        "fetched_at": today.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stats": {
            "stars": total_stars,
            "forks": total_forks,
            "followers": followers,
            "contributions_last_year": contributions_1y,
            "public_repos": public_repos_count,
        },
        "top_repos": raw_repos[:4],
        "daily_contributions_30d": contrib_30d,
        "cumulative_forks_30d": forks_30d,
        "languages_bytes": dict(sorted(languages_bytes.items(), key=lambda kv: -kv[1])),
        "stars_by_repo": stars_by_repo,
    }

    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    return result
