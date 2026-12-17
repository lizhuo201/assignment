#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
SolidWorks 3D 打印可行性检查脚本。

用法:
    python check_3d_print.py --part <model.SLDPRT> --out <report_dir>
    python check_3d_print.py                # 检查后台 SolidWorks 当前活动零件

流程:
    1) 通过 COM 附着 / 打开 SolidWorks 零件；
    2) 读取外包尺寸、特征树、关键尺寸；
    3) 隐藏基准面导出多视角截图；
    4) 导出 STL 做网格分析（体积、表面积、悬空面积、局部壁厚）；
    5) 输出 report.md + data.json + images/。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import struct
import sys
import time
from pathlib import Path

import numpy as np

try:
    import win32com.client
    import pythoncom
except Exception as _e:  # pragma: no cover
    print("ERROR: 需要 pywin32：pip install pywin32", _e)
    raise

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

PROG_IDS = ("SldWorks.Application.33", "SldWorks.Application.32", "SldWorks.Application")

VIEW_IDS = {
    "isometric": 7, "front": 1, "back": 2, "left": 3,
    "right": 4, "top": 5, "bottom": 6,
}

# 特征名关键词 -> 风险类别（启发式，用于把几何风险落到具体特征名上）
KEYWORDS = {
    "thin_wall": ("壁", "墙", "壳"),
    "small": ("镜杆", "镜面", "排气管", "警示灯", "灯座", "细杆", "悬臂", "细长"),
    "overhang": ("车顶", "顶", "底盘", "机罩", "驾驶室", "轮", "悬臂"),
}


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _com_variant_i4(value=0):
    return win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, value)


def _empty_dispatch_variant():
    return win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)


def connect_solidworks():
    """优先附着后台已运行的 SolidWorks 隐藏实例，否则启动。"""
    last_err = None
    for pid in PROG_IDS:
        try:
            sw = win32com.client.GetActiveObject(pid)
            return sw, pid, "attached"
        except Exception as e:
            last_err = e
    for pid in PROG_IDS:
        try:
            sw = win32com.client.Dispatch(pid)
            try:
                # 如果本脚本启动的新实例，保持后台运行
                if int(sw.GetDocumentCount) == 0:
                    sw.Visible = False
            except Exception:
                pass
            return sw, pid, "dispatch"
        except Exception as e:
            last_err = e
    raise RuntimeError(f"无法连接 SolidWorks COM: {last_err}")


def open_part(sw, part_path):
    """打开/定位零件，返回 (model, opened_by_script)。"""
    target = os.path.normcase(os.path.abspath(part_path))
    doc = sw.ActiveDoc
    if doc is not None:
        try:
            cur = os.path.normcase(os.path.abspath(doc.GetPathName))
            if cur == target:
                return doc, False
        except Exception:
            pass
    errors = _com_variant_i4(0)
    warnings = _com_variant_i4(0)
    doc = sw.OpenDoc6(os.path.abspath(part_path), 1, 0, "", errors, warnings)
    if doc is None:
        raise RuntimeError(f"打开零件失败 (err={errors.value}, warn={warnings.value}): {part_path}")
    return doc, True


def _idiff_mm(box):
    return [round(float(v) * 1000.0, 3) for v in box]


def read_bbox_mm(doc):
    box = doc.GetPartBox(True)
    if box is None or len(box) < 6:
        raise RuntimeError("GetPartBox 返回为空")
    v = _idiff_mm(box)
    # GetPartBox: xmin, ymin, zmin, xmax, ymax, zmax
    return {
        "xmin": v[0], "ymin": v[1], "zmin": v[2],
        "xmax": v[3], "ymax": v[4], "zmax": v[5],
        "dx": round(v[3] - v[0], 3),
        "dy": round(v[4] - v[1], 3),
        "dz": round(v[5] - v[2], 3),
        "raw_m": list(map(float, box)),
    }


def _feature_health(feature):
    code = None
    try:
        c = feature.GetErrorCode
        code = int(c() if callable(c) else c)
    except Exception:
        try:
            c = feature.GetErrorCode2(True)
            code = int(c)
        except Exception:
            pass
    if code is None:
        return "unknown", None
    return ("healthy" if code == 0 else "warning"), code


