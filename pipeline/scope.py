"""Render the public source list from the same settings as the daily job."""
from html import escape as esc
from pathlib import Path
import collect,pulse,patents

def tags(items):
    return ' '.join('<span>'+esc(t)+'</span>' for t in items)

def links(section):
    return ' '.join('<a href="https://github.com/'+esc(k)+'/releases">'+esc(k)+'</a>' for k,(s,_) in collect.RELEASES.items() if section==s)

def details(title,text):
    return '<details><summary>'+esc(title)+'</summary><div class="terms">'+esc(text)+'</div></details>'

def community(status):
    from community_papers import SOURCES as papers
    from curated_motion import SOURCES as curated
    from curated_imaging import VIA_URL,VIA,SOURCES as media
    report=status.get("community") or {}
    more=report.get("additional",[])
    table=""
    for name,url in {**curated,**papers,**media}.items():
        n=report.get("counts",{}).get(name)
        line="待核对" if not n else ("读取失败" if not n["available"] else f'{n["hits"]} 条匹配，补充 {n["extra"]} 条')
        table+='<li><a href="'+esc(url)+'">'+esc(name)+'</a>　'+line+'</li>'
    extra="".join('<li>'+esc(item["date"])+' · '+("运控" if item["section"]=="motion" else "影像")+'　<a rel="noopener" href="'+esc(item["url"])+'">'+esc(item["title"])+'</a>　<small>'+esc(item["via"])+'</small></li>' for item in more if item["url"].startswith("https://"))
    return f"""<section id="community"><h2>GitHub 社区补充了什么？</h2>
    <p>先查原始来源，再读其他维护者的公开清单。Embodied AI Radar 提供选读线索，机器人、视觉和物理日报提供论文编号。回到 arXiv 核对日期和题目，仓库回到 GitHub 核实活动。另从 <a href="{VIA_URL}">{VIA}</a> 人工挑选 5 家媒体，直接读它们的订阅。不会执行他人仓库里的代码。</p>
    <p>本次补充 <b>{len(more)} 条</b>。这里统计相对同一轮直接采集额外发现的候选，每条只归到最先找到的清单。部分候选可能往期已经提过，未必全都进精选。</p>
    <details open><summary>查看补充的原文链接</summary><ul>{extra}</ul></details><details><summary>各清单与订阅源的命中情况</summary><ul>{table}</ul></details></section>"""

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
section{{background:white;border:1px solid #e0e5f1;border-radius:17px;padding:22px 25px;margin-top:18px;min-width:0}}.two{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}}h1{{margin:22px 0 0;font-size:1.9rem}}h2{{margin:0 0 10px;line-height:1.35;font-size:1.3rem}}h3{{font-size:1rem;margin:19px 0 4px}}p{{margin:6px 0;color:#4b5870}}summary{{cursor:pointer;color:var(--tone,#2453ce);padding:7px 0;font-weight:550}}details{{border-top:1px solid #edf0f7;margin:4px 0}}ul{{padding-left:20px}}li{{margin:8px 0;overflow-wrap:anywhere}}small{{color:#728098}}.terms{{overflow-wrap:anywhere;font-size:.87rem;color:#40495c;padding-bottom:14px}}span,.links a{{display:inline-block;border-radius:6px;padding:3px 9px;margin:2px 1px 2px 0;color:var(--tone,#2453ce);background:var(--bg,#eff4ff);font-size:.87rem;max-width:100%;overflow-wrap:anywhere}}.imaging{{--tone:#7346b7;--bg:#f4efff}}.two h2{{color:var(--tone,#2453ce)}}.note{{padding:11px 14px;border-radius:9px;background:#fff7e8;color:#754310;margin:14px 0}}@media(max-width:760px){{.two{{display:block}}section{{padding:17px}}main{{padding-top:18px}}}}@media print{{section{{break-inside:avoid}}}}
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
<p>关注手机与新形态设备的光学、传感器、模组设计、执行结构和专利。优先判断整机能否装得下、性能提升来自哪里以及如何验证。</p>
<h3>三组论文检索</h3><p>在 arXiv 的光学、电子工程、图像、信号处理和计算机视觉分类中按标题查找，结合摘要筛掉纯软件话题。</p>
<p><b>光学与驱动</b>　折叠光路、潜望、变焦、长焦、液态镜头、超透镜、可变光圈、光学防抖、对焦执行器。</p>
<p><b>传感器与器件</b>　像素电路、堆叠 CMOS、全局快门、事件传感器、SPAD、飞行时间测距、偏振和深度传感。</p>
<p><b>整机与形态</b>　相机模组、屏下前摄、可穿戴、智能眼镜、无透镜、双目、光场与全景相机。云台、运动相机、空间影像、外接镜头和配件也在新闻中匹配。</p>
{''.join(details(k+' · arXiv',v) for k,v in collect.IMAGING_QUERIES.items())}
<h3>影像专利</h3>
<p>取 <a href="https://patentsgazette.uspto.gov/">USPTO 美国专利授权周报</a> 最近两期的部分索引。以授权日期为准，筛选相机硬件主题并核对权属和权利要求。不推断量产。</p>
{tags(patents.TOPICS)}
<p>为控制请求数，每期抽取 {len(patents.LETTERS)} 个首字母索引（{'、'.join(patents.LETTERS)}），每个方向最多选 3 件核对。该入口也保留日报中已收录的相关专利。</p>
{details("专利权人匹配词",patents.VENDOR.pattern)}
<h3>日常匹配的主题</h3>{tags(collect.TOPICS['imaging'])}
<h3>GitHub 搜索</h3><p>筛近一周新建、至少 2 星且有代码语言记录的仓库。</p>{tags(collect.SEARCHES['imaging'])}
<h3>固定检查版本</h3><div class="links">{links('imaging')}</div>
<div class="note">没有系统接入中国、欧洲、日本、韩国和 WIPO 专利库，也没有完整覆盖美国申请公开、外观设计和全部供应商。纯 ISP、RAW 降噪、软件滤镜与调色不再主动搜索。</div></section></div>
{community(status)}
<section><h2>运控必看横幅</h2><p>每天随早间简报检查一次。回看近期简报提到的仓库、固定跟踪的框架和 GitHub 搜索结果，优先找近期涨星和多人技术讨论。没有达到条件的消息时，横幅显示最近检查情况。热点保留 48 小时。</p>
<p>有可对比记录时，约一天净增 50 星，或净增至少 15 星且增幅至少 30%，就进入候选。新发现的仓库可通过加星时间补查短时增长。讨论检查最近 24 小时的 Issue 和 PR 常规评论，每仓最多 100 条，同一条讨论需至少 4 人、8 条非机器人评论。</p>
<h3>常用搜索</h3>{tags(pulse.QUERIES)}<h3>轮换补查</h3>{tags(pulse.ROTATE)}
<p>热度只代表关注度。GitHub Discussions、代码行内评审、微信、X、知乎、Reddit 和视频评论尚未接入。采样受公开信息、平台配额和检索排序影响。</p></section>
<section><h2>商业新闻与实测</h2><p>以下是两个版块共用的订阅源。匹配标题和正文摘要，过滤传闻、促销和导购。厂商官网、会议论文集与供应链拆解报告尚未系统接入。</p><div class="links">{feeds}</div>
{exclusions}</section>
<section><h2>谁负责更新</h2><p>每天 07:00 由 Codex 主编检索、交叉核对、整理精选并归档。GitHub Actions 检查当天版本是否已发布。主编未能更新时，云端 Python 脚本接手，必要时在临时运行环境用 llama.cpp 加载 Qwen3-4B 写摘要。两条路径都由 GitHub Pages 发布。网站只读取公开静态文件，复制 Prompt 不会自动把文章发给 AI。</p><p><a href="https://github.com/bgzou/prism-brief/blob/main/.github/workflows/daily.yml">定时配置</a>　<a href="https://github.com/bgzou/prism-brief/blob/main/pipeline/update.py">采编脚本</a>　<a href="https://github.com/bgzou/prism-brief/blob/main/pipeline/summarize.py">摘要调用</a></p></section>
<section><h2>怎么取舍</h2><p>北京时间 07:00 主编采编，08:23 和 11:43 检查是否需要补发。脚本接手时每天运控最多 8 条，影像最多 5 条。运控索引额外保留近七天匹配的论文和项目。自动摘要可能有误，重要结论请核对原文。</p>
<a href="https://github.com/bgzou/prism-brief/blob/main/pipeline/collect.py">采集脚本</a>　<a href="https://github.com/bgzou/prism-brief/actions">运行记录</a></section>
</main></body></html>"""
    Path("www/scope.html").write_bytes(page.encode("utf8"))
