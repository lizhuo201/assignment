# 第二周 AI 教学任务

**借助 Agent 使用 SolidWorks 建模拖拉机**

## 第一步：下载 SolidWorks 并安装 Python

下载并安装 SolidWorks。不知道选择什么版本的话，直接下载 **2025** 版本就行。

同时需要手动安装 **Python 3.10+**（安装界面务必勾选 **Add python.exe to PATH**）。安装完成后重启一次 Agent，后续的 **pywin32** 等依赖直接交由 AI 自动配置即可。

注：Python 和 SolidWorks 的具体安装步骤直接去 B 站搜教程跟着装即可。

## 第二步：打开 Agent 并安装 Skill

打开你的 Agent，让它安装 GitHub 上的 Skill：

```text
wzyn20051216/solidworks-automation-skill
```

## 第三步：后台打开 SW 并建模

在后台打开 SolidWorks，然后建模一个拖拉机。

## 第四步：自主让 AI 编写 3D 打印检查 Skill

自主指挥 Agent 编写一个属于自己的本地 Skill，实现对 SolidWorks 模型进行 3D 打印可行性检查：

- **搭建 Skill 结构**：让 AI 创建独立的 Skill 文件夹，包含说明文件（`SKILL.md`）和本地 Python 执行脚本。
- **提取模型数据与截图**：通过 COM 接口读取后台打开零件的外包尺寸、特征树与关键尺寸，并自动导出多视角截图。
- **排查 3D 打印风险**：结合尺寸数据与截图，检查常见打印隐患（如壁厚过薄、大角度悬空、细小悬挑结构、尺寸超限等），输出包含具体特征名与修改建议的检查报告。
- **实测验证**：新开一个对话窗口，用刚建好的拖拉机零件测试触发该 Skill，确认能正常完成检查并给出有效结果。
