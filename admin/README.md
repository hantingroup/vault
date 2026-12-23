# 汉听大典/行政区划

每个来源按域名建目录；共享域名后缀的站点收进同名目录，用子域名命名，如
`had.gov.hk` → `admin/gov.hk/had.py` 和 `admin/gov.hk/had/`；其余来源直接用完整域名。
各来源目录放该来源的抓取脚本（`update.py`）、来源原样的表，以及只用于该来源的
后处理和参考数据。抓取脚本只写来源原样的表，不做跨来源对齐；后处理脚本读取来源表，
处理来源之间的关系（行政级别、父子关系、码值、同级顺序、名称标记），成品表写在
对应来源目录下。公用模块放在 `admin/lib/`，手工核对工具放在`admin/scripts/`。

    admin/
      README.md
      dmfw.mca.gov.cn/
        update.py                 内地各级区划
        build.py                  dmfw.mca.gov.cn -> 省市区县、乡镇街道*
        divisions.csv
        省市区县.csv  乡镇街道.csv  乡镇街道.revoked.csv
      citypopulation.de/
        update.py                 各国行政区划列表页
        build.py                  citypopulation.de + huiruisoft -> 台湾、香港
        china.csv taiwan.csv hongkong.csv macau.csv
        台湾.csv  香港.csv
        refs/order.json           台港码值与同级顺序（huiruisoft 对照）
      huiruisoft.com/
        update.py                 区划代码与名称
        2022.csv  2022.patch.csv  fulldata.csv
      dsec.gov.mo/
        update.py                 澳门统计分区
        build.py                  dsec.gov.mo + refs/macau.json -> 澳门
        districts.csv
        澳门.csv
        refs/macau.json           澳门分区归组与码值布局
      gov.hk/
        had.py                    香港 18 区界（GeoJSON）
        had/districts.csv
        censtatd.py               2021 人口普查各级统计区
        censtatd/                 columns.csv dc.csv ...
        eac.py                    2023 区议会选区
        eac/dcgc_2023.csv
        pland.py                  规划统计区 TPU/TPUSU
        pland/tpu.csv  pland/tpusu_2021.csv
        reo.py                    2023 区议会选举点票结果
        reo/constituencies_2023.csv ...
        data.py                   data.gov.hk 目录（CKAN）
        data/datasets.csv  data/resources.csv
      gov.tw/
        nlsc.py                   台湾县市/乡镇/村里代码
        nlsc/counties.csv ...
        ris.py                    台湾村里户籍人口
        ris/villages.population.csv  ris/villages.vital.csv
        data.py                   台湾开放数据目录与地名
        data/datasets.csv ...
        post.py                   台湾乡镇邮编与村里英译名
        post/zip3.centroids.csv ...
      lib/                      各脚本共用的模块
      scripts/                  成品表的合并与拆分
      行政管理区.csv              开发区、管理区等非标准建制，手工维护

每个来源目录下的 `.cache/` 是解析后的抓取缓存（被 git 忽略）。

单站点来源的抓取脚本叫 `update.py`，放在域名目录里；共享后缀的站点把脚本放在
域名目录下、以子域名命名，数据放在同名子目录（`gov.hk/had.py` ↔ `gov.hk/had/`）。
`admin/lib/paths.py` 的 `source_dir('had.gov.hk')` 返回 `admin/gov.hk/had`，`.cache` 也按
来源放在对应目录下。脚本都可以直接按路径运行，如 `python admin/gov.hk/had.py`；
后处理需要用的时候用 importlib 按路径加载 `huiruisoft.com/update.py`。

脚本都是按路径直接运行的，没有父包，所以用不了 `from ..paths import ...` 这种
相对导入；共用模块放在 `admin/lib/`，脚本开头逐级向上找到 `admin/lib/paths.py`，把 `admin/`
加进 `sys.path` 后 `from lib import paths, table`。

`admin/lib/` 里的模块：

- `paths.py`：仓库与 `admin/` 下的路径、`source_dir(域名)`（按来源分组的目录）与各来源表位置。
- `table.py`：CSV 读写（成品五列与来源任意列）、查重、排序、分级统计。
- `divisions.py`：行政级别 `Level`（0 国、1 省、2 地、3 县、4 乡），区划码的父级推导、
  直辖市与省直管规则、撤销标记。
- `mark.py`：把名称标成「专名:通名」，内地按 type 定通名，台港澳按各自 type 定；
  民族名取自 `misc/五十六民族.csv`；市辖区名以「新区」「矿区」结尾时，前面至少
  两个字才把它当通名（清新区 → 清新:区，矿区 → 矿:区，浦东新区 → 浦东:新区）。
  香港島/九龍/新界、澳門半島/氹仔/路環/路氹城等预置地理分组行也在这里，供
  `dsec.gov.mo/build.py`、`citypopulation.de/build.py` 共用。
