---
name: solidworks-3dp-check
description: 对 SolidWorks 零件做 3D 打印（FDM/SLA）可行性检查。通过 COM 读取后台打开零件的外包尺寸、特征树与关键尺寸，自动导出多视角截图，排查壁厚过薄、大角度悬空、细小悬挑、尺寸超限、多实体等隐患，输出含具体特征名与修改建议的检查报告。当用户要求检查某个 SolidWorks 模型能否 3D 打印、打印可行性、DFM 审查、薄壁/悬空检查时使用。
---

# SolidWorks 3D 打印可行性检查

本 Skill 直接操作本机后台的 SolidWorks，通过 COM 读取真实模型数据并给出可落地的修改建议。

## 何时使用

- 用户给出一个 `.SLDPRT` 文件（或指定后台已打开的零件），询问能否 3D 打印。
- 用户要求检查薄壁、悬空、细小结构、尺寸超限、支撑需求等。

## 执行步骤

1. 确认 SolidWorks 已安装、Python 3.10+ 可用、`pywin32` 已安装。
2. 运行检查脚本（不需要把 SolidWorks 窗口显示出来）：

```bash
python SKILL_DIR/scripts/check_3dp.py --file "C:\path\to\part.SLDPRT" --output "C:\path\to\report_dir"
```

若零件已在后台打开，也可以用 `--doc` 按标题/文件名关键字匹配：

```bash
python SKILL_DIR/scripts/check_3dp.py --doc tractor --output "C:\path\to\report_dir"
```

可选参数：
- `--max-size 220`：单方向最大允许尺寸（mm，默认 220，对应常见 FDM 成型尺寸）。
- `--min-wall 3.0`：最小可接受壁厚（mm，默认 3.0）。
- `--min-feature 8.0`：最小可接受特征直径（mm，默认 8.0）。
- `--no-screenshots`：跳过多视角截图。

3. 脚本输出：
   - `report_3dp.json`：机器可读的结构化结果（含每条风险的 `feature_names`）。
   - `report_3dp.md`：中文检查报告，含特征名、证据与修改建议。
   - `views/`：等轴测、前视、俯视、右视 BMP 截图。

## 检查规则

| 规则 | 触发条件 | 主要建议 |
|---|---|---|
| `OVERSIZE` | 外包尺寸任一方向超过 `--max-size` | 分件打印后拼接，或等比缩小 |
| `THIN_WALL` | 平行平面间距 ≤ `--min-wall` 且重叠面积足够大；跨特征交叠会标注"需人工复核" | 加厚至 2~3 倍喷嘴直径以上，或改为加强筋 |
| `THIN_FEATURE` | 圆柱面直径 < `--min-feature` | 加粗，或改为独立打印后装配 |
| `SLENDER_OVERHANG` | 水平细长特征长径比 ≥ 5 | 缩短、加支撑或改为分件 |
| `SLENDER_COLUMN` | 竖直细长特征长径比 ≥ 5 | 加粗根部、缩短高度、加支撑或分件打印 |
| `LARGE_OVERHANG` | 顶棚/悬挑类特征无明显支撑 | 加支撑、减小悬挑或翻转摆放 |
| `MULTI_BODY` | 零件含多个实体 | 分件导出 STL，检查连接面 |
| `NO_MATERIAL` | 未指定材料 | 指定材料并重新计算质量/收缩补偿 |

## 输出要求

- 每条风险必须给出**具体特征名**（如 `凸台-拉伸5` / `挡泥板薄壁 FenderThinWall`）。
- 必须同时给出**证据数值**和**修改建议**，不能只写"可能有问题"。
- 未触发的规则也要在报告中列出"通过/未发现"，便于复核。

## 依赖

- `pywin32`、`comtypes`
- 复用已安装的 `solidworks-automation` Skill 中的 `sw_connect` / `sw_review` / `sw_measure` 模块（脚本会自动定位 `~/.workbuddy/skills/solidworks-automation`）。
