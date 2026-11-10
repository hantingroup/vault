# 汉听大典/行政区划

结构分两块：

- **`src/`**：每个来源一个脚本，路径按域名各段倒序，如 `had.gov.hk` →
  `src/hk/gov/had.py`、`dmfw.mca.gov.cn` → `src/cn/gov/mca/dmfw.py`。只负责抓取，
  写成该来源原样的表，放在同样反转的 `dist/hk/gov/had/` 下，不做跨来源对齐，
  也不套仓库格式。
- **`build/`**：统一后处理。读取 `dist/<反转域名>/` 的来源表，处理来源之间的关系
  （行政级别、父子关系、码值、同级顺序、名称标记），成品写在 `dist/` 顶层。

来源表和成品都在 `dist/` 下，靠子目录区分：`dist/` 的嵌套子目录是某个来源自己的表，
顶层是仓库成品。

    admin/
      README.md
      src/                     来源脚本（路径 = 域名的各段倒序）
        cn/gov/mca/dmfw.py            dmfw.mca.gov.cn
        de/citypopulation.py          citypopulation.de
        com/huiruisoft.py             huiruisoft.com
        mo/gov/dsec.py                dsec.gov.mo
        hk/gov/had.py                 香港 18 区界（GeoJSON）
        hk/gov/censtatd.py            2021 人口普查各级统计区
        hk/gov/eac.py                 2023 区议会选区
        hk/gov/pland.py               规划统计区 TPU/TPUSU
        hk/gov/reo.py                 2023 区议会选举点票结果
        hk/gov/data.py                data.gov.hk 目录（CKAN）
        tw/gov/nlsc.py                台湾县市/乡镇/村里代码
        tw/gov/ris.py                 台湾村里户籍人口
        tw/gov/data.py                台湾开放数据目录与地名
        tw/gov/post.py                台湾乡镇邮编与村里英译名
      build/                   统一后处理
        mainland.py            dist/cn/gov/mca/dmfw -> dist/省市区县、乡镇街道*
        taiwan_hongkong.py     dist/de/citypopulation + huiruisoft -> dist/台湾、香港
        macau.py               dist/mo/gov/dsec + refs/macau.json -> dist/澳门
      scripts/                 成品表的合并与拆分
        merge.py / split.py
      lib/                     各脚本共用的模块
        paths.py               admin/ 下的路径、source_dir(域名) 与来源表位置
        table.py               成品表/来源表读写、查重、按 code 排序、分级统计
        divisions.py           行政级别 `Level`、区划码规则、撤销标记
        mark.py                「专名:通名」标记、台港澳通名规则、预置地理分组行
        source.py              抓取的 fetch/parse/缓存基类 Source、重试
        csdi.py                香港 CSDI WFS 的 CSV 分页抓取
        jsonfile.py            JSON 文件与追加式 JSONL 缓存读写
        htmltext.py            HTML 正则与片段转文本
      refs/                    后处理参考数据（不是来源表，也不是成品）
        order.json             台港码值与同级顺序（huiruisoft 对照）
        macau.json             澳门分区归组与码值布局
      dist/                    来源表（子目录）与成品表（顶层）
        cn/gov/mca/dmfw/
          divisions.csv  divisions.revoked.csv
        com/huiruisoft/
          2022.csv  fulldata.csv  2022.patch.csv
        de/citypopulation/
          china.csv taiwan.csv hongkong.csv macau.csv
        mo/gov/dsec/districts.csv
        hk/gov/had/  hk/gov/censtatd/  hk/gov/eac/  hk/gov/pland/  hk/gov/reo/
        hk/gov/data/  tw/gov/nlsc/  tw/gov/ris/  tw/gov/data/  tw/gov/post/
        省市区县.csv  乡镇街道.csv  乡镇街道.revoked.csv
        台湾.csv      香港.csv      澳门.csv
        行政管理区.csv           开发区、管理区等非标准建制，手工维护
      .cache/<来源域名>/        解析后的抓取缓存

