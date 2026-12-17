"""按列名读取全部非空工作表，所有错误在绘图前一次报告。"""

import math
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from .model import Pump


FIELDS = {
    "tag": ("泵的设备位号", "设备位号", "泵设备位号", "位号"),
    "mass_kg": ("设备质量", "泵质量", "质量", "静荷载质量", "静载荷质量", "静载荷", "静荷载", "基础载荷"),
    "hole_count": ("螺栓孔个数", "预留孔个数", "孔数"),
    "hole_width": ("方孔尺寸", "预留方孔尺寸", "孔大小"),
    "hole_depth": ("孔深度", "孔深", "预留孔深度"),
    "A": ("底板宽度", "底板宽度A", "A"),
    "B": ("底板孔x方向间距", "底板孔x方向间距B", "横向孔距", "B"),
    "C": ("底板长度", "底板长度C", "C"),
    "D": ("泵中心线y方向距底板距离", "泵中心线y方向距底板距离D", "出口中心线距北边", "D"),
    "E": ("底板孔y方向距边缘距离", "底板孔y方向距边缘距离E", "首排孔距北边", "E"),
    "F": ("底板孔y方向间距", "底板孔y方向间距F", "纵向孔距", "F"),
    "elevation_m": ("基础顶标高", "基础顶标高H", "H"),
    "dynamic_factor": ("动力系数",),
    "foundation_margin": ("基础外扩边距", "底板至基础边缘距离"),
}
LABELS = {k: v[0] for k, v in FIELDS.items()}


def normalize(value):
    return re.sub(r"[\s_\-]", "", str(value)).lower()


ALIASES = {normalize(alias): key for key, aliases in FIELDS.items() for alias in aliases}


class InputError(ValueError):
    pass


@dataclass
class WorkbookData:
    pumps: list[Pump] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def parse_header(value):
    raw = str(value).strip().replace("（", "(").replace("）", ")").replace("[", "(").replace("]", ")")
    match = re.fullmatch(r"(.*?)\s*\((.*?)\)\s*", raw)
    name, unit = (match[1], normalize(match[2])) if match else (raw, "")
    key = ALIASES.get(normalize(name))
    # 允许“设备质量kg”“基础顶标高m”一类常用表头。
    if key is None:
        for suffix in ("kg", "kn", "mm", "m", "t"):
            if normalize(raw).endswith(suffix):
                candidate = normalize(raw)[:-len(suffix)]
                if candidate in ALIASES:
                    key, unit = ALIASES[candidate], suffix
                    break
    return key, unit


def factor_for(key, unit):
    if key == "mass_kg":
        units = {"": 1, "kg": 1, "千克": 1, "公斤": 1, "kn": 1000 / 9.80665, "t": 1000, "吨": 1000}
    elif key == "elevation_m":
        units = {"": 1, "m": 1, "米": 1, "mm": .001, "毫米": .001}
    elif key in {"hole_count", "dynamic_factor", "tag"}:
        units = {"": 1, "个": 1} if key == "hole_count" else {"": 1}
    else:
        units = {"": 1, "mm": 1, "毫米": 1}
    if unit not in units:
        raise ValueError(f"不支持单位 {unit}；质量用kg，标高用m，几何尺寸用mm")
    return units[unit]


def content_last_rows(path):
    """忽略文件中远至1048576行的纯格式单元格；仍保留真实行号。"""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    result = {}
    with zipfile.ZipFile(path) as archive:
        rels = {r.attrib["Id"]: r.attrib["Target"]
                for r in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))}
        wb = ET.fromstring(archive.read("xl/workbook.xml"))
        for sheet in wb.find(ns + "sheets"):
            rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = rels[rid]
            member = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
            last = 0
            with archive.open(member) as stream:
                for _, elem in ET.iterparse(stream, events=("end",)):
                    if elem.tag == ns + "row":
                        if any(c.find(ns + "v") is not None or c.find(ns + "is") is not None
                               or c.find(ns + "f") is not None for c in elem):
                            last = max(last, int(elem.attrib["r"]))
                        elem.clear()
            result[sheet.attrib["name"]] = last
    return result


