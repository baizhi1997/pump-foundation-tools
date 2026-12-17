"""以 mm 表示几何，以 kg/m 表示质量与标高。"""

import math
from dataclasses import dataclass


def round_up_100(value: float) -> float:
    return math.ceil((value - 1e-9) / 100) * 100.0


@dataclass(frozen=True)
class Pump:
    tag: str
    mass_kg: float
    hole_count: int
    hole_width: float
    hole_depth: float
    A: float
    B: float
    C: float
    D: float
    E: float
    F: float
    elevation_m: float
    dynamic_factor: float
    sheet: str = ""
    row: int = 0
    foundation_margin: float = 100.0
    mass_kn: float | None = None

    def __post_init__(self):
        if not isinstance(self.tag, str) or not self.tag.strip():
            raise ValueError("泵的设备位号：不能为空")
        if len(self.tag) > 200 or any(ord(c) < 32 for c in self.tag):
            raise ValueError("泵的设备位号：应为不超过200字的单行文字")
        positive = {"mass_kg": "设备质量", "hole_width": "方孔尺寸", "hole_depth": "孔深度",
                    "A": "底板宽度", "B": "底板孔x方向间距", "C": "底板长度",
                    "F": "底板孔y方向间距", "dynamic_factor": "动力系数",
                    "foundation_margin": "基础外扩边距"}
        for name in [*positive, "D", "E", "elevation_m", "hole_count"]:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{positive.get(name, name)}：必须为有限数字")
        for name, label in positive.items():
            if getattr(self, name) <= 0:
                raise ValueError(f"{label}：必须大于0")
        if self.hole_count != int(self.hole_count) or self.hole_count < 2 or self.hole_count > 200 or self.hole_count % 2:
            raise ValueError("螺栓孔个数：必须是2～200之间的偶数")
        object.__setattr__(self, "hole_count", int(self.hole_count))
        if self.B > self.A:
            raise ValueError("底板孔x方向间距：不能大于底板宽度")
        if self.E < 0:
            raise ValueError("底板孔y方向距边缘距离：不能小于0")
        if self.E + (self.hole_count // 2 - 1) * self.F > self.C + 1e-7:
            raise ValueError("底板孔y方向间距：最后一排孔中心超出底板；请核对孔数、首排边距和排距")
        if self.hole_count > 2 and self.F <= self.hole_width:
            raise ValueError("底板孔y方向间距：必须大于方孔尺寸，避免孔相交")
        if self.B <= self.hole_width:
            raise ValueError("底板孔x方向间距：必须大于方孔尺寸，避免孔相交")

    @property
    def foundation_width(self) -> float:
        # 原公式等价于 ceil((B + 孔宽)/100)*100 + 200。
        # 底板明显宽于孔列时，同时保证底板两边也有100mm余量。
        return round_up_100(max(self.B + self.hole_width + 200, self.A + 2 * self.foundation_margin))

    @property
    def foundation_length(self) -> float:
        end = self.E + (self.hole_count // 2 - 1) * self.F
        margin = max(self.foundation_margin, 100 + self.hole_width / 2 - self.E,
                     100 + self.hole_width / 2 - (self.C - end))
        return round_up_100(self.C + 2 * margin)

    @property
    def x_margin(self) -> float:
        return (self.foundation_width - self.A) / 2

    @property
    def y_margin(self) -> float:
        return (self.foundation_length - self.C) / 2

    @property
    def hole_centers(self) -> list[tuple[float, float]]:
        return [(x, -self.E - i * self.F)
                for i in range(self.hole_count // 2)
                for x in ((self.A - self.B) / 2, (self.A + self.B) / 2)]
