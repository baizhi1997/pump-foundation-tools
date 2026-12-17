"""在独立坐标绘制每台泵；实体、块和标注均可在CAD中编辑。"""

import math
from dataclasses import dataclass
from pathlib import Path

import ezdxf
from ezdxf import bbox, units, zoom

from .model import Pump


def number(value):
    return f"{value:.9f}".rstrip("0").rstrip(".") or "0"


def escape_mtext(text):
    return str(text).replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


@dataclass(frozen=True)
class Panel:
    tag: str
    sheet: str
    row: int
    x: float
    y: float
    width: float
    height: float
    text_height: float
    block_name: str


def rectangle(space, x1, y1, x2, y2, layer):
    return space.add_lwpolyline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)],
                                close=True, dxfattribs={"layer": layer})


def setup_document():
    doc = ezdxf.new("R2013", setup=["linetypes"])
    doc.units = units.MM
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LUNITS"] = 2
    doc.header["$LUPREC"] = 3
    doc.header["$INSUNITS"] = 4
    doc.styles.new("PUMP_TEXT", dxfattribs={"font": "simsun.ttc"})
    for name, color, weight, ltype in [
        ("PUMP_BASE", 7, 25, "Continuous"),
        ("PUMP_FOUNDATION", 3, 35, "Continuous"),
        ("PUMP_HOLE", 3, 25, "Continuous"),
        ("PUMP_CENTER", 5, 13, "CENTER2"),
        ("PUMP_DIM", 1, 13, "Continuous"),
        ("PUMP_TEXT", 7, 18, "Continuous"),
        ("PUMP_FRAME", 3, 18, "Continuous"),
        ("PUMP_DATUM", 2, 18, "Continuous"),
    ]:
        doc.layers.new(name, dxfattribs={"color": color, "lineweight": weight, "linetype": ltype})
    doc.dimstyles.new("PUMP", dxfattribs={"dimtxsty": "PUMP_TEXT", "dimtxt": 40,
                                        "dimclrd": 1, "dimclre": 1, "dimclrt": 1,
                                        "dimdec": 3, "dimzin": 8, "dimtad": 1,
                                        "dimtsz": 12, "dimasz": 25, "dimgap": 10})
    return doc


def create_hole(doc, width):
    name = "PUMP_HOLE_" + number(width).replace(".", "_")
    if name in doc.blocks:
        return name
    block = doc.blocks.new(name)
    w = width / 2
    rectangle(block, -w, -w, w, w, "PUMP_HOLE")
    block.add_line((w, w), (-width / 5, width / 5), dxfattribs={"layer": "PUMP_HOLE"})
    block.add_line((-w, -w), (-width / 5, width / 5), dxfattribs={"layer": "PUMP_HOLE"})
    for start, end in [((-width, 0), (width, 0)), ((0, -width), (0, width))]:
        block.add_line(start, end, dxfattribs={"layer": "PUMP_CENTER", "ltscale": max(1, width / 20)})
    return name


def dimension(space, p1, p2, base, angle, text_height):
    if abs(p1[angle == 90] - p2[angle == 90]) < 1e-7:
        return
    t = text_height
    dim = space.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle="PUMP",
                               override={"dimtxt": t, "dimtsz": t * .3, "dimasz": t * .6,
                                         "dimexo": t * .2, "dimexe": t * .35, "dimgap": t * .25,
                                         "dimtix": 0, "dimtmove": 1},
                               dxfattribs={"layer": "PUMP_DIM"})
    dim.render()


def chain(space, points, base, t):
    axis = 0 if base[2] == 0 else 1
    # 同一投影坐标只标一次，延伸线仍从实际孔中心/基础角点出发。
    unique = {point[axis]: point for point in points}
    ordered = [unique[value] for value in sorted(unique)]
    for p1, p2 in zip(ordered, ordered[1:]):
        dimension(space, p1, p2, base[:2], base[2], t)


