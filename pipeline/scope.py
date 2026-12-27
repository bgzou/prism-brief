"""Render the public source list from the same settings as the daily job."""
from html import escape as esc
from pathlib import Path
import collect,pulse

def tags(items):
    return ' '.join('<span>'+esc(t)+'</span>' for t in items)

def links(section):
    return ' '.join('<a href="https://github.com/'+esc(k)+'/releases">'+esc(k)+'</a>' for k,(s,_) in collect.RELEASES.items() if section==s)

def details(title,text):
    return '<details><summary>'+esc(title)+'</summary><div class="terms">'+esc(text)+'</div></details>'

def source_page(status):
    feeds=' '.join('<a href="'+esc(url)+'">'+esc(name)+'</a>' for name,url in collect.FEEDS.items())
    patterns=''.join(details(name+' · arXiv',text) for name,text in collect.MOTION_QUERIES.items())
    exclusions=details("新闻降噪规则",collect.HYPE.pattern)+details("部分排除词",collect.EXCLUDE.pattern)
    report=''
    if status.get('attempted'):
        report='上次采集 '+str(status.get('available',0))+' / '+str(status['attempted'])+' 个请求成功。'
    if status.get("failedSources"):
        report+=' 暂不可用的来源有 '+esc('、'.join(status["failedSources"]))+'。'
    page=f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">
