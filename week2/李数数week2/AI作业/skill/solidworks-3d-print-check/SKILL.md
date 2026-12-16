---
name: solidworks-3d-print-check
description: "检查 SolidWorks 零件是否适合 3D 打印：通过 COM 读取后台打开的零件（外包尺寸、特征树、关键尺寸），自动导出多视角截图与 STL，分析薄壁、大角度悬空、细小悬挑结构和打印尺寸超限，生成带具体特征名和修改建议的检查报告。"
---

# SolidWorks 3D 打印可行性检查 Skill

## 这个 Skill 做什么

给定一个已用 SolidWorks 打开（或可打开）的零件，自动完成：

1. **COM 读取**：外包尺寸（Bounding Box）、特征树（名称/类型/健康状态）、关键尺寸（DisplayDimension 的 D1…）；
2. **多视角截图**：等轴测 / 前 / 后 / 左 / 右 / 俯视，自动隐藏基准面；
3. **网格分析**：导出 STL，计算包围盒、体积、悬空面积、逐三角局部厚度；
4. **风险判定**：尺寸超限、薄壁、大角度悬空、细小悬挑结构（按特征树名称 + 几何位置归纳）；
5. **报告输出**：`report.md` + `data.json` + `images/*.png`。

## 输入

- `--part`：`.SLDPRT` 路径；**不传**则使用后台正在打开的 SolidWorks 活动文档。
- `--out`：输出目录（默认 `./print_check_out`）。
- `--bed`：打印机成型空间 `X,Y,Z`（毫米），默认 `220,220,250`。
- `--up-axis`：打印摆放的竖直轴，默认 `y`（SolidWorks 默认 Y 向上；切片前可按实际摆放改 `z`）。
- `--min-wall`：薄壁阈值（毫米），默认 `2.5`；小于该值的区域判为薄壁风险。
- `--overhang-angle`：悬空角阈值（与竖直方向夹角），默认 `45`（超过 45° 判为大角度悬空）。
- `--small-diameter`：细小结构直径阈值（毫米），默认 `4`。
- `--views`：截图视角列表，默认 `isometric,front,top,right,left,back`。

## 运行

```powershell
D:\Python\Python314\python.exe D:\李数数week2\skill\solidworks-3d-print-check\scripts\check_3d_print.py ^
  --part D:\李数数week2\model\tractor.SLDPRT ^
  --out D:\李数数week2\检查报告
```

依赖：`pywin32`、`numpy`、`Pillow`（D 盘 Python 已安装）；SolidWorks 2025（COM `SldWorks.Application.33`，脚本会依次尝试 33/32/通用 ProgID）。

如果后台没有打开 SolidWorks，脚本会尝试用 COM 启动一个隐藏实例并打开 `--part`；**不会修改原零件**（只读取 + 另存 STL/截图）。

## 判定规则（默认值，均可在命令行覆盖）

| 检查项 | 触发条件 | 严重度 |
|---|---|---|
| 尺寸超限 | 外包尺寸任一方向 > 成型空间 | FAIL |
| 尺寸贴近上限 | 最大方向 > 成型空间对应方向 90% | WARN |
| 薄壁 | 局部厚度 < `--min-wall`（2.5mm） | FAIL（<1.5mm）/ WARN |
| 大角度悬空 | 法线朝下且与竖直方向夹角 > `--overhang-angle` 的三角面积占比 > 3% 或 > 3000mm² | FAIL/WARN |
| 细小悬挑结构 | 特征树中细长/小直径结构（名字含 镜杆/排气管/警示灯/轴 等），或几何上等效直径 < `--small-diameter` | WARN |
| 悬空小平台 | 单个网格簇悬空面积 < 200mm² 但下方无支撑 | INFO/WARN |

> 判定为启发式辅助检查，不替代切片软件预览和工程师复核。

## 输出

```
out/
├── report.md            # 中文检查报告（含特征名、风险、修改建议）
├── data.json            # 原始提取数据（bbox/特征/尺寸/统计）
├── tractor.stl          # 导出给网格分析用的 STL
└── images/
    └── <name>_isometric.png 等
```

## SolidWorks 2025 注意点（实测）

- 后台启动：`connect_solidworks(visible=False)`，或直接 `Dispatch("SldWorks.Application.33")` 附着到隐藏实例。
- `InsertRefPlane` 的负偏移不可用；需要负方向定位时用 `FeatureExtrusion3(..., start_offset=<负值>)`。
- `InsertMirrorFeature2` 在本机返回 `None`，不要依赖镜像特征。
- 截图前要关闭基准面显示：`model.SetUserPreferenceToggle(5, False)`（`swDisplayPlanes=5`），或调用 `BlankRefGeom()`。
- 特征树里的挤出类型有时显示为 `ICE`，`GetDisplayDimension` 只取到部分驱动尺寸；实际壁厚以 STL 网格局部厚度分析为准。
