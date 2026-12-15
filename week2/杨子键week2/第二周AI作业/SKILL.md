---
name: print-check-3d
description: "3D 打印可行性检查技能：读取 SolidWorks 零件/装配体的外包尺寸、特征树、关键尺寸，导出 STL 做网格分析，多视角截图留证，并排查尺寸超限、壁厚过薄、大角度悬空、细小悬挑，输出 pass / review_required / fail 判定与整改建议。用户问“这个模型能不能打印”“检查壁厚/悬空/支撑”“打印前可行性评估”时使用。"
metadata: { "openclaw": { "os": ["win32"], "requires": { "anyBins": ["python", "py"] } } }
---

# 3D 打印可行性检查技能

## 用途

拿到一个 SolidWorks 模型（`.SLDPRT` / `.SLDASM`），判断**能不能直接拿去 FDM 打印**，并给出可执行的整改建议。五项核心排查：

| 检查项 | 判定口径 | 默认阈值 |
| --- | --- | --- |
| 尺寸超限 | 外包尺寸 vs 成型空间，任一轴超出即 critical | 256 × 256 × 256 mm |
| 壁厚过薄 | 表面采样点沿内法线对穿距离的低分位（p1） | < 1.2 mm 报警 |
| 大角度悬空 | 面法线与 -Z 夹角超出允许角度的面积占比 | > 45°、占比 > 5% |
| 细小悬挑 | 悬空面连通簇的 XY 投影最小跨度与面积 | 跨度 < 2 mm 或面积 < 4 mm² |
| 平台接触不足（弱底） | 贴平台首层面积占总表面积比例，过低则首层附着差、易翘边脱板 | 占比 < 3%（低于 1% 记 high） |

装配体输入会自动逐件检查并汇总，装配体本身只做整体尺寸与截图。

除上述五项硬检查外，报告同时给出**草图轮廓表**：逐草图列出段数（直线/弧）、截面包络尺寸、主要边长、圆弧半径、尺寸标注个数。草图未加尺寸标注时（自建模型常见），以段长与端点/圆心包络作为关键尺寸的替代口径，并在报告中显式注明，不把"无标注"当"零尺寸"。

## 使用前提

- Windows + 已安装 SolidWorks（本机 2025 SP05，注册表 `HKLM\SOFTWARE\SolidWorks\SOLIDWORKS 2025`）
- Python 解释器固定 `D:\Python312\python.exe`，依赖：`pywin32`、`comtypes`、`numpy`、`trimesh`、`scipy`、`rtree`、`Pillow`
- SolidWorks 需处于可启动/已运行状态；脚本自己连 COM，不依赖 PATH

缺依赖时先装（本机用阿里云源）：

```
D:\Python312\python.exe -m pip install -i https://mirrors.aliyun.com/pypi/simple/ trimesh scipy rtree
```

## 标准用法

技能目录以 `%SKILL_DIR%` 表示（本机注册位置：
`C:\Users\Administrator\AppData\Roaming\Tencent\Marvis\User\<openid>\skills\custom\print-check-3d`），入口脚本为 `%SKILL_DIR%\scripts\print_check.py`。

单件检查：

```
D:\Python312\python.exe "%SKILL_DIR%\scripts\print_check.py" --model "D:\path\to\part.SLDPRT" --out "D:\out\check_part"
```

装配体检查：

```
D:\Python312\python.exe "%SKILL_DIR%\scripts\print_check.py" --model "D:\path\to\asm.SLDASM" --out "D:\out\check_asm"
```

换设备 / 换工艺参数时覆盖阈值：

```
--printer 220,220,250 --min-wall 1.6 --max-overhang 50 --max-overhang-ratio 0.1 --min-bed-contact 0.05 --thin-span 3
```

其他开关：`--views` 指定截图视角（默认 `isometric,front,top,right`，可选 `back,left,bottom`）；`--no-stl` 跳过网格分析（只查尺寸与特征树）；`--samples` 壁厚采样点数（默认 2000）；`--seed` 壁厚射线采样随机种子（默认 0，同一模型结果可复现；传 -1 不固定）。

## 耗时分层（同一装配体实测）

| 模式 | 命令 | 耗时 | 适用 |
| --- | --- | --- | --- |
| 完整 | 不加开关 | 约 1370 秒（9 件） | 首次正式交付，含特征树、尺寸、草图轮廓、多视角预览 |
| 快速 | `--fast` | 约 37 秒 | 只出判定与网格结论，跳过特征/尺寸/元数据/预览 |
| 快速+缓存 | `--fast --stl-cache <dir>` | 复发检查约 20 秒 | 模型未改动时跳过 STL 导出；首跑建缓存，耗时同快速 |
| 纯网格 | `--fast --stl-cache <dir> --mesh-only` | 约 3 秒 | 缓存全命中时不连接 SolidWorks，尺寸取 STL 包围盒 |

`--mesh-only` 额外启用**装配体清单缓存**：首次由 SolidWorks 解析出的组件路径与装配体提取结果会随 STL 缓存一并落盘，下次整车复查整个装配体都不再连接 SolidWorks，耗时约 3 秒（旧版仅跳过零件文档约 6 秒）；任一零件缺缓存时只对该件懒连接回退，其余仍走纯网格（实测 8 件命中 + 1 件回退约 7 秒）。

