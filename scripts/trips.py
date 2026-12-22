"""Read local life lists and prepare a dated trip without an Excel round trip."""

import base64
import csv
import io
import re
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path

from build import PRIVATE, norm, selected, state, write, builtin_notes, generated_notes
from ebird import FORMER, parse_chart, report, taxonomy

SOURCES = ("center", "ebird")
OLD_NAMES = {norm(old): new for new, old in FORMER.items()}
NAMES = (
    "中文名",
    "鸟名",
    "物种中文名",
    "中文名称",
    "鸟种名称",
    "鸟种",
    "种名",
    "中文种名",
    "物种名称",
    "物种名",
    "中文鳥名",
    "鳥種",
    "常用名",
    "commonname",
    "species",
    "speciesname",
)
LATIN = ("学名", "學名", "拉丁名", "拉丁学名", "物种学名", "scientificname", "scientific", "latinname")
MAX_FILE = 8 * 1024 * 1024


def unpack(payload):
    try:
        raw = base64.b64decode(payload, validate=True)
    except (ValueError, TypeError):
        raise ValueError("读取文件失败，请重新选择。") from None
    if not raw or len(raw) > MAX_FILE:
        raise ValueError("请选择非空且不超过 8 MB 的文件。")
    return raw


def clean(v):
    return " ".join(str(v or "").strip("\ufeff").split())


def life_rows(raw):
    if raw.startswith(b"PK"):
        import openpyxl

        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(f.file_size for f in z.infolist()) > 64_000_000:
                raise ValueError("表格解压后过大，请只保留生涯列表。")
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)
        try:
            sheet = wb.worksheets[0]
            sheet.reset_dimensions()
            yield from sheet.iter_rows(max_col=64, values_only=True)
        finally:
            wb.close()
    elif raw.startswith(b"\xd0\xcf\x11\xe0"):
        try:
            import xlrd
        except ImportError:
            raise ValueError("当前环境未安装 xlrd，请把 .xls 另存为 .xlsx。") from None
        sheet = xlrd.open_workbook(file_contents=raw, on_demand=True).sheet_by_index(0)
        for i in range(sheet.nrows):
            yield sheet.row_values(i, 0, 64)
    else:
        for encoding in ("utf-8-sig", "utf-16", "gb18030"):
            if encoding == "utf-16" and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
                continue
            try:
                text = raw.decode(encoding)
                break
            except UnicodeError:
                pass
        else:
            raise ValueError("请使用 CSV、XLSX 或 XLS 生涯列表。")
        delim = max((",", "\t", ";"), key=lambda d: text[:4096].count(d))
        yield from csv.reader(io.StringIO(text), delimiter=delim)


def parse_life(raw):
    rows = life_rows(raw)
    try:
        for i, row in enumerate(rows):
            fields = {re.sub(r"[\s_.()（）-]", "", clean(v)).lower(): j for j, v in enumerate(row[:64])}
            cn = next((fields[k] for k in NAMES if k in fields), None)
            sci = next((fields[k] for k in LATIN if k in fields), None)
            if cn is not None or sci is not None:
                break
            if i >= 19:
                raise ValueError("没有找到鸟名或学名列，请使用原始生涯列表。")
        else:
            raise ValueError("没有找到生涯列表表头。")
        source = (
            "ebird"
            if fields.keys()
            & {"commonname", "scientificname", "subid", "locid", "row#", "s/p", "清单编号", "提交编号"}
            else "center"
        )
        result = []
        for i, row in enumerate(rows):
            if i >= 50000:
                raise ValueError("请上传生涯列表，最多支持 5 万行。")
            name = clean(row[cn]) if cn is not None and cn < len(row) else ""
            latin = clean(row[sci]) if sci is not None and sci < len(row) else ""
            if name in ("合计", "总计", "中文名", "Common Name") or len(name) > 120:
                continue
            # Never treat an ambiguous group or genus as a species.
            match = re.match(r"^([A-Za-z-]+ [A-Za-z-]+)(?:\s|$)", latin)
            latin = (
                match[1].capitalize() if match and match[1].split()[1].lower() not in ("sp", "spp") else ""
            )
            if not name and not latin:
                continue
            result.append(dict(name=name, sci=latin))
        if not result:
            raise ValueError("生涯列表里没有可用的鸟种。")
        return result, source
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("无法读取生涯列表，请检查格式及首张工作表。") from exc
    finally:
        rows.close()


