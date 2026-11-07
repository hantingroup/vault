# 汉听大典/行政区划

结构分两块：

- **`src/`**：每个来源一个脚本，文件名就是来源域名。只负责抓取，写成该来源原样的表，
  放在 `dist/<来源域名>/`，不做跨来源对齐，也不套仓库格式。
- **`build/`**：统一后处理。读取 `dist/<来源域名>/` 的来源表，处理来源之间的关系
  （行政级别、父子关系、码值、同级顺序、名称标记），成品写在 `dist/` 顶层。

来源表和成品都在 `dist/` 下，靠子目录区分：子目录是某个来源自己的表，顶层是仓库成品。

    admin/
      README.md
      行政管理区.csv           开发区、管理区等非标准建制，手工维护
      src/                     来源脚本（一个来源一个文件）
        dmfw.mca.gov.cn.py
        citypopulation.de.py
        huiruisoft.com.py
        dsec.gov.mo.py
      build/                   统一后处理
        build.py               依次运行三个 builder
        mark.py                「专名:通名」标记与台港澳通名规则
        regions.py             港澳预置地理分组行
        mainland.py            dist/dmfw -> dist/省市区县、乡镇街道*
        taiwan_hongkong.py     dist/citypopulation + huiruisoft -> dist/台湾、香港
        macau.py               dist/dsec + refs/macau.json -> dist/澳门
      scripts/                 成品表的合并与拆分
        merge.py / split.py
      lib/                     各脚本共用的工具（不单独运行）
        paths.py               admin/ 下的路径与来源表位置
        table.py               成品表/来源表读写、查重、按 code 排序、分级统计
        level.py               行政级别 `Level`
        divisions.py           区划码规则、撤销标记
        source.py              抓取的 fetch/parse/缓存基类 Source、重试
        jsonl.py               追加式 JSONL 缓存
        jsonfile.py            JSON 文件读写
        htmltext.py            HTML 正则与片段转文本
      refs/                    后处理参考数据（不是来源表，也不是成品）
        order.json             台港码值与同级顺序（huiruisoft 对照）
        macau.json             澳门分区归组与码值布局
      dist/                    来源表（子目录）与成品表（顶层）
        dmfw.mca.gov.cn/
          divisions.csv  divisions.revoked.csv
        huiruisoft.com/
          2022.csv  fulldata.csv  2022.patch.csv
        citypopulation.de/
          china.csv taiwan.csv hongkong.csv macau.csv
        dsec.gov.mo/districts.csv
        省市区县.csv  乡镇街道.csv  乡镇街道.revoked.csv
        台湾.csv      香港.csv      澳门.csv
      .cache/<来源域名>/        解析后的抓取缓存

`src/` 里的文件名带域名中的点（如 `dmfw.mca.gov.cn.py`），不能按普通模块名
`import`；直接按路径运行即可，后处理需要用的时候用 importlib 按路径加载。

脚本都是按路径直接运行的，没有父包，所以用不了 `from ..paths import ...` 这种
相对导入；共用模块放在 `lib/`，脚本开头把 `admin/` 加进 `sys.path` 后
`from lib import paths, table`。

`lib/` 里的模块：

- `paths.py`：`admin/` 路径与各来源表位置。
- `table.py`：CSV 读写（成品五列与来源任意列）、查重、排序、分级统计。
- `level.py`：行政级别 `Level`（0 国、1 省、2 地、3 县、4 乡）。
- `divisions.py`：区划码的父级推导、直辖市与省直管规则、撤销标记。
- `source.py`：抓取基类 `Source`/`ParsedSource`、重试与 JSON 读取。
- `jsonl.py`：追加式 JSONL 缓存。
- `jsonfile.py`：`refs/` 与缓存的 JSON 读写。
- `htmltext.py`：两个 HTML 爬虫共用的表格正则与文本提取。

## 来源脚本与来源表

### `dmfw.mca.gov.cn.py`

抓内地省、地、县、乡各级区划，分成两张表：`dist/dmfw.mca.gov.cn/divisions.csv`
（有效建制）和 `dist/dmfw.mca.gov.cn/divisions.revoked.csv`（名称带撤销标记的建制），
两表列相同：

