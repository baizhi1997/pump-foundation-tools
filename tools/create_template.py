"""生成带明确单位、字段解释和基本Excel输入限制的空白模板。"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation


def main():
    root = Path(__file__).resolve().parents[1]
    target = root / "templates" / "pump.xlsx"
    target.parent.mkdir(exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "泵参数"
    headers = ["泵的设备位号", "设备质量(kg)", "螺栓孔个数", "方孔尺寸(mm)", "孔深度(mm)",
               "底板宽度(mm)", "底板孔x方向间距(mm)", "底板长度(mm)",
               "泵中心线y方向距底板距离(mm)", "底板孔y方向距边缘距离(mm)",
               "底板孔y方向间距(mm)", "基础顶标高(m)", "动力系数", "基础外扩边距(mm)", "静荷载(kN)"]
    comments = ["一行代表一个提资图；如P-001A/B。", "填写质量kg。静荷载(kN)留空时，按kg出图。",
                "两列对称、等排距布置，2～200之间的偶数。", "预留方孔的边长mm。", "预留孔深度mm。",
                "A：横向底板宽度。", "B：两列孔中心距，应小于等于A。", "C：纵向底板长度。",
                "D：出口中心线距底板北边，负数表示中心线在底板外。",
                "E：首排孔中心距底板北边。", "F：相邻两排孔的中心距，所有排距相同。",
                "标高单位m，可填写0.1、0、-0.15等小数。", "仅标注，必须大于0。",
                "底板四边到基础边缘的最小距离(mm)，大于0；留空按100。圆整后可能更大，孔边仍至少100。",
                "填写静荷载kN后，图上按kN标注。两列都填时，以本列为准。"]
    sheet.append(headers)
    for cell, comment in zip(sheet[1], comments):
        cell.font = Font(name="宋体", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="245B78")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.comment = Comment(comment, "泵基础提资")
        sheet.column_dimensions[cell.column_letter].width = 20 if cell.column not in (9, 10) else 28
    sheet.row_dimensions[1].height = 50
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = "A1:O1000"
    positive = DataValidation(type="decimal", operator="greaterThan", formula1=0, allow_blank=True)
    positive.errorTitle, positive.error = "输入错误", "请输入大于0的数字。"
    positive.showErrorMessage = True
    sheet.add_data_validation(positive)
    for column in ["B", "D", "E", "F", "G", "H", "K", "M", "N", "O"]:
        positive.add(f"{column}2:{column}1000")
    holes = DataValidation(type="custom", formula1="AND(ISNUMBER(C2),C2=INT(C2),C2>=2,C2<=200,MOD(C2,2)=0)", allow_blank=True)
    holes.showErrorMessage = True
    holes.error = "孔数必须为2～200之间的偶数。"
    sheet.add_data_validation(holes)
    holes.add("C2:C1000")
    workbook.save(target)
    print(target)


if __name__ == "__main__":
    main()
