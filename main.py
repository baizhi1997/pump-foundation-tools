from pyautocad import Autocad, APoint, aDouble
import math
import argparse
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("-m", "--mode", type=int, help="运行模式：0为手动输入，1为读取文件", default=1)
args = parser.parse_args()
pycad = Autocad(create_if_not_exists=True)
pycad.prompt("Hello, Autocad from Python\n")
print(pycad.doc.Name)
version = pycad.Application.Version[:2]
centerline_style = "CENTER2"
try:
    pycad.ActiveDocument.Linetypes.Load(centerline_style, "acadiso.lin")
except:
    ...
dim_style = "pump"
try:
    dim_style_obj = pycad.ActiveDocument.DimStyles.Add(dim_style)
    # dim_style_obj.CopyFrom(pycad.ActiveDocument.DimStyles.Item("ISO-25"))
    pycad.ActiveDocument.SetVariable("DIMCLRD", 1)
    pycad.ActiveDocument.SetVariable("DIMCLRE", 1)
    # pycad.ActiveDocument.SetVariable("DIMDLI", 0.5)
    pycad.ActiveDocument.SetVariable("DIMEXE", 1.25)
    pycad.ActiveDocument.SetVariable("DIMEXO", 0.625)
    pycad.ActiveDocument.SetVariable("DIMFXLON", 0)
    pycad.ActiveDocument.SetVariable("DIMFXL", 100.0)
    pycad.ActiveDocument.SetVariable("DIMBLK", "_OBLIQUE")
    pycad.ActiveDocument.SetVariable("DIMBLK1", "_OBLIQUE")
    pycad.ActiveDocument.SetVariable("DIMBLK2", "_OBLIQUE")
    pycad.ActiveDocument.SetVariable("DIMLDRBLK", "_OBLIQUE")
    pycad.ActiveDocument.SetVariable("DIMASZ", 25.0)
    pycad.ActiveDocument.SetVariable("DIMCEN", 2.5)
    pycad.ActiveDocument.SetVariable("DIMARCSYM", 1)
    pycad.ActiveDocument.SetVariable("DIMCLRT", 1)
    pycad.ActiveDocument.SetVariable("DIMTXT", 40)
    pycad.ActiveDocument.SetVariable("DIMTAD", 1)
    pycad.ActiveDocument.SetVariable("DIMTOH", 0)
    pycad.ActiveDocument.SetVariable("DIMTMOVE", 0)
    pycad.ActiveDocument.SetVariable("DIMDEC", 2)
    dim_style_obj.CopyFrom(pycad.ActiveDocument)
except:
    ...
pycad.ActiveDocument.ActiveDimStyle = pycad.ActiveDocument.DimStyles.Item(dim_style)  # 设置标注样式
try:
    pycad.ActiveDocument.Layers.Add("Layer1")
except:
    ...
set_hole = set()


class Pump:
    def __init__(self, number="P-05609A/B", load=2570, hnums=6, hwidth=150, hdepth=300, width_a=870, width_b=820,
                 length_c=2070, length_d=160, length_e=230, length_f=800, height=0.048, power_coefficient=1.8):
        """
        :param number:  泵设备位号，例："P-05609A/B"
        :param load:    泵静载荷(单位：kN)，例：2.57
        :param hnums:   螺栓孔个数，例：6
        :param hwidth:  螺栓孔宽(单位：mm)，例：150
        :param hdepth:  螺栓深度(单位：mm)，例：300
        :param width_a:   泵底板宽度--x方向
        :param width_b:   泵底板螺栓孔距--x方向
        :param length_c:   泵底板长度--y方向
        :param length_d:   泵出口中心线距离底板边缘长度--y方向(泵出口应位于N方向)
        :param length_e:   最北螺栓孔离底板北边距离--y方向
        :param length_f:   泵底板螺栓孔距--y方向
        :param height:   泵基础顶标高--z方向
        :param power_coef:  泵动力系数
        """
        self.equip_number = number
        self.static_load = load
        self.hole_nums = hnums
        self.hole_width = hwidth
        self.hole_depth = hdepth
        self.A = width_a
        self.B = width_b
        self.C = length_c
        self.D = length_d
        self.E = length_e
        self.F = length_f
        self.H = height
        self.power_coef = power_coefficient
        # 初始化混凝土边缘距离(圆整到100的倍数,边缘>=100mm)
        self.x1 = ((100 - (self.B + self.hole_width)) % 100) / 2.0 + 100 + (self.hole_width - self.A + self.B) / 2.0
        self.y1 = ((100 - self.C) % 100) / 2.0 + 100