def read_features(doc):
    features = []
    f = doc.FirstFeature
    while f is not None:
        try:
            name = f.Name
            ftype = f.GetTypeName2
        except Exception:
            f = f.GetNextFeature
            continue
        health, code = _feature_health(f)
        dims = []
        try:
            dd = f.GetFirstDisplayDimension
            guard = 0
            while dd is not None and guard < 50:
                guard += 1
                try:
                    dim = dd.GetDimension2(0)
                    if dim is not None:
                        nm = dim.Name
                        val = dim.SystemValue
                        dims.append({"name": str(nm), "value_mm": round(float(val) * 1000.0, 3)})
                except Exception:
                    pass
                try:
                    dd = dd.GetNext
                except Exception:
                    break
        except Exception:
            pass
        # 只记录设计特征/草图，跳过文件夹类节点
        if ftype and (ftype.endswith("Folder") or ftype in ("RefPlane", "OriginProfileFeature", "ConfigTableFolder")):
            f = f.GetNextFeature
            continue
        features.append({
            "name": name, "type": ftype, "health": health,
            "error_code": code, "dimensions": dims,
        })
        f = f.GetNextFeature
    return features


def export_stl(doc, out_path):
    try:
        doc.SetUserPreferenceIntegerValue(78, 0)  # swSTLQuality fine
    except Exception:
        pass
    errors = _com_variant_i4(0)
    warnings = _com_variant_i4(0)
    ok = doc.Extension.SaveAs(os.path.abspath(str(out_path)), 0, 1,
                              _empty_dispatch_variant(), errors, warnings)
    return bool(ok), int(errors.value), int(warnings.value)


