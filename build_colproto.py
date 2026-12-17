#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从本仓库源数据生成 .colproto/ 下的全部词库 TSV 文件。

用法：
    python build_colproto.py
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / ".colproto"

INT_RE = re.compile(r"^[+-]?\d+$")
LEAD_ZERO_RE = re.compile(r"^[+-]?0\d")
CJK_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
GROUP_SAFE_RE = re.compile(r"[^\w]+", re.UNICODE)

PRIMARY_PRIORITY = [
    "name", "Name", "value", "word", "words", "PlaceName",
    "字", "词", "名称", "中文名称", "行政区划名称", "姓名", "中文",
    "countyname", "villagename", "townname",
    "车站", "station_name", "干员", "角色", "title", "雷达站", "城市",
    "district_zh", "name_zh",
]

# 分类/标签类 PT 列改为 EN8
ENUM8_COLUMNS: dict[str, set[str]] = {
    "七十二名泉.tsv": {"type"},
    "切韵.tsv": {"声母"},
    "平水韵.tsv": {"声调", "韵部"},
    "通用规范汉字表.tsv": {"级别"},
    "氨基酸.tsv": {"性质"},
    "原神角色.tsv": {"元素", "武器", "地区", "体型", "所属"},
    "明日方舟干员.tsv": {
        "职业", "位置", "性别", "标志", "出身地", "种族",
        "子职业", "团队", "国家", "组织",
    },
    "行政人口.tsv": {"status"},
    "轨交车站.tsv": {"系统", "线路", "分段"},
    "地铁线站.tsv": {"city", "line", "note"},
    "地铁线路.tsv": {"city", "slug", "name_en"},
    "地铁车站.tsv": {"city", "city_name"},
}

HEADER_RE = re.compile(r"^(\{(?P<group>[^}]*)\})?(?P<name>[^.]+)\.(?P<proto>[^.@\[]+)(?P<rest>(?:\[[^\]]*\])?(?:@.*)?)$")

# 覆盖自动选择的主列
PRIMARY_OVERRIDES = {
    "国铁车次.tsv": "new",
}


def apply_enum_columns(rel_tsv: str, headers: list[str]) -> list[str]:
    names = ENUM8_COLUMNS.get(rel_tsv)
    if not names:
        return headers
    out = []
    for h in headers:
        m = HEADER_RE.match(h)
        if m and m.group("name") in names and m.group("proto").upper() == "PT":
            h = h[:m.start("proto")] + "EN8" + m.group("rest")
        out.append(h)
    return out


def mark_primary_header(headers: list[str]) -> list[str]:
    """给带派生声明的派生主列加 *，使其在编译时优先处理并成为默认第一列。"""
    out = list(headers)
    for i, h in enumerate(out):
        if "[length" in h or "@pinyin" in h:
            if not out[i].startswith("*"):
                out[i] = "*" + out[i]
            break
    return out


# ---------------------------------------------------------------------------
# 通用 colproto 推断与表头生成
# ---------------------------------------------------------------------------

def int_type(minv: int, maxv: int) -> str | None:
    if minv >= 0:
        if maxv <= 2**8 - 1:
            return "U8"
        if maxv <= 2**16 - 1:
            return "U16"
        if maxv <= 2**32 - 1:
            return "U32"
        if maxv <= 2**64 - 1:
            return "U64"
        return None
    if -(2**7) <= minv and maxv <= 2**7 - 1:
        return "I8"
    if -(2**15) <= minv and maxv <= 2**15 - 1:
        return "I16"
    if -(2**31) <= minv and maxv <= 2**31 - 1:
        return "I32"
    if -(2**63) <= minv and maxv <= 2**63 - 1:
        return "I64"
    return None


def infer_proto(values: list[str], col_name: str) -> str:
    if not values or all(v == "" for v in values):
        return "PT"
    if any(v == "" for v in values):
        return "PT"

    if all(INT_RE.match(v) for v in values):
        if any(LEAD_ZERO_RE.match(v) for v in values):
            return "PT"
        nums = [int(v) for v in values]
        return int_type(min(nums), max(nums)) or "PT"

    if any(("." in v or "e" in v.lower()) for v in values):
        try:
            fs = [float(v) for v in values]
        except ValueError:
            return "PT"
        if all(math.isfinite(x) for x in fs):
            return "F64"

    return "PT"


def sanitize_group(name: str, used: set[str]) -> str:
    g = GROUP_SAFE_RE.sub("_", name).strip("_") or "col"
    if g not in used:
        used.add(g)
        return g
    i = 2
    while f"{g}_{i}" in used:
        i += 1
    g = f"{g}_{i}"
    used.add(g)
    return g


