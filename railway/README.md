# 汉听大典/铁路

数据按来源分目录，目录名就是来源域名：

| 目录          | 来源                                                                                                                                                                                    | 数据文件                         |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------- |
| `12306.cn/` | [中国铁路 12306](https://www.12306.cn/index/)（常用车站 `station_name.js`；[全国铁路列车车次编排公告](https://mobile.12306.cn/otsmobile/h5/otsbussiness/trainPrefix/trainPrefix.html)） | `stations.csv`、`trains.csv` |

    railway/
      12306.cn/
        stations.csv   车站电报码表
        trains.csv     第一批新旧车次对照

- `stations.csv`：车站电报码表，取自 12306 的
  [`station_name.js`](https://kyfw.12306.cn/otn/resources/js/framework/station_name.js)
  （`station_version=1.9379`，2026-11-27 更新，3,423 站）。
  列为 `value`（站名）、`id`（电报码）、`city_name`（所属地级市）、`py_code`（全拼）、
  `first_code`（首字母）、`short_code`（检索短码）、`index`（序号）、`city_code`（城市码）、
  `country_code`（国家码）、`country_name`（国家名）、`name_en`（英文名/别名）。
  旧版 `trainPrefix` 页面内嵌的 `COMMON_DATA_12306.station` 长期未更新（仅 2,655 站），
  已弃用。
- `trains.csv`：新旧车次对照，取自「全国铁路列车车次编排公告」页面「车次查询」内嵌的数据。
  列为 `old`（旧车次）、`src`（始发站）、`dest`（终到站）、`new`（新车次）。

## 车次编排

按 2026 版《列车车次编排规定》，普速旅客列车使用 Z、N、V 字头，普速旅游列车使用
Y 字头；动车组列车沿用 X、G、T、K、D、C 等字头。

`trains.csv` 是第一批车次变更，只涉及普速旅客列车，自 11 月 25 日 0 时起实施。
新车次的开行区段、运行时刻基本保持不变。动车组列车车次本次不变，计划 12 月下旬实施。

---

车站表于 2026 年 12 月按 `station_name.js`（2026-11-27 版）更新；
车次表于 2026 年 12 月按「全国铁路列车车次编排公告」页面最新数据更新（1,636 条）。
