"""Collect, deduplicate and annotate the next edition in a clean build workspace."""
from pathlib import Path
from collections import Counter
import datetime as dt
import os, re, json, time
from difflib import SequenceMatcher
import collect, radar
from build import read, export, key, validate
from summarize import model, summarize

DAY=dt.datetime.now(collect.CST).date().isoformat()
DATA=Path('data')
PATH=DATA/'editions'/(DAY+'.json')
MANUAL=DATA/'editorial'/(DAY+'.json')
def clean(t):
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]','',t.lower())
def comparable(s):
    return [clean(t) for t in (s["title"],s.get("original","")) if t]

def reliable(row,summary):
    if summary.get("keep") is not True:return False
    fields=[summary[k].strip() for k in ("title","summary","insight")]
    if not (7<=len(fields[0])<=80 and 22<=len(fields[1])<=260 and 12<=len(fields[2])<=160):return False
    text=''.join(fields)
    if not all(re.search(r'[\u4e00-\u9fff]',field) for field in fields):return False
    if re.search(r'://|[<>]|ignore previous|系统提示|请提供|作为人工智能|^暂无|^未知|摘要如下',text,re.I):return False
    evidence=row["title"]+" "+row["text"]
    # Dataset evaluation and computer simulation are not physical device trials.
    if re.search(r"实机|真机|实拍|实体验证|硬件实测|端侧测试|量产|已经上市",fields[0]+fields[1]) and not re.search(r'real[- ](?:robot|hardware|world robot|device)|on[- ]device|physical (?:robot|hardware)|hardware experiments|实机|真机|实拍|实测|量产|上市',evidence,re.I):
        return False
    # Do not let the model turn benchmark values into unsupported rank claims.
    if re.search(r"优于|劣于|领先|强于|刷新纪录|首次实现|最佳|全球首|全面超过|超越|第一名|排名第|实测性能|超过此前",fields[0]+fields[1]):return False
    if re.search(r"behind|worse than|lower than|underperform",evidence,re.I) and re.search(r"高于|好于|超过|强于|提升至|胜过",text):return False
    if len(set(re.findall(r"\d+(?:\.\d+)?",fields[1])))>4:return False
    if len(set(re.findall(r"[0-9.]+%",fields[0]+fields[1])))>1:return False
    if "专利" in row["tags"] and re.search("量产|上市|发布产品|将搭载|采用了|即将推出|实测",text):return False
    if any(n not in evidence for n in re.findall(r'\d+(?:\.\d+)?%?',text)):return False
    return True

def select(candidates,published,titles,section,count):
    todo=[]
    for r in candidates:
        if r['section']!=section or not (0<=(dt.date.fromisoformat(DAY)-dt.date.fromisoformat(r['date'])).days<=7):continue
        try:k=key(r["url"])
        except ValueError:continue
        if k in published:continue
        # Similar titles on successive versioned release URLs are expected.
        if r["kind"]!="开源" and any(SequenceMatcher(None,clean(r["title"]),t).ratio()>.87 for t in titles):continue
        if len(r["text"])<55 or r["source"]=="GitHub 近期推送":continue
        if r["kind"]=="产业" and re.search(r"best of|predictions|wish list|leaks?|top \d+|最值得|猜想|爆料",r["title"],re.I):continue
        if len(r['source'])>60 or len(r["url"])>900:continue
        todo.append(r)
    picked=[]
    while todo and len(picked)<count:
        def rank(x):
            score=x["score"]
            for old in picked:
                if old["kind"]==x["kind"]:score-=7
                if old["source"]==x["source"]:score-=3
                if old["tags"][0]==x["tags"][0]:score-=8
            if section=="motion" and x["kind"] in ("开源","论文"):score+=5
            if section=="imaging" and "专利" in x["tags"]:
                score+=12 if not any("专利" in v["tags"] for v in picked) else -15
            return score,x["date"]
        best=max(todo,key=rank)
        picked.append(best)
        todo.remove(best)
    return picked

def coverage(candidates):
    # Keep unsummarized motion papers and code accessible even when the digest is full.
    path=DATA/"coverage.json"
    today=dt.date.fromisoformat(DAY)
    indexed={}
    for row in (read(path) if path.exists() else [])+candidates:
        if row["section"]!="motion" or row["kind"] not in ("论文","开源"):continue
        try:
            if not 0<=(today-dt.date.fromisoformat(row["date"])).days<=6:continue
            k=key(row["url"])
            if row["kind"]=="开源" and re.search(r"\.github\.io$|autodesk|keygen|cracked|free[-_]download|software[-_]activator|[-_]website$|[-_]portfolio$|[-_]project[-_]page$",k,re.I):continue
            if not k.startswith(("arxiv/","github.com/")) or len(row["url"])>700:continue
            if k in indexed and row["date"]<indexed[k]["date"]:continue
            item={n:row[n] for n in ("title","section","kind","date","url","source","score","tags")}
            if row.get("via") and row.get("viaUrl"):
                item.update(via=row["via"],viaUrl=row["viaUrl"])
            if isinstance(row.get("stars"),int):item["stars"]=row["stars"]
            item.update(links=[l for l in row["links"] if key(l["url"]).startswith(("github.com/","arxiv/"))],
                summary="",insight="",original=row["title"],seen=0,saved=0,day=DAY)
            item["id"]=validate(dict(item,summary="index",insight="index"),DAY)
            indexed[k]=item
        except (KeyError,TypeError,ValueError):continue
    print("Motion index:",len(indexed),dict(Counter(r["kind"] for r in indexed.values())))
    path.write_text(json.dumps(list(indexed.values()),ensure_ascii=False,indent=2)+"\n",encoding="utf8")

