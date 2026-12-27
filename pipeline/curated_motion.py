"""Discover URLs in curated public lists and date them at the original source."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
import re
import time
import urllib.parse

import collect as feed
from radar import repository

RADAR = "hu-zlatan/embodied-ai-radar"
MIMIC = "miao-org/awesome-supermimic"
AS2 = "Alpen-Robotics/awesome-unitree-as2"
SOURCES = {name: "https://github.com/" + name for name in (RADAR, MIMIC, AS2)}
PICKS = "https://embodied-ai-radar.com/api/v1/picks-recent.json"
health = {}


def recent(stamp, today):
    return today - timedelta(days=6) <= feed.published(stamp) <= today


def picks(today):
    """Radar is a discovery index. Its 'added' field is not a publication date."""
    data = json.loads(feed.get(PICKS))
    if not data.get("items") or not data.get("schema", "").startswith("embodied-ai-radar.picks."):
        raise ValueError("Unexpected Radar pick list")
    choices = {}
    for item in data["items"]:
        key = item.get("arxiv") or ""
        if not re.fullmatch(r"\d{4}\.\d{4,5}", key) or not recent(item["added"], today):
            continue
        context = " ".join(term for k in ("topics", "tags", "robot_types")
                           for term in item.get(k, []))
        # Generic VLA serving and world-model papers often mention robot benchmarks.
        # Require a platform or a concrete physical control task in the metadata.
        if not re.search(r"locomotion|humanoid|legged|biped|quadruped|wheel.leg|loco.manip|"
                         r"dexter|in.hand|tactile|force.control|motion.track|contact.rich|"
                         r"robotic.arm|whole.body|impedance|torque|actuation|end.effector|"
                         r"motion.control|gait|trajectory.track|motor.control|sim.to.real",
                         item["title"] + " " + context, re.I):
            continue
        choices[key] = item
    if not choices:
        return []
    # Recheck title and first publication date, never reprint upstream summaries.
    time.sleep(3.2)
    ids = list(choices)[:60]
    args = urllib.parse.urlencode({"id_list": ",".join(ids), "max_results": len(ids)})
    doc = feed.xml("https://export.arxiv.org/api/query?" + args)
    rows = []
    matched = 0
    for entry in doc.iter("entry"):
        match = re.search(r"/abs/(\d{4}\.\d{4,5})", entry.findtext("id") or "")
        if not match or match[1] not in choices:
            continue
        matched += 1
        stamp = entry.findtext("published")
        if not stamp or not recent(stamp, today):
            continue
        item = choices[match[1]]
        title = feed.clean(entry.findtext("title"), 250)
        abstract = entry.findtext("summary") or ""
        tags = feed.match("motion", "论文", title, abstract)
        if not tags:
            continue
        if "tactile" in item["topics"] and len(tags) < 3 and "触觉" not in tags:
            tags.append("触觉")
        links = feed.paper_code(abstract)
        if item.get("code"):
            repo = repository(item["code"])
            if repo and not any(repository(link["url"]) == repo for link in links):
                links.append({"label": "代码仓库", "url": "https://github.com/" + repo})
        entry_url = "https://arxiv.org/abs/" + match[1]
        # The observation fields describe provenance; the title is from arXiv.
        note = f"arXiv {match[1]}，首版 {stamp[:10]}。分类 " + "、".join(tags)
        rows.append(dict(section="motion", kind="论文", date=stamp[:10], source="arXiv",
                         title=title, url=entry_url, text=feed.clean(abstract) or note, tags=tags, score=84, links=links,
                         via=RADAR, viaUrl=SOURCES[RADAR]))
    if not matched:
        raise ValueError("No matching arXiv records")
    return rows


def listed_projects(name, today):
    text = feed.get("https://raw.githubusercontent.com/" + name + "/main/README.md").decode("utf8")
    # Exclude general citations, navigation packages and vendor marketing.
    found = {}
    active = False
    for line in text.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
            if name == AS2:
                active = heading in ("RL Locomotion Frameworks", "Community AS2 Projects")
            elif heading == "Original SuperMimic":
                active = True
            elif heading == "Related methods and baselines":
                active = False
        if not active:
            continue
        for url in re.findall(r'https://github\.com/[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+', line):
            repo = repository(url.rstrip("."))
            if (not repo or repo in SOURCES or re.search(
                    r"awesome|teardown|_slam|paper-list|newsletter|\.github$|tutorial", repo, re.I)):
                continue
            found.setdefault(repo.lower(), repo)
    if not found:
        raise ValueError("No repository links in curated section")
    # Check prominent projects every day, and rotate through the rest over the week.
    projects = list(found.values())
    if len(projects) <= 16:
        return projects
    rest = projects[6:]
    start = (today.toordinal() * 10) % len(rest)
    return projects[:6] + (rest + rest)[start:start + 10]


def check_project(repo, name, today):
    data = feed.github("repos/" + repo)
    if (data.get("fork") or data.get("archived") or data.get("private") or not data.get("size")
            or data["full_name"].lower() != repo.lower()
            or repository(data["html_url"]) != data["full_name"]):
        return None
    stamp, source = data["created_at"], "GitHub 新仓库"
    if not recent(stamp, today):
        stamp, source = data["pushed_at"], "GitHub 近期推送"
        if not stamp or not recent(stamp, today):
            return None
    description = feed.clean(data.get("description"), 280)
    context = description + " " + " ".join(data.get("topics") or [])
    tags = feed.match("motion", "开源", repo, context)
    if name == AS2 and re.search(r"as2[-_ ]?w\b|as2[-_ ]?w[-_]", repo + " " + context, re.I):
        tags = ["轮足", "四足", "运动控制"]
    if not tags:
        if name == AS2 and re.search("as2|unitree|legged|locomotion|robot_lab|rsl_rl|parkour|rl_sar", repo, re.I):
            tags = ["四足", "运动控制"]
        elif name == MIMIC and re.search("mimic|motion track|sim2real|retarget|locomotion", repo+" "+context, re.I):
            tags = ["运动控制", "动作跟踪"]
        else:
            return None
    return dict(section="motion", kind="开源", source=source, date=stamp[:10],
                title=data["full_name"], text=description or data["full_name"], tags=tags,
                stars=data.get("stargazers_count",0),score=83 if source == "GitHub 新仓库" else 73,
                links=[], url=data["html_url"], via=name, viaUrl=SOURCES[name])


def projects(name, today):
    repos = listed_projects(name, today)
    rows, errors = [], 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(check_project, repo, name, today) for repo in repos]
        for task in tasks:
            try:
                row = task.result()
                if row:
                    rows.append(row)
            except Exception:
                errors += 1
    if errors == len(repos):
        raise RuntimeError("GitHub project lookup failed")
    if errors:
        print("Project checks unavailable:", name, errors, "of", len(repos))
    return rows


def collect(today: date) -> list[dict]:
    health.clear()
    unique = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {RADAR: pool.submit(picks, today), MIMIC: pool.submit(projects, MIMIC, today),
                 AS2: pool.submit(projects, AS2, today)}
        for source, task in tasks.items():
            try:
                rows = task.result()
                health[source] = len(rows)
                for row in rows:
                    unique.setdefault(row["url"], row)
            except Exception as exc:
                print("Curated source unavailable:", source, type(exc).__name__)
                health[source] = -1
    return sorted(unique.values(), key=lambda row: row["date"], reverse=True)
