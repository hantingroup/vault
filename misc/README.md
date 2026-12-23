# 汉听大典/杂项

各种名单、词表和字典，以及不好归到其他目录的数据集。

| 文件 | 内容 |
| - | - |
| `一百单八将.csv` | 水浒传一百单八将的座次、星宿名、绰号、姓名 |
| `五十六民族.csv` | 中国 56 个民族名称 |
| `百家姓.csv` | 百家姓姓氏 |
| `通用规范汉字表.txt` | 通用规范汉字表，按一级、二级、三级各占一行 |
| `平水韵.json` | 平水韵，平上去入四声下按韵部列字 |
| `切韵.json` | 切韵，按声母列字 |
| `千字文.txt` | 千字文正文 |
| `七十二名泉.csv` | 济南七十二名泉，列为 `name,type`（泉、池、潭、湾、井） |
| `名泉碑.csv` | 名泉碑所列泉名，列为 `place,name,alias` |
| `氨基酸.csv` | 20 种标准氨基酸的简写、缩写、英文、中文和性质 |
| `人体骨骼.json` | 人体骨骼层级，分中轴骨和附肢骨 |
| `雷达站.json` | 各省级行政区（含港澳台）的雷达站名单 |

## prts.wiki

`prts.wiki/characters.csv` 是明日方舟干员表，数据来自 [prts.wiki](https://prts.wiki/)
的 Cargo 导出，随游戏版本更新。

    cd misc/prts.wiki/scripts && python update.py

`update.py` 用 Playwright 过掉站点的 Anubis 挑战后下载导出的 CSV，反转义后写回
`../characters.csv`；`--from results.csv` 只处理已下载的原始 CSV。
`fetch.http` 是手动导出的兜底方案。

## gi.yatta.moe

`gi.yatta.moe/characters.csv` 是原神角色表，数据来自
[Project Amber](https://gi.yatta.moe/) 的角色接口，随游戏版本更新。

    cd misc/gi.yatta.moe/scripts && python update.py

`update.py` 抓取中、英、日三语角色名单和中文详情，合并后写回
`../characters.csv`，只依赖 Python 标准库。旅行者按元素分行；`地区` 是
Project Amber 的国家／阵营归类，`所属` 取自游戏内资料。

## wiki.biligame.com

`wiki.biligame.com/<站点>/characters.csv` 是哔哩哔哩 BWIKI 各游戏角色表，
数据来自对应 wiki 角色分类页面的角色模板，随游戏版本更新。

    cd misc/wiki.biligame.com/scripts && python update.py
    python update.py sr zzz     # 只更新指定站点
    python update.py --list     # 查看全部站点、游戏名与分类

目前收录（另见 `update.py` 中的 `GAMES` 配置）：

| 站点 | 游戏 | 分类 | 模板 |
| - | - | - | - |
| `sr` | 崩坏：星穹铁道 | 角色 | 角色图鉴 |
| `zzz` | 绝区零 | 角色 | 角色图鉴 |
| `blhx` | 碧蓝航线 | 舰娘 | 舰娘图鉴 |
| `bh3` | 崩坏3rd | 角色 | 角色 |
| `zspms` | 战双帕弥什 | 机体 | 机体 |
| `sonw` | 尘白禁区 | 角色 | 新角色、限定角色 |
| `wutheringwaves` | 鸣潮 | 共鸣者 | 共鸣者/基本资料 |
| `reverse1999` | 重返未来：1999 | 神秘学家 | 神秘学家 |
| `umamusume` | 赛马娘 | 赛马娘 | 赛马娘 |
| `dwrg` | 第五人格 | 角色 | 求生者角色/内容、监管者角色/内容 |
| `pcr` | 公主连结Re:Dive | 角色 | 角色 |
| `wqmt` | 无期迷途 | 禁闭者 | 禁闭者图鉴 |
| `whmx` | 物华弥新 | 器者 | 器者图鉴、器者、器者2 |
| `mist` | 雾境序列 | 角色 | 角色 |
| `byjg` | 白夜极光 | 光灵 | 角色 |
| `lol` | 英雄联盟 | 英雄 | 英雄图鉴 |
| `sgs` | 三国杀 | 武将 | 武将 |
| `sgsol` | 三国杀OL | 武将 | 武将 |
| `ys` | 原神 | 角色 | 角色 |
| `arknights` | 明日方舟 | 干员 | 干员 |
| `yys` | 阴阳师 | 式神档册 | 式神资料页面 |

原神和明日方舟已有专门来源（`gi.yatta.moe`、`prts.wiki`），这里另按 wiki 收录
一份，字段口径不同，可用于互相对照。
`update.py` 用 MediaWiki API 按分类分页读取页面源码，解析角色模板参数后写回
`../<站点>/characters.csv`。脚本只依赖 Python 标准库，有 curl 时通过 curl 发请求
（没有则退回 urllib）；请求间隔较长并带退避重试，避免触发站点安全防护。
新增站点时在 `GAMES` 里加一条模板与字段映射即可。
