# 泵基础提资程序

厂家DWG反向提取Excel使用独立的 `PumpExtractor.exe`，操作及识别范围见 [DWG批量提取说明](extractor.md)，测试结果见 [提取程序测试说明](extractor-verification.md)。分发包为 `PumpExtractor-v1.0.0-win64.zip`。

将 `PumpFoundation.exe` 和填写好的 `pump.xlsx` 放在同一个可写文件夹，双击 EXE，等待完成提示；同目录生成 `pump.dwg`。直接运行的版本不需要安装 Python。电脑需要安装完整 AutoCAD，并完成首次启动和许可设置。

程序会读取 **全部非空工作表**，第1行是表头、第2行起是泵数据，每行生成一张提资图，最后汇总到同一个 DWG。文件夹可含中文和空格，与从哪个快捷方式、哪个工作目录启动无关。Excel 文件名必须是 `pump.xlsx`。

分发包内的 `pump.xlsx` 或 `pump-空白模板.xlsx` 使用明确单位，填写后保存为 `pump.xlsx` 即可出图。若使用旧项目的历史表格，请核对历史质量单位。

## 单位与表头

| 新表推荐列名 | 含义 | 原表兼容列名 |
| --- | --- | --- |
| 泵的设备位号 | 单台泵或成组泵的名称/位号 | 同左 |
| 设备质量(kg) | 设备质量，不自动乘动力系数 | 静荷载质量 |
| 静荷载(kN) | 有填写时按 kN 出图，优先于设备质量(kg)列 | 静载荷(kN) |
| 螺栓孔个数 | 偶数，两列对称孔 | 同左 |
| 方孔尺寸(mm) | 单个预留方孔的边长 | 方孔尺寸 |
| 孔深度(mm) | 预留孔深度 | 孔深度 |
| 底板宽度(mm) | A，横向底板宽度 | 底板宽度 |
| 底板孔x方向间距(mm) | B，两列孔中心距 | 底板孔x方向间距 |
| 底板长度(mm) | C，纵向底板长度 | 底板长度 |
| 泵中心线y方向距底板距离(mm) | D，出口中心线距底板北边，允许为负数 | 泵中心线y方向距底板距离 |
| 底板孔y方向距边缘距离(mm) | E，首排孔中心距底板北边 | 底板孔y方向距边缘距离 |
| 底板孔y方向间距(mm) | F，相邻排孔中心距 | 底板孔y方向间距 |
| 基础顶标高(m) | 可为小数、零和负数 | 基础顶标高 |
| 动力系数 | 只标注，不参与基础结构计算 | 同左 |

列的顺序可以调整，可附加备注列。每行只填「设备质量(kg)」时，图上标注 kg。填了「静荷载(kN)」时，图上标注 kN，两列都填时以 kN 为准。两列都空会提示行号。整张表只保留其中一种单位的列也可以，其余必填项照常填写。纯空行和仅有备注的行会忽略。

旧表没有标单位时，质量按 **kg**、基础顶标高按 **m** 解释并写入日志。原标高若为mm，请将列名改为 `基础顶标高(mm)`，程序除以1000后以m出图。几何尺寸统一mm。公式必须先用Excel重新计算并保存。

## 出图规则

- 底板顶边为北边，X向右、Y向北；D负数表示出口中心线在底板北边以外，允许正常绘制。
- 孔分两列、纵向等间距。检查孔数、尺寸、孔中心位置及预留孔之间是否相交。预留方孔允许比底板上螺栓孔更宽，不要求整个方孔位于底板内。
- 基础宽度采用 `向上圆整至100mm(max(A, B + 方孔尺寸) + 200mm)`。一般设备与原程序一致，同时避免宽底板超出基础。
- 基础长度沿用底板两端各至少100mm的对称外扩，并检查孔外缘到基础边缘至少100mm；然后向上圆整至100mm。
- 基础轮廓与尺寸沿用提资规则。质量以 kg 标注，静荷载以 kN 标注。基础承载、振动和配筋计算由结构专业完成。
- 每台泵是独立图块；孔为嵌套块；尺寸为原生CAD标注，可使用块编辑器修改。不会全选、移动或清除用户图纸中的对象。
- 根据图形、标注和文字的范围扩大图框；每批最多四列排列，大尺寸设备相应调整文字与间距。

## 输出和错误处理

- `pump.dwg`：最终图纸，使用AutoCAD 2013 DWG文件格式；可由支持该格式的完整AutoCAD打开。
- `pump.backup-日期时间.dwg`：已有输出的备份。新图纸成功生成后才替换旧图；CAD正在打开输出时请先关闭该文件再重新运行。
- `pump.log`：本次运行进度、单位提示或输入错误；输入错误包含工作表、行号和字段，修正后重新双击程序。
- `pump-report.json`：最近一次成功生成的数量、单位、排版和AutoCAD版本记录。时间戳不代表正在运行状态。
- `pump-work/日期时间/pump.dxf`：保留的中间图，AutoCAD转换失败时仍可打开排查；不需要时可自行整理该目录。

程序优先连接正在运行的AutoCAD，否则根据本机已注册的版本从新到旧尝试启动，无需编辑注册表或Python库文件。多版本兼容通过动态COM接口实现；仅Windows完整AutoCAD，不支持AutoCAD LT、Mac版及未提供AutoCAD COM接口的其他CAD。实际测试版本见 [验证记录](verification.md)；不能把格式可读范围等同于全部版本均已实测。

绘图期间如CAD正在执行命令或显示模态对话框，程序会等待有限时间，超时后给出提示；处理CAD窗口中的提示后再次运行即可。程序保留AutoCAD进程，不退出用户的CAD。

## 可选基础外扩边距

在 `pump.xlsx` 增加「基础外扩边距(mm)」一列，每台泵填写大于0的数字，例如150。表示底板四边至基础边缘的最小距离；留空或旧表没有此列时按100mm。基础长宽向上圆整至100mm，实际距离可能更大；预留孔外缘至基础边缘仍至少100mm。

## 开发和打包

新程序入口是 `pump_app.py`：

```powershell
python -m pip install -r requirements.txt
python pump_app.py --no-dialog
python -m unittest discover -s tests -v
python tools/verify_dwg.py .
```

仅检查Excel：`python pump_app.py --check-only --no-dialog`。
仅生成DXF：`python pump_app.py --dxf-only --no-dialog`。
测试其他目录：`python pump_app.py --directory "E:\测试文件夹" --no-dialog`。
指定版本测试：`python pump_app.py --autocad-progid AutoCAD.Application.22 --no-dialog`。

在Windows 64位的独立构建环境打包：

```powershell
python -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv-build\Scripts\python.exe tools/build.py
```

交付目录为 `dist/PumpFoundation`，压缩包为 `dist/PumpFoundation-v1.0.0-win64.zip`。先解压到可写文件夹再运行，不要直接从压缩包内打开EXE。EXE首次启动时解压内置运行环境，需要短暂等待；运行后无需命令行操作。
