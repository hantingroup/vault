# 汉听大典/行政区划/香港政府来源

香港各政府部门发布的一手行政区划、统计区、选举与开放数据目录，来源目录名是
`admin/gov.hk/`。每个来源一个脚本，只写来源原样的表，不做跨来源对齐、不套仓库
成品格式；需要抓取的页面缓存到各自数据目录下的 `.cache/`。

## 来源脚本与数据

| 脚本 | 来源 | 输出 |
| - | - | - |
| `had/update.py` | 民政事务总署（HAD）18 区边界 GeoJSON | `had/districts.csv`：`code,district_en,district_zh` |
| `censtatd/update.py` | 政府统计处（C&SD）2021 年人口普查专题网站 ZIP | `censtatd/columns.csv`、`tables.csv` 及各统计区 CSV（见下） |
| `eac/update.py` | 选举管理委员会 2023 年区议会选区（CSDI WFS `csdi:DCGC_2023`） | `eac/dcgc_2023.csv`（44 个选区） |
| `pland/update.py` | 规划署 TPU/TPUSU（CSDI WFS `csdi:TPU`、`csdi:TPUSU_2021`） | `pland/tpu.csv`（292 行）、`pland/tpusu_2021.csv`（4,916 行） |
| `reo/update.py` | 选举事务处 2023 年区议会一般选举点票结果（data.gov.hk） | `reo/election_results_2023.csv`、`reo/resources.csv` |
| `data/update.py` | data.gov.hk 上 8 个机构的数据集目录（CKAN） | `data/datasets.csv`、`data/resources.csv` |

`censtatd/` 下的表：

| 文件 | 内容 |
| - | - |
| `dc.csv` | 18 区 |
| `dcca.csv` | 区议会选区（452） |
| `stpug.csv`、`ssug.csv` | 小三级规划统计区、小统计小区 |
| `ltpg.csv`、`lsug.csv` | 大三级规划统计区、大统计小区 |
| `hma.*.csv` | 房屋市场分析建筑组、区及全港汇总 |
| `columns.csv` | 各表的原文字段代码与中英文表头 |
| `tables.csv` | 各 ZIP 的成员、编码与行列数 |

街道/选区脚本（`had/update.py`、`eac/update.py`、`pland/update.py`）只保留属性列，几何留在缓存或丢弃；
`eac/update.py`、`pland/update.py` 走 `admin/lib/csdi.py` 的 CSDI WFS CSV 分页抓取。

## 更新

在仓库根目录执行：

```bash
python admin/gov.hk/had/update.py
python admin/gov.hk/censtatd/update.py
python admin/gov.hk/eac/update.py
python admin/gov.hk/pland/update.py
python admin/gov.hk/reo/update.py
python admin/gov.hk/data/update.py
```

各脚本都支持 `--refresh` 重新下载并覆盖缓存；`data/update.py` 还支持
`--org hk-censtatd --org hk-reo` 只刷新指定机构。第一次运行会下载较多文件，之后
默认复用 `.cache/` 缓存。

## 缓存与说明

- 缓存位于各自目录下：`had/.cache/`、`censtatd/.cache/`、`eac/.cache/`、
  `pland/.cache/`、`reo/.cache/`、`data/.cache/`。
- `censtatd/update.py` 的 ZIP 内 CSV 编码不统一（SSUG 为 Big5，其余为 UTF-8 BOM），脚本
  逐个解码后用字段代码作为 CSV 表头。
- `reo/update.py` 下载的各选区 CSV 编码也不统一，逐个尝试解码后合并。
- 这些来源目前不参与 `admin/` 顶层的行政区划成品表生成，只作为来源表保存。
