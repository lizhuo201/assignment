# SolidWorks 拖拉机建模 + 3D 打印检查 Skill（项目交付）

本文件夹包含全部项目文件与验证文件。

## 目录结构

```
SolidWorks-3DPrint-Project/
├── README.md                      本说明
├── model/                         拖拉机模型与建模脚本
│   ├── build_tractor.py           后台自动建模脚本（19 个特征）
│   ├── tractor.sldprt             初版简易拖拉机
│   ├── tractor_detailed.sldprt    详细版拖拉机（最终验收件）
│   ├── tractor_detailed.step / .stl
│   └── ...
├── skill/                         自研 3D 打印检查 Skill（项目副本）
│   ├── SKILL.md                   技能说明
│   └── scripts/check_3dprint.py   检查脚本
├── verification/                  验证文件
│   ├── 3dprint_check/
│   │   ├── report.md              打印可行性报告（给人看）
│   │   ├── report.json            结构化证据
│   │   └── screenshots/           四视角截图 BMP
│   ├── tractor_detailed_preview/  建模后自审查预览图 + review 报告
│   └── tractor_preview/           初版预览图
└── docs/                          需求与说明
```

## 已完成内容

1. **后台建模**：脚本驱动 SolidWorks 2026 建模一台细节较丰富的拖拉机，包含斜鼻引擎盖、前格栅、灯条、带车窗的空心驾驶室、外伸顶棚、竖直排气管、大小车轮及轮毂、前后挡泥板、前保险杠、侧踏板、后牵引钩、座椅，共 19 个特征，全部成功。
2. **自研 Skill**：`sw-3dprint-check`，经 COM 读取活动零件，检查包络尺寸/壁厚/悬空/细长结构/孔，导出四视角截图，输出 JSON + Markdown 报告。
3. **安装**：Skill 已安装到 `C:\Users\CHEMILUMINESCENCE\.workbuddy\skills\sw-3dprint-check\`，可在对话中通过“3D打印检查/打印可行性”等触发。
4. **实测验证**：用详细版拖拉机实测，识别出 4 类风险：
   - 外形 418×248×160 mm 超出 220×220×250 mm 成型空间（fail）
   - 3.0 mm 薄顶棚（warning）
   - 约 53957 mm² 朝下悬空面（warning）
   - 直径 14 mm、长 85 mm 的细长排气管（warning）
   结论：需修改后打印。

## 复现命令

后台建模：
```bash
cd model
python build_tractor.py
```

运行打印检查：
```bash
python "C:\Users\CHEMILUMINESCENCE\.workbuddy\skills\sw-3dprint-check\scripts\check_3dprint.py" \
  --out-dir "verification/3dprint_check" \
  --file "model/tractor_detailed.sldprt" \
  --build-volume 220,220,250
```

## 说明与限制

- 检查阈值为工程经验值（壁厚 1.2 mm、薄板 3 mm、长径比 5 等），可通过命令行参数按实际工艺调整。
- 报告是风险提示，不是制造承诺；最终可打印性需结合设备、材料、打印方向人工确认。
- 建模草图未逐一完全约束，`sw_review` 因此给出 `sketch_quality_review_required` 提示；几何已通过多视角截图目视复核。
