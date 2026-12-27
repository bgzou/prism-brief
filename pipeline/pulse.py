"""Daily public GitHub activity monitor. Only aggregate counts are retained."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

from radar import Direct, mentions, repository
from collect import CST, RELEASES

ROOT = Path("data")
STATE = ROOT / "pulse-state.json"
REPORT = ROOT / "pulse.json"
HOUR = 3600
# Time in hours, accepted actual interval, absolute gain, smaller projects'
# gain and minimum relative growth. No extrapolation from short intervals.
WINDOWS = [(1, .45, 1.65, 10, 5, .20), (6, 4, 8, 30, 12, .25), (24, 17, 31, 50, 15, .30)]
TOPICS = {
    "灵巧手": r"dexterous|dexhand|dex-hand|in.hand manipulation|multi.finger|robot(ic)? hand|allegro hand|shadow hand|灵巧手|多指手",
    "轮足": r"wheel(ed)?[ _-]?(leg|biped|quadruped)|go2.w\b|轮足|轮腿|轮式双足|轮式四足",
    "四足": r"quadruped|robot(ic)? dog|unitree[ -]?(go[12]|a1|b[12])|四足|机器狗",
    "双足": r"biped|humanoid|unitree[ -]?(g1|h1)|双足|人形",
    "全身控制": r"whole.body|wbc\b|全身控制",
    "运动控制": r"locomotion|gait|legged|motor control|motion control|步态|运控|运动控制",
    "机械臂": r"robot(ic)? arm|manipulator|机械臂",
    "力控": r"impedance control|force control|torque control|力控|阻抗控制",
    "仿真训练": r"sim2real|isaac.lab|mujoco|仿真训练",
}
IGNORE = re.compile(r"awesome|survey|paper[-_ ]?(list|reading|daily)|curated|tutorial|coursework|newsletter|"
                    r"resource list|daily[-_ ]?arxiv|roadmap|robotics[-_ ]?papers|论文合集|学习笔记|课程作业|"
                    r"human motion generation|character animation|hand gesture recognition|game engine", re.I)
CONTROL = re.compile(r"control|manipulat|locomotion|tracking|balance|gait|policy|walking|grasp|teleop|"
                     r"rl\b|reinf[oa]rcement learning|sim.?(to.?)?real|actuat|torque|stair|trajectory|"
                     r"运动|控制|抓取|操作|步态|行走|强化学习|关节|遥操", re.I)
QUERIES = ["dexterous hand", "humanoid locomotion", "quadruped robot", "wheel legged",
           "biped robot", "dexterous manipulation", "whole body control robot", "legged locomotion"]
ROTATE = ["wheeled biped", "robot force control", "humanoid tracking", "in-hand manipulation",
          "robot arm control", "unitree g1", "robot loco manipulation", "灵巧手", "轮足", "四足机器人",
          "humanoid control", "robot motor control", "quadruped locomotion", "unitree go2", "legged control"]


def stamp(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def epoch(value):
    return int(dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())


def read(path, fallback):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else fallback


class API:
    def __init__(self):
        self.token = os.environ.get("GITHUB_TOKEN")
        if not self.token:
            raise RuntimeError("Set GITHUB_TOKEN for the GitHub monitor.")
        self.opener = urllib.request.build_opener(Direct())
        self.start = time.monotonic()
        self.blocked = set()
        self.failures = 0
        self.last_search = 0

    def get(self, endpoint, **params):
        bucket = "search" if endpoint.startswith("search/") else "core"
        if bucket in self.blocked or time.monotonic() - self.start > 220:
            return None
        if bucket == "search":
            time.sleep(max(0, self.last_search + 2.15 - time.monotonic()))
            self.last_search = time.monotonic()
        url = "https://api.github.com/" + endpoint + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={
            "User-Agent": "Prism-Brief",
            "Accept": ("application/vnd.github.star+json" if endpoint.endswith("/stargazers")
                       else "application/vnd.github+json"),
            "Authorization": "Bearer " + self.token})
        try:
            with self.opener.open(req, timeout=8) as res:
                if int(res.headers.get("X-RateLimit-Remaining", "1000")) < 3:
                    self.blocked.add(bucket)
                return json.loads(res.read(4_000_000))
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.headers.get("Retry-After") or e.code == 401:
                self.blocked.update(("search", "core"))
            if e.headers.get("X-RateLimit-Remaining") == "0":
                self.blocked.add(bucket)
        except (OSError, ValueError):
            pass
        self.failures += 1
        return None


def topics(text):
    return [tag for tag, pattern in TOPICS.items() if re.search(pattern, text, re.I)][:3]


def tags_for(row):
    text = " ".join([row["full_name"].split("/")[-1], row.get("description") or "", *row.get("topics", [])])
    text = text.replace("_", " ").replace("-", " ")
    tags = topics(text)
    specific = any(x in tags for x in ("灵巧手", "轮足", "四足", "双足", "全身控制", "机械臂"))
    if (not tags or IGNORE.search(text) or not CONTROL.search(text) or
            not (specific or re.search(r"robot|unitree|legged|机器人|宇树", text, re.I))):
        return []
    return tags


def eligible(row):
    return (isinstance(row, dict) and repository("https://github.com/" + row.get("full_name", "")) == row.get("full_name", "")
            and type(row.get("stargazers_count")) is int and row.get("size", 0) > 0
            and not any(row.get(k) for k in ("archived", "disabled", "private")))


def discover(api, now, prior):
    day = dt.datetime.fromtimestamp(now, CST).date().isoformat()
    watch, found = {}, {}
    for repo, story in mentions(day, max_age=60):
        if story["section"] == "motion":
            watch.setdefault(repo.lower(), story["tags"][:3])
            if len(watch) >= 30:
                break
    for repo, (section, tags) in RELEASES.items():
        if section == "motion":
            watch.setdefault(repo.lower(), tags)
    # Search by recent creation as well as recent pushes to existing repositories.
    hour = now // (24 * HOUR)
    rotation = [ROTATE[(hour * 3 + i) % len(ROTATE)] for i in range(3)]
    for i, phrase in enumerate(QUERIES + rotation):
        recent = (hour + i) % 2 == 0
        after = stamp(now - (14 if recent else 30) * 24 * HOUR)[:10]
        q = f"{phrase} {'created' if recent else 'pushed'}:>={after} stars:>=2 fork:false archived:false"
        data = api.get("search/repositories", q=q, sort="stars", order="desc", per_page=24)
        n = 0
        for row in (data or {}).get("items", []):
            if not eligible(row) or row.get("fork"):
                continue
            tags = tags_for(row)
            if not tags:
                continue
            key = row["full_name"].lower()
            if key not in watch and n >= 6:
                continue
            if key not in watch:
                watch[key] = tags
                n += 1
            found[key] = row
    # Keep previous candidates through changes in rotating search results.
    for key, item in prior.items():
        if (key not in watch and len(watch) < 125 and now - item[0] < 52 * HOUR
                and repository("https://github.com/" + key) == key):
            watch[key] = item[1]
    for key, tags in watch.items():
        row = found.get(key) or api.get("repos/" + key)
        if eligible(row) and row["full_name"].lower() == key:
            yield key, tags, row, now if key in found or key not in prior else prior[key][0]


def growth(history, key, row, now):
    values = [(now - ts, obs[key]) for ts, obs in history if key in obs and ts < now]
    stars = row["stargazers_count"]
    for hours, low, high, absolute, small, relative in WINDOWS:
        options = [(dt_, n) for dt_, n in values if low * HOUR <= dt_ <= high * HOUR]
        if not options:
            continue
        duration, old = min(options, key=lambda x: abs(x[0] - hours * HOUR))
        delta = stars - old
        if delta >= absolute or (delta >= small and delta >= relative * old):
            return f"约 {duration / HOUR:.1f} 小时内净增 {delta} 星（{old} → {stars}）"
    # Do not assume that an existing repo's lifetime stars arrived today.
    if row.get("created_at"):
        age = now - epoch(row["created_at"])
        if 0 < age <= 24 * HOUR and stars >= (10 if age <= HOUR else 30 if age <= 6 * HOUR else 50):
            return f"仓库创建约 {max(1, round(age / 60))} 分钟，已获 {stars} 星"
    return None


def initial_stars(api, repo, stars, now):
    """Sample dated stars on first contact. This counts observed new stars, not net gain."""
    if stars < 5:
        return None
    times = {}
    last = (stars + 99) // 100
    for page in (last, last - 1):
        if page < 1 or len(times) >= 100:
            break
        events = api.get(f"repos/{repo}/stargazers", per_page=100, page=page)
        if not isinstance(events, list) or not events:
            break
        for event in events:
            uid = (event.get("user") or {}).get("id")
            if uid and event.get("starred_at"):
                times[uid] = epoch(event["starred_at"])
        if not times or min(times.values()) < now - 24 * HOUR:
            break
    for hours, _, _, absolute, small, relative in WINDOWS:
        count = sum(0 <= now - ts < hours * HOUR for ts in times.values())
        if count >= absolute or (count >= small and count >= relative * (stars - count)):
            return f"近 {hours} 小时至少新增 {count} 星（按逐条加星时间统计，当前 {stars} 星）"
    return None


def debate(comments, repo, now):
    by_thread = defaultdict(list)
    prefix = "https://api.github.com/repos/" + repo.lower() + "/issues/"
    for c in comments:
        user = c.get("user") or {}
        if (user.get("type") != "User" or not user.get("id") or
                re.search(r"\[bot\]$|[-_]bot$", user.get("login", ""), re.I)):
            continue
        address = c.get("issue_url", "").lower()
        number = address.removeprefix(prefix)
        if not number.isdigit() or not address.startswith(prefix):
            continue
        if 0 <= now - epoch(c["created_at"]) < 24 * HOUR:
            by_thread[int(number)].append(user["id"])
    hits = [(len(set(users)), len(users), no) for no, users in by_thread.items()
            if len(users) >= 8 and len(set(users)) >= 4]
    return max(hits, default=None)


def monitor(api, now, state, previous):
    history = [[ts, obs] for ts, obs in state.get("history", []) if 0 < now - ts <= 36 * HOUR][-39:]
    alerts = {(a["repo"].lower(), a["kind"]): a for a in previous.get("alerts", [])
              if 0 <= now - epoch(a["at"]) < 48 * HOUR}
    active, snapshot = {}, {}
    checked_comments = 0
    warmups = 0
    for key, tags, row, last in discover(api, now, state.get("active", {})):
        repo = row["full_name"]
        active[key] = [last, tags]
        snapshot[key] = row["stargazers_count"]
        def emit(kind, title, reason, url):
            old = alerts.get((key, kind))
            at = old["at"] if old else stamp(now)
            uid = hashlib.sha256((key + kind + at).encode()).hexdigest()[:20]
            alerts[key, kind] = dict(id=uid, repo=repo, kind=kind, title=tags[0] + " · " + title,
                                      reason=reason, tags=tags, at=at, url=url, observed=stamp(now))
        reason = growth(history, key, row, now)
        if not reason and not any(key in obs and 17*HOUR<=now-ts<=31*HOUR for ts, obs in history) and warmups < 55 and snapshot[key] >= 5:
            warmups += 1
            reason = initial_stars(api, repo, snapshot[key], now)
        if reason:
            emit("stars", "GitHub 星数快速增长", reason, "https://github.com/" + repo)
        comments = api.get(f"repos/{repo}/issues/comments", since=stamp(now - 24 * HOUR),
                           sort="created", direction="desc", per_page=100)
        if not isinstance(comments, list):
            continue
        checked_comments += 1
        hit = debate(comments, repo, now)
        if hit:
            users, total, no = hit
            issue = api.get(f"repos/{repo}/issues/{no}") or {}
            if re.match(r"(?:chore|deps|build|ci)(?:\(|:)|bump \S+ from ", issue.get("title", ""), re.I):
                continue
            pr = bool(issue.get("pull_request"))
            name = "PR" if pr else "Issue" if issue else "讨论"
            emit("discussion", f"{name} #{no} 讨论升温",
                 f"24 小时内同一话题至少 {users} 人、{total} 条评论（已过滤标记的机器人账号）",
                 f"https://github.com/{repo}/{'pull' if pr else 'issues'}/{no}")
    if not snapshot or not checked_comments or (previous.get("tracked", 0) >= 12 and len(snapshot) < previous["tracked"] * .25):
        raise RuntimeError("Insufficient GitHub observations, keep the previous snapshot.")
    # A temporary lookup failure should not evict an otherwise monitored repository.
    for key, (last, tags) in state.get("active", {}).items():
        if key not in active and now - last < 26 * HOUR and len(active) < 140:
            active[key] = [last, tags]
    history.append([now, snapshot])
    report = dict(checked=stamp(now), tracked=len(snapshot), discussionsChecked=checked_comments,
                  alerts=sorted(alerts.values(), key=lambda a: a["observed"], reverse=True))
    return {"active": active, "history": history}, report


def main():
    now=dt.datetime.now(CST)
    last=read(REPORT,{}).get("checked")
    if last:
        prev=dt.datetime.fromtimestamp(epoch(last),CST)
        if prev.date()==now.date() and prev.hour>=6:
            print("Daily banner is already up to date.")
            return
    api = API()
    state, report = monitor(api, int(time.time()), read(STATE, {}), read(REPORT, {}))
    for target, obj in ((STATE, state), (REPORT, report)):
        # One line per sample so git can efficiently store incremental updates.
        def compact(item):
            return json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        text = compact(obj)
        if target == STATE:
            samples = ",\n".join(map(compact, obj["history"]))
            text = '{"active":' + compact(obj["active"]) + ',\n"history":[\n' + samples + '\n]}'
        target.write_text(text + "\n", encoding="utf8")
    print("Tracked", report["tracked"], "discussions checked", report["discussionsChecked"],
          "alerts", len(report["alerts"]), "failed requests", api.failures)
    if api.failures or report["discussionsChecked"] != report["tracked"]:
        print("::warning::Incomplete GitHub coverage for this pulse.")


if __name__ == "__main__":
    main()