def export_views(doc, out_dir, stem, views):
    """隐藏基准面后导出多视角 BMP -> PNG。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    old = {}
    for pref in (5, 6, 4):  # Pl-anes / Origins / Axes
        try:
            old[pref] = bool(doc.GetUserPreferenceToggle(pref))
            doc.SetUserPreferenceToggle(pref, False)
        except Exception:
            pass
    paths = []
    for v in views:
        vid = VIEW_IDS.get(v.lower())
        if vid is None:
            continue
        try:
            doc.ClearSelection2(True)
            doc.ShowNamedView2("", vid)
            try:
                doc.ViewZoomtofit2
            except Exception:
                pass
            bmp = out_dir / f"{stem}_{v}.bmp"
            ok = doc.SaveBMP(str(bmp), 1600, 1000)
            if ok and bmp.exists():
                png = out_dir / f"{stem}_{v}.png"
                if Image is not None:
                    Image.open(bmp).save(png)
                else:
                    png = bmp
                paths.append(str(png))
        except Exception as e:
            print(f"  [warn] 视图 {v} 导出失败: {e}")
    for pref, val in old.items():
        try:
            doc.SetUserPreferenceToggle(pref, val)
        except Exception:
            pass
    return paths


# ---------------- STL 读取与网格分析 ----------------

def read_stl(path):
    path = Path(path)
    data = path.read_bytes()
    if data[:5].lower() == b"solid" and b"facet" in data[:400].lower():
        # ASCII STL
        tris = []
        for line in data.decode("utf-8", "ignore").splitlines():
            parts = line.strip().split()
            if len(parts) >= 4 and parts[0].lower() == "vertex":
                tris.append([float(parts[1]), float(parts[2]), float(parts[3])])
        arr = np.array(tris, dtype=np.float64).reshape(-1, 3, 3)
    else:
        n = struct.unpack("<I", data[80:84])[0]
        dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("attr", "<u2")])
        rec = np.frombuffer(data, dtype=dt, count=n, offset=84)
        arr = rec["v"].astype(np.float64)
    if arr.size == 0:
        raise RuntimeError("STL 为空")
    # 单位自适应：若最大尺寸 < 5 视为米，转 mm
    extent = float(np.ptp(arr.reshape(-1, 3), axis=0).max())
    if extent < 5.0:
        arr = arr * 1000.0
    return arr


def mesh_stats(tris):
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    cross = np.cross(v1 - v0, v2 - v0)
    area = 0.5 * np.linalg.norm(cross, axis=1)
    normals = cross / np.maximum(2.0 * area[:, None], 1e-12)
    vol = float(np.sum(v0 * np.cross(v1, v2)) / 6.0)
    if vol < 0:
        tris = tris[:, [0, 2, 1]]
        v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
        cross = np.cross(v1 - v0, v2 - v0)
        area = 0.5 * np.linalg.norm(cross, axis=1)
        normals = cross / np.maximum(2.0 * area[:, None], 1e-12)
        vol = -vol
    return {
        "tris": tris, "area": area, "normals": normals,
        "volume_mm3": vol, "area_mm2": float(area.sum()),
        "tri_count": int(len(tris)),
    }


def local_thickness_mm(tris, normals, area, max_samples=1800):
    """沿 -法线 向体内打射线，取首次离开实体距离作为局部厚度。"""
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    e1 = v1 - v0
    e2 = v2 - v0
    N = len(tris)
    if N > max_samples:
        idx = np.linspace(0, N - 1, max_samples).astype(int)
    else:
        idx = np.arange(N)
    thickness = np.full(len(idx), np.nan)
    for k, i in enumerate(idx):
        c = (v0[i] + v1[i] + v2[i]) / 3.0
        d = -normals[i]
        origin = c + d * 0.02  # 进入实体 0.02mm
        pvec = np.cross(d, e2)
        det = np.einsum("ij,ij->i", e1, pvec)
        good = np.abs(det) > 1e-12
        if not good.any():
            continue
        inv = np.zeros_like(det)
        inv[good] = 1.0 / det[good]
        tvec = origin - v0
        u = np.einsum("ij,ij->i", tvec, pvec) * inv
        qvec = np.cross(tvec, e1)
        v = (qvec @ d) * inv
        t = np.einsum("ij,ij->i", e2, qvec) * inv
        valid = good & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.0 + 1e-6) & (t > 0.05)
        if valid.any():
            thickness[k] = float(t[valid].min())
    return idx, thickness


def overhang_stats(normals, area, up_axis, angle_deg):
    ax = {"x": 0, "y": 1, "z": 2}[up_axis.lower()]
    mask = normals[:, ax] < -math.cos(math.radians(angle_deg))
    return mask, float(area[mask].sum()), float(area[mask].sum() / max(area.sum(), 1e-12))


def cluster_regions(tris, area, mask, up_axis, top_n=6):
    """按 20mm 网格分桶聚合同类悬空三角，输出主要区域。"""
    idx = np.where(mask)[0]
    if len(idx) == 0:
        return []
    centroids = tris[idx].mean(axis=1)
    keys = np.round(centroids / 20.0).astype(int)
    buckets = {}
    for k, j in zip(map(tuple, keys), idx):
        b = buckets.setdefault(k, {"area": 0.0, "pts": []})
        b["area"] += float(area[j])
    out = []
    for k, b in sorted(buckets.items(), key=lambda kv: -kv[1]["area"])[:top_n]:
        member = np.where((keys == np.array(k)).all(axis=1))[0]
        pts = centroids[member]
        verts = tris[idx[member]].reshape(-1, 3)
        out.append({
            "area_mm2": round(b["area"], 1),
            "center_mm": [round(float(x), 1) for x in pts.mean(axis=0)],
            "bbox_mm": [[round(float(verts[:, d].min()), 1), round(float(verts[:, d].max()), 1)] for d in range(3)],
        })
    return out


def match_feature_names(features, keywords):
    names = []
    for f in features:
        nm = f["name"]
        if any(k in nm for k in keywords) and nm not in names:
            names.append(nm)
    return names


def build_report(args, out_dir, part_path, bbox, features, mesh, thickness_info,
                 overhang_mask, overhang_area, overhang_ratio, regions, view_paths, stl_path):
    up = args.up_axis.upper()
    dx, dy, dz = bbox["dx"], bbox["dy"], bbox["dz"]
    bx, by, bz = (float(v) for v in args.bed.split(","))
    pct = max(dx / bx, dy / by, dz / bz)
    size_ok = (dx <= bx and dy <= by and dz <= bz)
    size_warn = pct > 0.9

    idx, thickness = thickness_info
    valid = thickness[~np.isnan(thickness)]
    tmin = float(valid.min()) if len(valid) else float("nan")
    tmedian = float(np.median(valid)) if len(valid) else float("nan")
    thin_mask = (~np.isnan(thickness)) & (thickness < args.min_wall)
    thin_area = float(mesh["area"][idx[thin_mask]].sum()) if len(idx) else 0.0
    thin_names = match_feature_names(features, KEYWORDS["thin_wall"])
    small_names = match_feature_names(features, KEYWORDS["small"])
    over_names = match_feature_names(features, KEYWORDS["overhang"])

    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = []
    a = lines.append
    a("# SolidWorks 3D 打印可行性检查报告")
    a("")
    a(f"- **检查时间**：{now}")
    a(f"- **零件**：`{part_path}`")
    a(f"- **打印成型空间**：{bx:.0f} × {by:.0f} × {bz:.0f} mm；**摆放竖直轴**：{up}")
    a(f"- **检查阈值**：薄壁 < {args.min_wall} mm；悬空 > {args.overhang_angle}°；细小结构直径 < {args.small_diameter} mm")
    a("")
    a("## 1. 模型基本数据（SolidWorks COM）")
    a("")
    a("| 项目 | 数值 |")
    a("|---|---|")
    a(f"| 外包尺寸 X × Y × Z | **{dx:.1f} × {dy:.1f} × {dz:.1f} mm** |")
    a(f"| 包围盒范围 | X[{bbox['xmin']:.1f}, {bbox['xmax']:.1f}] Y[{bbox['ymin']:.1f}, {bbox['ymax']:.1f}] Z[{bbox['zmin']:.1f}, {bbox['zmax']:.1f}] |")
    a(f"| 三角面片数 | {mesh['tri_count']} |")
    a(f"| 体积 | {mesh['volume_mm3']/1000.0:.1f} cm³ ({mesh['volume_mm3']:.0f} mm³) |")
    a(f"| 表面积 | {mesh['area_mm2']:.0f} mm² |")
    a("")
    a("## 2. 特征树与关键尺寸（COM）")
    a("")
    a(f"共读取到 **{len(features)}** 个设计特征/草图节点（已跳过文件夹节点）。COM 显示尺寸为特征驱动尺寸，部分拉伸的 D1 是草图/基准面偏置，实际壁厚以 §3.2 网格分析为准。")
    a("")
    a("| 特征名 | 类型 | 健康 | 显示尺寸 (mm) |")
    a("|---|---|---|---|")
    for f in features[:80]:
        dims = ", ".join(f"{d['name']}={d['value_mm']}" for d in f["dimensions"]) or "-"
        mark = "✅" if f["health"] == "healthy" else ("⚠️" if f["health"] == "warning" else "?")
        a(f"| {f['name']} | {f['type']} | {mark} | {dims} |")
    if len(features) > 80:
        a(f"| …共 {len(features)} 条，详见 data.json | | | |")
    a("")
    a("## 3. 3D 打印风险判定")
    a("")
    # 3.1 尺寸
    a("### 3.1 尺寸超限 / 余量")
    a("")
    if not size_ok:
        a(f"- ❌ **FAIL**：外包尺寸 {dx:.1f}×{dy:.1f}×{dz:.1f} mm 超出成型空间 {bx:.0f}×{by:.0f}×{bz:.0f} mm。建议缩小比例、分件打印或更换更大打印机。")
    elif size_warn:
        a(f"- ⚠️ **WARN**：最大方向占用成型空间的 {pct*100:.0f}%，接近上限。建议预留 ≥10% 余量，或旋转摆放。")
    else:
        a(f"- ✅ **PASS**：最大方向占用成型空间的 {pct*100:.0f}%，可放入 {bx:.0f}×{by:.0f}×{bz:.0f} mm 成型空间。")
    a("")
    # 3.2 薄壁
    a("### 3.2 薄壁 / 局部厚度")
    a("")
    if tmin < args.min_wall:
        sev = "FAIL" if tmin < 1.5 else "WARN"
        mark2 = "❌" if sev == "FAIL" else "⚠️"
        a(f"- {mark2} **{sev}**：网格局部最小厚度 **{tmin:.2f} mm**，中位厚度 {tmedian:.2f} mm；低于阈值 {args.min_wall} mm 的面积约 {thin_area:.0f} mm²。")
        if thin_names:
            a(f"- 对应特征（按特征树名称匹配“壁/墙/壳”）：**{', '.join(thin_names)}**。")
        a("- 修改建议：把薄壁加厚到 **≥ 2.5–3 mm**（如 `FT_驾驶室_前壁` 从 2 mm 加到 3 mm）；或把薄壁拆成单独零件打印后装配。")
    else:
        a(f"- ✅ **PASS**：网格局部最小厚度 {tmin:.2f} mm ≥ {args.min_wall} mm（中位 {tmedian:.2f} mm）。")
    a("")
    # 3.3 悬空
    a("### 3.3 大角度悬空")
    a("")
    sev = "FAIL" if overhang_ratio > 0.10 or overhang_area > 5000 else ("WARN" if overhang_ratio > 0.03 or overhang_area > 500 else "PASS")
    mark = {"FAIL": "❌", "WARN": "⚠️", "PASS": "✅"}[sev]
    a(f"- {mark} **{sev}**：法线朝下且夹角 > {args.overhang_angle}° 的悬空面积 **{overhang_area:.0f} mm²**，占表面积 **{overhang_ratio*100:.1f}%**。")
    if over_names:
        a(f"- 涉及特征（按名称关键词匹配）：**{', '.join(over_names)}**。")
    if regions:
        a("- 主要悬空区域（20mm 网格聚类）：")
        for r in regions:
            a(f"  - 面积 {r['area_mm2']:.0f} mm²，中心 ({r['center_mm'][0]:.0f}, {r['center_mm'][1]:.0f}, {r['center_mm'][2]:.0f}) mm，范围 X{r['bbox_mm'][0]} Y{r['bbox_mm'][1]} Z{r['bbox_mm'][2]}")
    a("- 修改建议：对照切片预览给这些区域加**树状支撑**；能改设计的部位做 **45° 倒角/斜坡**（如车顶边缘、轮缘）；车轮侧卧大幅悬空时建议把车轴/车轮改为分件打印后组装。")
    a("")
    # 3.4 细小悬挑
    a("### 3.4 细小悬挑 / 细长结构")
    a("")
    if small_names:
        a(f"- ⚠️ **WARN**：特征树中存在细小/细长结构：**{', '.join(small_names)}**。")
    else:
        a("- 未从特征树名称中匹配到镜杆/排气管/警示灯等细小结构，请结合截图复核。")
    a(f"- 判定阈值：等效直径 < {args.small_diameter} mm 属于易断风险。建议镜杆直径加大到 **≥4 mm**（或改分件打印）、排气管/警示灯底部加圆角或加厚连接，打印方向尽量让细杆沿层高方向。")
    a("")
    # 3.5 截图
    a("## 4. 多视角截图")
    a("")
    for p in view_paths:
        rel = os.path.relpath(p, out_dir).replace("\\", "/")
        a(f"- `{rel}`")
    a("")
    a("## 5. 结论")
    a("")
    fails = []
    if not size_ok:
        fails.append("尺寸超限")
    if tmin < args.min_wall:
        fails.append("薄壁")
    if sev == "FAIL":
        fails.append("大角度悬空")
    if small_names:
        fails.append("细小悬挑结构")
    if fails:
        a(f"❌ **风险汇总：{'、'.join(fails)}**。建议按第 3 节逐项修改后再切片验证。")
    else:
        a("✅ 未发现阻断性打印风险；仍建议在切片软件中确认支撑和首层粘附。")
    a("")
    a("> 本报告由启发式几何分析 + 特征树名称匹配自动生成，阈值可通过命令行调整；不替代切片软件预览和工程师复核。")
    report_text = "\n".join(lines) + "\n"

    data = {
        "timestamp": now,
        "part": str(part_path),
        "bed_mm": [bx, by, bz],
        "up_axis": up,
        "bbox_mm": bbox,
        "features": features,
        "mesh": {
            "tri_count": mesh["tri_count"],
            "volume_mm3": mesh["volume_mm3"],
            "area_mm2": mesh["area_mm2"],
        },
        "thickness_mm": {
            "min": tmin, "median": tmedian,
            "samples": int(len(valid)),
            "thin_area_mm2": thin_area,
            "thin_threshold": args.min_wall,
        },
        "overhang": {
            "angle": args.overhang_angle,
            "area_mm2": overhang_area,
            "ratio": overhang_ratio,
            "regions": regions,
        },
        "features_matched": {
            "thin": thin_names, "small": small_names, "overhang": over_names,
        },
        "views": view_paths,
        "stl": str(stl_path),
    }
    return report_text, data


def main(argv=None):
    _configure_stdio()
    ap = argparse.ArgumentParser(description="SolidWorks 3D 打印可行性检查")
    ap.add_argument("--part", default="", help="SLDPRT 路径；省略则用当前活动文档")
    ap.add_argument("--out", default="./print_check_out", help="输出目录")
    ap.add_argument("--bed", default="220,220,250", help="成型空间 X,Y,Z（mm）")
    ap.add_argument("--up-axis", default="y", choices=["x", "y", "z"])
    ap.add_argument("--min-wall", type=float, default=2.5)
    ap.add_argument("--overhang-angle", type=float, default=45.0)
    ap.add_argument("--small-diameter", type=float, default=4.0)
    ap.add_argument("--views", default="isometric,front,top,right,left,back")
    ap.add_argument("--no-views", action="store_true")
    args = ap.parse_args(argv)

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[1/5] 连接 SolidWorks COM ...")
    sw, pid, how = connect_solidworks()
    print(f"      使用 {pid} ({how})")
    part_path = args.part.strip()
    if not part_path:
        doc = sw.ActiveDoc
        if doc is None:
            raise SystemExit("没有活动文档，请提供 --part")
        part_path = doc.GetPathName
    else:
        doc, _ = open_part(sw, part_path)
    stem = Path(part_path).stem
    print(f"[2/5] 读取 COM 数据: {doc.GetTitle}")

    bbox = read_bbox_mm(doc)
    features = read_features(doc)
    print(f"      外包尺寸 {bbox['dx']} x {bbox['dy']} x {bbox['dz']} mm，特征 {len(features)} 条")

    stl_path = out_dir / f"{stem}.stl"
    print("[3/5] 导出 STL 与多视角截图 ...")
    ok, err, warn = export_stl(doc, stl_path)
    if not ok or not stl_path.exists():
        raise RuntimeError(f"STL 导出失败 err={err} warn={warn}")
    view_paths = []
    if not args.no_views:
        views = [v.strip() for v in args.views.split(",") if v.strip()]
        view_paths = export_views(doc, out_dir / "images", stem, views)
        print(f"      截图 {len(view_paths)} 张")

    print("[4/5] 网格分析 ...")
    tris = read_stl(stl_path)
    # SolidWorks STL 导出会把负坐标平移到正区间，按 COM bbox 平移回模型坐标系
    tris = tris + np.array([bbox["xmin"], bbox["ymin"], bbox["zmin"]], dtype=np.float64)
    mesh = mesh_stats(tris)
    idx, thickness = local_thickness_mm(tris, mesh["normals"], mesh["area"])
    oa_mask, oa_area, oa_ratio = overhang_stats(mesh["normals"], mesh["area"], args.up_axis, args.overhang_angle)
    regions = cluster_regions(mesh["tris"], mesh["area"], oa_mask, args.up_axis)
    print(f"      三角 {mesh['tri_count']}，悬空面积 {oa_area:.0f} mm² ({oa_ratio*100:.1f}%)，最小厚度 {np.nanmin(thickness):.2f} mm")

    print("[5/5] 生成报告 ...")
    report_text, data = build_report(
        args, out_dir, part_path, bbox, features, mesh,
        (idx, thickness), oa_mask, oa_area, oa_ratio, regions, view_paths, stl_path,
    )
    (out_dir / "report.md").write_text(report_text, encoding="utf-8")
    (out_dir / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"      报告: {out_dir / 'report.md'}")
    print(f"      数据: {out_dir / 'data.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
