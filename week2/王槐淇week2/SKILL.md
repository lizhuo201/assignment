---
name: solidworks-print-check
description: "SolidWorks 3D 打印可打印性检查（呼吸检查）：读取后台零件的特征树、关键尺寸与网格，导出多视角截图，排查尺寸超限、壁厚过薄、大角度悬空、细小悬空、小孔/深孔等 FDM 风险，并输出带特征名和修改建议的 Markdown/JSON 报告。用户说“3D打印检查/呼吸检查/可打印性/打印风险/壁厚/悬空/支撑/能不能打印/SolidWorks 零件打印”时使用。"
metadata: { "openclaw": { "os": ["win32"], "requires": { "bins": ["python"] } } }
---

# SolidWorks 3D 打印可打印性检查（呼吸检查）

对 SolidWorks 零件/装配体做**打印前几何复核**：用 COM 读取真实特征树、尺寸和三角网格，自动导出多视角截图，再按 FDM 规则给出带特征名、实测值和修改建议的风险清单。

**这不是切片仿真。** 结果用于快速发现明显问题，最终必须由工程师在切片软件中复核。

## 何时使用

- 用户问“这个零件能不能 3D 打印”“帮我做打印检查/呼吸检查”“有没有壁厚/悬空问题”。
- 建模完成后做打印前自检，或打印失败后回溯原因。
- 需要把 SolidWorks 模型交给 FDM/SLA 打印，先做尺寸、壁厚、悬空、孔径初筛。

## 前置条件

- Windows + 已安装 SolidWorks（2025 已验证；其他年份按 COM 兼容性自行确认）。
- Python 3.10+，依赖：`pywin32`、`numpy`、`Pillow`。
- **权限**：SolidWorks COM 需要访问交互桌面并启动外部进程。在 DSH 中请把会话权限设为**完全权限**；“工作区内修改/仅可查看”沙箱会导致 `CO_E_SERVER_EXEC_FAILURE` 或 SolidWorks 启动即崩溃。
- SolidWorks 可以未启动；脚本会自动连接或启动。模型可以已在后台打开。

```powershell
python -m pip install "pywin32>=305" numpy Pillow
```

## 快速开始

```powershell
python "<SKILL_DIR>\scripts\print_check.py" `
  --model "C:\path\to\part.SLDPRT" `
  --out "C:\path\to\print-check-output" `
  --printer "<SKILL_DIR>\printers\fdm_220.json"