def read_workbook(path: Path) -> WorkbookData:
    path = Path(path)
    if not path.is_file():
        raise InputError(f"未找到输入文件：{path}\n请把 pump.xlsx 放在程序所在目录。")
    data, errors = WorkbookData(), []
    try:
        last_rows = content_last_rows(path)
        cached = load_workbook(path, read_only=True, data_only=True)
        try:
            formulas = load_workbook(path, read_only=True, data_only=False)
        except Exception:
            cached.close()
            raise
    except Exception as exc:
        raise InputError(f"无法读取 {path.name}：{exc}。请确认文件为有效的xlsx文件。") from exc
    try:
        for sheet in cached:
            # 历史表常把 dimension 记录到 XFD，不能把空白格式当作实际数据。
            sheet.reset_dimensions()
            last = last_rows[sheet.title]
            if last > 100000:
                errors.append(f"{sheet.title} / 超过100000行，请清除多余的空白行。")
                continue
            if last == 0:
                continue
            rows = list(sheet.iter_rows(max_row=last, max_col=256, values_only=True))
            if not rows or all(all(blank(v) for v in r) for r in rows):
                continue
            headers = rows[0]
            mapping, factors, header_errors = {}, {}, []
            for col, header in enumerate(headers):
                if blank(header):
                    continue
                key, unit = parse_header(header)
                if key is None:
                    continue
                if key == "mass_kg" and unit == "kn":
                    key = "mass_kn"
                field = "mass_kg" if key == "mass_kn" else key
                if key in mapping:
                    header_errors.append(f"{sheet.title} / 第1行 / {header}：表头重复")
                mapping[key] = col
                try:
                    factors[key] = factor_for(field, unit)
                except ValueError as exc:
                    header_errors.append(f"{sheet.title} / 第1行 / {header}：{exc}")
                if key in {"mass_kg", "elevation_m"} and not unit:
                    assumed = "kg" if key == "mass_kg" else "m"
                    data.warnings.append(f"{sheet.title} / {header}：未标单位，按 {assumed} 读取；请核对历史表格。")
            for key in FIELDS.keys() - mapping.keys() - {"foundation_margin", "mass_kg"}:
                header_errors.append(f"{sheet.title} / 第1行 / {LABELS[key]}：缺少表头")
            if not {"mass_kg", "mass_kn"} & mapping.keys():
                header_errors.append(f"{sheet.title} / 第1行 / 静荷载：缺少 kg 或 kN 表头")
            if header_errors:
                errors.extend(header_errors)
                continue
            formulas[sheet.title].reset_dimensions()
            formula_rows = formulas[sheet.title].iter_rows(min_row=2, max_row=last, max_col=256)
            for row_number, (row, formula_row) in enumerate(zip(rows[1:], formula_rows), 2):
                if all(blank(row[col] if col < len(row) else None) for col in mapping.values()) and not any(
                    getattr(formula_row[col], "data_type", None) == "f" for col in mapping.values()
                ):
                    continue
                values, row_errors = {}, []
                kn_col = mapping.get("mass_kn")
                use_kn = kn_col is not None and (
                    not blank(row[kn_col]) or getattr(formula_row[kn_col], "data_type", None) == "f"
                )
                for key, col in mapping.items():
                    if key == "mass_kg" and use_kn:
                        continue
                    value = row[col] if col < len(row) else None
                    label = f"{sheet.title} / 第{row_number}行 / {LABELS.get(key, '静荷载(kN)')}"
                    if blank(value) and key in {"foundation_margin", "mass_kg", "mass_kn"} and formula_row[col].data_type != "f":
                        continue
                    if blank(value):
                        reason = "公式没有缓存值，请在Excel中重新计算并保存" if formula_row[col].data_type == "f" else "不能为空"
                        row_errors.append(f"{label}：{reason}")
                        continue
                    if key == "tag":
                        values[key] = str(value).strip()
                    else:
                        try:
                            if isinstance(value, bool):
                                raise ValueError
                            number = float(value)
                            if not math.isfinite(number):
                                raise ValueError
                            values[key] = number if key == "mass_kn" else number * factors[key]
                        except (TypeError, ValueError, OverflowError):
                            row_errors.append(f"{label}：必须为有限数字，当前值为 {value!r}")
                if not row_errors:
                    if "mass_kn" in values:
                        if values["mass_kn"] <= 0:
                            row_errors.append(f"{sheet.title} / 第{row_number}行 / 静荷载(kN)：必须大于0")
                        values["mass_kg"] = values["mass_kn"] * factors["mass_kn"]
                    elif "mass_kg" not in values:
                        row_errors.append(f"{sheet.title} / 第{row_number}行 / 设备质量（静荷载）：请填写 kg 或 kN")
                if not row_errors:
                    try:
                        data.pumps.append(Pump(**values, sheet=sheet.title, row=row_number))
                    except ValueError as exc:
                        row_errors.append(f"{sheet.title} / 第{row_number}行 / {exc}")
                errors.extend(row_errors)
    finally:
        cached.close()
        formulas.close()
    if errors:
        raise InputError("输入检查未通过，尚未修改输出图纸：\n" + "\n".join(errors))
    if not data.pumps:
        raise InputError("pump.xlsx 中没有可绘制的泵数据。第1行为表头，第2行起填写参数。")
    counts = Counter(p.tag for p in data.pumps)
    for tag, count in counts.items():
        if count > 1:
            data.warnings.append(f"设备位号 {tag} 重复出现{count}次；各行均会绘制，请核对是否为重复录入。")
    for pump in data.pumps:
        if abs(pump.elevation_m) >= 20:
            data.warnings.append(f"{pump.sheet} / 第{pump.row}行：标高为 {pump.elevation_m:g} m，请核对是否误填了mm。")
    return data
