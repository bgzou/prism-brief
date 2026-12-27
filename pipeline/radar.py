"""GitHub star snapshots for repositories linked from recent editions."""
import concurrent.futures as pool
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

EDITIONS = Path("data/editions")
STARS = Path("data/stars.json")
OWNER = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?")
NAME = re.compile(r"[a-zA-Z0-9_.-]{1,100}")
NON_REPOSITORIES = {
    "apps", "collections", "events", "explore", "features", "issues", "login",
    "marketplace", "orgs", "organizations", "pulls", "search", "settings",
    "sponsors", "topics", "trending", "users",
}


def repository(address):
    """Accept links to a GitHub repo or its contents, never arbitrary API paths."""
    try:
        url = urllib.parse.urlsplit(address)
    except (ValueError, TypeError):
        return None
    if url.scheme != "https" or url.netloc.lower() not in {
        "github.com", "www.github.com", "raw.githubusercontent.com"
    }:
        return None
    parts = url.path.split("/")
    if len(parts) < 3:
        return None
    owner, name = parts[1], parts[2]
    name = name.removesuffix(".git")
    if (not OWNER.fullmatch(owner) or "--" in owner or owner.lower() in NON_REPOSITORIES
            or not NAME.fullmatch(name) or name in {".", ".."}):
        return None
    return owner + "/" + name


def mentions(day, items=None, max_age=6):
    """Select by edition day, including the in-memory draft for ongoing updates."""
    end = date.fromisoformat(day)
    rows = []
    for age in range(max_age + 1):
        path = EDITIONS / ((end - timedelta(days=age)).isoformat() + ".json")
        if age == 0 and items is not None:
            rows.extend(items)
        elif path.exists():
            rows.extend(json.loads(path.read_text(encoding="utf-8-sig"))["items"])
    for row in sorted(rows, key=lambda r: r["date"], reverse=True):
        for link in [row, *row.get("links", [])]:
            repo = repository(link["url"])
            if repo:
                yield repo, row


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def stats(repo):
    if repository("https://github.com/" + repo) != repo:
        return None
    headers = {"User-Agent": "Prism-Brief/1.0"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    try:
        req = urllib.request.Request("https://api.github.com/repos/" + repo, headers=headers)
        with urllib.request.build_opener(Direct()).open(req, timeout=9) as response:
            return int(json.load(response)["stargazers_count"])
    except Exception:
        return None


def history():
    return json.loads(STARS.read_text(encoding="utf-8-sig")) if STARS.exists() else {}


def update(day, items):
    # Include the just-expired day for a possible future seven-day comparison.
    repos = {}
    for repo, _ in mentions(day, items, max_age=7):
        repos.setdefault(repo.lower(), repo)
    snapshots = history()
    previous = {k.lower(): v for k, v in snapshots.get(day, {}).items()}
    with pool.ThreadPoolExecutor(max_workers=4) as ex:
        readings = list(ex.map(stats, repos.values()))
    current = {}
    for repo, count in zip(repos.values(), readings):
        if count is None:
            count = previous.get(repo.lower())
        if count is not None:
            current[repo] = count
    snapshots[day] = current
    snapshots = dict(sorted(snapshots.items())[-15:])
    STARS.write_text(json.dumps(snapshots, indent=2, sort_keys=True) + "\n", encoding="utf8")
    print("Star observations:", sum(n is not None for n in readings), "of", len(repos))


def render():
    # build imports render, so access the shared ID function only at render time.
    from build import validate

    day = max((path.stem for path in EDITIONS.glob("*.json")), default="")
    if not day:
        return {"updated": "", "repos": []}
    snapshots = history()
    baseline = (date.fromisoformat(day) - timedelta(days=7)).isoformat()
    now = {k.lower(): v for k, v in snapshots.get(day, {}).items()}
    old = {k.lower(): v for k, v in snapshots.get(baseline, {}).items()}
    yesterday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    prior = {k.lower(): v for k, v in snapshots.get(yesterday, {}).items()}
    result = {}
    for repo, row in mentions(day):
        key = repo.lower()
        if key not in result:
            stars = now.get(key)
            gain = stars - old[key] if stars is not None and old.get(key) is not None else None
            daily = stars - prior[key] if stars is not None and prior.get(key) is not None else None
            result[key] = dict(repo=repo, stars=stars, gain=gain, dailyGain=daily,
                               section=row["section"], label=row["title"], storyIds=[])
        ids = result[key]["storyIds"]
        uid = validate(row, day)
        if uid not in ids:
            ids.append(uid)
    return {"updated": day, "repos": list(result.values())}
