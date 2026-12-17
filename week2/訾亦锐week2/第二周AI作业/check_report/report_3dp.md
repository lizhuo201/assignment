# SolidWorks 模型 3D 打印可行性检查报告

- 文档：**tractor.SLDPRT**
- 路径：`C:\Users\LEGION\WorkBuddy\2026-12-14-11-36-57\output\tractor.SLDPRT`
- 生成时间：2026-12-14T12:19:29

## 1. 模型概况

- 外包尺寸：**257 × 140 × 185 mm**
- 实体数：1
- 特征数：46
- 体积：2677836 mm³

## 2. 多视角截图

- `C:\Users\LEGION\WorkBuddy\2026-12-14-11-36-57\output\check_report\views\3dp_check_isometric.bmp`
- `C:\Users\LEGION\WorkBuddy\2026-12-14-11-36-57\output\check_report\views\3dp_check_front.bmp`
- `C:\Users\LEGION\WorkBuddy\2026-12-14-11-36-57\output\check_report\views\3dp_check_top.bmp`
- `C:\Users\LEGION\WorkBuddy\2026-12-14-11-36-57\output\check_report\views\3dp_check_right.bmp`

## 3. 风险清单

### 1. [高] 外包尺寸超出常见打印成型范围 (OVERSIZE)

- **相关特征**：整个零件
- **证据**：`{"size_mm": [257.0, 140.0, 185.0], "limit_mm": 220.0}`
- **修改建议**：最长边 257 mm 超过设定上限 220 mm；建议沿长轴分件打印后用定位榫/螺柱拼接，或整体等比缩小。

### 2. [中] 疑似薄壁（特征交叠，需人工复核） (THIN_WALL)

- **相关特征**：后轮 RearWheel-右, 驾驶室 Cabin
- **证据**：`{"thickness_mm": 2.0, "axis": "Y", "overlap_area_mm2": 2643.3, "overlap_extents_mm": [85.0, 31.1], "same_feature": false}`
- **修改建议**：在 Y 方向检测到约 2.0 mm 的薄区，重叠面积 2643 mm²。两处特征在此处交叠形成薄区，先确认是否为外露壁；若外露则建议加厚至 ≥ 6.0 mm（至少 2~3 倍喷嘴直径），或改为加强筋结构。

### 3. [中] 疑似薄壁（特征交叠，需人工复核） (THIN_WALL)

- **相关特征**：后轮 RearWheel-左, 驾驶室 Cabin
- **证据**：`{"thickness_mm": 2.0, "axis": "Y", "overlap_area_mm2": 2643.3, "overlap_extents_mm": [85.0, 31.1], "same_feature": false}`
- **修改建议**：在 Y 方向检测到约 2.0 mm 的薄区，重叠面积 2643 mm²。两处特征在此处交叠形成薄区，先确认是否为外露壁；若外露则建议加厚至 ≥ 6.0 mm（至少 2~3 倍喷嘴直径），或改为加强筋结构。

### 4. [中] 疑似薄壁（特征交叠，需人工复核） (THIN_WALL)

- **相关特征**：挡泥板薄壁 FenderThinWall, 驾驶室 Cabin
- **证据**：`{"thickness_mm": 3.0, "axis": "Y", "overlap_area_mm2": 3000.0, "overlap_extents_mm": [75.0, 40.0], "same_feature": false}`
- **修改建议**：在 Y 方向检测到约 3.0 mm 的薄区，重叠面积 3000 mm²。两处特征在此处交叠形成薄区，先确认是否为外露壁；若外露则建议加厚至 ≥ 6.0 mm（至少 2~3 倍喷嘴直径），或改为加强筋结构。

### 5. [中] 细长立柱，打印稳定性风险 (SLENDER_COLUMN)

- **相关特征**：排气管 Exhaust
- **证据**：`{"diameter_mm": 10.0, "axial_length_mm": 60.0, "slenderness": 6.0, "axis": [-0.0, -0.0, -1.0]}`
- **修改建议**：长径比约 6.0，打印时易抖动或折断；建议加粗根部、缩短高度、增加支撑或改为独立打印后装配。

### 6. [中] 悬挑/薄板类特征需确认支撑 (LARGE_OVERHANG)

- **相关特征**：顶棚 Roof
- **证据**：`{"feature_type": "ICE", "health_status": "healthy"}`
- **修改建议**：该特征名称表明存在悬挑或薄板；建议在切片软件中开启支撑并检查首层附着，必要时减小悬挑量或增加过渡圆角。

### 7. [中] 悬挑/薄板类特征需确认支撑 (LARGE_OVERHANG)

- **相关特征**：挡泥板薄壁 FenderThinWall
- **证据**：`{"feature_type": "ICE", "health_status": "healthy"}`
- **修改建议**：该特征名称表明存在悬挑或薄板；建议在切片软件中开启支撑并检查首层附着，必要时减小悬挑量或增加过渡圆角。

### 8. [低] 未指定材料 (NO_MATERIAL)

- **相关特征**：整个零件
- **证据**：`{"density_kg_m3": 1000.0}`
- **修改建议**：未指定材料，质量与收缩补偿不可靠；建议在 SolidWorks 中指定实际打印材料后复核尺寸补偿。

## 4. 规则覆盖情况

- OVERSIZE：已触发
- THIN_WALL：已触发
- THIN_FEATURE：通过 / 未发现
- SLENDER_OVERHANG：通过 / 未发现
- SLENDER_COLUMN：已触发
- LARGE_OVERHANG：已触发
- MULTI_BODY：通过 / 未发现
- NO_MATERIAL：已触发
