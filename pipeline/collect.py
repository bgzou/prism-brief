"""Prism Brief candidate collection. Feed text is untrusted and for analysis only."""
from __future__ import annotations

import concurrent.futures as futures
import datetime as dt
import email.utils
import html
import json
import os
import re
import time
import urllib.parse as url
import urllib.request as http
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

health: dict[str, int] = {}
CST = dt.timezone(dt.timedelta(hours=8))
FEEDS = {
    "IT之家": "https://www.ithome.com/rss/",
    "爱范儿": "https://www.ifanr.com/feed",
    "量子位": "https://www.qbitai.com/feed",
    "IEEE Spectrum": "https://spectrum.ieee.org/feeds/topic/robotics.rss",
    "GSMArena": "https://www.gsmarena.com/rss-news-reviews.php3",
    "Gizmochina": "https://www.gizmochina.com/feed/",
    "PetaPixel": "https://petapixel.com/feed/",
    "Image Sensors World": "https://image-sensors-world.blogspot.com/feeds/posts/default?alt=rss",
    "Android Authority": "https://www.androidauthority.com/feed/",
    "9to5Google": "https://9to5google.com/feed/",
    "9to5Mac": "https://9to5mac.com/feed/",
    "Tom’s Guide": "https://www.tomsguide.com/feeds/tag/phones",
    "Digital Camera World": "https://www.digitalcameraworld.com/feeds.xml",
    "PhoneArena": "https://www.phonearena.com/feed",
    "TechRadar": "https://www.techradar.com/feeds/tag/cameras",
    "The Robot Report": "https://www.therobotreport.com/feed/",
}
RELEASES = {
    "mujocolab/mjlab": ("motion", ["运动控制", "仿真训练"]),
    "isaac-sim/IsaacLab": ("motion", ["仿真训练", "实机迁移"]),
    "leggedrobotics/rsl_rl": ("motion", ["强化学习", "仿真训练"]),
    "google-deepmind/mujoco": ("motion", ["动力学", "仿真训练"]),
    "unitreerobotics/unitree_sdk2": ("motion", ["运动控制", "部署"]),
    "darktable-org/darktable": ("imaging", ["计算摄影", "RAW"]),
    "prophesee-ai/openeb": ("imaging", ["事件相机", "传感器"]),
    "gyroflow/gyroflow": ("imaging", ["防抖", "视频"]),
    "bjzhou/PhotonCamera": ("imaging", ["移动影像", "计算摄影"]),
}
QUERIES = {
    "motion": 'cat:cs.RO AND (ti:humanoid OR ti:legged OR ti:quadruped OR ti:"whole-body" OR ti:locomotion OR ti:"sim-to-real" OR ti:bipedal OR ti:"dexterous hand")',
    "imaging": '(cat:cs.CV OR cat:eess.IV OR cat:physics.optics) AND (ti:smartphone OR ti:"event camera" OR ti:"image sensor" OR ti:"image signal processor" OR ti:"mobile photography" OR ti:"computational photography" OR ti:"image stabilization" OR ti:"low-light" OR ti:"RAW image" OR ti:"HDR imaging" OR ti:"camera phones" OR ti:"wearable camera" OR ti:deblurring OR ti:ISP OR ti:"rolling shutter" OR ti:"lensless" OR ti:"optical zoom" OR ti:"vision sensor")',
}
SEARCHES = {
    "motion": ["humanoid locomotion", "legged robot", "quadruped control", "whole-body control"],
    "imaging": ['"event camera"', '"computational photography"', '"mobile photography"', '"RAW denoising"'],
}
TOPICS = {
    "motion": {
        "轮足": r"wheel(?:ed)?[- ]?(?:leg|biped|quadruped)|轮腿|轮足|轮式人形|轮式四足|go2[- ]?w\b",
        "四足": r"quadruped|robot(?:ic)? dog|四足|机器狗|\bgo[12]\b",
        "楼梯": r"stair|爬楼|楼梯|台阶",
        "多地形": r"terrain|obstacle traversal|越障|多地形|复杂地形",
        "全身控制": r"whole[- ]body|\bwbc\b|全身控制|全身运控",
        "实机迁移": r"sim[- ]?(?:to|2)[- ]?real|system identification|实机迁移|系统辨识",
        "运动控制": r"locomotion|motion control|motor control|运动控制|运控|步态|平衡控制|gait\b",
        "灵巧手": r"dexterous (?:hand|manipulation)|灵巧手",
        "球类运动": r"ping.pong|table tennis|football|badminton|乒乓|羽毛球|足球",
        "双足": r"biped|双足",
        "人形": r"humanoid|人形",
        "强化学习": r"reinforcement learning|强化学习",
    },
    "imaging": {
        "事件相机": r"event[- ](?:based camera|camera|vision|sensor)|neuromorphic vision|事件相机|事件视觉",
        "影像传感器": r"image sensor|camera sensor|vision sensor|图像传感器|影像传感器|堆栈式传感器|滚动快门|rolling shutter|global shutter|\b(?:CMOS|SPAD|ISOCELL)\b",
        "变焦": r"periscope|telephoto|optical zoom|潜望|长焦|光学变焦|可变光圈",
        "防抖": r"stabili[sz]ation|\bOIS\b|光学防抖|视频防抖",
        "可穿戴": r"smart glasses|camera glasses|wearable camera|AI ?眼镜|智能眼镜|拍摄眼镜",
        "空间影像": r"spatial (?:video|photo|image)|glasses-free 3D|空间照片|空间视频|空间影像",
        "新形态": r"action cam|360 camera|lensless|pocket camera|gimbal camera|无透镜|运动相机|全景相机|云台相机|影像套件|外接镜头",
        "计算摄影": r"computational photography|image signal process|\bISP\b|RAW image|demosaic|RAW denois|HDR imag|计算摄影|影像芯片|图像信号处理|影像算法|多帧融合",
        "低照度": r"low[- ]light|night mode|低照度|暗光|夜拍|夜景模式",
        "运动抓拍": r"deblur|burst photograph|运动抓拍|去模糊",
        "移动影像": r"phone camera|camera phone|mobile photography|smartphone photography|手机影像|手机摄影|手机拍摄|主摄|样张|超广角",
    }
}
EXCLUDE = re.compile(r"\b(?:medical|endoscop\w*|surgical|satellite|microscop\w*|surveillance|security camera|remote sensing|autonomous driving|underwater|animation|dataset survey|myocard\w*)\b|遥感|车载|snake robot|soft.body locomotion|exoskeleton|安防|医疗|监控摄像|手术机器人", re.I)
HYPE = re.compile(r"\b(?:leaks?|leaked|rumou?r\w*|tipped|reportedly|allegedly|could|might|deals?|discount|coupon|guide|giveaway|leaker|rumored|best|predictions?|winners? and losers?|top \d+|vs\.?)\b|据传|传闻|或将|有望|疑似|预计|爆料|曝光图|网传|谍照|优惠|开抢|促销|补贴|早报|晚报|周报|盘点|大促|降价|值得买|购买指南|all i want|year in review|early-20[0-9]{2}|wish list|wishlist|save [£$€]|[%] off|预告|即将|将于|下周|号称|首发预热", re.I)
DEVICE = re.compile(r"iphone|pixel \d|galaxy|xiaomi|vivo|oppo|smartphone|android|huawei|phone|手机|华为|小米|荣耀|影像旗舰|相机|camera|镜头|glasses", re.I)
LEG = re.compile(r"robot|locomotion|legged|biped|quadruped|humanoid|unitree|mjlab|机器狗|机器人|机器犬|人形|宇树|智元|轮足|四足|双足|灵巧手|云深处", re.I)
MOTOR = re.compile(r"control|locomotion|stair|whole.body|gait|balance|walking|walks|motion tracking|legs|wheels|dynamics|table tennis|ping.pong|terrain|actuator|球|步态|运控|运动控制|爬楼|移动|越障|关节|步行|行走|平衡|奔跑|轮式|轮足|落地|部署", re.I)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.hidden = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean(raw, cap=2200):
    p = _Text()
    p.feed(str(raw or "")[:60000])
    p.close()
    return " ".join(html.unescape(" ".join(p.parts)).split())[:cap]