def addDim(plist: list, angle: int, dll: APoint):
    for i in range(1, len(plist)):
        pycad.model.AddDimRotated(plist[i - 1], plist[i], dll, math.radians(angle))


def addRectang(pnts: list):
    points = [j for i in pnts for j in i]
    points = aDouble(points)
    return pycad.model.AddPolyLine(points)


def addHoleBlock(w, color):
    # 创建块（指定长度螺栓孔）
    grip = APoint(0, 0)
    blockObj = pycad.ActiveDocument.Blocks.Add(grip, "Hole_Block_" + str(w))
    ph1 = APoint(-w // 2, w // 2)
    ph2 = APoint(w // 2, w // 2)
    ph3 = APoint(w // 2, -w // 2)
    ph4 = APoint(-w // 2, -w // 2)
    pnts_hole = [ph1, ph2, ph3, ph4, ph1]
    pnts_hole = [j for i in pnts_hole for j in i]
    pnts_hole = aDouble(pnts_hole)
    plineObj_hole = blockObj.AddPolyLine(pnts_hole)
    ph5 = APoint(-w // 5, w // 5)
    plineObj_hole_1 = blockObj.AddLine(ph2, ph5)
    plineObj_hole_2 = blockObj.AddLine(ph4, ph5)
    plineObj_hole.TrueColor = color
    plineObj_hole_1.TrueColor = color
    plineObj_hole_2.TrueColor = color
    ph6 = APoint(0, w)
    ph7 = APoint(0, -w)
    ph8 = APoint(-w, 0)
    ph9 = APoint(w, 0)
    plineObj_hole_3 = blockObj.AddLine(ph6, ph7)
    plineObj_hole_4 = blockObj.AddLine(ph8, ph9)
    plineObj_hole_3.TrueColor = color
    plineObj_hole_4.TrueColor = color
    plineObj_hole_3.LineType = centerline_style
    plineObj_hole_4.LineType = centerline_style


def plot_pump(pump1: Pump):
    clr = pycad.Application.GetInterfaceObject("AutoCAD.AcCmColor.%s" % version)
    clr.SetRGB(0, 255, 0)
    if pump1.hole_width not in set_hole:
        set_hole.add(pump1.hole_width)
        addHoleBlock(pump1.hole_width, clr)
    origin_point = APoint(pump1.A / 2, -pump1.D)
    circle = pycad.model.AddCircle(origin_point, 30)
    circle.Layer = "Layer1"
    # 泵底板矩形创建
    p1 = APoint(0, 0)
    p2 = APoint(pump1.A, 0)
    p3 = APoint(pump1.A, -pump1.C)
    p4 = APoint(0, -pump1.C)
    plineObj1 = addRectang([p1, p2, p3, p4, p1])
    # 混凝土浇筑矩形范围创建
    p5 = APoint(-pump1.x1, pump1.y1)
    p6 = APoint(pump1.A + pump1.x1, pump1.y1)
    p7 = APoint(pump1.A + pump1.x1, -pump1.C - pump1.y1)
    p8 = APoint(-pump1.x1, -pump1.C - pump1.y1)
    plineObj2 = addRectang([p5, p6, p7, p8, p5])
    plineObj2.TrueColor = clr
    # 创建外边框
    p9 = APoint(-2000, 2000)
    p10 = APoint(3000, 2000)
    p11 = APoint(3000, -5000)
    p12 = APoint(-2000, -5000)
    plineObj3 = addRectang([p9, p10, p11, p12, p9])
    plineObj3.TrueColor = clr
    # 插入块
    insert_ph1 = APoint((pump1.A - pump1.B) / 2, -pump1.E)
    insert_ph2 = APoint((pump1.A + pump1.B) / 2, -pump1.E)
    hole_type = "Hole_Block_" + str(pump1.hole_width)
    hole_list = []
    for i in range(pump1.hole_nums // 2):
        ip1 = insert_ph1 + APoint(0, -pump1.F * i)
        ip2 = insert_ph2 + APoint(0, -pump1.F * i)
        hole_list.append([ip1, ip2])
        locals()[f'hole_1_{i}'] = pycad.model.InsertBlock(ip1, hole_type, 1, 1, 1, 0)
        locals()[f'hole_2_{i}'] = pycad.model.InsertBlock(ip2, hole_type, 1, 1, 1, 0)
    # 画中心线
    clr.SetRGB(0, 0, 255)
    lp1 = insert_ph1
    lp2 = insert_ph2
    for i in range(pump1.hole_nums // 2):
        ip1 = lp1 + APoint(-500, 0) + APoint(0, -pump1.F * i)
        ip2 = lp2 + APoint(500, 0) + APoint(0, -pump1.F * i)
        li = pycad.model.AddLine(ip1, ip2)
        li.LineType = centerline_style
        li.TrueColor = clr
    ip1 = APoint(pump1.A / 2, 500)
    ip2 = APoint(pump1.A / 2, -500 - pump1.C)
    li = pycad.model.AddLine(ip1, ip2)
    li.LineType = centerline_style
    li.TrueColor = clr
    # clr.SetRGB(255, 0, 0)
    ip1 = APoint((pump1.A - pump1.B) / 2 - 500, -pump1.D)
    ip2 = APoint((pump1.A + pump1.B) / 2 + 500, -pump1.D)
    li = pycad.model.AddLine(ip1, ip2)
    li.LineType = centerline_style
    li.TrueColor = clr
    # 标注长度
    DLL1 = APoint(-1000, 0)
    addDim([p5, p8], 90, DLL1)
    # 标注宽度
    DLL2 = APoint(0, -1000 - pump1.C)
    addDim([p7, p8], 0, DLL2)
    # 右侧标注
    list3 = [p2, origin_point] + [h[1] for h in hole_list] + [p3]
    DLL3 = APoint(pump1.A + 500, 0)
    addDim(list3, 90, DLL3)
    # 左侧标注
    list4 = [p5] + [h[0] for h in hole_list] + [p8]
    DLL4 = APoint(-600, 0)
    addDim(list4, 90, DLL4)
    # 下侧标注
    list5 = [p8] + hole_list[-1] + [p7]
    DLL5 = APoint(0, -600 - pump1.C)
    addDim(list5, 0, DLL5)
    # 创建多行文本注释
    insert_pnt = APoint(-2000, -3200) + (p1 + p2) / 2
    text = f'''
{pump1.equip_number} 基础载荷 {pump1.static_load}kN
基础顶标高{pump1.H}mm
基础预留孔{pump1.hole_nums}-{pump1.hole_width}×{pump1.hole_width}，孔深{pump1.hole_depth}mm
动力系数{pump1.power_coef}
'''
    textObj1 = pycad.model.AddMText(insert_pnt, 80, text)
    textObj1.ScaleEntity(insert_pnt, 50)
    textObj1.AttachmentPoint = 2

    pycad.ActiveDocument.SendCommand(
        "SELECT" + chr(13) + "ALL" + chr(13) + chr(13) + "M" + chr(13) + "0,0,0" + chr(13) + "10000,0,0" + chr(13))


if __name__ == '__main__':
    # plot_pump(Pump("P-05609A/B", 2570, 6, 150, 300, 870, 820, 2070, 160, 230, 800))
    if args.mode == 0:
        while True:
            print("请依次输入（以逗号分隔）泵的设备位号，静荷载质量，孔个数，孔大小，孔深，底板宽度，底板孔x方向间距，"
                  "底板长度，泵中心线y方向距底板距离，底板孔y方向距边缘距离，底板孔y方向间距，基础顶标高，动力系数：\n"
                  "例：P-05609A/B, 2570, 6, 150, 300, 870, 820, 2070, 160, 230, 800, 0.048")
            x = input()
            x = x.split(',')
            x = [x[0]] + [int(n) for n in x[1:]]
            plot_pump(Pump(*x))
    if args.mode == 1:
        pump_data = pd.read_excel('data/pump-260612.xlsx', sheet_name='02', header=0)
        for value in pump_data.values:
            plot_pump(Pump(*value))