| 列 | 含义 |
| - | - |
| `code` | 区划代码 |
| `level` | 接口给出的级别 |
| `type` | 区划类型（省、直辖市、市辖区、民族乡…） |
| `name` | 来源名称原文；撤销建制的「（撤销）」标记保留 |
| `revoked` | 名称带撤销标记时为 `1` |

同一个 code 在接口里返回多个名称时（镇和农场合并成了一个 code），只取第一个名称，
其余是同一个 code 的重复，不写入。

`--fresh` 删除解析缓存重抓。缓存 `.cache/dmfw.mca.gov.cn/cache.jsonl` 里每个节点
只存一份解析结果（名称、级别、type、子节点码、已抓取到第几层），另外记录每个
`(code, maxLevel)` 请求成功还是失败；重跑时抓过的请求直接从缓存重建，失败的会重试。
级别/父级推导、名称标记、去掉撤销标记都在 `build/mainland.py`，不在来源脚本里。

### `citypopulation.de.py`

通用抓取器，给一个 citypopulation.de 的行政区列表页，输出页面原始字段
（`parent,level,id,status,name,alt,native,wiki,wikidata,area,density`、
按页头生成的各期人口列 `pop_<C|E>_<date>`、`url`）。全国、国外的页面都能抓，不套仓库格式。
输出按 `id` 排序（字符串序；`id` 是层级码，子 id 紧随父 id；无 id 的页首行最前）。

    cd admin
    python src/citypopulation.de.py https://www.citypopulation.de/en/taiwan/admin/ -o dist/citypopulation.de/taiwan.csv
    python src/citypopulation.de.py https://www.citypopulation.de/en/china/admin/ -r -o dist/citypopulation.de/china.csv

`-r` 从该页所属的国家/地区首页顺着 `admin/` 列表页往下抓（如中国各省的县区页、
各市的乡镇页），按 `id` 合并成一张表，`level` 折算到国家页的口径；
单元详情页只有人口数据，`cities/`、城市群等分区不是行政区划，都不并入；
统计地区这类比现有层级更粗的页面（如台湾的 Regions & Counties）也不并入。

`dist/citypopulation.de/` 下的四张表都是这个脚本的来源输出。

### `huiruisoft.com.py`

通用抓取器，站点覆盖全国（省、市、县、乡镇逐级）和台港澳。
不写页码时取 `2022` 全国县及以上汇总，也可以指定 `110000` 北京市、`11/110101` 东城区、
`710000` 台湾省。按页面表头输出 CSV（区划代码、中文名称、电话区号…）。

    cd admin
    python src/huiruisoft.com.py 710000
    python src/huiruisoft.com.py 110000 -r
    python src/huiruisoft.com.py -r -o dist/huiruisoft.com/fulldata.csv   # 全国全层

全国县及以上汇总写到 `dist/huiruisoft.com/2022.csv`（`行政区划代码,行政区划名称`），
用来和 dmfw 的表对码、对名。更深的层级用 `-r` 按需抓取：站点到乡镇页为止，
每页列出村/居委会；全层抓取写到 `dist/huiruisoft.com/fulldata.csv`，共 44,686 个
页面、657,704 行（村/居委会占大头）。`fulldata.csv` 包含 `2022.csv` 的全部
3,208 个 code 且名称一致，另有 424 个汇总页没有的 6 位码（递归时才露出的单位，
如 710100 台北市、460321 西沙群岛）。这 424 条另存为
`dist/huiruisoft.com/2022.patch.csv`（列同 `2022.csv`，按 code 排序），
用来给汇总页补码。`--cached` 只用缓存重建，不联网，缺的页面单独计数。

缓存 `.cache/huiruisoft.com/pages.jsonl` 存解析后的结果，不存 HTML：每页一行
`{page, ok, rows, links}`，成功时带该页的表格行和待抓的子页面，失败时记
`ok: false`。已成功的页面不会重抓，失败的下次重跑再试，长抓取中断后可以直接续。

这个来源不单独产出仓库成品表；台湾、香港的码值和同级顺序由
`build/taiwan_hongkong.py --refresh-order` 从这里重建到 `refs/order.json`。

### `dsec.gov.mo.py`

下载 DSEC《統計年鑑》PDF，解析表 1.1「統計分區」，写成
`dist/dsec.gov.mo/districts.csv`：

| 列 | 含义 |
| - | - |
| `num` | 年鉴里的分区编号 1–26 |
| `name` | 分区中文名 |