def merge(lists, taxa=()):
    lookup = {}
    for t in taxa:
        if t["category"] != "species":
            continue
        for k in ("sciName", "comName"):
            lookup[norm(t[k])] = (t["comName"], t["sciName"])
    matches, by_name, by_latin = [], {}, {}
    for rows in lists:
        for row in rows:
            name, sci = row["name"], row["sci"]
            sci = OLD_NAMES.get(norm(sci), sci)
            name, sci = lookup.get(norm(sci)) or lookup.get(norm(name)) or (name, sci)
            existing = by_latin.get(norm(sci)) or by_name.get(norm(name))
            if existing is None:
                existing = dict(name=name, sci=sci)
                matches.append(existing)
            else:
                existing["name"] = existing["name"] or name
                existing["sci"] = existing["sci"] or sci
            if name:
                by_name[norm(name)] = existing
            if sci:
                by_latin[norm(sci)] = existing
    return matches


def profiles(st):
    return st.get("profiles", {"center": st["seen"]} if st["seen"] else {})


def profile_counts():
    return {k: len(v) for k, v in profiles(state()).items() if v}


def get_lists(data, st, taxa=()):
    saved = profiles(st)
    active = {}
    for k in SOURCES:
        file = data.get(k)
        if file == "saved":
            if k not in saved:
                raise ValueError("本地生涯列表已更新，请重新打开页面。")
            active[k] = saved[k]
        elif file:
            active[k] = parse_life(unpack(file))[0]
    seen = merge(active.values(), taxa)
    return active, seen, dict(count=len(seen), duplicates=sum(map(len, active.values())) - len(seen))


def inspect_file(data):
    raw = unpack(data.get("file"))
    if data.get("kind") == "chart":
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "chart.txt"
            path.write_bytes(raw)
            weights, rows = parse_chart(path)
            return dict(count=len(rows), sizes=[sum(weights[i : i + 4]) for i in range(0, 48, 4)])
    rows, source = parse_life(raw)
    return dict(source=source, count=len(merge([rows])))


def prepare_trip(data, commit=False):
    st = state()
    name = clean(data.get("name"))
    months = data.get("months", [])
    if not name or len(name) > 22:
        raise ValueError("请输入 1 至 22 字的目的地。")
    if (
        not isinstance(months, list)
        or not months
        or not all(type(m) is int and 1 <= m <= 12 for m in months)
    ):
        raise ValueError("请至少选择一个出行月份。")
    months = sorted(set(months))
    label = "全年" if len(months) == 12 else "、".join(str(m) for m in months) + "月"
    title = name + " · " + label
    old = next((a for a in st["areas"] if a.get("place") == name and a.get("months") == months), None)
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "chart.txt"
        path.write_bytes(unpack(data.get("chart")))
        try:
            taxa = taxonomy()
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            raise ValueError("无法获取 eBird 鸟种名录，请检查网络后重试。") from exc
        active, seen, counts = get_lists(data, st, taxa)
        summary = report(path, title, months, taxa, dict(seen=seen, areas=st["areas"]))
    targets = list(selected(summary["included"], seen))
    rows = [{k: b[k] for k in ("name", "sci", "rate", "order", "family")} for b in targets]
    unclear = [r[0] for r in summary["removed"] if "核对" in r[1]]
    notes = generated_notes() | builtin_notes()
    result = dict(
        **counts,
        title=title,
        total=len(summary["included"]),
        target=len(rows),
        missingNotes=sum(not notes.get(b["sci"]) for b in rows),
        first=[r["name"] for r in rows[:5]],
        unclear=unclear[:20],
        review=len(unclear),
        update=bool(old),
    )
    if not commit:
        return result
    if not rows:
        raise ValueError("所选月份的鸟种都已见过，请换月份或跳过生涯列表。")
    if not old:
        old = {"id": uuid.uuid4().hex[:12]}
        st["areas"].append(old)
    # The rows are a snapshot. Updating a profile must not change past trips.
    old.update(name=title, place=name, months=months, rows=rows, filtered=True)
    st["profiles"] = active or profiles(st)
    if active:
        st["seen"] = merge(st["profiles"].values(), taxa)
    result["id"] = old["id"]
    path = PRIVATE / "courses.json"
    if path.is_file():
        import shutil

        shutil.copyfile(path, PRIVATE / "courses.previous.json")
    write(path, st)
    return result
