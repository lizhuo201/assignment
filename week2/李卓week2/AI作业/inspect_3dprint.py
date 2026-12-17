# -*- coding: utf-8 -*-
"""
SolidWorks 3D 打印可行性检查数据采集与分析脚本。
功能：
1. 通过 COM 接口连接后台运行的 SolidWorks，读取当前活动零件的外包尺寸、质量属性、实体列表、特征树与关键尺寸。
2. 自动导出 6 个标准视角截图（等轴测、前、后、右、上、下）并合成 2x3 总览拼图 overview_grid.png。
3. 静默导出临时 STL 副本并使用纯 Python 解析三角面片，定量统计底面着床面积、>45°/>60° 大角度悬空面积及悬空高度区间。
4. 综合打印机成型尺寸与薄壁阈值，输出结构化 JSON 检查数据。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import struct
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pythoncom
import win32com.client
from PIL import Image, ImageDraw

STANDARD_VIEWS = {
    "isometric": (7, "Isometric 等轴测"),
    "front": (1, "Front 前视"),
    "right": (4, "Right 右视"),
    "top": (5, "Top 上视"),
    "bottom": (6, "Bottom 仰视/底面"),
    "back": (2, "Back 后视"),
}

# 需要重点纳入薄壁/尺寸检查的建模特征类型
GEOMETRY_FEAT_TYPES = {
    "Extrusion",
    "ICE",
    "Cut",
    "Boss",
    "Revolve",
    "RevCut",
    "Sweep",
    "SweepCut",
    "Loft",
    "LoftCut",
    "Shell",
    "Fillet",
    "Chamfer",
    "HoleWzd",
    "Rib",
    "Thin",
}


def to_mm(v: float) -> float:
    return float(v) * 1000.0


def _get_or_call(obj: Any, attr_name: str, *args: Any) -> Any:
    member = getattr(obj, attr_name)
    if args:
        return member(*args)
    if isinstance(member, win32com.client.CDispatch):
        return member
    if callable(member):
        return member()
    return member


def connect_active_solidworks(part_file: Optional[str] = None) -> Tuple[Any, Any]:
    """连接正在运行的 SolidWorks 并返回 (sw_app, active_doc)；如指定 part_file 且未运行则自动打开该零件"""
    pythoncom.CoInitialize()
    sw = None
    launched = False
    try:
        sw = win32com.client.GetActiveObject("SldWorks.Application")
    except Exception as exc:
        if not part_file:
            raise RuntimeError(
                "无法连接到后台运行的 SolidWorks（请确认 SolidWorks 已在后台打开并加载了零件文档，或通过 --file 指定 .SLDPRT 路径）。"
            ) from exc
        sw = win32com.client.Dispatch("SldWorks.Application")
        launched = True
        try:
            sw.Visible = True
            sw.UserControl = True
        except Exception:
            pass
        time.sleep(3.0)

    if part_file:
        abs_file = os.path.abspath(part_file)
        if not os.path.isfile(abs_file):
            raise FileNotFoundError(f"指定的零件文件不存在: {abs_file}")
        # 若当前活动文档不是目标文件，则打开它
        doc = _get_or_call(sw, "ActiveDoc")
        cur_path = ""
        if doc is not None:
            try:
                cur_path = os.path.abspath(str(_get_or_call(doc, "GetPathName") or ""))
            except Exception:
                cur_path = ""
        if doc is None or cur_path.lower() != abs_file.lower():
            errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            doc = sw.OpenDoc6(abs_file, 1, 1, "", errs, warns)
            if doc is None:
                raise RuntimeError(f"无法打开零件文件: {abs_file}")
            if launched:
                time.sleep(1.0)
    else:
        doc = _get_or_call(sw, "ActiveDoc")
        if doc is None:
            raise RuntimeError("SolidWorks 已运行，但当前没有打开任何活动文档。")

    doc_type = int(_get_or_call(doc, "GetType"))
    if doc_type != 1:
        raise RuntimeError(
            f"当前活动文档不是零件（GetType={doc_type}，1=零件/2=装配体/3=工程图），请先切换到零件文档。"
        )
    return sw, doc


def extract_bounding_box(doc: Any) -> Dict[str, float]:
    box = doc.GetPartBox(True)
    xmin, ymin, zmin, xmax, ymax, zmax = [to_mm(v) for v in box]
    return {
        "xmin_mm": round(xmin, 3),
        "ymin_mm": round(ymin, 3),
        "zmin_mm": round(zmin, 3),
        "xmax_mm": round(xmax, 3),
        "ymax_mm": round(ymax, 3),
        "zmax_mm": round(zmax, 3),
        "size_x_mm": round(xmax - xmin, 3),
        "size_y_mm": round(ymax - ymin, 3),
        "size_z_mm": round(zmax - zmin, 3),
    }


def extract_mass_properties(doc: Any) -> Dict[str, Any]:
    """提取体积、表面积与质心，估算 PLA 打印耗材"""
    info: Dict[str, Any] = {}
    try:
        ext = _get_or_call(doc, "Extension")
        mp = _get_or_call(ext, "CreateMassProperty")
        if mp is not None:
            vol_m3 = float(_get_or_call(mp, "Volume"))
            area_m2 = float(_get_or_call(mp, "SurfaceArea"))
            com = _get_or_call(mp, "CenterOfMass")
            vol_cm3 = vol_m3 * 1e6
            area_cm2 = area_m2 * 1e4
            info = {
                "volume_cm3": round(vol_cm3, 3),
                "surface_area_cm2": round(area_cm2, 3),
                "estimated_pla_solid_g": round(vol_cm3 * 1.24, 2),
                "estimated_pla_20pct_infill_g": round(vol_cm3 * 1.24 * 0.35, 2),
                "center_of_mass_mm": [round(to_mm(c), 3) for c in com] if com else [],
            }
    except Exception as exc:
        info["error"] = str(exc)
    return info


def extract_bodies(doc: Any) -> Dict[str, Any]:
    """读取所有实体及其外包尺寸，判断是否存在未合并多实体"""
    bodies_list: List[Dict[str, Any]] = []
    try:
        # swSolidBody = 0, VisibleOnly = True
        raw_bodies = doc.GetBodies2(0, True)
        if raw_bodies:
            for idx, body in enumerate(raw_bodies, start=1):
                bname = ""
                try:
                    bname = str(_get_or_call(body, "Name"))
                except Exception:
                    bname = f"Body_{idx}"
                bbox_info = {}
                try:
                    b = body.GetBodyBox()
                    if b and len(b) == 6:
                        xmin, ymin, zmin, xmax, ymax, zmax = [to_mm(v) for v in b]
                        bbox_info = {
                            "size_x_mm": round(xmax - xmin, 3),
                            "size_y_mm": round(ymax - ymin, 3),
                            "size_z_mm": round(zmax - zmin, 3),
                            "ymin_mm": round(ymin, 3),
                            "zmin_mm": round(zmin, 3),
                        }
                except Exception:
                    pass
                bodies_list.append({"name": bname, "bbox_mm": bbox_info})
    except Exception as exc:
        return {"body_count": -1, "error": str(exc), "bodies": []}

    return {
        "body_count": len(bodies_list),
        "is_single_solid": len(bodies_list) == 1,
        "bodies": bodies_list,
    }


def extract_features_and_dims(
    doc: Any, min_wall_mm: float
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """遍历特征树，提取所有特征、错误码、关键尺寸及薄壁/异常尺寸告警"""
    features: List[Dict[str, Any]] = []
    dim_warnings: List[Dict[str, Any]] = []

    feat = _get_or_call(doc, "FirstFeature")
    while feat is not None:
        fname = str(_get_or_call(feat, "Name"))
        try:
            ftype = str(_get_or_call(feat, "GetTypeName2"))
        except Exception:
            ftype = str(_get_or_call(feat, "GetTypeName"))

        err_code = 0
        try:
            err_code = int(_get_or_call(feat, "GetErrorCode2"))
        except Exception:
            err_code = 0

        suppressed = False
        try:
            sup_arr = feat.IsSuppressed2(1, None)
            if isinstance(sup_arr, (list, tuple)) and sup_arr:
                suppressed = bool(sup_arr[0])
            elif isinstance(sup_arr, bool):
                suppressed = sup_arr
        except Exception:
            pass

        dims: List[Dict[str, Any]] = []
        try:
            disp_dim = _get_or_call(feat, "GetFirstDisplayDimension")
            while disp_dim is not None:
                try:
                    dim = _get_or_call(disp_dim, "GetDimension2", 0)
                    if dim is not None:
                        dname = str(_get_or_call(dim, "FullName"))
                        sys_val = float(_get_or_call(dim, "GetSystemValue2", ""))
                        dim_type = int(_get_or_call(disp_dim, "Type2"))
                        if dim_type == 1:  # Angular
                            deg_val = round(math.degrees(sys_val), 3)
                            dims.append({"name": dname, "value": deg_val, "unit": "deg"})
                        else:
                            mm_val = round(to_mm(sys_val), 3)
                            dims.append({"name": dname, "value": mm_val, "unit": "mm"})
                            # 自动筛查薄壁/微小特征尺寸（忽略 0 值）
                            if 0.0 < mm_val < min_wall_mm and not suppressed:
                                severity = "high" if mm_val < 1.0 else "medium"
                                dim_warnings.append(
                                    {
                                        "severity": severity,
                                        "feature_name": fname,
                                        "feature_type": ftype,
                                        "dimension_name": dname,
                                        "value_mm": mm_val,
                                        "threshold_mm": min_wall_mm,
                                        "reason": f"特征尺寸 {mm_val} mm 小于安全壁厚阈值 {min_wall_mm} mm，FDM 喷嘴(0.4mm)打印易缺失或强度不足。",
                                    }
                                )
                except Exception:
                    pass
                disp_dim = _get_or_call(feat, "GetNextDisplayDimension", disp_dim)
        except Exception:
            pass

        # 过滤掉纯内部文件夹节点，保留基准面、草图与实体建模特征
        skip_types = {
            "HistoryFolder",
            "SensorFolder",
            "DetailCabinet",
            "EnvFolder",
            "MaterialFolder",
            "SolidBodyFolder",
            "SurfaceBodyFolder",
            "DocsFolder",
            "FavoritesFolder",
            "SelectionSetFolder",
            "EqnFolder",
            "CommentsFolder",
        }
        if ftype not in skip_types:
            features.append(
                {
                    "name": fname,
                    "type": ftype,
                    "suppressed": suppressed,
                    "error_code": err_code,
                    "dimensions": dims,
                }
            )
            if err_code != 0:
                dim_warnings.append(
                    {
                        "severity": "high",
                        "feature_name": fname,
                        "feature_type": ftype,
                        "dimension_name": "",
                        "value_mm": None,
                        "threshold_mm": None,
                        "reason": f"特征树重建错误 (error_code={err_code})，导出 STL 前必须先修复。",
                    }
                )

        feat = _get_or_call(feat, "GetNextFeature")

    return features, dim_warnings


def export_views_and_grid(
    sw: Any,
    doc: Any,
    out_dir: Path,
    width: int = 960,
    height: int = 720,
) -> Dict[str, str]:
    """导出多视角截图，并合成 2x3 总览拼图"""
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        sw.Visible = True
    except Exception:
        pass

    saved: Dict[str, str] = {}
    ordered_keys = ["isometric", "front", "right", "top", "bottom", "back"]
    for key in ordered_keys:
        view_id, _label = STANDARD_VIEWS[key]
        doc.ShowNamedView2("", view_id)
        doc.ViewZoomtofit2()
        try:
            active_view = _get_or_call(doc, "ActiveView")
            if active_view is not None:
                active_view.ZoomByFactor(0.88)
        except Exception:
            pass
        try:
            doc.GraphicsRedraw2()
        except Exception:
            pass
        time.sleep(0.2)

        bmp_path = out_dir / f"view_{key}.bmp"
        png_path = out_dir / f"view_{key}.png"
        ok = doc.SaveBMP(str(bmp_path), int(width), int(height))
        if ok and bmp_path.is_file():
            with Image.open(bmp_path) as img:
                img.save(png_path, "PNG")
            try:
                bmp_path.unlink()
            except OSError:
                pass
            saved[key] = str(png_path)

    # 切回等轴测方便用户查看
    try:
        doc.ShowNamedView2("", 7)
        doc.ViewZoomtofit2()
    except Exception:
        pass

    # 拼接 2x3 总览图
    if len(saved) >= 2:
        tile_w, tile_h = 640, 480
        cols, rows = 3, 2
        grid = Image.new("RGB", (tile_w * cols, tile_h * rows), (245, 245, 245))
        draw = ImageDraw.Draw(grid)
        for idx, key in enumerate(ordered_keys):
            if key not in saved:
                continue
            r, c = divmod(idx, cols)
            x0, y0 = c * tile_w, r * tile_h
            with Image.open(saved[key]) as tile:
                resized = tile.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
                grid.paste(resized, (x0, y0))
            # 角落贴视角文字标签
            label = key.upper()
            draw.rectangle([x0 + 8, y0 + 8, x0 + 130, y0 + 34], fill=(20, 20, 20))
            draw.text((x0 + 16, y0 + 14), label, fill=(255, 255, 255))

        grid_path = out_dir / "overview_grid.png"
        grid.save(grid_path, "PNG")
        saved["overview_grid"] = str(grid_path)

    return saved


def _read_stl_triangles(stl_path: Path) -> List[Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]]:
    """解析二进制或 ASCII STL，返回三角形顶点列表 [(v1, v2, v3), ...]"""
    data = stl_path.read_bytes()
    if len(data) >= 84:
        tri_count = struct.unpack_from("<I", data, 80)[0]
        expected_len = 84 + tri_count * 50
        if expected_len == len(data):
            tris = []
            offset = 84
            for _ in range(tri_count):
                vals = struct.unpack_from("<12fH", data, offset)
                v1 = (vals[3], vals[4], vals[5])
                v2 = (vals[6], vals[7], vals[8])
                v3 = (vals[9], vals[10], vals[11])
                tris.append((v1, v2, v3))
                offset += 50
            return tris

    # ASCII STL 回退解析
    text = data.decode("utf-8", errors="ignore")
    tris = []
    cur: List[Tuple[float, float, float]] = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("vertex "):
            parts = s.split()
            if len(parts) == 4:
                cur.append((float(parts[1]), float(parts[2]), float(parts[3])))
                if len(cur) == 3:
                    tris.append((cur[0], cur[1], cur[2]))
                    cur = []
    return tris


def analyze_stl_printability(
    doc: Any,
    out_dir: Path,
    up_axis: str = "y",
    overhang_deg: float = 45.0,
) -> Dict[str, Any]:
    """
    静默导出临时 STL 副本并定量分析：
    - 底层着床面积（接触构建板高度 min + 0.35mm 内的朝下面积）
    - >overhang_deg (默认 45°) 及 >60° 的悬空总面积与占比
    - 按高度分段（每 10mm 一档）聚类主要悬空区及其 X/Y/Z 坐标范围
    """
    tmp_stl = out_dir / "_temp_check.stl"
    # swSaveAsOptions_Copy = 2，不改变原活动文档路径
    ret = doc.SaveAs3(str(tmp_stl.resolve()), 0, 2)
    if ret != 0 or not tmp_stl.is_file():
        return {"error": f"临时 STL 导出失败 (ret={ret})"}

    try:
        tris = _read_stl_triangles(tmp_stl)
    finally:
        try:
            tmp_stl.unlink()
        except OSError:
            pass

    if not tris:
        return {"error": "STL 中未读取到有效三角面片。"}

    axis_idx = {"x": 0, "y": 1, "z": 2}[up_axis.lower()]

    # 自动检测 STL 坐标尺度（通常 SolidWorks 导出为 mm；若最大跨度 < 1 则按 m 转 mm）
    all_pts = [p for tri in tris for p in tri]
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    max_span = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    scale = 1000.0 if max_span < 2.0 else 1.0

    up_vals = [p[axis_idx] * scale for p in all_pts]
    up_min = min(up_vals)
    up_max = max(up_vals)

    total_area = 0.0
    bed_contact_area = 0.0
    overhang_45_area = 0.0
    overhang_60_area = 0.0
    overhang_90_horizontal_area = 0.0  # 近水平纯悬空 (角度 > 80°)

    # cos(theta_from_down): 与竖直向下向量 (0, -1, 0) 的夹角越小越陡峭悬空
    # 传统打印定义：与竖直墙面夹角 > 45° 即法向量向下分量 nz < -sin(45°) = -0.7071?
    # 注意几何推导：
    # - 水平朝下面（纯悬空，90° overhang）：法向量 = (0, -1, 0)，n_up = -1.0
    # - 竖直墙面（0° overhang）：法向量水平，n_up = 0.0
    # - 与竖直面倾斜 alpha 度的悬空面：法向量与竖直向下夹角 = (90° - alpha)，故 n_up = -sin(alpha)！
    #   alpha = 45° -> n_up = -sin(45°) = -0.7071（但对斜底面：alpha 越大越水平，n_up 越接近 -1）
    #   alpha = 60° -> n_up = -sin(60°) = -0.8660
    #   alpha = 80° -> n_up = -sin(80°) = -0.9848
    thresh_custom = -math.sin(math.radians(overhang_deg))
    thresh_60 = -math.sin(math.radians(60.0))
    thresh_80 = -math.sin(math.radians(80.0))

    # 按高度区间（10mm）聚合悬空热区
    band_stats: Dict[int, Dict[str, Any]] = defaultdict(
        lambda: {"area_mm2": 0.0, "xmin": 1e9, "xmax": -1e9, "ymin": 1e9, "ymax": -1e9, "zmin": 1e9, "zmax": -1e9}
    )

    for v1, v2, v3 in tris:
        p1 = (v1[0] * scale, v1[1] * scale, v1[2] * scale)
        p2 = (v2[0] * scale, v2[1] * scale, v2[2] * scale)
        p3 = (v3[0] * scale, v3[1] * scale, v3[2] * scale)

        e1 = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
        e2 = (p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2])
        cx = e1[1] * e2[2] - e1[2] * e2[1]
        cy = e1[2] * e2[0] - e1[0] * e2[2]
        cz = e1[0] * e2[1] - e1[1] * e2[0]
        norm = math.sqrt(cx * cx + cy * cy + cz * cz)
        if norm < 1e-12:
            continue
        area = 0.5 * norm
        total_area += area

        n_up = (cx, cy, cz)[axis_idx] / norm
        tri_up_avg = (p1[axis_idx] + p2[axis_idx] + p3[axis_idx]) / 3.0
        tri_up_max = max(p1[axis_idx], p2[axis_idx], p3[axis_idx])

        # 接触底板判断：位于最低高度 + 0.4mm 以内且朝下
        if tri_up_max <= up_min + 0.4 and n_up < -0.5:
            bed_contact_area += area
            continue

        # 悬空判断（排除底板面）
        if tri_up_avg > up_min + 0.5 and n_up < thresh_custom:
            overhang_45_area += area
            if n_up < thresh_60:
                overhang_60_area += area
            if n_up < thresh_80:
                overhang_90_horizontal_area += area

            rel_h = tri_up_avg - up_min
            band = int(rel_h // 10.0) * 10
            st = band_stats[band]
            st["area_mm2"] += area
            for p in (p1, p2, p3):
                st["xmin"] = min(st["xmin"], p[0])
                st["xmax"] = max(st["xmax"], p[0])
                st["ymin"] = min(st["ymin"], p[1])
                st["ymax"] = max(st["ymax"], p[1])
                st["zmin"] = min(st["zmin"], p[2])
                st["zmax"] = max(st["zmax"], p[2])

    # 按悬空面积降序排列主要悬空高度段
    hotspots = []
    for band, st in sorted(band_stats.items(), key=lambda kv: kv[1]["area_mm2"], reverse=True):
        if st["area_mm2"] < 5.0:
            continue
        hotspots.append(
            {
                "height_band_mm": f"{band}~{band + 10} mm",
                "overhang_area_mm2": round(st["area_mm2"], 1),
                "x_range_mm": [round(st["xmin"], 1), round(st["xmax"], 1)],
                "y_range_mm": [round(st["ymin"], 1), round(st["ymax"], 1)],
                "z_range_mm": [round(st["zmin"], 1), round(st["zmax"], 1)],
            }
        )

    # 估算外包底面积，用于评估着床稳定性
    footprint_axes = [i for i in (0, 1, 2) if i != axis_idx]
    spans = [
        (max(xs) - min(xs)) * scale,
        (max(ys) - min(ys)) * scale,
        (max(zs) - min(zs)) * scale,
    ]
    bbox_footprint = spans[footprint_axes[0]] * spans[footprint_axes[1]]

    return {
        "up_axis": up_axis.lower(),
        "triangle_count": len(tris),
        "height_range_mm": [round(up_min, 2), round(up_max, 2)],
        "total_surface_area_mm2": round(total_area, 1),
        "bed_contact_area_mm2": round(bed_contact_area, 1),
        "bed_contact_vs_footprint_pct": round(
            (bed_contact_area / bbox_footprint * 100.0) if bbox_footprint > 0 else 0.0, 2
        ),
        "overhang_threshold_deg": overhang_deg,
        "overhang_above_threshold_mm2": round(overhang_45_area, 1),
        "overhang_above_threshold_pct": round(
            (overhang_45_area / total_area * 100.0) if total_area > 0 else 0.0, 2
        ),
        "overhang_above_60deg_mm2": round(overhang_60_area, 1),
        "horizontal_unsupported_mm2": round(overhang_90_horizontal_area, 1),
        "top_overhang_hotspots": hotspots[:8],
    }


def check_bed_fit(bbox: Dict[str, float], bed_spec: str, up_axis: str) -> Dict[str, Any]:
    """校验零件尺寸是否超出打印机成型空间"""
    parts = [float(x) for x in bed_spec.lower().split("x")]
    if len(parts) != 3:
        raise ValueError(f"无效的打印平台尺寸格式: {bed_spec}，应为 LxWxH（如 220x220x250）")
    bed_l, bed_w, bed_h = parts

    sx, sy, sz = bbox["size_x_mm"], bbox["size_y_mm"], bbox["size_z_mm"]
    if up_axis.lower() == "y":
        part_h = sy
        part_plan = sorted([sx, sz], reverse=True)
    elif up_axis.lower() == "z":
        part_h = sz
        part_plan = sorted([sx, sy], reverse=True)
    else:
        part_h = sx
        part_plan = sorted([sy, sz], reverse=True)

    bed_plan = sorted([bed_l, bed_w], reverse=True)
    fits_plan = part_plan[0] <= bed_plan[0] and part_plan[1] <= bed_plan[1]
    fits_height = part_h <= bed_h
    fits = fits_plan and fits_height

    return {
        "printer_bed_mm": [bed_l, bed_w, bed_h],
        "up_axis": up_axis.lower(),
        "part_footprint_mm": [round(part_plan[0], 2), round(part_plan[1], 2)],
        "part_height_mm": round(part_h, 2),
        "fits_in_bed": fits,
        "exceeds_footprint": not fits_plan,
        "exceeds_height": not fits_height,
        "utilization_pct": {
            "length": round(part_plan[0] / bed_plan[0] * 100.0, 1),
            "width": round(part_plan[1] / bed_plan[1] * 100.0, 1),
            "height": round(part_h / bed_h * 100.0, 1),
        },
    }


def run_inspection(
    out_dir: Path,
    bed_spec: str = "220x220x250",
    up_axis: str = "y",
    min_wall_mm: float = 1.6,
    overhang_deg: float = 45.0,
    part_file: Optional[str] = None,
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sw, doc = connect_active_solidworks(part_file=part_file)

    title = str(_get_or_call(doc, "GetTitle"))
    path = str(_get_or_call(doc, "GetPathName") or "")
    rev = str(_get_or_call(sw, "RevisionNumber"))

    bbox = extract_bounding_box(doc)
    mass = extract_mass_properties(doc)
    bodies = extract_bodies(doc)
    features, dim_warnings = extract_features_and_dims(doc, min_wall_mm=min_wall_mm)
    bed_check = check_bed_fit(bbox, bed_spec=bed_spec, up_axis=up_axis)
    mesh = analyze_stl_printability(
        doc, out_dir=out_dir, up_axis=up_axis, overhang_deg=overhang_deg
    )
    views = export_views_and_grid(sw, doc, out_dir=out_dir)

    # 汇总初步风险提示供 Agent 结合截图细化
    auto_findings: List[Dict[str, Any]] = []
    if not bed_check["fits_in_bed"]:
        auto_findings.append(
            {
                "category": "尺寸超限",
                "severity": "high",
                "detail": f"模型尺寸超出目标打印机平台 {bed_spec} mm，需缩放或分件打印。",
            }
        )
    if bodies.get("body_count", 0) > 1:
        auto_findings.append(
            {
                "category": "多实体未合并",
                "severity": "high",
                "detail": f"检测到 {bodies['body_count']} 个独立实体，需核查是否存在悬浮分离部件或漏勾选合并结果。",
            }
        )
    if "bed_contact_vs_footprint_pct" in mesh and mesh["bed_contact_vs_footprint_pct"] < 5.0:
        auto_findings.append(
            {
                "category": "底面着床面积过小",
                "severity": "high",
                "detail": f"底层着床面积仅 {mesh['bed_contact_area_mm2']} mm²（占投影面积 {mesh['bed_contact_vs_footprint_pct']}%），打印极易倾倒或翘边，建议切平底部或启用 Brim/Raft。",
            }
        )
    if "overhang_above_60deg_mm2" in mesh and mesh["overhang_above_60deg_mm2"] > 100.0:
        auto_findings.append(
            {
                "category": "大角度悬空/水平桥接",
                "severity": "high",
                "detail": f">60° 严重悬空面积达 {mesh['overhang_above_60deg_mm2']} mm²（其中近水平纯悬空 {mesh['horizontal_unsupported_mm2']} mm²），必须启用支撑或调整结构/分件。",
            }
        )
    elif "overhang_above_threshold_mm2" in mesh and mesh["overhang_above_threshold_mm2"] > 50.0:
        auto_findings.append(
            {
                "category": "中等角度悬空",
                "severity": "medium",
                "detail": f">{overhang_deg}° 悬空面积为 {mesh['overhang_above_threshold_mm2']} mm²，建议局部加支撑或加大倒角过渡。",
            }
        )

    report = {
        "solidworks_revision": rev,
        "document": {"title": title, "path": path},
        "bounding_box_mm": bbox,
        "bed_check": bed_check,
        "mass_properties": mass,
        "bodies": bodies,
        "mesh_analysis": mesh,
        "auto_findings": auto_findings,
        "dimension_warnings": dim_warnings,
        "feature_count": len(features),
        "features": features,
        "screenshots": views,
    }

    report_path = out_dir / "inspection_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["report_json_path"] = str(report_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="SolidWorks 3D 打印可行性检查采集工具")
    parser.add_argument(
        "--out",
        default="",
        help="报告与截图输出目录（省略则在系统临时目录自动创建）",
    )
    parser.add_argument(
        "--bed",
        default="220x220x250",
        help="目标打印机成型尺寸 LxWxH (mm)，默认 220x220x250",
    )
    parser.add_argument(
        "--up-axis",
        choices=["x", "y", "z"],
        default="y",
        help="打印竖直向上轴向（SolidWorks 零件默认 y，部分导出件为 z）",
    )
    parser.add_argument(
        "--min-wall",
        type=float,
        default=1.6,
        help="最小安全壁厚阈值 (mm)，默认 1.6",
    )
    parser.add_argument(
        "--overhang-deg",
        type=float,
        default=45.0,
        help="悬空角度阈值 (deg)，默认 45",
    )
    parser.add_argument(
        "--file",
        default="",
        help="可选：指定 .SLDPRT 文件路径；若 SolidWorks 未运行则自动启动并打开该零件",
    )
    args = parser.parse_args()

    out_dir = (
        Path(args.out).resolve()
        if args.out
        else Path(tempfile.mkdtemp(prefix="sw_3dprint_check_"))
    )
    report = run_inspection(
        out_dir=out_dir,
        bed_spec=args.bed,
        up_axis=args.up_axis,
        min_wall_mm=args.min_wall,
        overhang_deg=args.overhang_deg,
        part_file=args.file or None,
    )
    # 控制台输出紧凑摘要（完整特征明细保存在 inspection_report.json）
    compact = {k: v for k, v in report.items() if k != "features"}
    compact["feature_names"] = [f["name"] for f in report["features"]]
    print(json.dumps(compact, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
