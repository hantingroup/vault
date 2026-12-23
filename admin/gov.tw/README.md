# 汉听大典/行政区划/台湾政府来源

台湾各政府机关发布的一手行政区划代码、户籍人口、开放数据目录与邮政参考资料，
来源目录名是 `admin/gov.tw/`。每个来源一个脚本，只写来源原样的表，不做跨来源
对齐、不套仓库成品格式；抓取内容缓存在各自数据目录下的 `.cache/`。

## 来源脚本与数据

| 脚本 | 来源 | 输出 |
| - | - | - |
| `nlsc/update.py` | 国土测绘中心（NLSC）代码服务 `api.nlsc.gov.tw/other` | `nlsc/counties.csv`、`towns.csv`、`towns.land.csv`、`villages.csv` |
| `ris/update.py` | 内政部户政司 Open API（村里户籍人口） | `ris/villages.csv`（ODRP010 与 ODRP014 按村里键合并） |
| `data/update.py` | data.gov.tw 开放数据目录与地名数据集 | `data/datasets.csv`、`curated_datasets.csv`、`curated_resources.csv`、`place_names.admin.csv` |
| `post/update.py` | 中华邮政下载专区（3 码邮编中心点、村里中英对照） | `post/zip3.centroids.csv`、`village_names.csv`、`resources.csv` |

各表说明：

- `nlsc/`：`counties.csv` 22 个县市；`towns.csv` 368 个乡镇市区（户政口径）；
  `towns.land.csv` 365 个乡镇市区（地政口径）；`villages.csv` 7,781 个村里。
  这里的 code 是官方码（县市 5 位、乡镇 8 位、村里 11 位），和仓库台湾成品使用的
  4/6 位合成码不同。
- `ris/`：ODRP010（出生、死亡、结婚、离婚）和 ODRP014（户数、单一年龄人口）按
  `statistic_yyymm,district_code,site_id,village` 合并成 `villages.csv`，约 7,781 行、
  218 列。最新月份从当前月往前逐月探测，API 每页 2,000 行；脚本校验总行数与
  `totalDataSize` 一致。
- `data/`：`datasets.csv` 是按行政区、村里、统计区、地名、界线等关键词从约 5.2 万
  行目录导出行中筛出的结果；`curated_*` 是行政相关数据集的元数据；
  `place_names.admin.csv` 是数据集 40281（臺灣地區地名資料_行政區域類）的原始 CSV。
- `post/`：`zip3.centroids.csv` 为 371 个乡镇市区的 3 码邮编与中心点；
  `village_names.csv` 为 8,369 个里/村/文字巷的中英对照；完整 3+3 邮编地址档已不
  公开，这两个文件仍可直接下载。

## 更新

在仓库根目录执行：

```bash
python admin/gov.tw/nlsc/update.py
python admin/gov.tw/ris/update.py
python admin/gov.tw/data/update.py
python admin/gov.tw/post/update.py
```

可用参数：

- `nlsc/update.py --refresh` 重新抓全部节点，`--offline` 只从缓存重建；
- `ris/update.py --month 11509` 指定民国年月，`--refresh` 重新抓取；
- `data/update.py --refresh`、`post/update.py --refresh` 重新下载。

## 缓存与说明

- 缓存位于各自目录下：`nlsc/.cache/pages/`、`ris/.cache/`、`data/.cache/`、
  `post/.cache/`。
- `nlsc/update.py`、`data/update.py`、`post/update.py` 的站点证书链缺 Subject Key Identifier，脚本设置了
  `Source.verify = False` 跳过证书校验。
- `nlsc/update.py` 的 `ListVillage` 会夹带少量没有名字的邻记录，脚本按空名过滤。
- 这些来源目前不参与 `admin/` 顶层的行政区划成品表生成，只作为来源表保存。
