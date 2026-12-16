---
name: sw-3dprint-check
description: "对 SolidWorks 中当前打开的零件做 3D 打印可行性检查：经 COM 读取包围盒尺寸、特征树、圆柱面/孔等 B-Rep 证据，自动导出等轴测/前/俯/右多视角截图，排查壁厚过薄、大角度悬空、细小易断结构、尺寸超限等隐患，输出含特征名与修改建议的 JSON + Markdown 报告。触发词：3D打印检查、打印可行性、壁厚、悬空、能否打印、打印风险。"
metadata:
  os: ["win32"]
  requires: { "anyBins": ["python"] }
---

# SolidWorks 3D 打印可行性检查

对 SolidWorks 里**当前打开**的零件做可打印性体检。只读模型，不修改几何。

## 何时使用

- 用户要求检查某 SolidWorks 零件能否 3D 打印 / FDM / SLA 打印。
- 用户提到壁厚过薄、悬空角度、细小易断、超出打印尺寸、需要打印风险评估。

## 前置条件

- Windows + SolidWorks 已安装并注册 COM（本技能依赖已安装的 `solidworks-automation` 技能脚本作为 COM 封装）。
- Python 3.10+，已装 `pywin32`、`comtypes`、`Pillow`。

## 使用方法

在技能目录执行（默认连接正在运行的 SolidWorks 并使用活动文档）：

```bash
python scripts/check_3dprint.py --out-dir <输出目录> [--file <零件.sldprt>] [--build-volume 220,220,250]
```

参数：
- `--out-dir`：报告与截图输出目录（必填）。
- `--file`：可选；指定要打开的零件，不传则用活动文档。
- `--build-volume`：打印机成型空间 X,Y,Z，单位 mm，默认 `220,220,250`。
- `--min-wall`：最小建议壁厚 mm，默认 `1.2`。
- `--thin-feature`：薄特征/薄板判定阈值 mm，默认 `3.0`。
- `--slender-aspect`：细长易断长径比阈值，默认 `5.0`。
- `--slender-max-dia`：细长判定最大直径 mm，默认 `20.0`。

## 检查项与证据

脚本从实时 COM 读取，不使用臆测值：

1. **包络尺寸** `GetPartBox(True)` → 与成型空间比对，超限为 `fail`。
2. **特征树** `FirstFeature/GetNextFeature` → 名称、类型、健康状态。
3. **B-Rep 实体** `GetBodies2/GetBodyBox` → 每个实体三轴尺寸，识别薄板（最小维 ≤ 阈值）与细长件（长径比 ≥ 阈值且直径 ≤ 上限）。
4. **平面法向与面积** → 朝下的大平面判定悬空/需支撑面积。
5. **圆柱面/孔** `GetSurface/CylinderParams/FaceInSurfaceSense` → 内部孔壁、外部圆柱直径。
6. **多视角截图** → `isometric/front/top/right` BMP，供人工目视复核。

阈值只是工程经验值，不同工艺/材料/设备需要调整参数；脚本给出的是**风险提示**，不是制造承诺。

## 输出

- `report.json`：结构化检查项（id/status/severity/message/evidence）与摘要。
- `report.md`：给人看的报告，含每条风险对应的特征/实体名与修改建议。
- `screenshots/*.bmp`：四视角截图。

## 判定原则

- 读不到证据就标 `warning`/`unknown`，不要臆测或报 `pass`。
- 每个 `fail`/`warning` 必须给出具体实体/特征名与可执行修改建议。
- 报告结尾给出总体结论（可打印/需修改/需人工复核）与理由。
