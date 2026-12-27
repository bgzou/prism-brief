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

import radar

health: dict[str, int] = {}
community_report = {}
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
    "prophesee-ai/openeb": ("imaging", ["事件相机", "传感器"]),
    "luxonis/depthai-core": ("imaging", ["双目相机", "深度传感"]),
}
MOTION_QUERIES = {
    "灵巧手": 'ti:dexterous OR ti:"in-hand" OR ti:"robot hand" OR ti:"robotic hand" OR ti:"multi-fingered" OR abs:"dexterous hands" OR abs:"dexterous manipulation" OR abs:"in-hand manipulation" OR abs:"dexterous hand" OR ti:"hand retargeting" OR ti:"hand teleoperation"',
    "双足": 'ti:humanoid OR ti:bipedal OR ti:biped OR abs:bipedal OR abs:"humanoid locomotion" OR abs:"humanoid robots" OR abs:"humanoid robot" OR abs:"humanoid control" OR abs:"biped robots"',
    "四足": 'ti:quadruped OR ti:quadrupedal OR abs:quadruped OR abs:quadrupedal OR abs:quadrupeds OR abs:"robot dog" OR abs:"four-legged" OR abs:"legged robot" OR abs:"legged robots"',
    "轮足": 'ti:"wheel-legged" OR ti:"wheeled-legged" OR ti:"wheel-leg" OR ti:"wheeled biped" OR abs:"wheel-legged" OR abs:"wheeled-legged" OR abs:"wheel-leg" OR abs:"wheeled biped" OR abs:"wheeled humanoid" OR abs:"wheeled quadruped" OR abs:"legged-wheeled" OR abs:"wheeled legged" OR abs:"wheel legged" OR abs:"wheeled legs"',
    "通用运控": 'ti:locomotion OR ti:gait OR ti:"whole-body" OR ti:"motion control" OR ti:"trajectory tracking" OR ti:"impedance control" OR ti:"force control" OR ti:"balance control" OR ti:"motion tracking" OR ti:"sim-to-real" OR ti:"torque control" OR ti:"model predictive control" OR ti:"contact-rich" OR ti:"manipulator control" OR ti:"legged robots"',
}
IMAGING_QUERIES = {
    "光学与驱动": 'ti:"optical zoom" OR ti:"folded optics" OR ti:"metalens" OR ti:"camera lens" OR ti:"liquid lens" OR ti:telephoto OR ti:"optical image stabilization" OR ti:"variable aperture" OR ti:"lens actuator" OR ti:"imaging optics" OR ti:"lens design" OR ti:"autofocus actuator" OR ti:"tunable lens"',
    "传感器": 'ti:"image sensor" OR ti:"event sensor" OR ti:"pixel circuit" OR ti:"event camera" OR ti:"global shutter" OR ti:"SPAD array" OR ti:"stacked CMOS" OR ti:"time-of-flight camera" OR ti:"depth sensor" OR ti:"polarization camera"',
    "整机与形态": 'ti:"under-display camera" OR ti:"wearable camera" OR ti:"lensless" OR ti:"smart glasses" OR ti:"camera module" OR ti:"light field camera" OR ti:"stereo camera" OR ti:"smartphone camera" OR ti:"miniature camera" OR ti:"panoramic camera" OR ti:"mobile camera" OR ti:"compact camera"',
}
QUERIES = {
    "motion": "cat:cs.RO AND (" + MOTION_QUERIES["通用运控"] + ")",
    "imaging": ' OR '.join(IMAGING_QUERIES.values())
}
SEARCHES = {
    "motion": [
        "humanoid locomotion", "legged robot", "quadruped", "whole-body control",
        "dexterous hand", "dexterous manipulation", "in-hand manipulation", "bipedal",
        "wheel-legged", "wheeled-legged", "robot motion control", "humanoid control",
        "biped", "轮足", "灵巧手", "四足 机器人",
    ],
    "imaging": ['"event camera"', '"camera module"', '"camera hardware"', '"open source camera"', '"image sensor"', '"wearable camera"', '"lens actuator"'],
}
TOPICS = {
    "motion": {
        "轮足": r"wheel(?:ed|s)?[- ]?(?:leg|biped|quadruped|humanoid|foot|limb)|leg(?:ged|s)?[- ]?wheel|wheel[- ]and[- ]leg|轮腿|轮足|轮式人形|轮式双足|轮式四足|go2[- ]?w\b",
        "灵巧手": r"dexterous[- ](?:\w+[- ]){0,2}(?:hand|manipulat|grasp)|(?:multi[- ]?finger\w*|robot(?:ic)?|anthropomorphic|shadow|allegro|leap|inspire|dex|evo|ability)[- ]?hand|in[- ]hand[- ](?:manipulat|reorient|rotat|object)|hand[- ](?:retarget|teleoperat)|\bdexhand|灵巧手|灵巧操作|多指手|手内操作|机械手指",
        "四足": r"quadruped|four[- ]legged|robot(?:ic)?[- ]dog|四足|机器狗|机器犬|\b(?:go[12]|anymal|aliengo|mini cheetah|spot robot)\b",
        "双足": r"biped|two[- ]legged|双足|两足|\b(?:cassie|unitree [gh]1)\b",
        "人形": r"humanoid|人形|仿人机器人",
        "楼梯": r"stair|爬楼|楼梯|台阶",
        "多地形": r"terrain|obstacle traversal|越障|多地形|复杂地形",
        "全身控制": r"whole[- ]body|\bwbc\b|全身控制|全身运控",
        "实机迁移": r"sim[- ]?(?:to|2)[- ]?real|system identification|实机迁移|系统辨识",
        "力控": r"impedance|admittance|force control|torque control|阻抗控制|导纳控制|力控|力矩控制",
        "运动控制": r"locomotion|motion control|motor control|运动控制|运控|步态|平衡控制|gait\b",
        "机械臂": r"robot(?:ic)? arm|manipulator|机械臂",
        "球类运动": r"ping.pong|table tennis|football|badminton|乒乓|羽毛球|足球",
        "强化学习": r"reinforcement learning|强化学习",
    },
    "imaging": {
        "专利": r"专利|patent(?:ed|s)?\b",
        "潜望与变焦": r"periscop|telephoto|optical zoom|folded (?:optics|optical)|潜望|长焦|光学变焦|连续变焦|折叠光路|棱镜",
        "光圈与镜组": r"metalens|aperture|lens design|imaging optics|camera lens|liquid lens|tunable lens|光圈|镜组|液态镜头|超透镜|非球面|可变焦距|镜片|超广角",
        "驱动与防抖": r"optical imag\w* stabili[sz]|\b(?:OIS|VCM)\b|lens actuator|autofocus actuator|sensor.shift|voice coil motor|光学防抖|传感器位移|音圈马达|对焦马达|镜头驱动|悬丝",
        "模组结构": r"camera module|camera hardware|open source camera|camera assembly|camera bump|camera island|camera teardown|lens barrel|摄像模组|摄像头模组|镜头模组|相机模组|影像模组|相机凸起|镜头凸起|影像拆解|镜筒",
        "前摄与屏下": r"under.display camera|selfie camera|front camera|pop.up camera|屏下摄像|升降镜头|前置摄像头|前摄镜头",
        "事件相机": r"event[- ](?:based camera|camera|vision|sensor)|neuromorphic vision|事件相机|事件视觉|事件传感",
        "影像传感器": r"image sensor|camera sensor|vision sensor|图像传感器|影像传感器|堆栈式传感器|滚动快门|rolling shutter|global shutter|pixel circuit|全局快门|像素结构|堆叠传感器|\b(?:CMOS|CIS|SPAD|ISOCELL)\b",
        "深度与多摄": r"depth sensor|time.of.flight camera|light field camera|stereo camera|polarization camera|\bToF\b|双目相机|偏振相机|光场相机|深度相机|多摄模组|多光谱相机",
        "可穿戴": r"smart glasses|camera glasses|wearable camera|AI ?眼镜|智能眼镜|拍摄眼镜|胸戴相机|可穿戴相机",
        "空间影像": r"spatial (?:video|photo|image|camera)|glasses.free 3D|空间相机|空间照片|空间视频|空间影像",
        "相机新形态": r"action cam|360 camera|lensless|pocket camera|gimbal camera|panoramic camera|miniature camera|compact camera|modular camera|无透镜|运动相机|全景相机|云台相机|口袋相机|磁吸相机|模块化相机|影像套件|外接镜头|增距镜|可拆卸镜头",
        "手机模组": r"smartphone camera|mobile camera|phone camera|camera phone|手机影像硬件|手机镜头|手机摄像头|主摄",

    }
}
EXCLUDE = re.compile(r"\b(?:medical|endoscop\w*|surgical|satellite|microscop\w*|surveillance|security camera|remote sensing|autonomous driving|underwater|animation|dataset survey|myocard\w*)\b|遥感|车载|snake robot|soft.body locomotion|exoskeleton|安防|医疗|监控摄像|手术机器人", re.I)
HYPE = re.compile(r"\b(?:leaks?|leaked|rumou?r\w*|tipped|reportedly|allegedly|could|might|deals?|discount|coupon|guide|giveaway|leaker|rumored|best|predictions?|winners? and losers?|top \d+|vs\.?)\b|据传|传闻|或将|有望|疑似|预计|爆料|曝光图|网传|谍照|优惠|开抢|促销|补贴|早报|晚报|周报|盘点|大促|降价|值得买|购买指南|all i want|year in review|early-20[0-9]{2}|wish list|wishlist|save [£$€]|[%] off|预告|即将|将于|下周|号称|首发预热", re.I)
DEVICE = re.compile(r"iphone|pixel \d|galaxy|xiaomi|vivo|oppo|smartphone|android|huawei|phone|手机|华为|小米|荣耀|影像旗舰|相机|camera|镜头|glasses", re.I)
LEG = re.compile(r"robot|locomotion|legged|biped|quadruped|humanoid|unitree|mjlab|manipulator|exoskeleton|drone|quadrotor|hexapod|机器狗|机器人|机器犬|人形|宇树|智元|轮足|四足|双足|灵巧手|云深处|机械臂|外骨骼|无人机", re.I)
MOTOR = re.compile(
    r"control|locomotion|stair|whole.body|gait|balanc|walking|walks|legs|wheels|dynamics|table tennis|ping.pong|terrain|actuat|"
    r"grasp|manipulat|reorient|retarget|teleoperat|dexterous|tactile|dextrous|in.hand|finger|contact.rich|"
    r"motion (?:track|imitation|planning|generation|policy|retarget)|trajectory|torque|impedance|admittance|"
    r"motor skill|motor polic|sim.to.real|sim2real|system identification|jumping|running|footstep|foot placement|kinematic|"
    r"步态|运控|运动控制|爬楼|移动|越障|关节|步行|行走|平衡|奔跑|轮式|轮足|部署|灵巧|抓取|触觉|操作|力控|遥操|模仿|踢球|打球", re.I)