def create_panel(doc, pump, index):
    p = pump
    block_name = f"PUMP_ITEM_{index:04d}"
    b = doc.blocks.new(block_name)
    t = max(40.0, max(p.foundation_width, p.foundation_length, abs(p.D)) / 65)
    xm, ym = p.x_margin, p.y_margin
    rectangle(b, 0, 0, p.A, -p.C, "PUMP_BASE")
    rectangle(b, -xm, ym, p.A + xm, -p.C - ym, "PUMP_FOUNDATION")
    name = create_hole(doc, p.hole_width)
    for x, y in p.hole_centers:
        b.add_blockref(name, (x, y), dxfattribs={"layer": "PUMP_HOLE"})
    center_attr = {"layer": "PUMP_CENTER", "ltscale": max(1, t / 2)}
    for y in sorted({-p.E - i * p.F for i in range(p.hole_count // 2)} | {-p.D}):
        b.add_line((-xm - 3 * t, y), (p.A + xm + 3 * t, y), dxfattribs=center_attr)
    top, bottom = max(ym, -p.D), min(-p.C - ym, -p.D)
    b.add_line((p.A / 2, top + 4 * t), (p.A / 2, bottom - 4 * t), dxfattribs=center_attr)
    b.add_circle((p.A / 2, -p.D), .65 * t, dxfattribs={"layer": "PUMP_DATUM"})
    # 两侧均以实际坐标排序，不让负D或重合中心线产生反向/零长尺寸。
    dimension(b, (-xm, ym), (-xm, -p.C - ym), (-xm - 12 * t, 0), 90, t)
    dimension(b, (-xm, -p.C - ym), (p.A + xm, -p.C - ym), (0, bottom - 12 * t), 0, t)
    chain(b, [(-xm, ym), (-xm, -p.C - ym)] + p.hole_centers[::2],
          (-xm - 6 * t, 0, 90), t)
    chain(b, [(p.A, 0), (p.A, -p.C), (p.A / 2, -p.D)] + p.hole_centers[1::2],
          (p.A + xm + 8 * t, 0, 90), t)
    chain(b, [(-xm, -p.C - ym), *p.hole_centers[-2:], (p.A + xm, -p.C - ym)],
          (0, bottom - 6 * t, 0), t)
    # 北向仅表示现有模型的北边方向，与厂家图的管口方向无关。
    nx, ny = p.A / 2, top + 7 * t
    b.add_line((nx, ny), (nx, ny + 3 * t), dxfattribs={"layer": "PUMP_DATUM"})
    b.add_lwpolyline([(nx - .5 * t, ny + 2 * t), (nx, ny + 3 * t),
                      (nx + .5 * t, ny + 2 * t)], dxfattribs={"layer": "PUMP_DATUM"})
    b.add_mtext("N", dxfattribs={"insert": (nx, ny + 4.5 * t), "char_height": t,
                                  "attachment_point": 2, "layer": "PUMP_TEXT", "style": "PUMP_TEXT"})
    # 用已生成实体的包围框决定说明区，长设备也不会压住下面的文字。
    ext = bbox.extents(b, fast=True)
    content_left = ext.extmin.x - 3 * t
    content_right = ext.extmax.x + 3 * t
    content_width = max(content_right - content_left, 46 * t)
    center = (content_left + content_right) / 2
    title_y = ext.extmin.y - 4 * t
    title = b.add_mtext(escape_mtext(p.tag), dxfattribs={
        "insert": (center, title_y), "width": content_width, "char_height": t * 1.25,
        "attachment_point": 2, "layer": "PUMP_TEXT", "style": "PUMP_TEXT"})
    title_bottom = bbox.extents([title], fast=True).extmin.y
    load = (f"静荷载 {number(p.mass_kn)} kN" if p.mass_kn is not None else f"设备质量 {number(p.mass_kg)} kg")
    lines = [load, f"基础顶标高 {number(p.elevation_m)} m",
             f"基础预留孔 {p.hole_count}-{number(p.hole_width)}×{number(p.hole_width)}，孔深 {number(p.hole_depth)} mm",
             f"动力系数 {number(p.dynamic_factor)}",
             f"基础尺寸 {number(p.foundation_width)}×{number(p.foundation_length)} mm",
             f"工作表 {p.sheet} / 第{p.row}行；尺寸单位 mm"]
    b.add_mtext("\\P".join(escape_mtext(line) for line in lines), dxfattribs={
        "insert": (center, title_bottom - 1.5 * t), "width": content_width, "char_height": t,
        "attachment_point": 2, "layer": "PUMP_TEXT", "style": "PUMP_TEXT", "line_spacing_factor": 1.3})
    ext = bbox.extents(b, fast=True)
    left, right = ext.extmin.x - 4 * t, ext.extmax.x + 4 * t
    lower, upper = ext.extmin.y - 4 * t, ext.extmax.y + 4 * t
    rectangle(b, left, lower, right, upper, "PUMP_FRAME")
    # 块基点放在图框左上角，排版时无需平移任何已有实体。
    b.block.dxf.base_point = (left, upper, 0)
    return block_name, right - left, upper - lower, t


def build_drawing(pumps: list[Pump], path: Path, progress=None) -> list[Panel]:
    if not pumps:
        raise ValueError("没有可绘制的泵数据")
    doc = setup_document()
    specs = []
    for i, pump in enumerate(pumps, 1):
        specs.append(create_panel(doc, pump, i))
        if progress and (i == 1 or i % 10 == 0 or i == len(pumps)):
            progress(f"已绘制 {i}/{len(pumps)} 台泵")
    # 固定最多四列，各列/行由本批最大图框确定；避免尺寸不同的设备互相覆盖。
    columns = min(4, math.ceil(math.sqrt(len(pumps))))
    gap = max(s[3] for s in specs) * 12
    cell_width = max(s[1] for s in specs) + gap
    cell_height = max(s[2] for s in specs) + gap
    panels = []
    for i, (pump, (block_name, width, height, t)) in enumerate(zip(pumps, specs)):
        x, y = (i % columns) * cell_width, -(i // columns) * cell_height
        doc.modelspace().add_blockref(block_name, (x, y))
        panels.append(Panel(pump.tag, pump.sheet, pump.row, x, y, width, height, t, block_name))
    zoom.extents(doc.modelspace(), factor=1.05)
    audit = doc.audit()
    if audit.has_errors or audit.has_fixes:
        raise RuntimeError(f"图纸审计未通过：{len(audit.errors)}个错误，{len(audit.fixes)}项修复")
    doc.saveas(path)
    return panels