```

常用参数：

| 参数 | 说明 |
|---|---|
| `--model` | SLDPRT/SLDASM 路径；省略时使用当前活动文档 |
| `--out` | 输出目录（必填） |
| `--printer` | 打印机配置 JSON；默认内置 220×220×250、0.4 mm 喷嘴 |
| `--up-axis` | `y`（默认，SolidWorks 约定）、`z`（STL 已按 Z 向上）、`x`，或 `auto` 自动比较三轴 |
| `--no-screenshots` | 跳过截图（无图形环境时） |
| `--max-rays` | 壁厚射线采样上限，默认 4000；大装配可降到 800 |

输出：

- `<模型名>_print_check.md`：中文报告，含截图、风险表、特征树、尺寸、建议。
- `<模型名>_print_check.json`：完整结构化数据（`issues`、`parts[].features`、`parts[].analysis`）。
- `images/`：等轴测/前/俯/右/仰视 PNG，以及 `*_overhang_map.png` 悬空示意图。

## Agent 工作流（必须按顺序）

1. **确认输入**：模型路径、零件还是装配体、打印机/材料。用户没指定打印机时用 `fdm_220.json`，并在报告里注明。
2. **运行脚本**：先跑上面的命令。脚本退出码 `0` 表示完成，`2` 表示失败；失败时读 stderr，不要猜结果。
3. **读 JSON**：重点看
   - `verdict` 与 `summary`（高/中/低风险数量）
   - `issues[]`：`severity`、`category`、`feature`、`measured`、`evidence`、`suggestion`
   - `parts[].analysis.thickness`、`overhang_area_mm2`、`overhang_components`
   - `parts[].cylinders_holes`、`parts[].features[].dimensions`
4. **看截图**：用图片查看工具打开 `images/*.png`；至少看等轴测 + 仰视 + 悬空示意图。若当前模型不能直接看图，用 `deepseek_vision` 识别并描述，重点问“是否有细长悬空、薄片、孤立小结构、明显缺料/穿插”。
5. **交叉复核**：截图里的视觉疑点要回到 JSON 找对应特征名和尺寸；JSON 里没有证据的，不要写成确定结论，标为“需人工复核”。
6. **给最终答复**：用中文，结构建议：
   - 结论：可直接打印 / 需修改或加支撑 / 不建议直接打印
   - 关键风险表（等级、特征、实测、建议），只列高/中风险，低风险合并一句
   - 打印建议：摆放方向、支撑、拆分/缩放、孔径补偿
   - 证据与局限：报告路径、截图、未做切片仿真
7. **不要修改模型**，除非用户明确要求修改；本技能只做检查。

## 判据（默认 FDM / 0.4 mm 喷嘴）

| 项目 | 默认阈值 | 说明 |
|---|---|---|
| 打印空间 | 220×220×250 mm | 按排序后的三边判断是否能放入 |
| 最小壁厚 | 0.8 mm | 低于 0.4 mm 判高风险；0.4–0.8 mm 中风险 |
| 推荐壁厚 | 1.2 mm | 低于此值提示低风险 |
| 免支撑悬空角 | 45° | 法线与向上轴夹角超过 45° 计悬空；贴床面不计 |
| 细小悬空岛 | 2 mm² | 离床且面积很小的悬空连通区 |
| 小孔 | 1.5 mm | 小于 1 mm 高风险，1–1.5 mm 中风险 |
| 深孔 | 深径比 8 | 超过提示排屑/散热问题 |
| 细小特征 | 0.8 mm | 两个方向都小于阈值才判“细小特征” |

判定是**启发式**：壁厚用三角网格射线估计，圆角/曲面有离散误差；悬空依赖当前向上轴。报告必须写明这些局限。

## 装配体

- 脚本遍历顶层组件和子装配，按**唯一零件路径**分析，统计实例数量。
- 每个零件单独出风险；另加“装配整体超限”判断。
- 零件在装配中的旋转未逐件变换到打印坐标；若组件有旋转，`--up-axis` 结论需人工确认。

## 常见问题

| 现象 | 处理 |
|---|---|
| `CO_E_SERVER_EXEC_FAILURE` / 服务器运行失败 | 当前沙箱禁止启动 COM/桌面程序。改用“完全权限”会话；或先在桌面上手动打开 SolidWorks 再重试 |
| `OpenDoc6` 返回 None | 确认路径、文件未被占用、SolidWorks 许可正常；看 `errors/warnings` |
| 截图全白/失败 | 让 SolidWorks 窗口可见；脚本会激活文档，最小化窗口也可能失败 |
| 壁厚全是很大的值 | 模型是实体块，正常；薄壁件才有小值 |
| 悬空面积异常大 | 检查 `--up-axis` 是否与实际打印姿态一致；用 `auto` 对比 |
| 装配体很慢 | 加 `--max-rays 800`，或只检查目标零件 |
| 特征类型显示 ICE | SolidWorks 内部类型名；脚本已按特征名前缀翻译成中文 |

## 文件说明

| 文件 | 用途 |
|---|---|
| `scripts/print_check.py` | 主程序：COM 读取、网格分析、截图、报告 |
| `printers/fdm_220.json` | 通用 220×220×250 / 0.4 mm 配置 |
| `printers/fdm_256.json` | 256×256×256 配置 |
| `references/rules.md` | 规则依据、阈值调整和二次开发说明 |
