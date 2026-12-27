"""Daily GitHub snapshots for projects in the reading list."""
import os, json, urllib.request, concurrent.futures as pool
from pathlib import Path
from datetime import date, timedelta
PROJECTS={
 "mujocolab/mjlab":("motion","MuJoCo 强化学习训练"),
 "google-deepmind/mujoco":("motion","多体动力学与仿真"),
 "isaac-sim/IsaacLab":("motion","并行训练与实机迁移"),
 "leggedrobotics/rsl_rl":("motion","足式机器人策略学习"),
 "unitreerobotics/unitree_rl_gym":("motion","四足与人形控制"),
 "HybridRobotics/supersafe":("motion","人形全身避障"),
 "couder-04/DHAV-Hy":("motion","轮足多技能控制"),
 "Jokejoker-designer/real2dsim":("motion","真实场地仿真"),
 "darktable-org/darktable":("imaging","RAW 处理与色彩管理"),
 "gyroflow/gyroflow":("imaging","陀螺仪视频防抖"),
 "prophesee-ai/openeb":("imaging","事件视觉与传感器"),
 "bjzhou/PhotonCamera":("imaging","安卓计算摄影"),
 "MingChaoXu/MambaSEE":("imaging","事件流与曝光恢复"),
 "RawTherapee/RawTherapee":("imaging","RAW 解码与调色"),
 "opencv/opencv":("imaging","端侧视觉处理"),
 "cognimachina/genx320-person-detection":("imaging","事件相机常开感知")
}
class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def stats(repo):
    h={'User-Agent':'Prism-Brief/1.0'}
    if os.getenv("GITHUB_TOKEN"):h["Authorization"]="Bearer "+os.environ["GITHUB_TOKEN"]
    try:
        req=urllib.request.Request('https://api.github.com/repos/'+repo,headers=h)
        with urllib.request.build_opener(Direct()).open(req,timeout=9) as r:
            return int(json.load(r)["stargazers_count"])
    except Exception:return None

def update(day):
    path=Path("data/stars.json")
    history=json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
    with pool.ThreadPoolExecutor(max_workers=4) as ex: current=dict(zip(PROJECTS,ex.map(stats,PROJECTS)))
    daystats={k:v for k,v in current.items() if v is not None}
    if daystats:
        history[day]={**history.get(day,{}),**daystats}
        history=dict(sorted(history.items())[-15:])
        path.write_text(json.dumps(history,indent=2,sort_keys=True)+"\n",encoding="utf8")
    print("Star observations:",len(daystats))
def render():
    path=Path("data/stars.json")
    if not path.exists():return {"updated":"","repos":[]}
    history=json.loads(path.read_text(encoding="utf8"))
    day=max(history)
    old=history.get((date.fromisoformat(day)-timedelta(days=7)).isoformat(),{})
    repos=[]
    for k,v in history[day].items():
        if k in PROJECTS:
            topic,label=PROJECTS[k]
            repos.append(dict(repo=k,stars=v,section=topic,label=label,gain=v-old[k] if k in old else None))
    return {"updated":day,"repos":repos}

