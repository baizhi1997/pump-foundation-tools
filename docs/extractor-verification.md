# DWG提取程序测试记录

测试日期：2026-10-19。环境：Windows 10 64位、本机完整AutoCAD 2024及2018。

## 实际图纸与Excel

使用 `pics/碳酸锂车间` 中全部37份厂家DWG，35份卧式泵提取为35行；LY液下泵和AYG立式泵共2份跳过。成组位号保留一行。逐条与35份对照数据核对设备位号、整机质量、孔数、方孔边长、孔深和A～F尺寸；Excel单元格与识别报告一致，每项附提取依据。37份原DWG的SHA256未变化。

覆盖ZA/ZAO和CZ图纸、4/6孔、两段连续孔距、总孔距、图框外残留标注、数值覆盖及显示精度。另对 `144-G CZ300-400-315L.dwg` 回归：P-05609A/B，2570kg，6孔，方孔100mm、深320mm，A～F为870/820/2070/160/230/800mm。

实际输出为 `pics/碳酸锂车间/pump.xlsx`，35行的基础顶标高、动力系数均保持空白。仅在测试副本补填这两项，通过现有出图程序的Excel读取和参数关系检查，确认35条可作为出图输入。此次验收不自动替项目确定这两项条件。

## 独立EXE和AutoCAD

将EXE与37份DWG复制到含中文、空格的独立目录，从系统临时目录启动；PATH只保留Windows目录，找不到Python。默认能读取EXE同目录并输出Excel。

- AutoCAD 2024完成整批无缓存读取；最终EXE通过整批已核验缓存回归，并用改成普通中文文件名的ZAO图重新进行无缓存读取，参数相同。
- AutoCAD 2018在前一打包版本通过5份无缓存样本实测：ZAO、CZ四孔、CZ六孔各1份和2份排除类型；提取的3条参数与2024一致。最终EXE复测时，2018出现Autodesk许可提示，`Documents.Open` 返回“执行环境无效”（`0x802000C8`），3条读取失败、2条正常跳过，未生成Excel；本轮记为受阻，需先处理2018的许可提示再重测。最终版本的实际CAD读取以2024通过结果为准，未宣称所有AutoCAD版本均已实测。
- 最终EXE连续运行三次，手填质量、负标高、动力系数及备注仍保留；备份与重跑前的Excel哈希一致。空图纸目录返回提示并保留已有Excel。
- 再次对真实图纸目录生成表格并核对，不填入验收用的假定标高和动力系数。

最终EXE SHA256：`a75d7ad90fd10f326ef5f7cb8244a84c1f3f8dc770be04b155e214925d77e9f7`。

## 自动检查与记录

`python -m unittest discover -s tests -v`：30项通过，包括新增15项提取测试及原出图程序15项回归。提取测试覆盖参考表、厂家较大要求、严格大于、未知组合、尺寸歧义、翻转与负D、不等排距、缺少质量单位、原生标注、人工改值及备注连续保留、自动加列、重复位号、旧记录保护、替换失败和无关表格保护。

复核入口为 `tools/verify_extractor.py` 与 `tools/test_extractor_packaged.py`，35条对照值位于 `tests/fixtures/carbonate-pumps.csv`。工作区测试记录：

- `build/extraction-real-verification.json`：实际Excel、原图哈希及出图输入兼容性。
- `build/extraction-packaged-verification-cold2024.json`：整批无缓存EXE读取记录。
- `build/extraction-packaged-verification.json`：最终EXE、中文路径、重跑保护、2024实际读取及2018受阻原因。
- 图纸目录中的 `pump-extract-report.json`：逐图结果、参数依据、跳过原因与原图哈希。

## 当前适用范围

本版面向这批CZ/ZA/ZAO厂家安装图中的原生文字、原生标注和两列等排距孔。不能保证扫描图片、炸开的尺寸、旋转整图或不同厂家版式都能自动提取。识别不唯一时留空并列出原因，结果仍需审核。运行EXE不需Python，但需完整AutoCAD；其他CAD及AutoCAD LT未验证。
