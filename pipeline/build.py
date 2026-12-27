"""Validate the archive and build a read-only site."""
import datetime as dt, hashlib, json, re
import urllib.parse as parse
from pathlib import Path
from collections import Counter
from radar import render

def key(url):
    u=parse.urlsplit(url)
    if u.scheme!='https' or not u.hostname or u.username or u.password or any(c.isspace() for c in url):
        raise ValueError('Invalid source URL')
    slug=u.path.rstrip("/")
    if u.hostname.endswith("arxiv.org"):
        m=re.match(r"/(?:abs|pdf|html)/(\d{4}\.\d{4,5})",slug)
        if m:return "arxiv/"+m.group(1)
    params=sorted((k,v) for k,v in parse.parse_qsl(u.query) if not k.lower().startswith(("utm_","fbclid","gclid")))
    return u.hostname.lower() + (slug.lower() if u.hostname=="github.com" else slug) + ("?"+parse.urlencode(params) if params else "")

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def export(path,obj):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n',encoding="utf8")

def validate(s,day):
    if s["kind"] not in ("论文","开源","产业") or s["section"] not in ("motion","imaging"):
        raise ValueError("Unexpected category")
    if dt.date.fromisoformat(s["date"])>dt.date.fromisoformat(day):raise ValueError("Invalid date")
    for name in ("title","url","insight","summary","source"):
        if not isinstance(s[name],str) or not s[name].strip():raise ValueError("Missing "+name)
    if not 0<=s['score']<=100 or not s['tags'] or any(not isinstance(k,str) for k in s['tags']):raise ValueError("Invalid metadata")
    for l in s["links"]:key(l["url"])
    return hashlib.sha256(key(s["url"]).encode()).hexdigest()[:24]

def build():
    issues,all_items,seen=[],[],set()
    for path in sorted(Path("data/editions").glob("*.json"),reverse=True):
        issue=read(path)
        day=issue["day"]
        if day!=path.stem:raise ValueError("Invalid archive name")
        dt.datetime.fromisoformat(issue['checked'].replace('Z','+00:00'))
        rows=[]
        for s in issue["items"]:
            uid=validate(s,day)
            if uid in seen:raise ValueError("Duplicate item "+uid)
            seen.add(uid)
            rows.append(dict(s,day=day,id=uid,seen=0,saved=0))
        issues.append(dict(day=day,checked=issue["checked"],note=issue.get("note",""),count=len(rows)))
        export(Path('www/archive')/path.name,rows)
        all_items.extend(rows)
    if not all_items:raise RuntimeError("No valid data")
    export(Path("www/brief.json"),dict(issues=issues,recent=all_items[:400]))
    export(Path("www/radar.json"),render())
    export(Path("www/search.json"),all_items)
    today=dt.date.fromisoformat(issues[0]['day'])
    full={}
    def include(item):
        if item["section"]!="motion" or item["kind"] not in ("论文","开源"):return
        age=(today-dt.date.fromisoformat(item["date"])).days
        if 0<=age<=6:full[key(item["url"])]=item
    raw=Path("data/coverage.json")
    for row in (read(raw) if raw.exists() else []):include(row)
    for row in reversed(all_items):include(row)
    export(Path("www/coverage.json"),sorted(full.values(),key=lambda s:(s["date"],s["score"]),reverse=True))
    patent_index=Path("data/patents.json")
    grants=read(patent_index) if patent_index.exists() else []
    combined={key(r["url"]):r for r in grants}
    for r in reversed(all_items):
        if "专利" in r["tags"] and 0<=(today-dt.date.fromisoformat(r["date"])).days<14:
            combined[key(r["url"])]=r
    export(Path("www/patents.json"),sorted(combined.values(),key=lambda r:(r["date"],r["score"]),reverse=True))
    alerts=Path("data/pulse.json")
    export(Path("www/pulse.json"),read(alerts) if alerts.exists() else {"checked":"","tracked":0,"alerts":[]})
    status=Path("data/status.json")
    export(Path("www/status.json"),read(status) if status.exists() else {"edition":issues[0]})
    from scope import source_page
    source_page(read(status) if status.exists() else {})
    print("Archive",len(issues),"editions,",len(all_items),"items",Counter(s["kind"] for s in all_items))
if __name__=="__main__":build()