各档的判定与风险码在本机拖拉机装配体上逐件一致（尺寸差异仅三角化精度，≤0.06 mm）。`--mesh-only` 只跳过 COM，规则与网格口径不变；缓存以源模型 size+mtime 为指纹，模型一改即自动失效并回退常规流程。

**选档建议**：首次正式交付用完整模式留档；日常判定用 `--fast`；同一模型反复复查用 `--fast --stl-cache <dir>`；只要结论（改前改后对比、批量筛查）直接加 `--mesh-only`。

**退出码**：0 = pass，1 = fail / review_required，2 = 脚本异常。判定为 fail 属正常业务结果，不是脚本错误。

## 输出物

`--out` 目录下：

| 文件 | 内容 |
| --- | --- |
| `report.md` | 可直接交付的检查报告：总览表、风险明细、已提取数据、方法与局限 |
| `report.json` | 同内容的机器可读版，含每条 finding 的 code / severity / metric / threshold / recommendation |
| `model_data.json` | COM 提取原始数据：外包尺寸、实体/组件、质量属性、特征树、关键尺寸、草图轮廓（段类型/长度/端点/圆心/半径/包络/标注数） |
| `mesh_metrics.json` | 网格指标：体积/表面积/壁厚分位/悬空面积与占比/悬挑簇 |
| `previews/*.png` | 多视角截图，人工复核用 |
| `mesh/*.stl` | 导出网格，供下游切层或复检 |

## 判定口径（写报告时必须原样交代）

- **壁厚**：对 STL 表面按面积采样，沿内法线发射射线取最近对穿距离，报 min / p1 / p5 / median。p1 作主口径，因单点最小值易被边缘切线污染。凹槽、圆角、孔的切向上会给出偏保守值。
- **悬空**：打印方向固定 +Z。法线与 -Z 夹角超过允许角度的面计入悬空面积；**贴在平台上的首层朝下面按 Z 最低点 +0.2 mm 容差剔除**，不算悬空。
- **细小悬挑**：对悬空面做连通簇分解，用 XY 投影最小跨度与面积判定，反映易断薄片，不代表力学强度。
- **平台接触**：贴平台首层面积 ÷ 总表面积。占比低说明底部支撑面小，即使悬空不超标也可能翘边、被喷头带离平台；此时应建议 brim/raft 或改朝向，而非直接判死。
- **草图轮廓**：走 `GetSketchSegments` → 逐段 `GetType` / `GetLength` / `GetStartPoint` / `GetEndPoint`（后代另取 `GetRadius`、`GetCenterPoint2`）。坐标系为草图局部坐标，包络为段端点（弧含圆心±半径）的 XY 范围，不是零件外包尺寸。草图若带尺寸标注，另由特征尺寸链提供 `关键尺寸`；两者并存时以标注尺寸为准，段几何用于核对。
- 结论只覆盖几何可打印性，不覆盖材料收缩、翘曲、装配公差与支撑可达性。

## 数据可信性校验（重要）

脚本内置两级校验，任一不通过都不应把壁厚/悬空结论当真：

1. **文档身份校验**：打开后比对 `GetPathName` 与目标文件，不符则关闭重开，二次不符抛错。防止把装配体或别的零件当目标件分析。
2. **网格一致性校验**：STL 包围盒与 COM 外包尺寸偏差 > 1.5 mm 时自动重导一次，仍不一致记 `STL_MISMATCH`（high），报告明确标注结论不可信。

遇到 `STL_MISMATCH` / `EXTRACT_FAILED`，处理顺序：重跑一次 → 单独检查该零件 → 在 SolidWorks 里手动另存 STL 后复检。

## 常见故障

| 现象 | 原因与处置 |
| --- | --- |
| `GetTitle` 报 `'str' object is not callable` | 它是属性不是方法，写成 `com(model, "GetTitle")` |
| 各零件 STL 尺寸互相错位 | 导出前未激活目标文档，`SaveAs` 会落到上一个活动文档；`export_stl` 里已强制 `activate(model)` |
| 装配体逐件检查全被污染 | 先 `CloseDoc` 掉装配体再逐件打开，避免 `SaveAs` 作用于装配体 |
| 壁厚 p1 远大于实际 | 多为网格未细化或法线朝向异常；脚本已用 `SetUserPreferenceIntegerValue(78, 0)` 强制精细 |
| `rtree` 缺失导致悬挑簇分析失效 | 装上 `rtree` 后重跑 |
| `GetSpecificFeature2` 报 `找不到成员` | 迟绑定下 Feature 上不可见，需用 `win32com.client.dynamic.DumbDispatch` 包装后再取 |
| 草图 `GetDimensionCount` / `GetFirstDisplayDimension` 报错或返回 None | SW2025 迟绑定下不可用；改走 `GetSketchSegments` 段几何口径，报告已据此降级并注明 |
| 整圆草图包络算成 0 × 0 | 圆弧起止点重合，需用 `GetCenterPoint2` 圆心 ± 半径补包络（脚本已处理） |

## 结果呈现

- 报告路径用 `output` 结果目录，中间产物（临时 STL、探针脚本、日志）放 `temp`，不混放。
- 向用户汇报时先给判定（pass / review_required / fail），再列 critical/high 项与整改动作，数值必须来自 report.json，不臆测。
- 截图与报告一并交代路径，便于用户复核。