`src/` 和 `dist/` 用同一套反转域名路径，脚本可以直接按路径运行，如
`python src/hk/gov/had.py`；后处理需要用的时候用 importlib 按路径加载。
`lib/paths.py` 的 `source_dir('had.gov.hk')` 返回 `dist/hk/gov/had`。

脚本都是按路径直接运行的，没有父包，所以用不了 `from ..paths import ...` 这种
相对导入；共用模块放在 `lib/`，脚本开头逐级向上找到 `lib/paths.py`，把 `admin/`
加进 `sys.path` 后 `from lib import paths, table`。

`lib/` 里的模块：

- `paths.py`：`admin/` 路径、`source_dir(域名)`（反转域名目录）与各来源表位置。
- `table.py`：CSV 读写（成品五列与来源任意列）、查重、排序、分级统计。
- `divisions.py`：行政级别 `Level`（0 国、1 省、2 地、3 县、4 乡），区划码的父级推导、
  直辖市与省直管规则、撤销标记。
- `mark.py`：把名称标成「专名:通名」，内地按 type 定通名，台港澳按各自 type 定；
  民族名取自 `misc/五十六民族.csv`；市辖区名以「新区」「矿区」结尾时，前面至少
  两个字才把它当通名（清新区 → 清新:区，矿区 → 矿:区，浦东新区 → 浦东:新区）。
  香港島/九龍/新界、澳門半島/氹仔/路環/路氹城等预置地理分组行也在这里，供
  `macau.py`、`taiwan_hongkong.py` 共用。
- `source.py`：抓取基类 `Source`/`ParsedSource`、重试与 JSON 读取。个别政府站点的
  证书链缺 Subject Key Identifier，脚本可设 `Source.verify = False` 跳过校验。
- `csdi.py`：香港 CSDI WFS 的 `GetFeature` CSV 分页抓取，去掉 `Shape` 几何列，
  反转义 XML 实体。
- `jsonfile.py`：`refs/` 的 JSON 读写，以及来源抓取用的追加式 JSONL 缓存。
- `htmltext.py`：两个 HTML 爬虫共用的表格正则与文本提取。

## 来源脚本与来源表

### `cn/gov/mca/dmfw.py`（dmfw.mca.gov.cn）

抓内地省、地、县、乡各级区划，分成两张表：`dist/cn/gov/mca/dmfw/divisions.csv`
（有效建制）和 `dist/cn/gov/mca/dmfw/divisions.revoked.csv`（名称带撤销标记的建制），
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

### `de/citypopulation.py`（citypopulation.de）

通用抓取器，给一个 citypopulation.de 的行政区列表页，输出页面原始字段
（`parent,level,id,status,name,alt,native,wiki,wikidata,area,density`、
按页头生成的各期人口列 `pop_<C|E>_<date>`、`url`）。全国、国外的页面都能抓，不套仓库格式。
输出按 `id` 排序（字符串序；`id` 是层级码，子 id 紧随父 id；无 id 的页首行最前）。

    cd admin
    python src/de/citypopulation.py https://www.citypopulation.de/en/taiwan/admin/ -o dist/de/citypopulation/taiwan.csv
    python src/de/citypopulation.py https://www.citypopulation.de/en/china/admin/ -r -o dist/de/citypopulation/china.csv

`-r` 从该页所属的国家/地区首页顺着 `admin/` 列表页往下抓（如中国各省的县区页、
各市的乡镇页），按 `id` 合并成一张表，`level` 折算到国家页的口径；
单元详情页只有人口数据，`cities/`、城市群等分区不是行政区划，都不并入；
统计地区这类比现有层级更粗的页面（如台湾的 Regions & Counties）也不并入。

`dist/de/citypopulation/` 下的四张表都是这个脚本的来源输出。

### `com/huiruisoft.py`（huiruisoft.com）

通用抓取器，站点覆盖全国（省、市、县、乡镇逐级）和台港澳。
不写页码时取 `2022` 全国县及以上汇总，也可以指定 `110000` 北京市、`11/110101` 东城区、
`710000` 台湾省。按页面表头输出 CSV（区划代码、中文名称、电话区号…）。

    cd admin
    python src/com/huiruisoft.py 710000
    python src/com/huiruisoft.py 110000 -r
    python src/com/huiruisoft.py -r -o dist/com/huiruisoft/fulldata.csv   # 全国全层