- `source.py`：抓取基类 `Source`/`ParsedSource`、重试与 JSON 读取。个别政府站点的
  证书链缺 Subject Key Identifier，脚本可设 `Source.verify = False` 跳过校验。
- `csdi.py`：香港 CSDI WFS 的 `GetFeature` CSV 分页抓取，去掉 `Shape` 几何列，
  反转义 XML 实体。
- `jsonfile.py`：JSON 读写，以及来源抓取用的追加式 JSONL 缓存。
- `htmltext.py`：两个 HTML 爬虫共用的表格正则与文本提取。

## 来源脚本与来源表

### `dmfw.mca.gov.cn/update.py`

抓内地省、地、县、乡各级区划，写 `dmfw.mca.gov.cn/divisions.csv`，撤销建制也在同一张表里，用 `revoked` 列标记：

| 列 | 含义 |
| - | - |
| `code` | 区划代码 |
| `level` | 接口给出的级别 |
| `type` | 区划类型（省、直辖市、市辖区、民族乡…） |
| `name` | 来源名称原文；撤销建制的「（撤销）」标记保留 |
| `revoked` | 名称中被撤销过滤掉的标记原文，如 `（撤销）`；无标记时为空 |

同一个 code 在接口里返回多个名称时（镇和农场合并成了一个 code），只取第一个名称，
其余是同一个 code 的重复，不写入。

`--fresh` 删除解析缓存重抓。缓存 `dmfw.mca.gov.cn/.cache/cache.jsonl` 里每个节点
只存一份解析结果（名称、级别、type、子节点码、已抓取到第几层），另外记录每个
`(code, maxLevel)` 请求成功还是失败；重跑时抓过的请求直接从缓存重建，失败的会重试。
级别/父级推导、名称标记、去掉撤销标记、按级别和撤销状态拆分都在 `dmfw.mca.gov.cn/build.py`，不在来源脚本里。

### `citypopulation.de/update.py`

通用抓取器，给一个 citypopulation.de 的行政区列表页，输出页面原始字段
（`parent,level,id,status,name,alt,native,wiki,wikidata,area,density`、
按页头生成的各期人口列 `pop_<C|E>_<date>`、`url`）。全国、国外的页面都能抓，不套仓库格式。
输出按 `id` 排序（字符串序；`id` 是层级码，子 id 紧随父 id；无 id 的页首行最前）。

    python admin/citypopulation.de/update.py https://www.citypopulation.de/en/taiwan/admin/ -o admin/citypopulation.de/taiwan.csv
    python admin/citypopulation.de/update.py https://www.citypopulation.de/en/china/admin/ -r -o admin/citypopulation.de/china.csv

`-r` 从该页所属的国家/地区首页顺着 `admin/` 列表页往下抓（如中国各省的县区页、
各市的乡镇页），按 `id` 合并成一张表，`level` 折算到国家页的口径；
单元详情页只有人口数据，`cities/`、城市群等分区不是行政区划，都不并入；
统计地区这类比现有层级更粗的页面（如台湾的 Regions & Counties）也不并入。

`citypopulation.de/` 下的四张表都是这个脚本的来源输出。

### `huiruisoft.com/update.py`

通用抓取器，站点覆盖全国（省、市、县、乡镇逐级）和台港澳。
不写页码时取 `2022` 全国县及以上汇总，也可以指定 `110000` 北京市、`11/110101` 东城区、
`710000` 台湾省。按页面表头输出 CSV（区划代码、中文名称、电话区号…）。

    python admin/huiruisoft.com/update.py 710000
    python admin/huiruisoft.com/update.py 110000 -r
    python admin/huiruisoft.com/update.py -r -o admin/huiruisoft.com/fulldata.csv   # 全国全层

全国县及以上汇总写到 `huiruisoft.com/2022.csv`（`行政区划代码,行政区划名称`），
用来和 dmfw 的表对码、对名。更深的层级用 `-r` 按需抓取：站点到乡镇页为止，
每页列出村/居委会；全层抓取写到 `huiruisoft.com/fulldata.csv`，共 44,686 个
页面、657,704 行（村/居委会占大头）。`fulldata.csv` 包含 `2022.csv` 的全部
3,208 个 code 且名称一致，另有 424 个汇总页没有的 6 位码（递归时才露出的单位，
如 710100 台北市、460321 西沙群岛）。这 424 条另存为
`huiruisoft.com/2022.patch.csv`（列同 `2022.csv`，按 code 排序），
用来给汇总页补码。`--cached` 只用缓存重建，不联网，缺的页面单独计数。

