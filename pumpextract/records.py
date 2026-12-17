"""提取可定位的文字与原生尺寸，块变换后仍保留标注语义。"""
import math
import re
from collections import Counter
from dataclasses import dataclass, field

import ezdxf


@dataclass
class Text:
    text: str
    x: float
    y: float
    height: float = 20


@dataclass
class Dimension:
    value: float | None
    x1: float
    y1: float
    x2: float
    y2: float
    lx: float
    ly: float
    angle: float
    override: str = ''
    handle: str = ''

    @property
    def horizontal(self):
        return abs(math.sin(math.radians(self.angle))) < 1e-5

    @property
    def lo(self):
        return min(self.x1, self.x2)

    @property
    def hi(self):
        return max(self.x1, self.x2)

    def describe(self):
        return (f'原生标注 {self.value:g}mm；端点({self.x1:.3f},{self.y1:.3f})→'
                f'({self.x2:.3f},{self.y2:.3f})；标注线y={self.ly:.3f}'
                + (f'；文字覆盖={self.override}' if self.override else ''))


@dataclass
class DrawingRecords:
    texts: list[Text] = field(default_factory=list)
    dimensions: list[Dimension] = field(default_factory=list)
    frames: list[tuple] = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    units: int = 0


def flattened(entities, depth=0):
    if depth > 30:
        raise ValueError('嵌套块超过30层，请检查循环块或外部参照')
    for entity in entities:
        if entity.dxftype() == 'INSERT':
            yield from entity.attribs
            yield from flattened(entity.virtual_entities(), depth + 1)
        else:
            yield entity


def read_records(path):
    doc = ezdxf.readfile(path)
    out = DrawingRecords(units=doc.header.get('$INSUNITS', 0))
    entities = list(flattened(doc.modelspace()))
    out.counts = dict(Counter(e.dxftype() for e in entities))
    horizontal, vertical = {}, []
    for entity in entities:
        kind = entity.dxftype()
        if kind in {'TEXT', 'MTEXT', 'ATTRIB', 'ATTDEF'}:
            value = entity.plain_text() if kind == 'MTEXT' else entity.dxf.text
            point = entity.dxf.insert
            height = entity.dxf.char_height if kind == 'MTEXT' else entity.dxf.height
            out.texts.append(Text(value, point.x, point.y, height))
        elif kind == 'DIMENSION' and entity.dxf.dimtype & 15 in {0, 1}:
            a, b = entity.dxf.defpoint2, entity.dxf.defpoint3
            loc = entity.dxf.defpoint
            override = entity.dxf.get('text', '').strip()
            value = None
            if override in {'', '<>'}:
                style = entity.override()
                value = float(entity.get_measurement()) * style.get('dimlfac', 1)
                rounding = style.get('dimrnd', 0)
                if rounding:
                    value = round(value / rounding) * rounding
                value = round(value, max(0, min(8, style.get('dimdec', 2))))
            elif re.fullmatch(r'\d+(?:\.\d+)?', override):
                value = float(override)
            angle = entity.dxf.get('angle', 0) if entity.dxf.dimtype & 15 == 0 else math.degrees(math.atan2(b.y-a.y, b.x-a.x))
            out.dimensions.append(Dimension(value, a.x, a.y, b.x, b.y, loc.x, loc.y,
                                            angle, override, entity.dxf.get('handle', '') or ''))
        elif kind == 'LWPOLYLINE':
            points = list(entity.get_points('xy'))
            closed = entity.closed or (len(points) >= 4 and points[0] == points[-1])
            unique = list(dict.fromkeys((round(x,3),round(y,3)) for x,y in points))
            if closed and len(unique) == 4:
                xs, ys = sorted(set(p[0] for p in unique)), sorted(set(p[1] for p in unique))
                if len(xs) == len(ys) == 2:
                    out.frames.append((xs[0], ys[0], xs[1], ys[1]))
        elif kind == 'LINE':
            a, b = entity.dxf.start, entity.dxf.end
            if abs(a.y-b.y) < .001 and abs(a.x-b.x) > 500:
                key = tuple(sorted((round(a.x,3),round(b.x,3))))
                horizontal.setdefault(key,[]).append(round(a.y,3))
            elif abs(a.x-b.x) < .001 and abs(a.y-b.y) > 500:
                vertical.append((round(a.x,3), min(a.y,b.y), max(a.y,b.y)))
    for (x0,x1), levels in horizontal.items():
        for i,y0 in enumerate(sorted(set(levels))):
            for y1 in sorted(set(levels))[i+1:]:
                if y1-y0 < 500:
                    continue
                if all(any(abs(vx-x)<.01 and abs(v0-y0)<.01 and abs(v1-y1)<.01
                           for vx,v0,v1 in vertical) for x in (x0,x1)):
                    out.frames.append((x0,y0,x1,y1))
    return out