全国县及以上汇总写到 `dist/com/huiruisoft/2022.csv`（`行政区划代码,行政区划名称`），
用来和 dmfw 的表对码、对名。更深的层级用 `-r` 按需抓取：站点到乡镇页为止，
每页列出村/居委会；全层抓取写到 `dist/com/huiruisoft/fulldata.csv`，共 44,686 个
页面、657,704 行（村/居委会占大头）。`fulldata.csv` 包含 `2022.csv` 的全部
3,208 个 code 且名称一致，另有 424 个汇总页没有的 6 位码（递归时才露出的单位，
如 710100 台北市、460321 西沙群岛）。这 424 条另存为
`dist/com/huiruisoft/2022.patch.csv`（列同 `2022.csv`，按 code 排序），
用来给汇总页补码。`--cached` 只用缓存重建，不联网，缺的页面单独计数。

缓存 `.cache/huiruisoft.com/pages.jsonl` 存解析后的结果，不存 HTML：每页一行
`{page, ok, rows, links}`，成功时带该页的表格行和待抓的子页面，失败时记
`ok: false`。已成功的页面不会重抓，失败的下次重跑再试，长抓取中断后可以直接续。

这个来源不单独产出仓库成品表；台湾、香港的码值和同级顺序由
`build/taiwan_hongkong.py --refresh-order` 从这里重建到 `refs/order.json`。

### `mo/gov/dsec.py`（dsec.gov.mo）

下载 DSEC《統計年鑑》PDF，解析表 1.1「統計分區」，写成
`dist/mo/gov/dsec/districts.csv`：

| 列 | 含义 |
| - | - |
| `num` | 年鉴里的分区编号 1–26 |
| `name` | 分区中文名 |

26 个分区的编号和名字取自 PDF；年鉴升版后 `--refresh` 重新下载，
名字对不上会在后处理时报错。分区归哪个堂區/新城區写在 `refs/macau.json`。

### 香港、台湾的一手来源

以下脚本都以官方发布为准，只写来源原样的表，不参与现有成品后处理。

#### `hk/gov/had.py`（had.gov.hk）

下载民政事务总署（HAD）的 `hksar_18_district_boundary.json`，把 18 个区议会
分区的边界 GeoJSON 属性写成 `dist/hk/gov/had/districts.csv`：

| 列 | 含义 |
| - | - |
| `code` | 分区代号 `A`–`T`（无 `I`） |
| `district_en` | 英文名 |
| `district_zh` | 中文名 |

#### `hk/gov/censtatd.py`（censtatd.gov.hk）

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

#### `hk/gov/eac.py`（eac.gov.hk）

通过 CSDI WFS 抓 2023 年区议会一般选举的 44 个选区（`csdi:DCGC_2023`），
写 `dist/hk/gov/eac/dcgc_2023.csv`。

#### `hk/gov/pland.py`（pland.gov.hk）

通过 CSDI WFS 抓规划署的两套规划统计区：`csdi:TPU` → `tpu.csv`（292 行）、
`csdi:TPUSU_2021` → `tpusu_2021.csv`（4,916 行）。

#### `hk/gov/reo.py`（reo.gov.hk）

从 data.gov.hk 的 `hk-reo-reopsi01-election-result-dc-2023dcoe` 包下载 44 个
点票结果 CSV，合并成：

- `election_results_2023.csv`：按票站的结果，候选人为 ballot number（631 行）；
- `constituencies_2023.csv`：44 个选区；
- `stations_2023.csv`：631 个票站；
- `resources.csv`：下载的资源清单。

CSV 的编码不统一（UTF-8 BOM / Big5），脚本逐个尝试解码。

#### `hk/gov/data.py`（data.gov.hk）

用 CKAN `package_search` 抓 8 个与行政区划、统计、规划、选举有关的机构
（`hk-censtatd`、`hk-had`、`hk-landsd`、`hk-pland`、`hk-reo`、`eac`、`dc`、`tpd`），
写 `datasets.csv`（1,213 行）和 `resources.csv`（9,670 行）。