缓存 `.cache/pages.jsonl`（在 `huiruisoft.com/` 下）存解析后的结果，不存 HTML：每页一行
`{page, ok, rows, links}`，成功时带该页的表格行和待抓的子页面，失败时记
`ok: false`。已成功的页面不会重抓，失败的下次重跑再试，长抓取中断后可以直接续。

这个来源不单独产出仓库成品表；台湾、香港的码值和同级顺序由
`citypopulation.de/build.py --refresh-order` 从这里重建到 `citypopulation.de/refs/order.json`。

### `dsec.gov.mo/update.py`

下载 DSEC《統計年鑑》PDF，解析表 1.1「統計分區」，写成
`dsec.gov.mo/districts.csv`：

| 列 | 含义 |
| - | - |
| `num` | 年鉴里的分区编号 1–26 |
| `name` | 分区中文名 |

26 个分区的编号和名字取自 PDF；年鉴升版后 `--refresh` 重新下载，
名字对不上会在后处理时报错。分区归哪个堂區/新城區写在 `dsec.gov.mo/refs/macau.json`。

### 香港、台湾的一手来源

以下脚本都以官方发布为准，只写来源原样的表，不参与现有成品后处理。

#### `gov.hk/had.py`

下载民政事务总署（HAD）的 `hksar_18_district_boundary.json`，把 18 个区议会
分区的边界 GeoJSON 属性写成 `gov.hk/had/districts.csv`：

| 列 | 含义 |
| - | - |
| `code` | 分区代号 `A`–`T`（无 `I`） |
| `district_en` | 英文名 |
| `district_zh` | 中文名 |

#### `gov.hk/censtatd.py`

下载政府统计处 2021 年人口普查专题网站的 7 个 ZIP，解析其中的 CSV。ZIP 内前几行是
中英双语表头，随后一行是字段代码；脚本用字段代码当 CSV 表头，把双语表头留在
`columns.csv`。每个 ZIP 的编码和行列数记在 `tables.csv`。

| 表 | 内容 | 行数 |
| - | - | - |
| `dc.csv` | 18 区 | 19 |
| `dcca.csv` | 区议会选区 | 453 |
| `stpug.csv` | 小三级规划统计区 | 212 |
| `ssug.csv` | 小统计小区 | 2,343 |
| `ltpg.csv` | 大三级规划统计区 | 160 |
| `lsug.csv` | 大统计小区 | 1,747 |
| `hma.building_group.csv` | 房屋市场分析建筑组 | 3,323 |
| `hma.dcd.csv` | 房屋市场分析 18 区 | 19 |
| `hma.housing_market_area.csv` | 房屋市场分析区 | 174 |
| `hma.lsug.csv` | 房屋市场分析大统计小区 | 1,747 |
| `hma.whole_territory.csv` | 全港 | 1 |

#### `gov.hk/eac.py`

通过 CSDI WFS 抓 2023 年区议会一般选举的 44 个选区（`csdi:DCGC_2023`），
写 `gov.hk/eac/dcgc_2023.csv`。

#### `gov.hk/pland.py`

通过 CSDI WFS 抓规划署的两套规划统计区：`csdi:TPU` → `tpu.csv`（292 行）、
`csdi:TPUSU_2021` → `tpusu_2021.csv`（4,916 行）。

#### `gov.hk/reo.py`

从 data.gov.hk 的 `hk-reo-reopsi01-election-result-dc-2023dcoe` 包下载 44 个
点票结果 CSV，合并成：

- `election_results_2023.csv`：按票站的结果，候选人为 ballot number（631 行）；
- `constituencies_2023.csv`：44 个选区；
- `stations_2023.csv`：631 个票站；
- `resources.csv`：下载的资源清单。

CSV 的编码不统一（UTF-8 BOM / Big5），脚本逐个尝试解码。

#### `gov.hk/data.py`

用 CKAN `package_search` 抓 8 个与行政区划、统计、规划、选举有关的机构
（`hk-censtatd`、`hk-had`、`hk-landsd`、`hk-pland`、`hk-reo`、`eac`、`dc`、`tpd`），
写 `datasets.csv`（1,213 行）和 `resources.csv`（9,670 行）。

#### `gov.tw/nlsc.py`

抓国土测绘中心的代码服务（`api.nlsc.gov.tw/other`），覆盖台湾完整层级：

- `counties.csv`：22 个县市；
- `towns.csv`：368 个乡镇市区（户政口径）；
- `towns.land.csv`：365 个乡镇市区（地政口径）；
- `villages.csv`：7,781 个村里。

`ListVillage` 会夹带少量没有名字的邻（`...S01`）记录，脚本按空名过滤；过滤后的
村里数与户政司的 7,781 正好一致。该站证书链缺 Subject Key Identifier，
脚本设了 `Source.verify = False`。