26 个分区的编号和名字取自 PDF；年鉴升版后 `--refresh` 重新下载，
名字对不上会在后处理时报错。分区归哪个堂區/新城區写在 `refs/macau.json`。

## 后处理 `build/`

- `mark.py`：把名称标成「专名:通名」，内地按 type 定通名，台港澳按各自 type 定；
  民族名取自 `misc/五十六民族.csv`；市辖区名以「新区」「矿区」结尾时，前面至少
  两个字才把它当通名（清新区 → 清新:区，矿区 → 矿:区，浦东新区 → 浦东:新区）。
- `regions.py`：香港島/九龍/新界、澳門半島/氹仔/路環/路氹城等预置地理分组行，
  供 `macau.py`、`taiwan_hongkong.py` 共用。
- `build.py`：依次运行 `mainland.py`、`macau.py`、`taiwan_hongkong.py`。
- `mainland.py`：读 `dist/dmfw.mca.gov.cn/divisions.csv` 和 `divisions.revoked.csv`，
  按 code 推导级别和父级，用 `mark.py` 标名称；省市县写 `省市区县.csv`，乡镇街道写
  `乡镇街道.csv`，撤销建制去掉标记后写入 `乡镇街道.revoked.csv`。
- `taiwan_hongkong.py`：读 `dist/citypopulation.de/taiwan.csv`、`hongkong.csv`，
  状态映射成 type，名称标「专名:通名」，码值和同级顺序取自 `refs/order.json`
  （`--refresh-order` 从 `src/huiruisoft.com.py` 重建）。澳门页面的口径跟 DSEC 不同，
  不在这里。
- `macau.py`：读 `dist/dsec.gov.mo/districts.csv`，按 `refs/macau.json` 归组、编号、标名称。

`scripts/` 里是手工核对用的辅助工具，不参与自动构建：

- `merge.py` / `split.py`：成品表合并、拆分（`FILE@LEVEL`、`@级别:码前缀`）。

成品表写在 `admin/dist/` 顶层：

| 文件 | 内容 |
| - | - |
| `省市区县.csv` | 内地省、地、县，带 `level` 列 |
| `乡镇街道.csv` | 内地乡镇街道，带 `level` 列 |
| `乡镇街道.revoked.csv` | 内地已撤销乡镇街道 |
| `台湾.csv` | 台湾 |
| `香港.csv` | 香港 |
| `澳门.csv` | 澳门 |

`行政管理区.csv` 不参与生成，手工维护，列是 `level,parent,code,raw,name`，
多一列 `raw` 记原始 code。

## 更新

先在各来源脚本刷新来源表，再统一跑后处理：

    cd admin
    python src/dmfw.mca.gov.cn.py
    python src/huiruisoft.com.py 2022 -o dist/huiruisoft.com/2022.csv
    python src/citypopulation.de.py <页面> -r -o dist/citypopulation.de/<文件>.csv
    python src/dsec.gov.mo.py
    python build/build.py

抓取缓存放在 `admin/.cache/<来源域名>/`，只存解析后的数据和抓取状态，不存原始
HTML/响应。只有需要重排台港码值和同级顺序时，
才另外运行 `python build/taiwan_hongkong.py --refresh-order`。

内地数据不包含：

- 加格达奇区等非标准建制，
- 港澳台地区。

台港澳的 type 不跟内地的行政区划分类对齐（台湾没有地级市，省辖市就是「市」，
县下是「縣轄市」），名字和 type 照来源原文写繁体。

如有需要可以去看看 [https://github.com/montmorill/data_location](https://github.com/montmorill/data_location)，该仓库包含了更多数据。

## 关于 `name` 的格式

`name` 由专名部分（民族部分使用 `|` 标记）与通名部分用 `:` 连接而成，如：

- `北京:市`、`津市:市`、`辉县:市`，
- (清远市) `清新:区`、`浦东:新区`，
- (阳泉) `矿:区`、`峰峰:矿区`、`神农架:林区`、`六枝:特区`，
- `青龙|满族:自治县`、`威宁|彝族|回族|苗族:自治县`，
- `|东乡族:自治县`、`|鄂伦春:自治旗`、`|鄂温克族:自治旗`（此三县(旗)无地名，直接由“民族名+自治县(旗)”构成），
- `龙胜|各族:自治县`、`隆林|各族:自治县`（“各族”在这里指的是多个民族）。