#### `tw/gov/nlsc.py`（nlsc.gov.tw）

抓国土测绘中心的代码服务（`api.nlsc.gov.tw/other`），覆盖台湾完整层级：

- `counties.csv`：22 个县市；
- `towns.csv`：368 个乡镇市区（户政口径）；
- `towns.land.csv`：365 个乡镇市区（地政口径）；
- `villages.csv`：7,781 个村里。

`ListVillage` 会夹带少量没有名字的邻（`...S01`）记录，脚本按空名过滤；过滤后的
村里数与户政司的 7,781 正好一致。该站证书链缺 Subject Key Identifier，
脚本设了 `Source.verify = False`。

#### `tw/gov/ris.py`（ris.gov.tw）

抓户政司 Open API 的最新月份（当前 `11509`），两个数据集各 7,781 行：

- `villages.vital.csv`：各村（里）出生、死亡、结婚、离婚（ODRP010）；
- `villages.population.csv`：各村（里）户数与单一年龄人口（ODRP014）。

API 每页 2,000 行，页码用 `?PAGE=n`；脚本校验总行数与 `totalDataSize` 一致。

#### `tw/gov/data.py`（data.gov.tw）

下载政府资料开放平台的完整目录导出（约 5.2 万行），按行政区、村里、统计区、
地名、界线、地段、门牌、户政、选区等关键词筛出 11,744 行写 `datasets.csv`。
另取 12 个行政区划相关数据集的元数据（`curated_datasets.csv`、
`curated_resources.csv`），并把数据集 40281（臺灣地區地名資料_行政區域類）的
CSV 原样存为 `place_names.admin.csv`（8,585 行）。

#### `tw/gov/post.py`（post.gov.tw）

抓中华邮政下载专区的两个参考文件：

- `zip3.centroids.csv`：371 个乡镇市区的 3 码邮编与中心点经纬度；
- `village_names.csv`：8,369 个里/村/文字巷的中英对照；
- `resources.csv`：文件清单。

完整的 3+3 邮编地址档已不公开，这两个文件仍可直接下载。

## 后处理 `build/`

- `mainland.py`：读 `dist/cn/gov/mca/dmfw/divisions.csv` 和 `divisions.revoked.csv`，
  按 code 推导级别和父级，用 `mark.py` 标名称；省市县写 `省市区县.csv`，乡镇街道写
  `乡镇街道.csv`，撤销建制去掉标记后写入 `乡镇街道.revoked.csv`。
- `taiwan_hongkong.py`：读 `dist/de/citypopulation/taiwan.csv`、`hongkong.csv`，
  状态映射成 type，名称标「专名:通名」，码值和同级顺序取自 `refs/order.json`
  （`--refresh-order` 从 `src/com/huiruisoft.py` 重建）。澳门页面的口径跟 DSEC 不同，
  不在这里。
- `macau.py`：读 `dist/mo/gov/dsec/districts.csv`，按 `refs/macau.json` 归组、编号、标名称。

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

`dist/行政管理区.csv` 不参与生成，手工维护，列是 `level,parent,code,raw,name`，
多一列 `raw` 记原始 code。

## 更新

先在各来源脚本刷新来源表，再统一跑后处理：

    cd admin
    python src/cn/gov/mca/dmfw.py
    python src/com/huiruisoft.py 2022 -o dist/com/huiruisoft/2022.csv
    python src/de/citypopulation.py <页面> -r -o dist/de/citypopulation/<文件>.csv
    python src/mo/gov/dsec.py
    # 香港、台湾的一手来源（按需刷新，不进入下面的成品后处理）
    python src/hk/gov/had.py
    python src/hk/gov/censtatd.py
    python src/hk/gov/eac.py
    python src/hk/gov/pland.py
    python src/hk/gov/reo.py
    python src/hk/gov/data.py
    python src/tw/gov/nlsc.py
    python src/tw/gov/ris.py
    python src/tw/gov/data.py
    python src/tw/gov/post.py
    python build/mainland.py
    python build/macau.py
    python build/taiwan_hongkong.py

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
