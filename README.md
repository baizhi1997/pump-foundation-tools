# 泵基础提资自动化工具集（Pump Foundation Tools）

面向化工与工业设计场景的两套 **Windows 免安装可执行程序**，打通「**厂家泵安装图 DWG → 参数表 Excel → 泵基础条件提资图 DWG**」全流程：

1. **PumpExtractor（厂家图批量提取程序）**：扫描文件夹中的厂家卧式泵 DWG 图纸，自动识别底板尺寸、地脚螺栓孔布置、整机质量并查表推导预留方孔与孔深，生成标准 `pump.xlsx`（自动跳过液下泵与立式泵，成组位号合并，保留人工修改与项目参数）。
2. **PumpFoundation（泵基础提资出图程序）**：读取 `pump.xlsx` 全部非空工作表，执行几何与单位校验后，自动生成包含原生 CAD 尺寸标注、嵌套螺栓孔图块与自适应图框排版的 `pump.dwg`。

> 详细参数规则、排错方式与测试记录分别见：
> - [PumpExtractor 使用说明](docs/extractor.md) · [提取程序测试说明](docs/extractor-verification.md)
> - [PumpFoundation 使用说明](docs/foundation.md) · [出图程序测试说明](docs/verification.md)

---

## 典型工作流

```text
厂家安装图文件夹 (*.dwg)
   │
   ▼  双击 PumpExtractor.exe（或把图纸文件夹拖到 EXE 上）
参数表 pump.xlsx
   │  ├─ 黄色单元格：人工核对，并补填「基础顶标高(m)」「动力系数」
   │  └─ 可选修改：「静荷载(kN)」「基础外扩边距(mm)」
   ▼  双击 PumpFoundation.exe（与 pump.xlsx 放在同一目录）
泵基础提资图 pump.dwg（AutoCAD 2013 DWG，含图块与原生尺寸标注）
```

---

## 快速下载与使用

前往本仓库 [Releases](../../releases) 下载对应压缩包并**解压到可写文件夹**后使用（无需安装 Python）：

- `PumpExtractor-v1.0.0-win64.zip`：包含 `PumpExtractor.exe`、`参考表/`（方孔尺寸与螺栓孔深参考表）、`使用说明.pdf` / `使用说明.md`、`测试说明.md`
- `PumpFoundation-v1.0.0-win64.zip`：包含 `PumpFoundation.exe`、`pump-空白模板.xlsx`、`pump.xlsx`、`使用说明.pdf` / `使用说明.md`

### 运行环境要求

- **操作系统**：Windows 10 / 11（64 位）
- **CAD 软件**：需本机安装**完整版 AutoCAD** 并完成首次启动与许可激活（通过动态 COM 接口自动适配本机已注册版本，优先连接当前已运行的 AutoCAD 实例，运行结束后不退出用户 CAD）
- **不支持**：AutoCAD LT、Mac 版 AutoCAD 及未提供 AutoCAD COM 接口的其他 CAD 软件

---

## 核心特性

### 1. PumpExtractor（`pumpextract` / `pump_extract_app.py`）

- **批量只读提取**：复制源文件到隔离缓存目录后由 AutoCAD 导出 DXF，不修改原始厂家图，并校验源文件 SHA-256。
- **设备筛选与成组**：自动跳过 `LY` 液下泵、`AYG` 立式泵及文字标注为液下/立式的图纸；`P-05102A/B` 等同图成组位号合并为一行。
- **查表与大值优先**：依据随包两张参考表（`方孔尺寸.png`、`螺栓孔深表.png`）由螺栓规格推导预留方孔边长与孔深；厂家图纸有明确要求时取较大值，严格满足“大于某值”约束。
- **重跑保护**：重新运行前自动备份旧表（`pump.backup-日期时间.xlsx`），保留已填的标高、动力系数、人工改值及备注，并用橙色高亮提示差异。

### 2. PumpFoundation（`pumpgen` / `pump_app.py`）

- **全表校验与单位兼容**：读取全部非空工作表；支持 `设备质量(kg)` 与 `静荷载(kN)` 双单位列（填了 kN 时按 kN 出图并优先于 kg），支持 `基础顶标高(m)/(mm)` 和可选 `基础外扩边距(mm)`；出错时明确指出工作表、行号与字段。
- **独立图块与原生标注**：每台泵生成独立图块（`PUMP_ITEM_xxxx`），螺栓孔为嵌套块，尺寸为原生 CAD 标注；不执行全选/移动/清空操作，不影响用户当前打开的其他图纸。
- **自适应排版**：按图形、标注和文字包围盒自动扩大图框，每批最多 4 列排布，兼容大尺寸设备与长位号。
- **安全替换**：仅在 AutoCAD 转换成功后再替换 `pump.dwg`，原有输出自动备份为 `pump.backup-日期时间.dwg`。

---

## 仓库目录结构

```text
.
├── pump_extract_app.py        # PumpExtractor 入口
├── pump_app.py                # PumpFoundation 入口
├── pumpextract/               # DWG 识别、规则查表、DXF 解析与 Excel 生成模块
├── pumpgen/                   # Excel 解析、几何校验、DXF 绘图与 AutoCAD COM 转换模块
├── templates/pump.xlsx        # 带数据校验与字段批注的空白 Excel 模板
├── 方孔尺寸.png               # 预留方孔尺寸参考表
├── 螺栓孔深表.png             # 预留螺栓孔深度参考表
├── docs/                      # 两套程序的使用说明、设计规范与测试记录
├── tests/                     # 单元测试与对照样本夹具（不依赖本机 AutoCAD）
├── tools/                     # 模板生成、PDF 手册渲染、PyInstaller 打包与验证脚本
├── main.py                    # 早期原版脚本（保留参考）
├── requirements.txt           # 运行/开发依赖
└── requirements-build.txt     # 打包依赖（含 PyInstaller）
```

---

## 本地开发、测试与打包

### 安装依赖与运行单元测试

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

### 命令行运行源码

```powershell
# 1. 提取指定目录中的厂家 DWG
python pump_extract_app.py --directory "E:\厂家图\碳酸锂车间" --no-dialog

# 2. 仅检查 Excel 参数合法性
python pump_app.py --check-only --no-dialog

# 3. 仅生成中间 DXF（不调用 AutoCAD）
python pump_app.py --dxf-only --no-dialog

# 4. 完整生成 pump.dwg
python pump_app.py --no-dialog
```

### 打包为 Windows 单文件 EXE

建议使用干净的 64 位虚拟环境，避免打入无关依赖：

```powershell
python -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -r requirements-build.txt

# 重新生成空白模板
.\.venv-build\Scripts\python.exe tools/create_template.py

# 打包 PumpFoundation 与 PumpExtractor
.\.venv-build\Scripts\python.exe tools/build.py
.\.venv-build\Scripts\python.exe tools/build_extractor.py

# （可选）使用本机 Edge 渲染 PDF 说明书并重新打入 ZIP
.\.venv-build\Scripts\python.exe tools/render_manual.py PumpFoundation --pdf
.\.venv-build\Scripts\python.exe tools/render_manual.py PumpExtractor --pdf
.\.venv-build\Scripts\python.exe tools/build.py --package-only
.\.venv-build\Scripts\python.exe tools/build_extractor.py --package-only
```

打包产物输出至 `dist/PumpFoundation-v1.0.0-win64.zip` 与 `dist/PumpExtractor-v1.0.0-win64.zip`。
