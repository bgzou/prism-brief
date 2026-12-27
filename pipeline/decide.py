"""Decide whether a scheduled run should collect, repair the deployment, or exit."""
import datetime as dt
import json, os, time
from pathlib import Path
from urllib.request import urlopen

def decide(event,issue,browser_checked):
    if event=="push":return "publish"
    if event=="workflow_dispatch":return "collect"
    if not issue or issue.get("producer") not in ("codex","github"):return "collect"
    if issue.get("checked") and issue["checked"]==browser_checked:return "skip"
    return "publish"

def main():
    day=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date().isoformat()
    path=Path("data/editions")/(day+".json")
    issue=json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    event=os.environ["GITHUB_EVENT_NAME"]
    live=None
    if event=="schedule" and issue:
        try:
            with urlopen("https://bgzou.github.io/prism-brief/brief.json?check="+str(int(time.time())),timeout=15) as r:
                latest=json.load(r)["issues"][0]
                if latest["day"]==day and latest["count"]==len(issue["items"]):live=latest["checked"]
        except Exception as e:
            print("Live verification unavailable",type(e).__name__)
    mode=decide(event,issue,live)
    print(day,event,issue.get("producer","no producer"),"->",mode)
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf8") as output:
        print("mode="+mode,file=output)
if __name__=="__main__":main()