def choose_primary(headers: list[str], protos: list[str], rows: list[list[str]], override: str | None = None) -> int | None:
    if override is not None and override in headers:
        return headers.index(override)
    pt_idx = [i for i, p in enumerate(protos) if p == "PT"]
    if not pt_idx:
        return None
    by_name = {headers[i]: i for i in pt_idx}
    for cand in PRIMARY_PRIORITY:
        if cand in by_name:
            return by_name[cand]
    for i in pt_idx:
        if any(CJK_RE.search(r[i]) for r in rows[:500]):
            return i
    return pt_idx[0]


def make_headers(headers: list[str], protos: list[str], rows: list[list[str]], primary_override: str | None = None) -> list[str]:
    used_groups: set[str] = set()
    groups = [sanitize_group(h.lstrip("﻿"), used_groups) for h in headers]

    primary = choose_primary(headers, protos, rows, primary_override)
    existing = set(headers)

    def uniq(base: str) -> str:
        name = base
        i = 2
        while name in existing:
            name = f"{base}{i}"
            i += 1
        existing.add(name)
        return name

    derived = None
    if primary is not None:
        maxlen = max((len(r[primary]) for r in rows), default=0)
        lproto = "L8" if maxlen <= 255 else ("L16" if maxlen <= 65535 else "L32")
        len_name = uniq("length")
        pin_name = uniq("pinyin") if any(CJK_RE.search(r[primary]) for r in rows) else None
        derived = (len_name, lproto, pin_name)

    out = []
    for i, (h, p, g) in enumerate(zip(headers, protos, groups)):
        head = f"{{{g}}}{h}.{p}"
        if primary == i:
            ln, lp, pn = derived
            head += f"[{ln}.{lp}]"
            if pn:
                head += f"@{pn}.PY"
        out.append(head)
    return out


