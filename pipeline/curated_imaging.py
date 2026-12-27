"""Independent imaging hardware RSS feeds from Plenary's GitHub recommendations.

Only the reviewed feed URLs are used. Upstream lists are attribution, never
executable configuration. Article dates come from pubDate/published/date.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import re
from urllib.parse import urlsplit

from collect import HYPE, add, clean, published, xml

VIA = "plenaryapp/awesome-rss-feeds"
VIA_URL = "https://github.com/" + VIA
# Photography, Apple and Tech categories of the curated feed catalogue.
SOURCES = {
    "Engadget": "https://www.engadget.com/rss.xml",
    "Canon Rumors": "https://www.canonrumors.com/feed/",
    "AppleInsider": "https://appleinsider.com/rss/news/",
    "The Verge": "https://www.theverge.com/rss/index.xml",
    "CNET": "https://www.cnet.com/rss/news/",
}
health = {}

TOPICS = {
    "事件相机": r"\bevent[- ](?:based |driven )?(?:camera|sensor|vision)|neuromorphic (?:imaging|vision|sensor)",
    "影像传感器": r"(?:image|camera|CMOS|SPAD|stacked|global.shutter|BSI) sensor|\b(?:CIS|IMX\d{3,}|ISOCELL)\b",
    "闪烁与快门": r"\b(?:flicker|rolling.shutter|global.shutter|banding|shutter speed|readout speed)\b",
    "光学镜头": r"\b(?:lenses|lens|teleconverters?|extenders?|variable aperture|focal length|optical zoom|periscope|telephoto|ultra.wide|anamorphic)\b",
    "视频防抖": r"\b(?:OIS|EIS|IBIS|gimbal|(?:video|image|optical) stabili[sz]ation)\b",
    "计算摄影": r"computational photography|image signal processor|\b(?:ProRAW|DNG|ISP|Ultra HDR|night mode|pixel binning|demosaic)\b",
    "可穿戴影像": r"smart glasses|camera glasses|wearable camera|body.worn camera|smartglasses",
    "空间影像": r"spatial (?:photo|video|camera)|stereoscopic (?:camera|video)|3D camera|360.degree camera",
    "移动影像": r"\b(?:phone|smartphone|pixel|iphone|galaxy|xiaomi|vivo|oppo|oneplus|huawei)\b",
}
DEVICE = re.compile(r"\b(?:cameras?|mirrorless|DSLR|photography|camcorder|image sensor|computational photography|"
                    r"cinema eos|canon|nikon|fujifilm|leica|panasonic lumix|ricoh gr|dji|insta360|gopro|"
                    r"lenses|telephoto|optical zoom|smart glasses|periscope)\b", re.I)
SKIP = re.compile(r"\b(?:rumou?rs?|leaks?|speculat\w*|unreleased|predic\w*|registered|probably|allegedly|"
                  r"might|may|could|will reportedly|concept render|buying|discount|deals?|gift|savings?|"
                  r"contest|giveaway|photo of|gallery|wallpapers?|security|doorbell|spy|surveillance|"
                  r"telescope|astronom\w*|webcams?|dashcam|satellite|password|tips|favourite|favorite)\b|"
                  r"^how to |^what to |^why i |^the best ", re.I)


def classify(title, text):
    if HYPE.search(title) or SKIP.search(title):
        return []
    focus = title + " " + text[:420]
    if not DEVICE.search(title) and not (
            any(re.search(p, title, re.I) for tag, p in TOPICS.items() if tag != "移动影像")
            and DEVICE.search(focus)):
        return []
    # Generic gadget coverage mentioning a camera in passing does not qualify.
    tags = [k for k, v in TOPICS.items() if re.search(v, focus, re.I)]
    if re.search(r"\bpatents?\b|patent application", title, re.I):
        tags.insert(0, "影像专利")
    if "可穿戴影像" in tags and not re.search(r"camera|optical|capture|photography|recording", focus, re.I):
        return []
    if not tags and re.search(r"firmware|released|launched|announced|review|hands.on|autofocus|sensor", title, re.I):
        tags.append("相机硬件")
    return tags[:3]


def fetch(today, source):
    feed_url = SOURCES[source]
    domain = urlsplit(feed_url).hostname.removeprefix("www.")
    doc = xml(feed_url)
    rows = []
    for item in (*doc.iter("item"), *doc.iter("entry")):
        try:
            stamp = item.findtext("pubDate") or item.findtext("published") or item.findtext("date")
            if not stamp or not 0 <= (today - published(stamp)).days < 7:
                continue
            address = next((a.get("href") or a.text for a in item.findall("link")
                            if a.get("rel", "alternate") == "alternate"), "")
            host = urlsplit(address or "").hostname
            if not host or not (host == domain or host.endswith("." + domain)):
                continue
            title = clean(item.findtext("title"), 250)
            excerpt = max((clean(item.findtext(k)) for k in ("description", "summary", "encoded", "content")), key=len)
            tags = classify(title, excerpt)
            if not tags:
                continue
            add(rows, today, "imaging", "产业", stamp, title, source, address, excerpt,
                fixed=tags, boost=3 if any(t in tags for t in ("事件相机", "影像传感器", "影像专利")) else 0)
        except (ValueError, TypeError, AttributeError, OverflowError, IndexError):
            continue
    for row in rows:
        row.update(via=VIA, viaUrl=VIA_URL)
    return rows


def collect(today):
    health.clear()
    unique = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = {name: pool.submit(fetch, today, name) for name in SOURCES}
        for name, future in jobs.items():
            try:
                rows = future.result()
                health[name] = len(rows)
                for row in rows:
                    unique.setdefault(row["url"], row)
            except Exception:
                health[name] = -1
    return sorted(unique.values(), key=lambda r: (r["date"], r["score"]), reverse=True)