MORPHOLOGY = ("轮足", "灵巧手", "四足", "双足", "人形")
CODE = re.compile(
    r"(?<![\w./:@-])(?:https?://)?(?:www\.)?github\.com/"
    r"([a-z0-9-]+/[a-z0-9._-]+)(?=$|[\s/#?.,;:!)}\]>'\x22，。；、）])", re.I | re.ASCII)


def paper_code(raw):
    links = {}
    for match in CODE.finditer(raw or ""):
        repo = radar.repository("https://github.com/" + match[1].rstrip("."))
        if repo and repo.lower() not in links:
            label = "代码仓库" if not links else "代码仓库 " + str(len(links) + 1)
            links[repo.lower()] = {"label": label, "url": "https://github.com/" + repo}
    return list(links.values())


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
    if kind == "产业" and HYPE.search(title):
        return []
    focus = title + " " + text[:280]
    if section == "motion":
        # Repository slugs often hold the only useful content for brand-new projects.
        title = re.sub(r"[_-]+", " ", title)
        focus = title + " " + re.sub(r"[_-]+", " ", text if kind != "产业" else text[:650])
        patterns = TOPICS["motion"]
        shape = [k for k in MORPHOLOGY if re.search(patterns[k], focus, re.I)]
        if not (shape or LEG.search(focus)):
            return []
        if kind == "产业":
            if EXCLUDE.search(title) or not (LEG.search(title) or MOTOR.search(title)):
                return []
        if not MOTOR.search(focus) and not (shape and (
            kind == "开源" or re.search(r"skill learning|policy|policies|agility|agile|climbing|rollout|imitation|standing|traversal|recovery|parkour|acrobat|falling|推扰|抗扰|越野|翻滚|跳跃|强化学习", focus, re.I)
        )):
            return []
        tags = [k for k, p in patterns.items() if re.search(p, focus, re.I)]
        # A morphology named in the title wins over platforms cited in passing.
        tags.sort(key=lambda k: (k not in MORPHOLOGY, not re.search(patterns[k], title, re.I)))
        if not tags or (len(tags) < 3 and not any(t in tags for t in ("全身控制", "运动控制", "力控"))):
            tags.append("运动控制")
        return tags[:3]
    if EXCLUDE.search(title):
        return []
    if kind == "产业":
        if not DEVICE.search(title) and not any(re.search(p, title, re.I) for p in TOPICS[section].values()):
            return []
        if re.search(r"security camera|camera app update|软件更新|滤镜包", title, re.I):
            return []
    tags = [name for name, patt in TOPICS[section].items() if re.search(patt, focus, re.I)]
    if not tags or tags==["专利"]:return []
    photo=title+" "+text[:950]
    if kind in ("论文","开源"):
        if not re.search(r"hardware|prototype|camera module|camera board|lens design|optical design|sensor design|fabricat|pixel pitch|pixel circuit|stacked|readout|image sensor|metalens|lensless|aperture|lens actuator|CMOS|低功耗|镜组|芯片|驱动|传感器|模组|camera driver|optics|camera system|open.source camera|camera hardware|PCB|firmware|camera rig|microcontroller|lens array|optical zoom|shutter pixel|SPAD",photo,re.I):return []
        if re.search(r"dataset|depth estimation|object detection|image enhancement|reconstruction with|image restoration|recognition|tracking with|pose estimation|deblurr|denois",title,re.I) and not re.search(r"prototype|fabricat|chip design|new sensor|we built",photo,re.I):return []
    if section == "imaging" and "可穿戴" in tags and not re.search(r"camera|photo|拍摄|摄像头|影像|镜头|录像", focus, re.I):
        return []
    return tags[:3]


