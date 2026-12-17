"""项目图片中的预留孔参考表；空白组合不作插值。单位mm。"""
import re

WIDTHS = {6: 80, 8: 80, 10: 80, 12: 80, 16: 100, 20: 120,
          24: 140, 30: 140, 36: 180, 42: 180, 48: 220}
DEPTH_ROWS = {
    80: {6: 100, 8: 100}, 120: {6: 140, 8: 140},
    160: {6: 180, 8: 180, 10: 180, 12: 180},
    220: {8: 240, 10: 240, 12: 240, 16: 260},
    300: {10: 320, 12: 320, 16: 320, 20: 320},
    400: {12: 420, 16: 420, 20: 420, 24: 440},
    500: {16: 520, 20: 520, 24: 520, 30: 540},
    630: {20: 660, 24: 680, 30: 680, 36: 860},
    800: {24: 840, 30: 840, 36: 860, 42: 860},
    1000: {30: 1100, 36: 1100, 42: 1100, 48: 1100},
}


def parse_bolts(text):
    match = re.search(r'(\d+)\s*[-—–－]\s*M\s*(\d+)\s*[xX×＊*]\s*(\d+)', text, re.I)
    return tuple(map(int, match.groups())) if match else None


def hole_dimensions(diameter, length, requirements):
    width, depth = WIDTHS.get(diameter), DEPTH_ROWS.get(length, {}).get(diameter)
    notes = [f'参考图片：M{diameter} 方孔边长{width if width else "未覆盖"}mm；'
             f'M{diameter}×{length} 孔深{depth if depth else "无有效组合"}mm']
    depth_min, strict = 0, False
    for text in requirements:
        for m in re.finditer(r'(\d+(?:\.\d+)?)\s*[xX×*]\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*方(?:形)?孔', text):
            a, b = map(float, m.groups())
            if a != b:
                notes.append('厂家指定非方形孔，现有提资模型不支持')
                width = None
                break
            width = max(width or 0, a)
            notes.append(f'厂家方孔{a:g}×{b:g}mm，与参考边长取较大值')
        for m in re.finditer(r'孔深(?:度)?\s*(大于|不小于|不少于|≥|>|=|为|:|：)?\s*(\d+(?:\.\d+)?)\s*(?:mm|毫米)?', text):
            value = float(m[2])
            is_strict = m[1] in {'大于', '>'}
            if value > depth_min:
                depth_min, strict = value, is_strict
            elif value == depth_min:
                strict |= is_strict
            notes.append('厂家要求：' + m[0])
    if strict and (depth is None or depth <= depth_min):
        depth = None
        notes.append(f'厂家要求孔深严格大于{depth_min:g}mm，参考值不能满足；需项目确定')
    elif depth_min:
        depth = max(depth or 0, depth_min)
    return width, depth, notes
