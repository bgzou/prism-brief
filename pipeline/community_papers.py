"""Read public indexes as pointers only. Verify publications against arXiv."""
from __future__ import annotations
import concurrent.futures as futures
import datetime as dt
import json
import re
import time
import urllib.parse as parse
import collect as base

INDEXES={
    "chang-xinhai/Awesome-Robot-Data-Engine":["arXiv_daily/sections/robot-centric.md","arXiv_daily/sections/simulation.md","arXiv_daily/sections/umi.md","arXiv_daily/sections/human-egocentric.md"],
    "Zweisteine96/daily-paper":["data/search-index.json"],
    "Vincentqyw/cv-arxiv-daily":["README.md"],
    "exopoiesis/arxiv-radar-physics":["data/papers-{month}.json"]
}
SOURCES={name:"https://github.com/"+name for name in INDEXES}
health={}
FOCUS=re.compile(
    r"locomotion|hand.object|tactile|bimanual|dexter|teleoperat|manipulat|in.hand|grasp|legged|humanoid|biped|quadrup|"
    r"torque|actuator|robot control|whole.body|wheel.leg|loco.manip|sim.to.real|action policy|contact.rich|"
    r"robot.*(?:motion|policy|force|tracking|learning|real.world)|(?:motion|policy|tracking|real.world).*robot|"
    r"image sensor|event camera|lensless|camera module|metalens|stacked cmos|opti(?:c|cal).*lens|pixel array|"
    r"lens assembly|smart glasses|wearable camera|telephoto|lens actuator|autofocus|optical zoom|photodiode|"
    r"spad|light field camera|image stabili[sz]ation|light.field imaging|under.display camera|image sensing",re.I)
ID=re.compile(r"^\d{4}\.\d{4,5}$")
def records(key, path):
    url=f"https://raw.githubusercontent.com/{key}/main/{path}"
    blob=base.get(url)
    if path.endswith(".md"):
        for line in blob.decode("utf8","replace").splitlines():
            if not line.startswith("|"):continue
            date=re.search(r"20\d\d-\d\d-\d\d",line[:27])
            paper=re.search(r"arxiv\.org/abs/(\d{4}\.\d{4,5})",line,re.I)
            if date and paper:yield date[0],paper[1],line.split('|')[2]
    elif "search-index" in path:
        for row in json.loads(blob)["items"]:
            if row.get("t")=="paper":yield row["date"],row["id"],row["title"]
    else:
        for code,row in json.loads(blob).items():yield row['published'],code,row['title']

def collect(today):
    health.clear()
    after=(today-dt.timedelta(days=6)).isoformat()
    before=today.isoformat()
    def each(key):
        ids={}
        ok=0
        for template in INDEXES[key]:
            months=sorted({after[:7],before[:7]},reverse=True) if "{month}" in template else [""]
            for month in months:
                try:
                    for date,code,title in records(key,template.format(month=month)):
                        if after<=date[:10]<=before and ID.fullmatch(code) and FOCUS.search(title):
                            ids[code]=date[:10]
                    ok+=1
                except Exception as exc:
                    print("Index read failed",key,type(exc).__name__)
        health[key]=len(ids) if ok else -1
        return ids
    origins={}
    with futures.ThreadPoolExecutor(max_workers=4) as ex:
        for key,ids in zip(INDEXES,ex.map(each,INDEXES)):
            for code in ids:origins.setdefault(code,[]).append(key)
    codes=sorted(origins,reverse=True)[:180]
    out=[]
    for i in range(0,len(codes),40):
        time.sleep(3.25)
        qt=parse.urlencode(dict(id_list=",".join(codes[i:i+40]),max_results=40))
        try:
            feed=base.xml("https://export.arxiv.org/api/query?"+qt)
            rows=feed.findall("entry")
            if not rows:raise ValueError("No verified results")
        except Exception as exc:
            health["社区论文原站核验 "+str(i//40+1)]=-1
            print("arXiv check failed",type(exc).__name__)
            continue
        for row in rows:
            m=re.search(r"/abs/(\d{4}\.\d{4,5})",row.findtext("id") or "")
            if not m or m[1] not in origins:continue
            code=m[1]
            title=base.clean(row.findtext("title"),250)
            desc=row.findtext("summary") or ""
            stamp=row.findtext("published")
            if not stamp:continue
            for sec in ("motion","imaging"):
                potential=[]
                base.add(potential,today,sec,"论文",stamp,title,"arXiv","https://arxiv.org/abs/"+code,desc,boost=3)
                if not potential:continue
                item=potential[0]
                if sec=="motion":
                    if not re.search(r"humanoid|quadruped|biped|legged|retarget|robot control|dexter|bimanual|in.hand|tactile|force feedback|grasp|whole.body|actuat|robot hand|teleoperat|visual servo|impedance|locomotion|motion track|contact.rich|sim.to.real|torque",title,re.I):
                        continue
                    if re.search(r"tactile|fingertip",title,re.I):item["tags"]=(["触觉"]+item["tags"])[:3]
                if item['date']<after:continue
                origin=origins[code][0]
                item.update(via=origin,viaUrl=SOURCES[origin],alsoVia=origins[code][1:])
                out.append(item)
                break
    return out