def add(out, today, section, kind, stamp, title, source, address, text, fixed=None, boost=0):
    try:
        date = published(stamp)
        age = (today - date).days
        if not 0 <= age <= 7:
            return
        target = link(address)
        links = paper_code(text) if kind == "论文" else []
        title, text = clean(title, 250), clean(text)
        if not target or not title:
            return
        if section == "motion" and kind == "开源":
            text = text or title
        elif len(text) < 28:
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
                        url=target, text=text, tags=tags, score=max(60, min(score, 99)), links=links))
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


def papers(today, section, terms=None):
    expression = QUERIES[section]
    if section=="imaging":
        expression = "(cat:cs.CV OR cat:eess.IV OR cat:physics.optics OR cat:eess.SP OR cat:physics.ins-det) AND (" + (terms or expression) + ")"
    elif terms:
        expression = "(cat:cs.RO OR cat:eess.SY OR cat:cs.SY OR cat:cs.LG) AND (" + terms + ")"
    query = url.urlencode(dict(search_query=expression, start=0, max_results=150,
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
    since = today - dt.timedelta(days=7)
    if section == "motion":
        # Include old projects with new activity. A push is not a software release.
        query = keyword + " pushed:>=" + since.isoformat() + " fork:false archived:false"
        sort, limit = "updated", 65
    else:
        query = keyword + " created:>=" + since.isoformat() + " stars:>=2 fork:false archived:false"
        sort, limit = "stars", 12
    result = github("search/repositories?" + url.urlencode(dict(q=query, sort=sort, per_page=limit)))
    out = []
    for row in result["items"]:
        if row.get("fork") or row.get("archived") or row.get("private") or not row.get("size"):
            continue
        if section != "motion" and (not row.get("language") or row["size"] < 20):
            continue
        title = row["full_name"]
        if radar.repository(row["html_url"]) != title:
            continue
        text = row.get("description") or ""
        if re.search(r"awesome[-_ ]|survey|paper[-_ ]?list|newsletter|daily|[-_]skill$|[-_]edu|tutorial|curriculum", title + " " + text, re.I):
            continue
        stamp, source = row["created_at"], "GitHub 新仓库"
        if section == "motion":
            if published(stamp) < since:
                stamp, source = row.get("pushed_at"), "GitHub 近期推送"
                if not stamp:
                    continue
            topics = ", ".join(row.get("topics", [])[:12])
            if topics:
                text += (" · " if text else "") + topics
        add(out, today, section, "开源", stamp, title, source, row["html_url"], text,
            boost=-6 if source == "GitHub 近期推送" else 0)
        if out and out[-1]["url"]==row["html_url"]:
            out[-1]["stars"]=row.get("stargazers_count",0)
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
        backup = False
        for topic, terms in MOTION_QUERIES.items():
            label = "arXiv " + topic
            output.extend(run(label, papers, "motion", terms))
            backup |= health[label] < 0
            time.sleep(3.2)
        if backup or not output:
            output.extend(run("arXiv RSS cs.RO", latest_rss, "motion", "cs.RO"))
            time.sleep(3.2)
        rows = []
        for i,(topic,terms) in enumerate(IMAGING_QUERIES.items()):
            if i:time.sleep(3.2)
            rows.extend(run("arXiv "+topic, papers, "imaging", terms))
        output.extend(rows)
        if not rows:
            for category in ("cs.CV", "eess.IV"):
                time.sleep(3.2)
                output.extend(run("arXiv RSS " + category, latest_rss, "imaging", category))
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
                time.sleep(2.1 if os.getenv("GITHUB_TOKEN") else 6.1)
        return output

    import patents
    with futures.ThreadPoolExecutor(max_workers=7) as pool:
        jobs = [pool.submit(arxiv), pool.submit(search),pool.submit(run,"USPTO 专利授权",patents.collect)]
        jobs.extend(pool.submit(run, name, news, name, address) for name, address in FEEDS.items())
        jobs.extend(pool.submit(versions, repo) for repo in RELEASES)
        rows = [item for job in jobs for item in job.result()]
    unique = {}
    for row in sorted(rows, key=lambda r: (r["score"], r["date"]), reverse=True):
        address = row["url"]
        if row["kind"] == "论文":
            address = re.sub(r"v[0-9]+$", "", address)
            row["url"] = address
        unique.setdefault(address, row)
    import curated_motion, curated_imaging, community_papers
    from build import key
    direct={key(x["url"]):x for x in unique.values()}
    stats={}
    extra=set()
    community_report.clear()
    for module in (community_papers,curated_motion,curated_imaging):
        if module==curated_motion:time.sleep(3.3)
        try:linked=module.collect(today)
        except Exception as e:
            print("Community check failed",module.__name__,type(e).__name__)
            health[module.__name__]=-1
            continue
        for name,n in module.health.items():
            health[name]=n
            stats[name]={"hits":0,"extra":0,"available":n>=0}
        for row in linked:
            if row.get("via")==curated_imaging.VIA:
                name=row["source"]
            else:name=row["via"]
            try:k=key(row["url"])
            except ValueError:continue
            stats[name]["hits"]+=1
            if k not in direct:
                stats[name]["extra"]+=1
                direct[k]=row
                extra.add(k)
            else:
                old=direct[k]
                old.setdefault("via",row["via"])
                old.setdefault("viaUrl",row["viaUrl"])
                for link in row["links"]:
                    if link["url"] not in [l["url"] for l in old["links"]]:old["links"].append(link)
    details=[{n:x[n] for n in ("url","title","kind","section","via","date","viaUrl","source")} for k,x in direct.items() if k in extra]
    community_report.update(day=today.isoformat(),counts=stats,additional=details)
    print("Community supplement:",len(details),"unique additions")
    return list(direct.values())


if __name__ == "__main__":
    candidates = collect()
    print(json.dumps(health, ensure_ascii=False))
    for item in candidates:
        print(item["section"], item["kind"], item["score"], item["date"], item["title"][:110])
