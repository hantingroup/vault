# 汉听大典/行政区划/澳门（dsec.gov.mo）

澳门统计暨普查局（DSEC）《統計年鑑》表 1.1「統計分區」是澳门统计分区的来源。
目录 `admin/dsec.gov.mo/` 同时放抓取脚本、来源表、参考数据和澳门成品表。

## 文件

| 文件 | 内容 |
| - | - |
| `update.py` | 下载并解析《統計年鑑》PDF 表 1.1，写 `districts.csv` |
| `districts.csv` | 26 个统计分区：`num,name`，按年鉴编号 1–26 |
| `refs/macau.json` | 统计分区 → 堂区/新城区的归组与码值布局 |
| `build.py` | 读 `districts.csv` + `refs/macau.json`，生成 `澳门.csv` |
| `澳门.csv` | 仓库成品：`level,parent,code,type,name` |

`build.py` 会按 `admin/lib/mark.py` 的规则把名称标成「专名:通名」；澳门 type
保持繁体。默认会在 `82` 下补出 `8201 澳門半島`、`8202 氹仔`、`8203 路環`、
`8204 路氹城` 四个地理分组行（type 为 `區域`），`--mo-regions=TYPE` 可改类型，
`--mo-regions=` 不标记，`--no-mo-regions` 省略这四行并把 10 个县级单位直接挂在
`82` 下。年鉴中找不到的分区、或参考映射里多出的分区都会报错。

## 更新

在仓库根目录执行：

```bash
python admin/dsec.gov.mo/update.py
python admin/dsec.gov.mo/build.py
```

参数：

- `update.py --refresh`：重新下载年鉴 PDF 和发布列表；
- `update.py --pdf local.pdf`：使用本地 PDF，不下载；
- `build.py --districts PATH`、`--output PATH`：指定输入/输出文件。

## 缓存与说明

- PDF 和发布列表缓存在 `admin/dsec.gov.mo/.cache/`。
- `update.py` 依赖 `pypdf` 解析 PDF。
- 统计分区按坐标从 PDF 表格中提取，年鉴升版后分行/列错位会在解析或后处理时报错。
