"""Recent camera hardware grants from the USPTO Official Gazette (no API key)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from html import unescape
import re
from urllib.request import Request, urlopen

BASE = "https://patentsgazette.uspto.gov/"
# The index contains titles beside the first inventor. Other entries are cross-references.
LETTERS = "LKSCHW"
ENTRY = re.compile(r'<div class="list_item1">([^<>]*(?:<a name="[^"]+">[^<>]+</a>)?[^<>]*)'
                   r'<a href="\.\./(html/\d+-\d+/US(\d+)-(\d{8})\.html)">', re.I)
TOPICS = {
    "变焦": r"periscop|folded (?:optical|camera|lens)|optical zoom|zoom lens|telephoto|light folding|folded optics",
    "可变光圈": r"aperture (?:module|device|mechanism|assembly)|variable aperture|iris (?:module|mechanism|assembly)",
    "防抖": r"image stabili[sz]|shake correction|shake compensation|sensor.shift",
    "镜头驱动": r"lens (?:driv|mov|actuat)|camera actuator|actuator for (?:a )?camera|autofocus actuator",
    "可穿戴": r"smart glasses|camera glasses|eyewear|head.mounted|wearable camera",
    "移动镜组": r"photographing lens|imaging lens|camera lens|imaging (?:system|optical) lens|optical imaging system|optical imaging lens|lens assembly",
    "相机模组": r"camera module|camera assembly|camera device|camera housing|camera apparatus|camera system|camera unit|camera structure|lens barrel",
    "影像传感器": r"image sensor|imaging sensor|solid.state imag|photoelectric conversion (?:device|apparatus)|event.based imag",
}
VENDOR = re.compile(r"LARGAN|SUNNY OPTICAL|SAMSUNG|SONY|LG INNOTEK|LG ELECTRONICS|APPLE INC|"
                    r"OMNIVISION|HUAWEI|HONOR DEVICE|XIAOMI|VIVO MOBILE|OPPO|GUANGDONG|"
                    r"META PLATFORMS|GOOGLE LLC|CANON|NIKON|FUJIFILM|PANASONIC|"
                    r"SEMCO|AAC OPTICS|OFILM|NEWMAX|GENIUS ELECTRONIC OPTICAL|COWELL|"
                    r"SEKONIX|MITSUMI|ALPS ALPINE|SHARP KABUSHIKI|MOTOROLA|QUALCOMM", re.I)
EXCLUDE = re.compile(r"vehicle|automotive|driving.assist|automobile|endoscop|medical|surveillance|microscop|industrial|"
                     r"inspection|ophthalm|security camera|surgical|radiation|projector|lithograph|x.ray", re.I)


def fetch(path):
    req = Request(BASE + path, headers={"User-Agent": "PrismBrief/1.0 (public innovation research digest)"})
    with urlopen(req, timeout=12) as response:
        raw = response.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError("Gazette page too large")
        return raw.decode("utf-8", "replace")


def plain(text):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", text)).split())


def topic(text):
    if EXCLUDE.search(text):
        return None
    for tag, pattern in TOPICS.items():
        if re.search(pattern, text, re.I):
            return tag
    return None


def index(job):
    week, letter, today = job
    html = fetch(week + "/OG/patentee/alpha" + letter + ".html")
    rows = ENTRY.findall(html)
    if not rows or "LIST OF PATENTEES" not in html.upper():
        raise ValueError("Unexpected USPTO patentee index")
    found = []
    for raw, path, number, stamp in rows:
        day = date.fromisoformat(stamp[:4] + "-" + stamp[4:6] + "-" + stamp[6:])
        if not 0 <= (today - day).days < 14:
            continue
        text = plain(raw)
        tag = topic(text)
        if tag and VENDOR.search(text):
            found.append((day, tag, number, week + "/OG/" + path))
    return found


def detail(job):
    day, tag, number, path = job
    page = fetch(path)
    title = re.search(r'text-transform:\s*uppercase[^>]*>\s*<b>(.+?)</b>', page, re.I | re.S)
    owner = re.search(r"<b>Assigned to\s+(.+?)</b>", page, re.I | re.S)
    claim = re.search(r'<div class="claim_text_root">(.+?)</td>', page, re.I | re.S)
    code = re.search(r"<b>US ([\d,]+) (B[12])</b>", page)
    if not (title and owner and claim and code and code[1].replace(",", "") == number):
        raise ValueError("Unverified patent record")
    title, owner, claim = map(lambda m: plain(m[1]), (title, owner, claim))
    if not topic(title) or not VENDOR.search(owner):
        return None
    if tag == "可穿戴" and not re.search("camera|image sensor|image captur", title + " " + claim, re.I):
        return None
    patent = "US" + number + code[2]
    score = 89 if tag in ("移动镜组", "影像传感器") else 94
    return dict(section="imaging", kind="产业", date=day.isoformat(), source="USPTO · 专利授权",
                title=title + " (" + patent + ")", url=BASE + path,
                text=(f"USPTO 于 {day} 授权 {patent}。授权不代表产品上市。"
                      f"专利权人：{owner}。权利要求节选：{claim[:1450]}"),
                tags=["专利", tag], score=score,
                links=[{"label": "USPTO 专利全文", "url":
                        "https://ppubs.uspto.gov/pubwebapp/external.html?q=" + number + ".pn.&db=USPAT"}])


def batch(fn, jobs):
    results = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        requests = [pool.submit(fn, job) for job in jobs]
        for task in requests:
            try:
                results.append(task.result())
            except Exception as exc:
                print("USPTO", fn.__name__, type(exc).__name__)
    if not results and requests:
        raise RuntimeError("No valid USPTO " + fn.__name__ + " pages")
    return results


def collect(today: date) -> list[dict]:
    # The Gazette numbers its issues by the Tuesday's ordinal within the year.
    latest = today - timedelta(days=(today.weekday() - 1) % 7)
    weeks = ["week%02d" % ((d.timetuple().tm_yday - 1) // 7 + 1)
             for d in (latest, latest - timedelta(days=7))]
    entries = batch(index, [(w, letter, today) for w in weeks for letter in LETTERS])
    jobs = sorted(set(row for rows in entries for row in rows), reverse=True)
    # Keep the number of detail requests bounded and include a range of technologies.
    counts = {}
    chosen = []
    for row in jobs:
        tag = row[1]
        if counts.get(tag, 0) >= 3:
            continue
        counts[tag] = counts.get(tag, 0) + 1
        chosen.append(row)
    result = [r for r in batch(detail, chosen) if r]
    return sorted(result, key=lambda r: (r["date"], r["score"]), reverse=True)


def save_index(candidates, day):
    """Store factual metadata, not a copy of the patent claim."""
    import json
    from pathlib import Path
    from build import validate
    path = Path("data/patents.json")
    today = date.fromisoformat(day)
    old = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else []
    found = {r["url"]: r for r in old if 0 <= (today-date.fromisoformat(r["date"])).days < 14}
    for r in candidates:
        if r["source"]!="USPTO · 专利授权" or r["url"] in found:
            continue
        code=re.search(r"US\d+B[12]",r["title"])
        owner=re.search(r"专利权人：(.+?)。",r["text"])
        if not code or not owner:continue
        code=code[0]
        kind=r["tags"][1]
        company=owner[1].split(",")[0][:65]
        title=company+" · "+kind+"专利 "+code
        summary=company+" 的美国授权专利 "+code+"，授权日为 "+r["date"]+"。原题为 "+r["title"].split(" (US")[0]+"。"
        item={k:v for k,v in r.items() if k!="text"}
        item.update(title=title,summary=summary,original=r["title"],day=day,saved=0,seen=0,
            insight="从第一项权利要求定位"+kind+"的必要组件，再对照附图检查空间布局、装配公差和整机约束。授权本身不能证明有量产机采用。")
        item["links"]=[{"label":"专利附图与全文","url":"https://patents.google.com/patent/"+code+"/en"}]+r["links"]
        item["id"]=validate(item,day)
        found[r["url"]]=item
    data=sorted(found.values(),key=lambda x:x["date"],reverse=True)
    path.write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode())
    print("Patent records:",len(data))