#### `gov.tw/ris.py`

抓户政司 Open API 的最新月份（当前 `11509`），两个数据集各 7,781 行：

- `villages.vital.csv`：各村（里）出生、死亡、结婚、离婚（ODRP010）；
- `villages.population.csv`：各村（里）户数与单一年龄人口（ODRP014）。

API 每页 2,000 行，页码用 `?PAGE=n`；脚本校验总行数与 `totalDataSize` 一致。

#### `gov.tw/data.py`

下载政府资料开放平台的完整目录导出（约 5.2 万行），按行政区、村里、统计区、
地名、界线、地段、门牌、户政、选区等关键词筛出 11,744 行写 `datasets.csv`。
另取 12 个行政区划相关数据集的元数据（`curated_datasets.csv`、
`curated_resources.csv`），并把数据集 40281（臺灣地區地名資料_行政區域類）的
CSV 原样存为 `place_names.admin.csv`（8,585 行）。

#### `gov.tw/post.py`

抓中华邮政下载专区的两个参考文件：

- `zip3.centroids.csv`：371 个乡镇市区的 3 码邮编与中心点经纬度；
- `village_names.csv`：8,369 个里/村/文字巷的中英对照；
- `resources.csv`：文件清单。

完整的 3+3 邮编地址档已不公开，这两个文件仍可直接下载。

## 后处理

- `dmfw.mca.gov.cn/build.py`：读 `dmfw.mca.gov.cn/divisions.csv`，
  按 code 推导级别和父级，用 `mark.py` 标名称；省市县写 `dmfw.mca.gov.cn/省市区县.csv`，
  乡镇街道写 `dmfw.mca.gov.cn/乡镇街道.csv`，撤销建制去掉标记后写入
  `dmfw.mca.gov.cn/乡镇街道.revoked.csv`。
- `citypopulation.de/build.py`：读 `citypopulation.de/taiwan.csv`、`hongkong.csv`，
  状态映射成 type，名称标「专名:通名」，码值和同级顺序取自 `citypopulation.de/refs/order.json`
  （`--refresh-order` 从 `huiruisoft.com/update.py` 重建）。澳门页面的口径跟 DSEC 不同，
  不在这里。
- `dsec.gov.mo/build.py`：读 `dsec.gov.mo/districts.csv`，按 `dsec.gov.mo/refs/macau.json` 归组、编号、标名称，
  写 `dsec.gov.mo/澳门.csv`。

`admin/scripts/` 里是手工核对用的辅助工具，不参与自动构建：

- `merge.py` / `split.py`：成品表合并、拆分（`FILE@LEVEL`、`@级别:码前缀`）。

成品表写在对应来源目录下：

| 文件 | 内容 |
| - | - |
| `dmfw.mca.gov.cn/省市区县.csv` | 内地省、地、县，带 `level` 列 |
| `dmfw.mca.gov.cn/乡镇街道.csv` | 内地乡镇街道，带 `level` 列 |
| `dmfw.mca.gov.cn/乡镇街道.revoked.csv` | 内地已撤销乡镇街道 |
| `citypopulation.de/台湾.csv` | 台湾 |
| `citypopulation.de/香港.csv` | 香港 |
| `dsec.gov.mo/澳门.csv` | 澳门 |

`admin/行政管理区.csv` 不参与生成，手工维护，列是 `level,parent,code,raw,name`，
多一列 `raw` 记原始 code。

## 更新

先在各来源脚本刷新来源表，再统一跑后处理：

    python admin/dmfw.mca.gov.cn/update.py
    python admin/huiruisoft.com/update.py 2022 -o admin/huiruisoft.com/2022.csv
    python admin/citypopulation.de/update.py <页面> -r -o admin/citypopulation.de/<文件>.csv
    python admin/dsec.gov.mo/update.py
    # 香港、台湾的一手来源（按需刷新，不进入下面的成品后处理）
    python admin/gov.hk/had.py
    python admin/gov.hk/censtatd.py
    python admin/gov.hk/eac.py
    python admin/gov.hk/pland.py
    python admin/gov.hk/reo.py
    python admin/gov.hk/data.py
    python admin/gov.tw/nlsc.py
    python admin/gov.tw/ris.py
    python admin/gov.tw/data.py
    python admin/gov.tw/post.py
    python admin/dmfw.mca.gov.cn/build.py
    python admin/dsec.gov.mo/build.py
    python admin/citypopulation.de/build.py

抓取缓存放在各来源目录的 `.cache/` 下，只存解析后的数据和抓取状态，不存原始
HTML/响应。只有需要重排台港码值和同级顺序时，
才另外运行 `python admin/citypopulation.de/build.py --refresh-order`。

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