<title>检索范围 · 棱镜日报</title><link rel="icon" href="favicon.svg">
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f5f7fb;color:#192640;font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif}}main{{max-width:1180px;margin:auto;padding:32px 4% 64px}}a{{text-decoration:none;color:#2453ce;overflow-wrap:anywhere}}a:hover{{text-decoration:underline}}
section{{background:white;border:1px solid #e0e5f1;border-radius:17px;padding:22px 25px;margin-top:18px;min-width:0}}.two{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}}h1{{margin:22px 0 0;font-size:1.9rem}}h2{{margin:0 0 10px;line-height:1.35;font-size:1.3rem}}h3{{font-size:1rem;margin:19px 0 4px}}p{{margin:6px 0;color:#4b5870}}summary{{cursor:pointer;color:var(--tone,#2453ce);padding:7px 0;font-weight:550}}details{{border-top:1px solid #edf0f7;margin:4px 0}}.terms{{overflow-wrap:anywhere;font-size:.87rem;color:#40495c;padding-bottom:14px}}span,.links a{{display:inline-block;border-radius:6px;padding:3px 9px;margin:2px 1px 2px 0;color:var(--tone,#2453ce);background:var(--bg,#eff4ff);font-size:.87rem;max-width:100%;overflow-wrap:anywhere}}.imaging{{--tone:#7346b7;--bg:#f4efff}}.two h2{{color:var(--tone,#2453ce)}}.note{{padding:11px 14px;border-radius:9px;background:#fff7e8;color:#754310;margin:14px 0}}@media(max-width:760px){{.two{{display:block}}section{{padding:17px}}main{{padding-top:18px}}}}@media print{{section{{break-inside:avoid}}}}
</style></head>
<body><main><a href="./">← 棱镜日报</a><h1>每天都查哪些内容？</h1><p>关键词和来源来自当前线上采集配置。论文、仓库与新闻分别检索，只有一部分会进入每日精选。{report}</p>
<div class="two"><section><h2>具身运控</h2>
<p>重点看机器人本体如何动起来、如何保持稳定、能不能在实机上复现。</p>
<h3>论文检索</h3><p>在 arXiv 的机器人、系统与控制和机器学习分类中分五组查找。每组最多读取最近 150 条，按标题和摘要过滤。</p>
<p><b>灵巧手</b>　多指抓取、手内转动、动作重定向、遥操作、接触装配。</p>
<p><b>双足与人形</b>　行走、平衡、全身动作跟踪、移动操作。</p>
<p><b>四足与轮足</b>　步态、楼梯、复杂地形、轮腿协同与切换。</p>
<p><b>其他本体与通用控制</b>　机械臂、轨迹跟踪、力矩与阻抗、模型预测控制、仿真到实机。其他形态靠通用检索与关键词匹配。</p>
{patterns}
<h3>日常匹配的主题</h3>{tags(collect.TOPICS['motion'])}
<h3>GitHub 搜索</h3><p>找最近一周新建及有推送的非归档、非分叉仓库。新提交不等于发布新版本。</p>{tags(collect.SEARCHES['motion'])}
<h3>固定检查版本</h3><div class="links">{links('motion')}</div>
<div class="note">还没有逐个会议和实验室检查。电机伺服、关节驱动器、减速器、触觉芯片、足端状态估计、无人机和外骨骼没有独立检索组。</div></section>
<section class="imaging"><h2>消费电子影像创新</h2>
<p>重点看手机拍摄、新器件、新形态和用户能感知的画质变化。</p>
<h3>论文检索</h3><p>在 arXiv 的计算机视觉、图像与视频处理和光学分类中按标题检索。</p>
<p><b>器件与光学</b>　图像传感器、事件相机、滚动快门、光学变焦、无透镜成像。</p>
<p><b>计算摄影</b>　手机摄影、ISP、RAW、HDR、低照度、去模糊和防抖。</p>
<p><b>新形态</b>　可穿戴相机。智能眼镜、云台、运动相机、全景相机、空间影像和手机影像配件也在新闻中匹配。</p>
{details('查看 arXiv 完整检索式',collect.QUERIES['imaging'])}
<h3>日常匹配的主题</h3>{tags(collect.TOPICS['imaging'])}
<h3>GitHub 搜索</h3><p>筛近一周新建、至少 2 星且有代码语言记录的仓库。</p>{tags(collect.SEARCHES['imaging'])}
<h3>固定检查版本</h3><div class="links">{links('imaging')}</div>
<div class="note">前摄与自拍覆盖弱，新闻标题中的英文 front camera 会被过滤。人像肤色、视频编码、生成式修图、端侧 NPU、相机应用和影像专利没有独立检索组。</div></section></div>
<section><h2>运控必看横幅</h2><p>每天随早间简报检查一次。回看近期简报提到的仓库、固定跟踪的框架和 GitHub 搜索结果，优先找近期涨星和多人技术讨论。没有达到条件的消息时，横幅显示最近检查情况。热点保留 48 小时。</p>
<p>有可对比记录时，约一天净增 50 星，或净增至少 15 星且增幅至少 30%，就进入候选。新发现的仓库可通过加星时间补查短时增长。讨论检查最近 24 小时的 Issue 和 PR 常规评论，每仓最多 100 条，同一条讨论需至少 4 人、8 条非机器人评论。</p>
<h3>常用搜索</h3>{tags(pulse.QUERIES)}<h3>轮换补查</h3>{tags(pulse.ROTATE)}
<p>热度只代表关注度。GitHub Discussions、代码行内评审、微信、X、知乎、Reddit 和视频评论尚未接入。采样受公开信息、平台配额和检索排序影响。</p></section>
<section><h2>商业新闻与实测</h2><p>以下是两个版块共用的订阅源。匹配标题和正文摘要，过滤传闻、促销和导购。厂商官网、专利库与会议论文集未系统接入。</p><div class="links">{feeds}</div>
{exclusions}</section>
<section><h2>怎么取舍</h2><p>北京时间 06:47 开始采编，08:23 和 11:43 补查。常规每天运控最多 8 条，影像最多 5 条。运控索引额外保留近七天匹配的论文和项目。自动摘要可能有误，重要结论请核对原文。</p>
<a href="https://github.com/bgzou/prism-brief/blob/main/pipeline/collect.py">采集脚本</a>　<a href="https://github.com/bgzou/prism-brief/actions">运行记录</a></section>
</main></body></html>"""
    Path("www/scope.html").write_bytes(page.encode("utf8"))