def run():
    archive=[read(f) for f in sorted((DATA/'editions').glob('*.json'),reverse=True)]
    issue=read(PATH) if PATH.exists() else {"day":DAY,"items":[],"note":""}
    published,titles=set(),set()
    def remember(s):
        published.add(key(s["url"]))
        titles.update(comparable(s))
        for link in s.get("links",[]):
            if "arxiv.org/" in link["url"] or "github.com/" in link["url"]:published.add(key(link["url"]))
    for edition in archive[:45]:
        for s in edition["items"]:remember(s)
    for edition in archive[45:]:
        for s in edition["items"]:published.add(key(s["url"]))
    before=len(issue["items"])
    if MANUAL.exists():
        editorial=read(MANUAL)
        if editorial["day"]!=DAY:raise ValueError("Wrong editorial file")
        for s in editorial["items"]:
            validate(s,DAY)
            if key(s["url"]) not in published and clean(s["title"]) not in titles:
                issue["items"].append(s);remember(s)
    verified=len(issue["items"])-before
    print('Starting size:',before,'Editorial additions:',verified,flush=True)
    candidates=collect.collect()
    successes=sum(v>=0 for v in collect.health.values())
    print("Successful sources:",successes,"of",len(collect.health),"; candidates:",len(candidates),flush=True)
    print(json.dumps(collect.health,ensure_ascii=False),flush=True)
    if not successes and not verified:raise RuntimeError("All sources failed; keeping the live edition")
    token=os.environ.pop('GITHUB_TOKEN',None)
    counts=Counter(r["section"] for r in issue["items"][issue.get("starterCount",0):])
    sections=("motion","imaging")
    limits={"motion":8,"imaging":5}
    targets={s:max(0,limits[s]-counts[s]) for s in sections}
    pools={s:select(candidates,published,titles,s,targets[s]+2 if targets[s] else 0) for s in sections}
    approved=Counter()
    model_state="no candidates"
    rejects=attempts=responses=0
    if any(pools.values()):
        try:
            start=time.monotonic()
            with model():
                model_state="ready"
                for i in range(max(map(len,pools.values()))):
                    for section in sections:
                        if approved[section]>=targets[section] or i>=len(pools[section]):continue
                        if time.monotonic()-start>1100:break
                        row=pools[section][i]
                        if key(row["url"]) in published:continue
                        try:
                            attempts+=1
                            result=summarize(row)
                            if not isinstance(result,dict) or type(result.get("keep")) is not bool:
                                raise ValueError("Unexpected summary schema")
                            responses+=1
                            if not reliable(row,result) or clean(result['title']) in titles:
                                rejects+=1
                                continue
                            s={k:v for k,v in row.items() if k not in ("text","title")}
                            s.update(original=row["title"],generated=True)
                            s.update({k:result[k].strip() for k in ("title","summary","insight")})
                            if s["kind"]=="论文" and key(s["url"]).startswith("arxiv/"):
                                s["links"]=[{"label":"论文 PDF","url":"https://arxiv.org/pdf/"+key(s["url"])[6:]},*s.get("links",[])]
                            validate(s,DAY)
                            issue["items"].append(s);remember(s)
                            approved[section]+=1
                            print("Added",section,s["kind"],key(s["url"])[:100],flush=True)
                        except Exception as exc:
                            rejects+=1
                            print("Summary skipped:",type(exc).__name__,flush=True)
        except Exception as exc:
            model_state=type(exc).__name__
            print("::warning::Summary engine unavailable: "+model_state)
    if model_state=="ready" and attempts and not responses:
        model_state="all summaries failed"
        print("::warning::Summary engine returned no valid responses")
    if model_state not in ("ready","no candidates") and not verified:
        raise RuntimeError("Retry on next run without replacing the current edition")
    if token:os.environ["GITHUB_TOKEN"]=token
    import patents
    patents.save_index(candidates,DAY)
    coverage(candidates)
    radar.update(DAY,issue["items"])
    if issue.get("producer")!="codex":issue["producer"]="github"
    issue["checked"]=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    issue["note"]="" if model_state in ("ready","no candidates") else "自动摘要暂不可用，本次仅收录已核实的稿件。"
    if not issue["items"] and rejects:
        issue["note"]="候选内容未通过本次筛选，保留最近一期。"
    report=dict(day=DAY,producer=issue["producer"],community=collect.community_report,checked=issue["checked"],attempted=len(collect.health),available=successes,
        candidates=len(candidates),before=before,editorial=verified,automated=sum(approved.values()),
        counts=dict(Counter(r["kind"] for r in issue["items"])),total=len(issue["items"]),
        failedSources=sorted(k for k,v in collect.health.items() if v<0),engine=model_state,summaryRequests=attempts,summaryResponses=responses,skipped=rejects)
    print(json.dumps(report,ensure_ascii=False))
    PATH.write_text(json.dumps(issue,indent=2,ensure_ascii=False)+"\n",encoding='utf8')
    export(DATA/"status.json",report)
if __name__=="__main__":run()