def read_csv(rel: str) -> tuple[list[str], list[list[str]]]:
    with (ROOT / rel).open("r", encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        headers = [h.lstrip("﻿") for h in next(r)]
        rows = [list(row) for row in r]
    return headers, rows


def convert_csv(rel: str) -> tuple[list[str], list[str], list[list[str]]]:
    headers, rows = read_csv(rel)
    protos = [infer_proto([row[i] for row in rows], h) for i, h in enumerate(headers)]
    return headers, protos, rows


def write_base_tsv(rel_tsv: str, headers: list[str], protos: list[str], rows: list[list[str]]) -> None:
    out_headers = make_headers(headers, protos, rows, PRIMARY_OVERRIDES.get(rel_tsv))
    write_rows(rel_tsv, out_headers, rows)


def write_rows(rel_tsv: str, headers: list[str], rows: list[list[str]], *, trailing_newline: bool = True) -> None:
    headers = mark_primary_header(apply_enum_columns(rel_tsv, headers))
    path = OUT / rel_tsv
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(headers)
        w.writerows(rows)
        if not trailing_newline and rows:
            f.seek(f.tell() - 1)
            f.truncate()


# ---------------------------------------------------------------------------
# JSON / TXT 转换
# ---------------------------------------------------------------------------

def convert_misc_json(rel: str):
    path = ROOT / rel
    d = json.loads(path.read_text(encoding="utf-8"))

    if rel == "misc/平水韵.json":
        rows = []
        for tone, rhymes in d.items():
            for rhyme, chars in rhymes.items():
                for ch in chars:
                    rows.append([str(tone), str(rhyme), str(ch)])
        headers = ["声调", "韵部", "字"]
    elif rel == "misc/切韵.json":
        rows = []
        for initial, chars in d.items():
            for ch in chars:
                rows.append([str(initial), str(ch)])
        headers = ["声母", "字"]
    elif rel == "misc/雷达站.json":
        rows = []
        for province, stations in d.items():
            for st in stations:
                rows.append([str(province), str(st)])
        headers = ["省份", "雷达站"]
    elif rel == "misc/人体骨骼.json":
        rows = []

        def rec_map(mapping: dict, parent: str, parent_path: list[str] | None, level: int):
            for k, v in mapping.items():
                k = str(k)
                cur_path = (parent_path or []) + [k]
                rows.append(["/".join(cur_path), str(level), parent, k])
                if isinstance(v, dict):
                    rec_map(v, k, cur_path, level + 1)
                elif isinstance(v, list):
                    for child in v:
                        child = str(child)
                        rows.append(["/".join(cur_path + [child]), str(level + 1), k, child])
                else:
                    rows.append(["/".join(cur_path + [str(v)]), str(level + 1), k, str(v)])

        rec_map(d, "", [], 1)
        headers = ["路径", "层级", "父级", "名称"]
    else:
        raise ValueError(f"unhandled json: {rel}")

    protos = [infer_proto([r[i] for r in rows], h) for i, h in enumerate(headers)]
    return headers, protos, rows


def convert_misc_txt(rel: str):
    text = (ROOT / rel).read_text(encoding="utf-8")
    if rel == "misc/通用规范汉字表.txt":
        lines = text.splitlines()
        labels = ["一级", "二级", "三级"]
        rows = []
        for idx, line in enumerate(lines[:3]):
            for seq, ch in enumerate(line, 1):
                rows.append([labels[idx], str(seq), ch])
        headers = ["级别", "序号", "字"]
    elif rel == "misc/千字文.txt":
        rows = [[str(i), c] for i, c in enumerate((c for c in text if not c.isspace()), 1)]
        headers = ["序号", "字"]
    else:
        raise ValueError(f"unhandled txt: {rel}")
    protos = [infer_proto([r[i] for r in rows], h) for i, h in enumerate(headers)]
    return headers, protos, rows


# ---------------------------------------------------------------------------
# 地铁
# ---------------------------------------------------------------------------

def build_metro_stations() -> None:
    """地铁车站.tsv：由地铁通 cities/lines/stations 生成，并补中文城市名和线路名。"""
    _, city_rows = read_csv("metro/metroman.cn/cities.csv")  # slug,name,...
    _, line_rows = read_csv("metro/metroman.cn/lines.csv")  # city,slug,name,...
    _, stations = read_csv("metro/metroman.cn/stations.csv")

    city_name = {r[0]: r[1] for r in city_rows}
    line_name = {(r[0], r[1]): r[2] for r in line_rows}

    rows = []
    for city, slug, name, name_en, line_slugs in stations:
        lnames = []
        for ls in line_slugs.split(";"):
            if ls:
                lnames.append(line_name.get((city, ls), ls))
        rows.append([city, city_name.get(city, ""), slug, name, name_en, line_slugs, ";".join(lnames)])

    header = [
        "{city}city.PT",
        "{city_name}city_name.PT",
        "{slug}slug.PT",
        "{name}name.PT[length.L8]@pinyin.PY",
        "{name_en}name_en.PT",
        "{lines}lines.PT",
        "{line_names}line_names.PT",
    ]
    write_rows("地铁车站.tsv", header, rows)


def curated_metro_json_files() -> list[pathlib.Path]:
    files = sorted((ROOT / "metro").rglob("*.json"))
    return [p for p in files if "metroman.cn" not in p.parts and p.name != "地铁系统.json"]


def build_metro_curated() -> None:
    """轨交车站.tsv：整理版城市 JSON 展平为 系统/线路/分段/站序/车站。"""
    rows = []
    for path in curated_metro_json_files():
        d = json.loads(path.read_text(encoding="utf-8"))
        stem = path.stem
        if isinstance(d, list):
            for seq, st in enumerate(d, 1):
                rows.append([stem, stem, "", str(seq), str(st)])
        else:
            for line, v in d.items():
                if isinstance(v, list):
                    for seq, st in enumerate(v, 1):
                        rows.append([stem, str(line), "", str(seq), str(st)])
                elif isinstance(v, dict):
                    for section, stations in v.items():
                        for seq, st in enumerate(stations, 1):
                            rows.append([stem, str(line), str(section), str(seq), str(st)])
                else:
                    raise TypeError((path, line, type(v)))

    header = [
        "{系统}系统.PT",
        "{线路}线路.PT",
        "{分段}分段.PT",
        "{站序}站序.U8",
        "{车站}车站.PT[length.L8]@pinyin.PY",
    ]
    # 现有文件末尾没有换行符
    write_rows("轨交车站.tsv", header, rows, trailing_newline=False)


# ---------------------------------------------------------------------------
# 行政区划
# ---------------------------------------------------------------------------

def build_admin_divisions() -> None:
    """行政区划.tsv：5 个成品表合并，按 code 字符串升序。"""
    files = [
        "admin/dist/省市区县.csv",
        "admin/dist/乡镇街道.csv",
        "admin/dist/台湾.csv",
        "admin/dist/香港.csv",
        "admin/dist/澳门.csv",
    ]
    rows = []
    for rel in files:
        headers, raw = read_csv(rel)
        idx = {n: i for i, n in enumerate(headers)}
        for r in raw:
            rows.append([r[idx[k]] for k in ("level", "parent", "code", "type", "name")])
    rows.sort(key=lambda r: r[2])

    header = [
        "{level}level.U8",
        "{parent}parent.U32",
        "{code}code.U32",
        "{type}type.EN8",
        "{name}name.PT[length.L8]@pinyin.PY",
    ]
    write_rows("行政区划.tsv", header, rows)


def build_admin_zones() -> None:
    """行政管理区.tsv：原 src 生成规则（level,parent,code,raw,name）。"""
    headers, protos, rows = convert_csv("admin/dist/行政管理区.csv")
    write_base_tsv("行政管理区.tsv", headers, protos, rows)


# ---------------------------------------------------------------------------
# citypopulation -> 行政人口.tsv
# ---------------------------------------------------------------------------

def build_citypopulation() -> None:
    sources = [
        ("中国", "admin/dist/citypopulation.de/china.csv"),
        ("香港", "admin/dist/citypopulation.de/hongkong.csv"),
        ("澳门", "admin/dist/citypopulation.de/macau.csv"),
        ("台湾", "admin/dist/citypopulation.de/taiwan.csv"),
    ]

    data = []
    for label, rel in sources:
        headers, protos, rows = convert_csv(rel)
        generated_hdr = make_headers(headers, protos, rows)
        data.append((label, headers, generated_hdr, rows))

    base = ["parent", "level", "id", "status", "name", "alt", "native", "wiki", "wikidata", "area", "density"]
    pop_order = []
    for label, headers, generated_hdr, rows in data:
        for n in headers:
            if n.startswith("pop_") and n not in pop_order:
                pop_order.append(n)
    pop_order = sorted(pop_order, key=lambda n: (n[4], n[6:]))
    order = ["地区"] + base + pop_order + ["url"]

    hdr_by_name: dict[str, str] = {}
    for label, headers, generated_hdr, rows in data:
        for raw, h in zip(headers, generated_hdr):
            hdr_by_name.setdefault(raw, h)

    out_header = ["{地区}地区.EN8"] + [hdr_by_name[n] for n in order[1:]]
    out_rows = []
    for label, headers, generated_hdr, rows in data:
        idx = {n: i for i, n in enumerate(headers)}
        for r in rows:
            out_rows.append([label] + [r[idx[n]] if n in idx else "" for n in order[1:]])

    # 主列改为 native（中文名），name 改为普通 PT
    name_i = 1 + order[1:].index("name")
    native_i = 1 + order[1:].index("native")
    native_vals = [r[native_i] for r in out_rows]
    maxlen = max((len(v) for v in native_vals), default=0)
    lproto = "L8" if maxlen <= 255 else ("L16" if maxlen <= 65535 else "L32")
    out_header[name_i] = "{name}name.PT"
    native_h = "{native}native.PT" + f"[length.{lproto}]"
    if any(CJK_RE.search(v) for v in native_vals):
        native_h += "@pinyin.PY"
    out_header[native_i] = native_h

    write_rows("行政人口.tsv", out_header, out_rows)


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

BASE_CSV = {
    "一百单八将.tsv": "misc/一百单八将.csv",
    "七十二名泉.tsv": "misc/七十二名泉.csv",
    "五十六民族.tsv": "misc/五十六民族.csv",
    "原神角色.tsv": "misc/gi.yatta.moe/characters.csv",
    "名泉碑.tsv": "misc/名泉碑.csv",
    "明日方舟干员.tsv": "misc/prts.wiki/characters.csv",
    "氨基酸.tsv": "misc/氨基酸.csv",
    "百家姓.tsv": "misc/百家姓.csv",
    "国铁车次.tsv": "railway/12306.cn/trains.csv",
    "国铁车站.tsv": "railway/12306.cn/stations.csv",
    "地铁城市.tsv": "metro/metroman.cn/cities.csv",
    "地铁线路.tsv": "metro/metroman.cn/lines.csv",
    "地铁线站.tsv": "metro/metroman.cn/line_stations.csv",
}
BASE_JSON = {
    "人体骨骼.tsv": "misc/人体骨骼.json",
    "切韵.tsv": "misc/切韵.json",
    "平水韵.tsv": "misc/平水韵.json",
    "雷达站.tsv": "misc/雷达站.json",
}
BASE_TXT = {
    "通用规范汉字表.tsv": "misc/通用规范汉字表.txt",
    "千字文.tsv": "misc/千字文.txt",
}


def main() -> None:
    OUT.mkdir(exist_ok=True)

    for target, rel in BASE_CSV.items():
        headers, protos, rows = convert_csv(rel)
        write_base_tsv(target, headers, protos, rows)

    for target, rel in BASE_JSON.items():
        headers, protos, rows = convert_misc_json(rel)
        write_base_tsv(target, headers, protos, rows)

    for target, rel in BASE_TXT.items():
        headers, protos, rows = convert_misc_txt(rel)
        write_base_tsv(target, headers, protos, rows)

    build_metro_stations()
    build_metro_curated()
    build_admin_divisions()
    build_admin_zones()
    build_citypopulation()

    print(f"generated {len(list(OUT.glob('*.tsv')))} files under {OUT}")


if __name__ == "__main__":
    main()
