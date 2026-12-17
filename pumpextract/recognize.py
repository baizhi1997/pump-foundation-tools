"""按图框、原生标注端点和尺寸链识别卧式泵；不绑定文件编号或坐标。"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from pumpgen.model import Pump
from .rules import hole_dimensions, parse_bolts

FIELDS = ('tag', 'mass_kg', 'hole_count', 'hole_width', 'hole_depth',
          'A', 'B', 'C', 'D', 'E', 'F', 'elevation_m', 'dynamic_factor')


@dataclass
class ExtractionResult:
    source: str
    values: dict = field(default_factory=lambda: dict.fromkeys(FIELDS))
    evidence: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    name: str = ''
    model: str = ''
    bolts: str = ''
    skipped: str = ''
    error: str = ''
    source_sha256: str = ''
    frame: tuple | None = None
    validation_error: str = ''


def excluded_type(text):
    if re.search(r'液下|地坑泵|(?:^|[\s_-])LY\d', text, re.I):
        return '液下泵，不在提取范围'
    if re.search(r'立式|(?:^|[\s_-])AYG\d', text, re.I):
        return '立式泵，不在提取范围'
    return ''


def inside(frame, x, y):
    return frame[0] - 1 <= x <= frame[2] + 1 and frame[1] - 1 <= y <= frame[3] + 1


def number(value):
    if abs(value - round(value)) < 1e-5:
        return int(round(value))
    return round(value, 4)


def geometry_candidates(dims, rows):
    """找出底板端点→首排孔→末排孔的连通尺寸链，并匹配相邻端视图。"""
    dims = [d for d in dims if d.horizontal and d.value is not None and d.value > 0]
    found = []
    tol = 1.1
    for base in dims:
        if base.value < 300 or base.hi - base.lo < 300:
            continue
        zone = [d for d in dims if d is not base
                and base.ly - 3 <= d.ly <= base.ly + base.value * .27
                and d.lo >= base.lo - base.value * .25
                and d.hi <= base.hi + base.value * .25]
        for edge, sign in ((base.lo, 1), (base.hi, -1)):
            edge_dims = []
            for d in zone:
                if abs(d.x1-edge) < tol:
                    edge_dims.append((d, d.x2))
                elif abs(d.x2-edge) < tol:
                    edge_dims.append((d, d.x1))
            for first, start in edge_dims:
                E = sign * (start-edge)
                if E < 0 or E > base.value * .65:
                    continue
                # 孔间距既可能标成首末孔总距，也可能是连续的两段相等排距。
                # 必须遍历整条孔距链，不能把第一段误当成首末孔距再除以排数。
                nodes, spans = [start], []
                for _ in range(len(zone)+1):
                    changed = False
                    for d in zone:
                        if any(d is item[0] for item in edge_dims) or any(d is s for s in spans):
                            continue
                        if d.lo < base.lo-tol or d.hi > base.hi+tol:
                            continue
                        if min(sign*(d.x1-start), sign*(d.x2-start)) < -tol:
                            continue
                        if any(abs(d.x1-n)<tol or abs(d.x2-n)<tol for n in nodes):
                            spans.append(d)
                            for point in (d.x1,d.x2):
                                if not any(abs(point-n)<tol for n in nodes):
                                    nodes.append(point)
                                    changed = True
                    if not changed:
                        break
                if not spans or len(nodes) != rows or rows < 2:
                    continue
                positions = sorted(sign*(n-start) for n in nodes)
                gaps = [b-a for a,b in zip(positions,positions[1:])]
                if max(gaps)-min(gaps) > tol:
                    continue
                total_span = positions[-1]
                total_dims = [d for d in spans if abs((d.hi-d.lo)-total_span)<tol]
                if total_dims:
                    pitch = total_dims[0].value/(rows-1)
                else:
                    adjacent = [d.value for d in spans if abs((d.hi-d.lo)-gaps[0])<tol]
                    if not adjacent or max(adjacent)-min(adjacent) > .01:
                        continue
                    pitch = sum(adjacent)/len(adjacent)
                if E + pitch*(rows-1) > base.value + tol:
                    continue
                if any(abs(d.value / pitch - round(d.value / pitch)) > .01 for d in spans):
                    continue
                # 其余从同一端出发、未连入孔链的短尺寸才可能是出口中心偏距。
                outlet = [(d, p) for d, p in edge_dims if d is not first and abs(p-start) > tol
                          and not any(abs(p-s.x1)<tol or abs(p-s.x2)<tol for s in spans)]
                if len(outlet) != 1:
                    continue
                Ddim, out_x = outlet[0]
                pairs = []
                for a in dims:
                    if a is base or a.value >= base.value or not (a.lo > base.hi+tol or a.hi < base.lo-tol):
                        continue
                    if abs(a.ly-base.ly) > base.value*.18:
                        continue
                    for b in dims:
                        if b is a or b.value >= a.value or b.value < a.value*.4:
                            continue
                        if not (a.lo-tol <= b.lo and b.hi <= a.hi+tol):
                            continue
                        if abs((a.lo+a.hi-b.lo-b.hi)/2) > max(2, a.value*.01):
                            continue
                        if not (a.ly-3 <= b.ly <= a.ly+base.value*.15):
                            continue
                        pairs.append((abs(a.ly-base.ly) + abs(b.ly-a.ly), a, b))
                if not pairs:
                    continue
                pairs.sort(key=lambda p:p[0])
                near_pairs=[p for p in pairs if p[0]<=pairs[0][0]+2]
                if len({(p[1].value,p[2].value) for p in near_pairs})>1:
                    continue
                _, a, b = pairs[0]
                found.append(({'A': number(a.value), 'B': number(b.value), 'C': number(base.value),
                               'D': number(Ddim.value if sign*(out_x-edge) >= 0 else -Ddim.value),
                               'E': number(first.value), 'F': number(pitch)},
                              {'A': a.describe(), 'B': b.describe(), 'C': base.describe(),
                               'D': Ddim.describe() + f'；基准端x={edge:.3f}，向设备内为正',
                               'E': first.describe(), 'F': '；'.join(d.describe() for d in spans)
                               + f'；识别{rows}个孔排节点，等排距{pitch:g}mm'}, base))
    return found


def extract_pump(records, source):
    result = ExtractionResult(str(Path(source).resolve()))
    result.skipped = excluded_type(Path(source).stem)
    if result.skipped:
        return result
    tag_pattern = re.compile(r'(?:设备)?位号\s*[:：]\s*([A-Za-z0-9][A-Za-z0-9_./~～\-]*)')
    tags = [(t, tag_pattern.search(t.text)) for t in records.texts if tag_pattern.search(t.text)]
    if len(set(m[1] for _, m in tags)) != 1:
        result.error = '未识别唯一设备位号，请核对图纸中文字或多设备合图'
        return result
    tag_text, match = tags[0]
    result.values['tag'] = match[1]
    result.evidence['tag'] = tag_text.text
    frames = []
    for frame in records.frames:
        w, h = frame[2]-frame[0], frame[3]-frame[1]
        if w > 500 and h > 500 and inside(frame, tag_text.x, tag_text.y):
            count = sum(inside(frame, d.lx, d.ly) for d in records.dimensions)
            if count >= 8:
                frames.append((w*h, frame))
    if frames:
        result.frame = min(frames)[1]
    texts = [t for t in records.texts if not result.frame or inside(result.frame,t.x,t.y)]
    dims = [d for d in records.dimensions if not result.frame or inside(result.frame,d.lx,d.ly)]
    combined = '\n'.join(t.text for t in texts)
    result.skipped = excluded_type(combined)
    if result.skipped:
        return result
    for t in texts:
        m = re.search(r'(?:设备|泵)名称\s*[:：]\s*(.+)', t.text)
        if m:
            result.name = m[1].strip()
        m = re.search(r'(?:SL)?(?:ZAO|ZA|CZ)\d+[\dA-Za-z\-]*', t.text, re.I)
        if m:
            result.model = m[0].strip()
    if not result.model:
        m = re.search(r'(?:ZAO|ZA|CZ)\d+[\dA-Za-z\-]*', Path(source).stem, re.I)
        result.model = m[0] if m else ''
    bolts = {parse_bolts(t.text) for t in texts if parse_bolts(t.text)}
    if len(bolts) == 1:
        count, diameter, length = next(iter(bolts))
        result.values['hole_count'] = count
        result.bolts = f'{count}-M{diameter}×{length}'
        result.evidence['hole_count'] = result.bolts
        width, depth, notes = hole_dimensions(diameter, length, [t.text for t in texts])
        result.values.update(hole_width=width, hole_depth=depth)
        result.evidence['hole_width'] = result.evidence['hole_depth'] = '；'.join(notes)
        if width is None or depth is None:
            result.notes.append('预留孔参考表未覆盖或厂家要求待确定')
    else:
        result.notes.append('未找到唯一地脚螺栓规格，孔数、孔宽和孔深需确认')
    mass_candidates = []
    for t in texts:
        compact = re.sub(r'\s+', '', t.text)
        m = re.search(r'静(?:载荷|荷载)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(kg|kN|N|t|千克|公斤|吨)?', compact, re.I)
        if m:
            mass_candidates.append((float(m[1]), m[2], t.text))
        elif re.search(r'静(?:载荷|荷载)', compact):
            nearby = [v for v in texts if 0 < v.x-t.x < max(20,t.height)*25
                      and abs(v.y-t.y) < max(v.height,t.height)*.65]
            for v in sorted(nearby, key=lambda v:v.x):
                m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(kg|kN|N|t|千克|公斤|吨)\s*',v.text,re.I)
                if m:
                    mass_candidates.append((float(m[1]),m[2], t.text+' '+v.text))
                    break
    masses = {}
    for value, unit, evidence in mass_candidates:
        if not unit:
            result.notes.append('静载荷没有明确单位，需确认kg或kN')
            continue
        factor = {'kg':1,'千克':1,'公斤':1,'t':1000,'吨':1000,'kn':1000/9.80665,'n':1/9.80665}[unit.lower()]
        masses[number(value*factor)] = evidence
    if len(masses) == 1:
        result.values['mass_kg'], result.evidence['mass_kg'] = next(iter(masses.items()))
    else:
        result.notes.append('静载荷未能唯一识别，请确认整机质量，勿用泵体重量代替')
    count = result.values['hole_count']
    if count and count >= 4 and count % 2 == 0:
        candidates = geometry_candidates(dims, count//2)
        unique = {tuple(c[0].values()):c for c in candidates}
        if len(unique) == 1:
            values, evidence, _ = next(iter(unique.values()))
            result.values.update(values)
            result.evidence.update(evidence)
            if len(candidates)>1:
                result.notes.append('重复视图的基础参数一致，合并为一条记录')
        else:
            result.notes.append(f'底板尺寸链未能唯一匹配（候选{len(unique)}组），需核对图框、孔位或非等排距布置')
    else:
        result.notes.append('现有识别规则需要两列对称且至少两排孔，孔数待确认')
    missing = [k for k in FIELDS[:-2] if result.values[k] is None]
    if missing:
        result.notes.append('未提取字段：'+', '.join(missing))
    else:
        try:
            Pump(**{**result.values,'elevation_m':0,'dynamic_factor':1})
        except ValueError as exc:
            result.validation_error=str(exc)
            result.notes.append('参数关系检查：'+str(exc))
    return result