def link(raw):
    u = url.urlsplit(raw.strip())
    if u.scheme not in ("https", "http") or not u.hostname or u.username or u.password:
        return ""
    params = [(k, v) for k, v in url.parse_qsl(u.query) if not k.lower().startswith(("utm_", "fbclid", "gclid"))]
    return url.urlunsplit(("https", u.netloc, u.path, url.urlencode(params), ""))


def published(stamp):
    try:
        parsed = dt.datetime.fromisoformat(stamp.strip().replace("Z", "+00:00"))
    except ValueError:
        parsed = email.utils.parsedate_to_datetime(stamp.strip())
    return parsed.date()


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(address, github=False):
    headers = {"User-Agent": "PrismBrief/1.0 (public research digest)"}
    if github:
        if url.urlsplit(address)[:2] != ("https", "api.github.com"):
            raise ValueError("unexpected GitHub host")
        headers["Accept"] = "application/vnd.github+json"
        if os.getenv("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    opener = http.build_opener(NoRedirect()) if github else http.build_opener()
    with opener.open(http.Request(address, headers=headers), timeout=12) as resp:
        data = resp.read(5_000_001)
        if len(data) > 5_000_000:
            raise ValueError("oversized response")
        return data


def xml(address):
    raw = get(address)
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("unexpected XML declarations")
    doc = ET.fromstring(raw)
    if doc.tag.split("}")[-1] not in ("feed", "rss", "RDF"):
        raise ValueError("invalid feed")
    for tag in doc.iter():
        tag.tag = tag.tag.split("}")[-1]
    return doc


def match(section, kind, title, text):
    if EXCLUDE.search(title) or (kind == "产业" and HYPE.search(title)):
        return []
    focus = title + " " + text[:280]
    if section == "motion":
        if not LEG.search(focus) or not MOTOR.search(title + " " + text[:650]):
            return []
        if kind == "产业" and not (LEG.search(title) or MOTOR.search(title)):
            return []
    elif kind == "产业":
        if not DEVICE.search(title) and not any(re.search(p, title, re.I) for p in TOPICS[section].values()):
            return []
        if re.search(r"耳机|手表|tablet|watch \d|front camera|security|camera app update|laptop", title, re.I):
            return []
    tags = [name for name, patt in TOPICS[section].items() if re.search(patt, focus, re.I)]
    if section == "imaging" and "可穿戴" in tags and not re.search(r"camera|photo|拍摄|摄像头|影像|镜头|录像", focus, re.I):
        return []
    if section == "motion" and set(tags) <= {"人形", "强化学习"} and not MOTOR.search(title):
        return []
    return tags[:3]


def add(out, today, section, kind, stamp, title, source, address, text, fixed=None, boost=0):
    try:
        date = published(stamp)
        age = (today - date).days
        if not 0 <= age <= 7:
            return
        target = link(address)
        title, text = clean(title, 250), clean(text)
        if not target or not title or len(text) < 28:
            return
        tags = fixed or match(section, kind, title, text)
        if not tags:
            return
        if len(tags) == 1:
            tags.append({"motion": "机器人", "imaging": "消费影像"}[section])
        score = 83 - age * 2 + boost
        if re.search(r"real.world|hardware|real.robot|on.device|实机|真机|实测|样张|量产|开售|部署|released|hands.on", text + " " + title, re.I):
            score += 5
        if any(t in tags for t in ["轮足", "楼梯", "影像传感器", "事件相机", "全身控制", "实机迁移"]):
            score += 4
        out.append(dict(section=section, kind=kind, date=date.isoformat(), title=title, source=source,
                        url=target, text=text, tags=tags, score=max(60, min(score, 99)), links=[]))
    except (ValueError, TypeError, IndexError, OverflowError):
        return


def news(today, source, address):
    result = []
    doc = xml(address)
    for row in doc.iter("item"):
        stamp = row.findtext("pubDate") or row.findtext("date")
        href = row.findtext("link")
        if not stamp or not href:
            continue
        title = row.findtext("title")
        excerpt = row.findtext("description") or ""
        if len(clean(excerpt)) < 95 and row.findtext("encoded"):
            excerpt = row.findtext("encoded")
        for section in ("motion", "imaging"):
            before = len(result)
            add(result, today, section, "产业", stamp, title, source, href, excerpt)
            if len(result) != before:
                break
    return result


def papers(today, section):
    query = url.urlencode(dict(search_query=QUERIES[section], start=0, max_results=100,
                               sortBy="submittedDate", sortOrder="descending"))
    doc = xml("https://export.arxiv.org/api/query?" + query)
    out = []
    for row in doc.iter("entry"):
        title = row.findtext("title") or ""
        if title.lower() == "error":
            raise ValueError("arXiv error")
        paper = re.search(r"/abs/(\d{4}\.\d{4,5})", row.findtext("id") or "")
        if not paper or not row.findtext("published"):
            continue
        add(out, today, section, "论文", row.findtext("published"), title, "arXiv",
            "https://arxiv.org/abs/" + paper[1], row.findtext("summary"), boost=3)
    return out


def latest_rss(today, section, category):
    out = []
    doc = xml("https://rss.arxiv.org/rss/" + category)
    for item in doc.iter("item"):
        text = item.findtext("description") or ""
        if not item.findtext("pubDate") or not item.findtext("link"):
            continue
        if re.search(r"Announce Type:\s*replace", text, re.I):
            continue
        add(out, today, section, "论文", item.findtext("pubDate"), item.findtext("title"), "arXiv",
            item.findtext("link"), text.split("Abstract:")[-1], boost=2)
    return out


def github(path):
    return json.loads(get("https://api.github.com/" + path, github=True))


def release(today, repo):
    row = github("repos/" + repo + "/releases/latest")
    out = []
    if not row.get("prerelease") and not row.get("draft") and not re.search(r"nightly|snapshot", row["tag_name"], re.I):
        section, tags = RELEASES[repo]
        add(out, today, section, "开源", row["published_at"], repo.split("/")[-1] + " " + row["tag_name"],
            "GitHub Releases", row["html_url"], row.get("body"), fixed=tags, boost=5)
    return out


def release_atom(today, repo):
    # Atom supplies update time, so explicitly label these as release-note updates.
    section, tags = RELEASES[repo]
    out = []
    doc = xml("https://github.com/" + repo + "/releases.atom")
    for row in doc.iter("entry"):
        href = row.find("link")
        title = row.findtext("title") or ""
        if href is None or not row.findtext("updated"):
            continue
        target = href.get("href") or ""
        if "/releases/tag/" not in target or re.search(r"nightly|snapshot|alpha|beta|pre[-_ ]?release|(?:^|[.-])rc[0-9]", title + " " + target, re.I):
            continue
        project = repo.split("/")[-1]
        if project.casefold() not in title.casefold():
            title = project + " " + title
        add(out, today, section, "开源", row.findtext("updated"), title, "GitHub 版本说明更新",
            target, row.findtext("content"), fixed=tags, boost=2)
        if out:
            break
    return out


def repos(today, section, keyword):
    query = keyword + " created:>=" + (today - dt.timedelta(days=7)).isoformat() + " stars:>=2 fork:false archived:false"
    result = github("search/repositories?" + url.urlencode(dict(q=query, sort="stars", per_page=12)))
    out = []
    for row in result["items"]:
        if row.get("fork") or not row.get("language") or row.get("size", 0) < 20:
            continue
        title = row["full_name"]
        text = row.get("description") or ""
        if re.search(r"awesome[-_ ]|survey|paper[-_ ]?list|newsletter|daily|[-_]skill|[-_]edu|tutorial|curriculum", title + " " + text, re.I):
            continue
        add(out, today, section, "开源", row["created_at"], title, "GitHub 新仓库", row["html_url"], text)
    return out


def collect() -> list[dict]:
    """Collect original dated candidates. A negative health entry indicates a failed source."""
    health.clear()
    today = dt.datetime.now(CST).date()

    def run(label, fn, *args):
        try:
            rows = fn(today, *args)
            health[label] = len(rows)
            return rows
        except Exception:
            health[label] = -1
            return []

    def arxiv():
        output = []
        for section in QUERIES:
            rows = run("arXiv " + section, papers, section)
            output.extend(rows)
            if not rows:
                for cat in (["cs.RO"] if section == "motion" else ["cs.CV", "eess.IV"]):
                    time.sleep(3.2)
                    output.extend(run("arXiv RSS " + cat, latest_rss, section, cat))
            if section != "imaging":
                time.sleep(3.2)
        return output

    def versions(repo):
        rows = run(repo, release, repo)
        if health[repo] < 0:
            return run(repo + " Atom", release_atom, repo)
        return rows

    def search():
        output = []
        for section, keys in SEARCHES.items():
            for keyword in keys:
                output.extend(run("GitHub " + keyword, repos, section, keyword))
                time.sleep(1.0)
        return output

    with futures.ThreadPoolExecutor(max_workers=7) as pool:
        jobs = [pool.submit(arxiv), pool.submit(search)]
        jobs.extend(pool.submit(run, name, news, name, address) for name, address in FEEDS.items())
        jobs.extend(pool.submit(versions, repo) for repo in RELEASES)
        rows = [item for job in jobs for item in job.result()]
    unique = {}
    for row in sorted(rows, key=lambda r: (r["score"], r["date"]), reverse=True):
        unique.setdefault(row["url"], row)
    return list(unique.values())


if __name__ == "__main__":
    candidates = collect()
    print(json.dumps(health, ensure_ascii=False))
    for item in candidates:
        print(item["section"], item["kind"], item["score"], item["date"], item["title"][:110])
