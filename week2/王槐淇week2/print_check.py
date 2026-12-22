#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SolidWorks 3D 打印可打印性检查（“呼吸检查”）。

通过 SolidWorks COM 读取零件/装配体的特征树、关键尺寸、实体与网格，
导出多视角截图，并对常见 FDM 打印风险做几何启发式排查：
尺寸超限、壁厚过薄、大角度悬空、细小悬空结构、小孔/深孔等。

本工具不修改模型，不替代切片软件仿真；结果需工程师复核。
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import numpy as np

AXES = {
    "x": np.array([1.0, 0.0, 0.0]),
    "y": np.array([0.0, 1.0, 0.0]),
    "z": np.array([0.0, 0.0, 1.0]),
}

MM = 1000.0  # 米 -> 毫米

DEFAULT_CONFIG = {
    "name": "通用 FDM / 0.4 mm 喷嘴",
    "build_volume_mm": [220.0, 220.0, 250.0],
    "min_wall_mm": 0.8,
    "recommended_wall_mm": 1.2,
    "min_hole_mm": 1.5,
    "max_overhang_deg": 45.0,
    "small_island_area_mm2": 2.0,
    "large_flat_overhang_area_mm2": 300.0,
    "min_feature_mm": 0.8,
    "max_rays": 4000,
}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------


def _unit(vector: np.ndarray) -> np.ndarray | None:
    length = float(np.linalg.norm(vector))
    if length < 1e-12:
        return None
    return vector / length


def _safe_float(value: Any, default: float | None = None) -> float | None:
    try:
        return float(value)
    except Exception:
        return default


def _fmt_mm(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f} mm"


def _fmt_dims(dims_mm: Iterable[float]) -> str:
    return " × ".join(f"{float(v):.1f}" for v in dims_mm)


# ---------------------------------------------------------------------------
# COM 读取
# ---------------------------------------------------------------------------


def _com_imports():
    try:
        import win32com.client  # noqa: F401
        from win32com.client import VARIANT
        import pythoncom

        return win32com.client, VARIANT, pythoncom
    except Exception as exc:  # pragma: no cover - 环境相关
        raise RuntimeError(
            "缺少 pywin32/comtypes。请先执行：python -m pip install \"pywin32>=305\""
        ) from exc


def connect_solidworks(wait_seconds: int = 60):
    """连接已运行的 SolidWorks；没有实例时启动一个可见实例。"""
    win32com_client, _VARIANT, _pythoncom = _com_imports()
    sw = None
    try:
        sw = win32com_client.GetActiveObject("SldWorks.Application")
    except Exception:
        try:
            sw = win32com_client.Dispatch("SldWorks.Application")
        except Exception as exc:
            raise RuntimeError(
                "无法连接或启动 SolidWorks（COM 服务器执行失败）。"
                "请在能访问交互桌面、可启动外部进程的权限模式下运行；"
                "DSH 中请把会话权限设为“完全权限”。"
                f"原始错误：{exc}"
            ) from exc
    try:
        sw.Visible = True
    except Exception:
        pass
    # 等待 SolidWorks 完成初始化；失败也不阻塞读取。
    for _ in range(max(1, min(wait_seconds, 20))):
        try:
            if sw.ActiveDoc is not None:
                break
        except Exception:
            pass
        time.sleep(1)
    return sw


def open_document(sw, path: str):
    """打开文档（若已打开则复用），返回 (model, already_open)。"""
    win32com_client, VARIANT, pythoncom = _com_imports()
    path = os.path.abspath(path)
    if not os.path.exists(path):
        raise FileNotFoundError(f"模型不存在：{path}")

    model = None
    try:
        model = sw.GetOpenDocumentByName(path)
    except Exception:
        model = None
    if model is None:
        try:
            for doc in sw.GetDocuments() or ():
                if os.path.normcase(str(doc.GetPathName)) == os.path.normcase(path):
                    model = doc
                    break
        except Exception:
            pass
    if model is not None:
        return model, True

    ext = Path(path).suffix.lower()
    doc_type = {".sldprt": 1, ".sldasm": 2, ".slddrw": 3}.get(ext)
    if doc_type is None:
        raise ValueError(f"不支持的格式：{ext}（仅支持 SLDPRT/SLDASM）")
    errors = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warnings = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    model = sw.OpenDoc6(path, doc_type, 0, "", errors, warnings)
    if model is None:
        raise RuntimeError(
            f"打开失败：{path}（errors={errors.value}, warnings={warnings.value}）"
        )
    return model, False


def activate_document(sw, model) -> None:
    win32com_client, VARIANT, pythoncom = _com_imports()
    title = str(model.GetTitle)
    errors = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    try:
        sw.ActivateDoc3(title, False, 0, errors)
        return
    except Exception:
        pass
    try:
        sw.ActivateDoc2(title, False, errors)
    except Exception:
        pass


def iter_features(model) -> Iterable[Any]:
    try:
        feature = model.FirstFeature
    except Exception:
        return
    guard = 0
    while feature is not None and guard < 5000:
        yield feature
        try:
            feature = feature.GetNextFeature
        except Exception:
            return
        guard += 1


def _feature_type(feature) -> str:
    try:
        raw = str(feature.GetTypeName2 or "")
    except Exception:
        raw = ""
    if raw and raw != "ICE":
        raw_map = {
            "Extrusion": "拉伸凸台",
            "Cut": "拉伸切除",
            "Revolve": "旋转",
            "Fillet": "圆角",
            "Chamfer": "倒角",
            "Shell": "抽壳",
            "HoleWzd": "异型孔",
        }
        return raw_map.get(raw, raw)
    try:
        name = str(feature.Name or "")
    except Exception:
        name = ""
    mapping = (
        ("凸台-拉伸", "拉伸凸台"),
        ("切除-拉伸", "拉伸切除"),
        ("旋转", "旋转"),
        ("圆角", "圆角"),
        ("倒角", "倒角"),
        ("抽壳", "抽壳"),
        ("异型孔", "异型孔"),
        ("孔", "孔"),
        ("阵列", "阵列"),
        ("扫描", "扫描"),
        ("放样", "放样"),
        ("筋", "筋"),
    )
    for prefix, label in mapping:
        if name.startswith(prefix):
            return label
    return raw or "特征"


def _read_dimensions(feature) -> list[dict[str, Any]]:
    dims: list[dict[str, Any]] = []
    try:
        display = feature.GetFirstDisplayDimension
    except Exception:
        return dims
    guard = 0
    while display is not None and guard < 16:
        try:
            dim = display.GetDimension2(0)
            full_name = str(dim.FullName or "")
            short = full_name.split("@")[0] if "@" in full_name else full_name
            value_mm = None
            try:
                value_mm = float(dim.GetSystemValue2("")) * MM
            except Exception:
                raw = _safe_float(getattr(dim, "Value", None))
                if raw is not None:
                    # 兜底：Value 在文档单位下；本技能默认按 mm 解释并标注。
                    value_mm = raw
            dims.append(
                {
                    "name": short,
                    "full_name": full_name,
                    "value_mm": None if value_mm is None else round(value_mm, 3),
                }
            )
        except Exception:
            pass
        try:
            display = display.GetNext3
        except Exception:
            break
        guard += 1
    return dims


# ---------------------------------------------------------------------------
# 网格与特征数据
# ---------------------------------------------------------------------------


def _new_mesh_buffers():
    return {
        "v0": [],
        "v1": [],
        "v2": [],
        "feature": [],
        "body": [],
        "face": [],
        "face_kind": [],
        "chunk_body": [],
    }


def _face_is_cylinder(face) -> bool:
    try:
        surface = face.GetSurface
        return bool(surface is not None and surface.IsCylinder)
    except Exception:
        return False


def extract_part(model, max_rays: int) -> dict[str, Any]:
    """读取零件：特征树、尺寸、实体、按面细分的三角网格、圆柱面。"""
    feature_records: dict[str, dict[str, Any]] = {}
    for feature in iter_features(model):
        name = str(feature.Name)
        try:
            suppressed = bool(feature.IsSuppressed)
        except Exception:
            suppressed = False
        feature_records[name] = {
            "name": name,
            "type": _feature_type(feature),
            "suppressed": suppressed,
            "dimensions": _read_dimensions(feature),
            "face_count": 0,
            "triangle_count": 0,
            "area_mm2": 0.0,
            "bbox_mm": None,
        }

    buffers = _new_mesh_buffers()
    body_records: list[dict[str, Any]] = []
    cylinder_faces: list[dict[str, Any]] = []
    face_id = 0

    try:
        bodies = model.GetBodies2(0, True) or ()
    except Exception:
        bodies = ()

    for body_index, body in enumerate(bodies):
        try:
            body_name = str(body.Name)
        except Exception:
            body_name = f"实体{body_index + 1}"
        try:
            faces = body.GetFaces() or ()
        except Exception:
            faces = ()
        body_tris: list[np.ndarray] = []
        body_face_ids: list[list[int]] = []

        for face in faces:
            face_id += 1
            try:
                feature = face.GetFeature
            except Exception:
                feature = None
            feature_name = str(feature.Name) if feature is not None else body_name
            if feature_name not in feature_records:
                feature_records[feature_name] = {
                    "name": feature_name,
                    "type": _feature_type(feature) if feature is not None else "",
                    "suppressed": False,
                    "dimensions": [],
                    "face_count": 0,
                    "triangle_count": 0,
                    "area_mm2": 0.0,
                    "bbox_mm": None,
                }
            try:
                triangles = face.GetTessTriangles(True)  # True -> 米
            except Exception:
                triangles = None
            if not triangles:
                continue
            array = np.asarray(triangles, dtype=np.float64)
            if array.size < 9:
                continue
            if array.size % 9:
                array = array[: (array.size // 9) * 9]
            array = array.reshape(-1, 3, 3)
            if array.size == 0:
                continue

            # 去掉退化三角形
            cross = np.cross(array[:, 1] - array[:, 0], array[:, 2] - array[:, 0])
            norm = np.linalg.norm(cross, axis=1)
            keep = norm > 1e-12
            array = array[keep]
            if len(array) == 0:
                continue

            body_tris.append(array)
            body_face_ids.append([face_id] * len(array))
            buffers["v0"].append(array[:, 0])
            buffers["v1"].append(array[:, 1])
            buffers["v2"].append(array[:, 2])
            buffers["feature"].extend([feature_name] * len(array))
            buffers["body"].extend([body_index] * len(array))
            buffers["face"].extend([face_id] * len(array))
            buffers["face_kind"].extend([1 if _face_is_cylinder(face) else 0] * len(array))
            buffers["chunk_body"].append(body_index)

            record = feature_records[feature_name]
            record["face_count"] += 1
            record["triangle_count"] += int(len(array))

            cyl = _cylinder_record(face, array)
            if cyl is not None:
                cyl["feature"] = feature_name
                cyl["body"] = body_name
                cylinder_faces.append(cyl)

        body_record: dict[str, Any] = {
            "name": body_name,
            "face_count": len(faces),
            "triangle_count": 0,
            "volume_mm3": 0.0,
            "area_mm2": 0.0,
            "bbox_mm": None,
        }
        if body_tris:
            tris = np.concatenate(body_tris, axis=0)
            # 保证法线朝外：有向体积为负则翻转
            signed = float(
                np.einsum(
                    "ij,ij->i",
                    tris[:, 0],
                    np.cross(tris[:, 1], tris[:, 2]),
                ).sum()
                / 6.0
            )
            if signed < 0:
                tris = tris[:, [0, 2, 1], :]
                for i, chunk in enumerate(body_tris):
                    body_tris[i] = chunk[:, [0, 2, 1], :]
                # 修正 buffers 中该实体的三角形（按 body 索引过滤）
                _flip_body_in_buffers(buffers, body_index)
            vertices = tris.reshape(-1, 3)
            body_record["triangle_count"] = int(len(tris))
            body_record["volume_mm3"] = round(abs(signed) * 1e9, 3)
            body_record["area_mm2"] = round(
                float(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1).sum())
                / 2.0
                * 1e6,
                3,
            )
            body_record["bbox_mm"] = _bbox_mm(vertices)
        body_records.append(body_record)

    if not buffers["v0"]:
        return {
            "kind": "part",
            "features": list(feature_records.values()),
            "bodies": body_records,
            "mesh": None,
            "cylinders": cylinder_faces,
        }

    v0 = np.concatenate(buffers["v0"], axis=0)
    v1 = np.concatenate(buffers["v1"], axis=0)
    v2 = np.concatenate(buffers["v2"], axis=0)
    feature_names = list(buffers["feature"])
    body_indices = np.asarray(buffers["body"], dtype=np.int64)
    face_ids = np.asarray(buffers["face"], dtype=np.int64)
    face_kind = np.asarray(buffers["face_kind"], dtype=np.int8)
    normals = np.cross(v1 - v0, v2 - v0)
    areas = np.linalg.norm(normals, axis=1) / 2.0
    normals = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-15)

    # 特征几何汇总
    feature_names_arr = np.asarray(feature_names, dtype=object)
    for name, record in feature_records.items():
        mask = feature_names_arr == name
        if not mask.any():
            continue
        tri = np.stack([v0[mask], v1[mask], v2[mask]], axis=1).reshape(-1, 3)
        record["area_mm2"] = round(float(areas[mask].sum()) * 1e6, 3)
        record["bbox_mm"] = _bbox_mm(tri)

    mesh = {
        "v0": v0,
        "v1": v1,
        "v2": v2,
        "normals": normals,
        "areas": areas,
        "feature_names": feature_names,
        "body_index": body_indices,
        "face_id": face_ids,
        "face_kind": face_kind,
        "bbox_mm": _bbox_mm(np.concatenate([v0, v1, v2], axis=0)),
        "area_mm2": float(areas.sum()) * 1e6,
    }

    return {
        "kind": "part",
        "features": list(feature_records.values()),
        "bodies": body_records,
        "mesh": mesh,
        "cylinders": cylinder_faces,
    }


def _flip_body_in_buffers(buffers: dict[str, list], body_index: int) -> None:
    """按面块翻转指定实体的三角形绕向，保证法线朝外。"""
    for i, chunk_body in enumerate(buffers.get("chunk_body", [])):
        if chunk_body != body_index:
            continue
        buffers["v1"][i], buffers["v2"][i] = buffers["v2"][i], buffers["v1"][i]


def _bbox_mm(points: np.ndarray) -> list[float]:
    if points.size == 0:
        return [0.0, 0.0, 0.0]
    low = points.min(axis=0) * MM
    high = points.max(axis=0) * MM
    return [round(float(v), 3) for v in (high - low)]


def _cylinder_record(face, triangles: np.ndarray) -> dict[str, Any] | None:
    try:
        surface = face.GetSurface
    except Exception:
        return None
    if surface is None:
        return None
    try:
        if not bool(surface.IsCylinder):
            return None
    except Exception:
        return None
    try:
        params = surface.CylinderParams
    except Exception:
        return None
    if params is None or len(params) < 7:
        return None
    origin = np.asarray(params[0:3], dtype=np.float64)
    axis = _unit(np.asarray(params[3:6], dtype=np.float64))
    radius = _safe_float(params[6])
    if axis is None or radius is None or radius <= 0:
        return None
    centroids = triangles.mean(axis=1)
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    normal = normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-15)
    rel = centroids - origin
    axial = rel @ axis
    radial = rel - np.outer(axial, axis)
    radial_len = np.linalg.norm(radial, axis=1, keepdims=True)
    radial_unit = radial / np.maximum(radial_len, 1e-15)
    score = float(np.mean(np.einsum("ij,ij->i", normal, radial_unit)))
    points = triangles.reshape(-1, 3)
    axial_points = (points - origin) @ axis
    depth = float(axial_points.max() - axial_points.min()) if len(axial_points) else 0.0
    return {
        "center_mm": [round(float(v) * MM, 2) for v in origin],
        "axis": [round(float(v), 5) for v in axis],
        "radius_mm": round(radius * MM, 3),
        "diameter_mm": round(radius * 2 * MM, 3),
        "depth_mm": round(depth * MM, 3),
        "is_hole": score < -0.15,
        "normal_score": round(score, 3),
    }


# ---------------------------------------------------------------------------
# 分析
# ---------------------------------------------------------------------------


@dataclass
class Issue:
    id: str
    severity: str
    category: str
    feature: str
    measured: str
    threshold: str
    evidence: str
    suggestion: str
    details: dict[str, Any] = field(default_factory=dict)


def analyze_mesh(mesh: dict[str, Any], config: dict[str, Any], up_axis: str) -> dict[str, Any]:
    up = AXES[up_axis]
    v0, v1, v2 = mesh["v0"], mesh["v1"], mesh["v2"]
    normals, areas = mesh["normals"], mesh["areas"]
    feature_names = mesh["feature_names"]
    total_area_mm2 = float(areas.sum()) * 1e6

    overhang_mask, bed_mask, n_up, bed_area = _overhang_masks(
        mesh, up, float(config["max_overhang_deg"])
    )
    overhang_area_mm2 = float(areas[overhang_mask].sum()) * 1e6
    bed_area_mm2 = bed_area * 1e6
    severe_mask = (n_up < -0.9) & overhang_mask
    severe_area_mm2 = float(areas[severe_mask].sum()) * 1e6

    by_feature: dict[str, dict[str, float]] = {}
    for name in set(feature_names):
        mask = np.asarray([n == name for n in feature_names])
        by_feature[name] = {
            "area_mm2": float(areas[mask].sum()) * 1e6,
            "overhang_mm2": float(areas[mask & overhang_mask].sum()) * 1e6,
            "severe_mm2": float(areas[mask & severe_mask].sum()) * 1e6,
        }

    thickness = _compute_thickness(mesh, int(config["max_rays"]))
    thin_info = _thickness_summary(mesh, thickness, float(config["min_wall_mm"]))

    components = _overhang_components(mesh, overhang_mask, up, config)
    return {
        "up_axis": up_axis,
        "total_area_mm2": round(total_area_mm2, 3),
        "bed_area_mm2": round(bed_area_mm2, 3),
        "overhang_area_mm2": round(overhang_area_mm2, 3),
        "overhang_ratio": round(overhang_area_mm2 / total_area_mm2, 4) if total_area_mm2 else 0.0,
        "severe_area_mm2": round(severe_area_mm2, 3),
        "by_feature": {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in by_feature.items()},
        "thickness": thin_info,
        "overhang_components": components,
    }


def _nearest_hit(origin, direction, v0, v1, v2, min_t=5e-5):
    """Möller–Trumbore，返回最近交点参数 t（米），无交点返回 None。"""
    edge1 = v1 - v0
    edge2 = v2 - v0
    h = np.cross(direction, edge2)
    a = np.einsum("ij,ij->i", edge1, h)
    ok = np.abs(a) > 1e-14
    if not ok.any():
        return None
    f = np.zeros_like(a)
    f[ok] = 1.0 / a[ok]
    s = origin - v0
    u = f * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, edge1)
    v = f * (q @ direction)
    t = f * np.einsum("ij,ij->i", edge2, q)
    valid = ok & (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (u + v <= 1.0) & (t > min_t)
    if not valid.any():
        return None
    return float(t[valid].min())


def _compute_thickness(mesh: dict[str, Any], max_rays: int) -> list[tuple[int, float]]:
    v0, v1, v2 = mesh["v0"], mesh["v1"], mesh["v2"]
    normals, areas = mesh["normals"], mesh["areas"]
    count = len(areas)
    if count == 0:
        return []
    if count > max_rays:
        probabilities = areas / areas.sum()
        rng = np.random.default_rng(20261204)
        indices = rng.choice(count, size=max_rays, replace=False, p=probabilities)
    else:
        indices = np.arange(count)
    results: list[tuple[int, float]] = []
    eps = 1e-5  # 10 µm，避免从原面自交
    for index in indices:
        origin = (v0[index] + v1[index] + v2[index]) / 3.0 - normals[index] * eps
        hit = _nearest_hit(origin, -normals[index], v0, v1, v2)
        if hit is not None:
            results.append((int(index), hit))
    return results


def _thickness_summary(mesh, thickness, min_wall_mm: float) -> dict[str, Any]:
    areas = mesh["areas"]
    feature_names = mesh["feature_names"]
    min_wall_m = min_wall_mm / MM
    per_feature: dict[str, dict[str, Any]] = {}
    values_mm: list[float] = []
    for index, t in thickness:
        mm_value = t * MM
        values_mm.append(mm_value)
        name = feature_names[index]
        record = per_feature.setdefault(
            name,
            {"min_mm": None, "thin_area_mm2": 0.0, "samples": 0, "worst_point_mm": None},
        )
        record["samples"] += 1
        if record["min_mm"] is None or mm_value < record["min_mm"]:
            record["min_mm"] = round(mm_value, 3)
            centroid = (mesh["v0"][index] + mesh["v1"][index] + mesh["v2"][index]) / 3.0
            record["worst_point_mm"] = [round(float(v) * MM, 1) for v in centroid]

    # 按采样比例换算薄壁面积
    sample_area = float(sum(areas[i] for i, _ in thickness)) if thickness else 0.0
    scale = (float(areas.sum()) / sample_area) if sample_area > 0 else 0.0
    for index, t in thickness:
        if t < min_wall_m:
            name = feature_names[index]
            per_feature[name]["thin_area_mm2"] += float(areas[index]) * 1e6 * scale

    for record in per_feature.values():
        record["thin_area_mm2"] = round(record["thin_area_mm2"], 3)

    sorted_values = sorted(values_mm)
    percentile5 = sorted_values[max(0, int(len(sorted_values) * 0.05) - 1)] if sorted_values else None
    return {
        "min_mm": round(min(values_mm), 3) if values_mm else None,
        "p5_mm": round(percentile5, 3) if percentile5 is not None else None,
        "sample_count": len(values_mm),
        "per_feature": per_feature,
    }


class _UnionFind:
    def __init__(self, items: Iterable[int]):
        self.parent = {int(i): int(i) for i in items}

    def find(self, x: int) -> int:
        parent = self.parent
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _overhang_masks(mesh, up, angle_deg: float):
    """返回 (悬空掩码, 贴床掩码, 法线在 up 上的投影, 贴床面积 m²)。

    位于模型最低处、法线朝下的三角形视为贴床面，不计入悬空。
    """
    normals = mesh["normals"]
    areas = mesh["areas"]
    n_up = normals @ up
    vertices = np.stack([mesh["v0"], mesh["v1"], mesh["v2"]], axis=1)
    projections = vertices @ up
    base_level = float(projections.min())
    tri_min = projections.min(axis=1)
    tolerance = 5e-5  # 0.05 mm
    bed_mask = (tri_min <= base_level + tolerance) & (n_up < 0.0)
    overhang_mask = (n_up < -math.cos(math.radians(angle_deg))) & ~bed_mask
    return overhang_mask, bed_mask, n_up, float(areas[bed_mask].sum())


def choose_up_axis(mesh, config: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """在 X/Y/Z 中选一个悬空少、贴床面积大的默认打印方向。"""
    total = float(mesh["areas"].sum())
    candidates: dict[str, Any] = {}
    for axis in ("y", "z", "x"):
        up = AXES[axis]
        overhang_mask, bed_mask, _n_up, bed_area = _overhang_masks(
            mesh, up, float(config["max_overhang_deg"])
        )
        overhang_area = float(mesh["areas"][overhang_mask].sum())
        overhang_ratio = overhang_area / total if total else 0.0
        bed_ratio = bed_area / total if total else 0.0
        # 悬空越少越好；贴床面积越大越稳。
        score = overhang_ratio - 0.8 * bed_ratio
        candidates[axis] = {
            "axis": axis,
            "overhang_area_mm2": round(overhang_area * 1e6, 1),
            "overhang_ratio": round(overhang_ratio, 4),
            "bed_area_mm2": round(bed_area * 1e6, 1),
            "bed_ratio": round(bed_ratio, 4),
            "score": round(score, 5),
        }
    best = min(candidates.values(), key=lambda item: item["score"])
    return best["axis"], candidates


def _overhang_components(mesh, overhang_mask, up, config) -> dict[str, Any]:
    indices = np.where(overhang_mask)[0]
    if len(indices) == 0:
        return {"count": 0, "small_islands": [], "large_flat": [], "total_area_mm2": 0.0}

    v0, v1, v2 = mesh["v0"], mesh["v1"], mesh["v2"]
    vertices = np.stack([v0[indices], v1[indices], v2[indices]], axis=1)
    keys = np.round(vertices * 1e5).astype(np.int64)  # 0.01 mm
    key_map: dict[tuple[int, int, int], int] = {}
    uf = _UnionFind(range(len(indices)))
    for local, triangle in enumerate(keys):
        for vertex in triangle:
            key = (int(vertex[0]), int(vertex[1]), int(vertex[2]))
            if key in key_map:
                uf.union(key_map[key], local)
            else:
                key_map[key] = local

    groups: dict[int, list[int]] = {}
    for local in range(len(indices)):
        root = uf.find(local)
        groups.setdefault(root, []).append(local)

    mesh_projection = np.concatenate([mesh["v0"], mesh["v1"], mesh["v2"]], axis=0) @ up
    base_projection = float(mesh_projection.min())
    small_limit = float(config["small_island_area_mm2"])
    large_limit = float(config["large_flat_overhang_area_mm2"])
    small_islands: list[dict[str, Any]] = []
    large_flat: list[dict[str, Any]] = []
    total_area = 0.0

    for locals_ in groups.values():
        tri = vertices[locals_]
        area = float(
            np.linalg.norm(
                np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1
            ).sum()
            / 2.0
            * 1e6
        )
        total_area += area
        centroids = tri.mean(axis=1)
        center = centroids.mean(axis=0)
        height = float(center @ up - base_projection)
        bbox = (tri.reshape(-1, 3).max(axis=0) - tri.reshape(-1, 3).min(axis=0)) * MM
        normal_up = float((mesh["normals"][indices[locals_]] @ up).mean())
        face_kind = mesh.get("face_kind")
        cylinder_ratio = (
            float(face_kind[indices[locals_]].mean()) if face_kind is not None and len(face_kind) else 0.0
        )
        record = {
            "area_mm2": round(area, 3),
            "center_mm": [round(float(v) * MM, 1) for v in center],
            "height_mm": round(height * MM, 1),
            "bbox_mm": [round(float(v), 1) for v in bbox],
            "normal_up": round(normal_up, 3),
            "cylinder_ratio": round(cylinder_ratio, 2),
        }
        if area <= small_limit and height * MM > 2.0 and cylinder_ratio < 0.6:
            small_islands.append(record)
        if area >= large_limit and normal_up < -0.9:
            large_flat.append(record)

    small_islands.sort(key=lambda item: item["area_mm2"], reverse=True)
    large_flat.sort(key=lambda item: item["area_mm2"], reverse=True)
    return {
        "count": len(groups),
        "total_area_mm2": round(total_area, 3),
        "small_islands": small_islands[:8],
        "large_flat": large_flat[:8],
    }


def _detect_holes(cylinders: list[dict[str, Any]], up_axis: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    up = AXES[up_axis]
    holes: list[dict[str, Any]] = []
    seen: list[dict[str, Any]] = []
    for cyl in cylinders:
        if not cyl.get("is_hole"):
            continue
        # 同一孔可能由多个同轴圆柱面组成，按直径 + 轴线 + 位置去重
        axis = np.asarray(cyl["axis"], dtype=np.float64)
        center = np.asarray(cyl["center_mm"], dtype=np.float64)
        duplicate = False
        for item in seen:
            if abs(item["diameter_mm"] - cyl["diameter_mm"]) > 1.0:
                continue
            if abs(float(np.dot(item["axis"], axis))) < 0.995:
                continue
            if float(np.linalg.norm(item["center_mm"] - center)) > 3.0:
                continue
            duplicate = True
            break
        if duplicate:
            continue
        seen.append(cyl)
        horizontal = abs(float(np.dot(axis, up))) < 0.9
        diameter = float(cyl["diameter_mm"])
        depth = float(cyl["depth_mm"])
        record = dict(cyl)
        record["horizontal"] = horizontal
        record["aspect_ratio"] = round(depth / diameter, 2) if diameter > 0 else None
        record["too_small"] = diameter < float(config["min_hole_mm"])
        record["deep"] = depth > 0 and depth / max(diameter, 1e-6) > 8.0
        holes.append(record)
    holes.sort(key=lambda item: item["diameter_mm"])
    return holes


# ---------------------------------------------------------------------------
# 风险判定
# ---------------------------------------------------------------------------


def build_issues(
    part: dict[str, Any],
    analysis: dict[str, Any],
    config: dict[str, Any],
    scope_name: str,
) -> list[Issue]:
    issues: list[Issue] = []
    counter = {"size": 0, "wall": 0, "overhang": 0, "hole": 0, "feature": 0}

    def add(prefix: str, severity: str, category: str, feature: str, measured: str,
            threshold: str, evidence: str, suggestion: str, details: dict | None = None):
        counter[prefix] += 1
        issues.append(
            Issue(
                id=f"{prefix.upper()}-{counter[prefix]:02d}",
                severity=severity,
                category=category,
                feature=feature,
                measured=measured,
                threshold=threshold,
                evidence=evidence,
                suggestion=suggestion,
                details=details or {},
            )
        )

    mesh = part.get("mesh")
    if mesh is None:
        add(
            "size", "high", "无实体", scope_name,
            "0 个实体", "至少 1 个实体",
            "模型没有可三角化的实体（可能是曲面/导入空文档）。",
            "确认模型包含实体；曲面模型请先缝合/加厚。",
        )
        return issues

    # 0) 多实体/断开实体
    bodies = part.get("bodies") or []
    if len(bodies) > 1:
        names = "、".join(str(body.get("name", "实体")) for body in bodies[:6])
        volumes = "、".join(
            f"{body.get('name', '实体')} {body.get('volume_mm3', 0) / 1000.0:.1f} cm³"
            for body in bodies[:4]
        )
        add(
            "feature", "medium", "多实体/断开实体", names,
            f"{len(bodies)} 个独立实体",
            "1 个连通实体（或明确的分件打印方案）",
            f"同一零件内存在多个互不连接的实体：{volumes}。一次打印会分别成形，可能互相干涉或漏件。",
            "确认是否应合并为一个实体；若本来就该分件打印，把每个实体单独导出 STL 并分别摆放，"
            "同时检查装配间隙和定位结构。",
            {"bodies": [{"name": b.get("name"), "volume_mm3": b.get("volume_mm3")} for b in bodies]},
        )

    # 1) 总体尺寸
    dims = mesh["bbox_mm"]
    build = [float(v) for v in config["build_volume_mm"]]
    fit = all(a <= b for a, b in zip(sorted(dims), sorted(build)))
    if not fit:
        scale = min(b / a for a, b in zip(sorted(dims), sorted(build)) if a > 0)
        over = [
            f"{axis} 轴 {dims[i]:.1f} > {build[i]:.1f}"
            for i, axis in enumerate("XYZ")
            if dims[i] > build[i]
        ]
        sorted_dims = sorted(dims)
        if sorted_dims[-2] <= max(build):
            split_note = (
                f"或沿最长方向拆成 {max(1, math.ceil(sorted_dims[-1] / max(build)))} 段并设计拼接结构"
            )
        else:
            split_note = "或沿两个以上方向拆分（截面尺寸也超出打印空间）"
        add(
            "size", "high", "尺寸超限", "整体模型",
            _fmt_dims(dims) + " mm",
            _fmt_dims(build) + " mm",
            "按打印空间方向比较：" + ("；".join(over) if over else "排序后仍无法放入打印空间") + "。",
            f"按约 {scale * 100:.1f}% 整体缩放可放入；{split_note}。缩放后需重新检查壁厚。",
            {"dims_mm": dims, "build_mm": build, "scale_to_fit": round(scale, 4)},
        )
    elif max(dims) > 0.95 * max(build):
        add(
            "size", "low", "接近打印边界", "整体模型",
            _fmt_dims(dims) + " mm",
            _fmt_dims(build) + " mm",
            "模型已接近打印空间上限，裙边/支撑/夹具可能没有余量。",
            "预留至少 5–10 mm 支撑与裙边余量，必要时缩小 3%–5%。",
        )

    # 2) 壁厚
    thickness = analysis["thickness"]
    if thickness["min_mm"] is not None:
        if thickness["min_mm"] < 0.4:
            add(
                "wall", "high", "壁厚过薄", _thinnest_feature(thickness),
                f"最小 {thickness['min_mm']:.2f} mm",
                f">= {config['min_wall_mm']:.1f} mm",
                f"最薄处低于单层挤出线宽，实际打印会破洞或缺失（5% 分位 {thickness['p5_mm']:.2f} mm）。",
                "把该处壁厚加到至少 0.8 mm（推荐 1.2 mm）；或改为实体填充/增加加强筋。",
                {"thickness": thickness},
            )
        elif thickness["min_mm"] < float(config["min_wall_mm"]):
            add(
                "wall", "medium", "壁厚偏薄", _thinnest_feature(thickness),
                f"最小 {thickness['min_mm']:.2f} mm",
                f">= {config['min_wall_mm']:.1f} mm",
                f"薄于 2 圈 0.4 mm 挤出线，强度和密封性不足（5% 分位 {thickness['p5_mm']:.2f} mm）。",
                "局部加厚到 1.2 mm 以上，或调整摆放让薄壁沿 XY 平面成形。",
                {"thickness": thickness},
            )
        elif thickness["min_mm"] < float(config["recommended_wall_mm"]):
            add(
                "wall", "low", "壁厚低于推荐值", _thinnest_feature(thickness),
                f"最小 {thickness['min_mm']:.2f} mm",
                f"推荐 >= {config['recommended_wall_mm']:.1f} mm",
                "可打印但偏薄，受力或后处理时容易开裂。",
                "受力区域建议加到 1.2 mm 以上。",
            )

        # 按特征列出薄壁面积较大的
        thin_features = [
            (name, data) for name, data in thickness["per_feature"].items()
            if data["thin_area_mm2"] >= 5.0
        ]
        thin_features.sort(key=lambda item: item[1]["thin_area_mm2"], reverse=True)
        for name, data in thin_features[:3]:
            if name == _thinnest_feature(thickness):
                continue
            add(
                "wall", "medium", "局部薄壁", name,
                f"薄壁面积约 {data['thin_area_mm2']:.1f} mm²，最小 {data['min_mm']:.2f} mm",
                f">= {config['min_wall_mm']:.1f} mm",
                "该特征存在成片低于最小壁厚的区域。",
                "加厚该特征或增加加强筋；若为装饰面可接受则注明。",
                {"thickness_feature": data},
            )

    # 3) 悬空
    overhang_area = analysis["overhang_area_mm2"]
    if overhang_area >= 1.0:
        top = sorted(
            analysis["by_feature"].items(),
            key=lambda item: item[1]["overhang_mm2"],
            reverse=True,
        )
        top = [(name, data) for name, data in top if data["overhang_mm2"] >= 1.0][:3]
        feature_label = "、".join(name for name, _ in top) if top else "多个特征"
        severity = "medium" if overhang_area >= 200.0 else "low"
        largest_flat = analysis["overhang_components"]["large_flat"]
        flat_note = ""
        if largest_flat:
            flat = largest_flat[0]
            flat_note = (
                f" 最大水平悬空区约 {flat['area_mm2']:.0f} mm²，离床高度 {flat['height_mm']:.1f} mm。"
            )
        rotate_note = ""
        if analysis["overhang_ratio"] >= 0.15:
            rotate_note = " 当前姿态悬空比例偏高，建议先比较 X/Y/Z 三种摆放（本工具 --up-axis 可切换）。"
        add(
            "overhang", severity, "大角度悬空", feature_label,
            f"悬空面积 {overhang_area:.1f} mm²（占表面 {analysis['overhang_ratio'] * 100:.1f}%）",
            f"悬空角 <= {config['max_overhang_deg']:.0f}° 可免支撑",
            "沿打印方向向下、离床且超过免支撑角度的面需要支撑，否则塌边/拉丝。" + flat_note,
            "在切片软件中开启支撑；优先旋转模型让主要悬空面朝上或改为 45° 斜面/倒角。" + rotate_note,
            {"top_features": [{"name": n, **d} for n, d in top], "largest_flat": largest_flat[:1]},
        )

    islands = analysis["overhang_components"]["small_islands"]
    if islands:
        worst = islands[0]
        add(
            "overhang", "medium", "细小悬空结构", "悬空面片",
            f"{len(islands)} 处，最大 {worst['area_mm2']:.2f} mm²，高度 {worst['height_mm']:.1f} mm",
            f">= {config['small_island_area_mm2']:.1f} mm² 或落地",
            "小面积悬空岛没有足够材料附着，打印时易掉落或形成瘤点。",
            "增加支撑/连接筋，或把该结构改为落地/倒角；也可调整摆放方向使其成为上表面。",
            {"islands": islands},
        )

    # 4) 孔
    holes = part.get("cylinders_holes", [])
    small_holes = [h for h in holes if h.get("too_small")]
    if small_holes:
        worst = min(small_holes, key=lambda h: h["diameter_mm"])
        add(
            "hole", "high" if worst["diameter_mm"] < 1.0 else "medium",
            "小孔易堵", worst.get("feature", "圆柱孔"),
            f"最小孔径 {worst['diameter_mm']:.2f} mm，深 {worst['depth_mm']:.2f} mm",
            f">= {config['min_hole_mm']:.1f} mm",
            f"共 {len(small_holes)} 个孔小于最小可打印孔径，FDM 容易封口或严重缩孔。",
            "放大孔径到 1.5–2 mm，或打印后用钻头/铰刀修整；关键配合孔预留 0.2 mm 余量。",
            {"holes": small_holes[:8]},
        )
    deep_holes = [h for h in holes if h.get("deep") and not h.get("too_small")]
    if deep_holes:
        worst = max(deep_holes, key=lambda h: h["aspect_ratio"] or 0)
        add(
            "hole", "low", "深孔", worst.get("feature", "圆柱孔"),
            f"孔径 {worst['diameter_mm']:.2f} mm，深 {worst['depth_mm']:.2f} mm，深径比 {worst['aspect_ratio']}",
            "深径比 <= 8",
            "深孔内部散热差、易拉丝，钻孔清理困难。",
            "改为通孔/阶梯孔，或增加 0.2–0.3 mm 孔径余量；必要时打印后钻孔。",
            {"holes": deep_holes[:8]},
        )
    horizontal_holes = [
        h for h in holes
        if h.get("horizontal") and not h.get("too_small") and h["diameter_mm"] < 8.0
    ]
    if horizontal_holes:
        worst = min(horizontal_holes, key=lambda h: h["diameter_mm"])
        add(
            "hole", "low", "水平孔需支撑", worst.get("feature", "圆柱孔"),
            f"孔径 {worst['diameter_mm']:.2f} mm",
            "水平孔建议 <= 8 mm 或改泪滴孔",
            "水平圆孔顶部悬空，容易椭圆/下垂。",
            "把孔旋转为竖直，或使用泪滴孔/加支撑；配合孔预留 0.2 mm 余量。",
            {"holes": horizontal_holes[:8]},
        )

    # 5) 细小特征（要求两个方向都细小；薄板/薄壁由壁厚规则负责）
    for feature in part.get("features", []):
        bbox = feature.get("bbox_mm")
        if not bbox or feature.get("suppressed"):
            continue
        if "切除" in str(feature.get("type", "")) or "孔" in str(feature.get("type", "")):
            continue
        ordered = sorted(bbox)
        if ordered[0] <= 0 and feature.get("triangle_count", 0) == 0:
            continue
        smallest = ordered[0]
        second = ordered[1] if len(ordered) > 1 else smallest
        if 0 < smallest < float(config["min_feature_mm"]) and second < float(config["min_feature_mm"]):
            add(
                "feature", "medium" if smallest >= 0.4 else "high",
                "细小特征", feature["name"],
                f"特征包围盒 {_fmt_dims(bbox)} mm",
                f"两个方向均 >= {config['min_feature_mm']:.1f} mm",
                "特征截面两个方向都接近/小于喷嘴直径，打印后可能缺失或变形。",
                "加粗到 0.8 mm 以上；装饰性细节可接受时注明，否则删除或放大。",
                {"feature": feature["name"], "bbox_mm": bbox},
            )

    order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda item: (order.get(item.severity, 9), item.id))
    return issues


def _thinnest_feature(thickness: dict[str, Any]) -> str:
    best_name = "整体模型"
    best_value = None
    for name, data in thickness["per_feature"].items():
        value = data.get("min_mm")
        if value is None:
            continue
        if best_value is None or value < best_value:
            best_value = value
            best_name = name
    return best_name


# ---------------------------------------------------------------------------
# 截图
# ---------------------------------------------------------------------------


VIEW_IDS = {
    "iso": 7,
    "front": 1,
    "top": 5,
    "right": 4,
    "bottom": 6,
}

VIEW_NAMES = {
    "iso": "等轴测",
    "front": "前视",
    "top": "俯视",
    "right": "右视",
    "bottom": "仰视",
}


def capture_views(model, sw, out_dir: Path, basename: str, size=(1600, 1000)) -> dict[str, str | None]:
    """导出标准视图 BMP 并转 PNG。"""
    from PIL import Image

    activate_document(sw, model)
    results: dict[str, str | None] = {}
    for key, view_id in VIEW_IDS.items():
        try:
            model.ClearSelection2(True)
            model.ShowNamedView2("", view_id)
            model.ViewZoomtofit2()
            model.GraphicsRedraw2()
            time.sleep(0.2)
            bmp_path = out_dir / f"{basename}_{key}.bmp"
            ok = model.SaveBMP(str(bmp_path), int(size[0]), int(size[1]))
            if not ok or not bmp_path.exists():
                raise RuntimeError("SaveBMP 返回失败")
            png_path = out_dir / f"{basename}_{key}.png"
            Image.open(bmp_path).save(png_path)
            bmp_path.unlink(missing_ok=True)
            results[key] = str(png_path)
        except Exception as exc:
            results[key] = None
            print(f"[WARN] {VIEW_NAMES[key]}截图失败：{exc}", file=sys.stderr)
    return results


def render_overhang_map(
    mesh, analysis, up_axis: str, output_path: Path, view: str = "bottom", angle_deg: float = 45.0
) -> str | None:
    """把悬空/薄壁三角形投影成一张辅助示意图（painter's algorithm）。"""
    try:
        from PIL import Image, ImageDraw

        up = AXES[up_axis]
        if view == "bottom":
            view_dir = up.copy()          # 从下往上看
            screen_up = np.array([0.0, 0.0, 1.0]) if abs(up[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
        else:
            candidate = _unit(np.array([1.0, -1.0, 1.0]))
            view_dir = up if candidate is None else candidate
            screen_up = up
        right = _unit(np.cross(view_dir, screen_up))
        if right is None:
            right = np.array([1.0, 0.0, 0.0])
        candidate_up = _unit(np.cross(right, view_dir))
        screen_up = np.array([0.0, 1.0, 0.0]) if candidate_up is None else candidate_up

        v0, v1, v2 = mesh["v0"], mesh["v1"], mesh["v2"]
        centroids = (v0 + v1 + v2) / 3.0
        depth = centroids @ view_dir
        order = np.argsort(depth)[::-1]  # 远 -> 近（depth 越大越远）
        u = np.stack([v0, v1, v2], axis=1) @ right
        v = np.stack([v0, v1, v2], axis=1) @ screen_up
        u_min, u_max = float(u.min()), float(u.max())
        v_min, v_max = float(v.min()), float(v.max())
        width, height = 1400, 1000
        margin = 40
        scale = min(
            (width - 2 * margin) / max(u_max - u_min, 1e-9),
            (height - 2 * margin) / max(v_max - v_min, 1e-9),
        )

        image = Image.new("RGB", (width, height), (250, 250, 248))
        draw = ImageDraw.Draw(image)
        overhang_mask, bed_mask, up_dot, _bed_area = _overhang_masks(mesh, up, angle_deg)
        severe_mask = overhang_mask & (up_dot < -0.9)

        for index in order:
            polygon = [
                (
                    margin + (u[index][k] - u_min) * scale,
                    height - margin - (v[index][k] - v_min) * scale,
                )
                for k in range(3)
            ]
            if bed_mask[index]:
                color = (175, 215, 175)
            elif overhang_mask[index]:
                color = (210, 60, 50) if severe_mask[index] else (240, 150, 80)
            else:
                shade = int(205 + 25 * max(0.0, up_dot[index]))
                color = (shade, shade, shade)
            draw.polygon(polygon, fill=color)

        draw.rectangle([10, 10, 560, 90], fill=(255, 255, 255))
        draw.text(
            (20, 20),
            f"Red/orange = overhang >{angle_deg:.0f}deg, green = bed contact",
            fill=(150, 30, 20),
        )
        draw.text((20, 42), f"view: {view}, up axis: {up_axis.upper()}", fill=(60, 60, 60))
        draw.text((20, 62), "Schematic only; not a slicer preview.", fill=(60, 60, 60))
        image.save(output_path)
        return str(output_path)
    except Exception as exc:
        print(f"[WARN] 悬空示意图生成失败：{exc}", file=sys.stderr)
        return None


# ---------------------------------------------------------------------------
# 装配体
# ---------------------------------------------------------------------------


def _component_transform(component) -> tuple[np.ndarray, np.ndarray]:
    try:
        data = component.Transform2.ArrayData
        values = [float(v) for v in data]
    except Exception:
        return np.eye(3), np.zeros(3)
    if len(values) < 16:
        return np.eye(3), np.zeros(3)
    rotation = np.asarray(values[0:9], dtype=np.float64).reshape(3, 3)
    translation = np.asarray(values[9:12], dtype=np.float64)
    return rotation, translation


def collect_assembly(model, config: dict[str, Any], up_axis: str) -> dict[str, Any]:
    """遍历装配体组件，分析唯一零件，并保留实例数量与装配包围盒。"""
    components_info: list[dict[str, Any]] = []
    unique_parts: dict[str, dict[str, Any]] = {}
    boxes: list[tuple[np.ndarray, np.ndarray]] = []

    try:
        components = model.GetComponents(False) or ()
    except Exception:
        components = ()

    def visit(comps, parent: str = ""):
        for component in comps:
            try:
                name = str(component.Name2)
            except Exception:
                name = parent + "组件"
            try:
                suppressed = bool(component.IsSuppressed)
            except Exception:
                suppressed = False
            try:
                visible = bool(component.Visible)
            except Exception:
                visible = True
            try:
                path = str(component.GetPathName)
            except Exception:
                path = ""
            try:
                box = component.GetBox(False, False)
            except Exception:
                box = None
            if box is not None and len(box) >= 6:
                low = np.asarray(box[0:3], dtype=np.float64)
                high = np.asarray(box[3:6], dtype=np.float64)
                boxes.append((low, high))
            info = {
                "name": name,
                "path": path,
                "suppressed": suppressed,
                "visible": visible,
                "bbox_mm": (
                    [round(float(v) * MM, 1) for v in (np.asarray(box[3:6]) - np.asarray(box[0:3]))]
                    if box is not None and len(box) >= 6
                    else None
                ),
            }
            components_info.append(info)
            if suppressed or not path:
                continue
            ext = Path(path).suffix.lower()
            if ext == ".sldasm":
                try:
                    sub = component.GetModelDoc2
                    if sub is not None:
                        visit(sub.GetComponents(False) or (), name + "/")
                except Exception:
                    pass
                continue
            if ext != ".sldprt":
                continue
            if path not in unique_parts:
                try:
                    part_doc = component.GetModelDoc2
                except Exception:
                    part_doc = None
                if part_doc is None:
                    continue
                try:
                    part_data = extract_part(part_doc, int(config["max_rays"]))
                    part_data["path"] = path
                    part_data["name"] = part_doc.GetTitle
                    unique_parts[path] = part_data
                except Exception as exc:
                    unique_parts[path] = {"error": str(exc), "path": path}
            unique_parts[path].setdefault("instances", []).append(name)

    visit(components)

    total_low = None
    total_high = None
    for low, high in boxes:
        total_low = low if total_low is None else np.minimum(total_low, low)
        total_high = high if total_high is None else np.maximum(total_high, high)

    return {
        "kind": "assembly",
        "components": components_info,
        "unique_parts": unique_parts,
        "bbox_mm": (
            [round(float(v) * MM, 1) for v in (total_high - total_low)]
            if total_low is not None and total_high is not None
            else None
        ),
    }


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------

SEVERITY_NAMES = {"high": "高", "medium": "中", "low": "低"}


def verdict_for(issues: list[Issue]) -> tuple[str, str]:
    high = sum(1 for issue in issues if issue.severity == "high")
    medium = sum(1 for issue in issues if issue.severity == "medium")
    if high:
        return "不建议直接打印", "存在高风险项，需先修改模型或调整打印方案。"
    if medium:
        return "需修改/加支撑后打印", "存在中风险项，建议按清单处理后切片复核。"
    if issues:
        return "基本可打印", "仅有低风险提示，建议在切片软件中做最终确认。"
    return "未发现明显风险", "几何启发式检查未发现超限；仍需切片软件验证支撑与细节。"


def write_markdown(
    output_path: Path,
    model_name: str,
    model_path: str,
    part: dict[str, Any],
    analysis: dict[str, Any] | None,
    issues: list[Issue],
    config: dict[str, Any],
    images: dict[str, str | None],
    extra_images: list[str],
    meta: dict[str, Any],
) -> None:
    verdict, verdict_detail = verdict_for(issues)
    high = sum(1 for i in issues if i.severity == "high")
    medium = sum(1 for i in issues if i.severity == "medium")
    low = sum(1 for i in issues if i.severity == "low")
    mesh = part.get("mesh")
    features = part.get("features", [])

    lines: list[str] = []
    lines.append(f"# 3D 打印可打印性检查报告：{model_name}")
    lines.append("")
    lines.append(f"> 生成时间：{_dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ")
    lines.append(f"> 模型：`{model_path}`  ")
    lines.append(f"> 打印配置：{config.get('name', '默认')}，打印空间 "
                 f"{_fmt_dims(config['build_volume_mm'])} mm，免支撑角 {config['max_overhang_deg']}°，"
                 f"最小壁厚 {config['min_wall_mm']} mm  ")
    axis_label = analysis["up_axis"].upper() if analysis else meta.get("up_axis", "?").upper()
    axis_note = "（自动比较 X/Y/Z 后选择）" if meta.get("up_axis_auto") else "（可用 --up-axis 覆盖）"
    lines.append(f"> 向上方向：{axis_label} 轴{axis_note}")
    lines.append("")
    lines.append(f"## 结论：{verdict}")
    lines.append("")
    lines.append(f"{verdict_detail} 高风险 {high} 项 / 中风险 {medium} 项 / 低风险 {low} 项。")
    lines.append("")

    if images:
        lines.append("## 多视角截图")
        lines.append("")
        keys = [k for k in ("iso", "front", "top", "right", "bottom") if images.get(k)]
        if keys:
            lines.append("| " + " | ".join(VIEW_NAMES[k] for k in keys) + " |")
            lines.append("|" + "---|" * len(keys))
            lines.append("| " + " | ".join(
                f"![]({Path(images[k]).relative_to(output_path.parent).as_posix()})" for k in keys
            ) + " |")
            lines.append("")
        for extra in extra_images:
            try:
                rel = Path(extra).relative_to(output_path.parent).as_posix()
            except ValueError:
                rel = extra
            lines.append(f"![]({rel})")
            lines.append("")

    lines.append("## 模型概览")
    lines.append("")
    lines.append("| 项目 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| 文档类型 | {'装配体' if meta.get('kind') == 'assembly' else '零件'} |")
    if meta.get("kind") == "assembly":
        lines.append(f"| 组件数 | {len(meta.get('components', []))} |")
        lines.append(f"| 唯一零件数 | {meta.get('unique_part_count', len(meta.get('part_summaries', [])))} |")
        lines.append(f"| 装配包围盒 | {_fmt_dims(meta['bbox_mm']) + ' mm' if meta.get('bbox_mm') else '—'} |")
    else:
        lines.append(f"| 实体数 | {len(part.get('bodies', []))} |")
        lines.append(f"| 三角面数 | {len(mesh['areas']) if mesh else 0} |")
        lines.append(f"| 表面积 | {mesh['area_mm2']:.1f} mm² |" if mesh else "| 表面积 | — |")
        if mesh:
            lines.append(f"| 包围盒 | {_fmt_dims(mesh['bbox_mm'])} mm |")
        lines.append(f"| 特征数 | {len(features)} |")
        lines.append(f"| 特征树错误 | {meta.get('feature_errors', 0)} |")
    lines.append("")

    if meta.get("kind") == "assembly":
        lines.append("## 零件清单")
        lines.append("")
        lines.append("| 零件 | 包围盒 (mm) | 三角面 | 最小壁厚 (mm) | 悬空面积 (mm²) | 高/中/低风险 |")
        lines.append("|---|---|---|---|---|---|")
        for summary in meta.get("part_summaries", []):
            bbox = summary.get("bbox_mm")
            analysis = summary.get("analysis") or {}
            thickness = (analysis.get("thickness") or {}).get("min_mm")
            lines.append(
                f"| {summary['name']} | {_fmt_dims(bbox) if bbox else '—'} | "
                f"{summary.get('triangles', 0)} | "
                f"{f'{thickness:.2f}' if thickness is not None else '—'} | "
                f"{(analysis.get('overhang_area_mm2') or 0):.1f} | "
                f"{summary['high']}/{summary['medium']}/{summary['low']} |"
            )
        lines.append("")
        errors = [s for s in meta.get("part_summaries", []) if s.get("error")]
        if errors:
            lines.append("读取失败的零件：" + "、".join(f"{s['name']}（{s['error']}）" for s in errors[:5]))
            lines.append("")

    if meta.get("kind") == "assembly":
        lines.append("## 装配体组件")
        lines.append("")
        lines.append("| 组件 | 路径 | 抑制 | 包围盒 (mm) |")
        lines.append("|---|---|---|---|")
        for comp in meta.get("components", [])[:40]:
            lines.append(
                f"| {comp['name']} | {Path(comp['path']).name if comp['path'] else '—'} | "
                f"{'是' if comp['suppressed'] else '否'} | "
                f"{_fmt_dims(comp['bbox_mm']) if comp['bbox_mm'] else '—'} |"
            )
        lines.append("")

    lines.append("## 风险清单")
    lines.append("")
    if not issues:
        lines.append("未发现达到阈值的风险项。")
    else:
        lines.append("| 编号 | 等级 | 类别 | 特征 | 实测 | 阈值/判据 | 证据 | 建议 |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for issue in issues:
            lines.append(
                f"| {issue.id} | {SEVERITY_NAMES.get(issue.severity, issue.severity)} | "
                f"{issue.category} | {issue.feature} | {issue.measured} | "
                f"{issue.threshold} | {issue.evidence} | {issue.suggestion} |"
            )
    lines.append("")

    if analysis:
        lines.append("## 几何分析")
        lines.append("")
        lines.append("| 指标 | 数值 |")
        lines.append("|---|---|")
        lines.append(f"| 总表面积 | {analysis['total_area_mm2']:.1f} mm² |")
        lines.append(f"| 贴床面积 | {analysis.get('bed_area_mm2', 0):.1f} mm² |")
        lines.append(f"| 悬空面积 (> {config['max_overhang_deg']}°) | {analysis['overhang_area_mm2']:.1f} mm² "
                     f"（{analysis['overhang_ratio'] * 100:.1f}%） |")
        lines.append(f"| 近水平悬空面积 | {analysis['severe_area_mm2']:.1f} mm² |")
        if analysis["thickness"]["min_mm"] is not None:
            lines.append(f"| 最小壁厚（估计） | {analysis['thickness']['min_mm']:.2f} mm |")
            lines.append(f"| 壁厚 5% 分位 | {analysis['thickness']['p5_mm']:.2f} mm |")
        lines.append(f"| 悬空连通区 | {analysis['overhang_components']['count']} 处 |")
        lines.append(f"| 细小悬空岛 | {len(analysis['overhang_components']['small_islands'])} 处 |")
        lines.append("")

        if meta.get("axis_candidates"):
            lines.append("### 摆放方向比较")
            lines.append("")
            lines.append("| 向上轴 | 悬空面积 (mm²) | 悬空比例 | 贴床面积 (mm²) | 评分（越低越好） |")
            lines.append("|---|---|---|---|---|")
            for axis, data in meta["axis_candidates"].items():
                mark = " ✅" if axis == analysis["up_axis"] else ""
                lines.append(
                    f"| {axis.upper()}{mark} | {data['overhang_area_mm2']:.1f} | "
                    f"{data['overhang_ratio'] * 100:.1f}% | {data['bed_area_mm2']:.1f} | {data['score']:.4f} |"
                )
            lines.append("")

        top_overhang = sorted(
            analysis["by_feature"].items(),
            key=lambda item: item[1]["overhang_mm2"],
            reverse=True,
        )
        top_overhang = [(n, d) for n, d in top_overhang if d["overhang_mm2"] > 0][:5]
        if top_overhang:
            lines.append("### 悬空面积最大的特征")
            lines.append("")
            lines.append("| 特征 | 悬空面积 (mm²) | 特征总面积 (mm²) |")
            lines.append("|---|---|---|")
            for name, data in top_overhang:
                lines.append(f"| {name} | {data['overhang_mm2']:.1f} | {data['area_mm2']:.1f} |")
            lines.append("")

        thin_features = sorted(
            (
                (name, data)
                for name, data in analysis["thickness"]["per_feature"].items()
                if data["min_mm"] is not None
            ),
            key=lambda item: item[1]["min_mm"],
        )[:5]
        if thin_features:
            lines.append("### 最薄的特征")
            lines.append("")
            lines.append("| 特征 | 最小壁厚 (mm) | 薄壁面积 (mm²) | 最薄点 (mm) |")
            lines.append("|---|---|---|---|")
            for name, data in thin_features:
                point = data.get("worst_point_mm") or []
                lines.append(
                    f"| {name} | {data['min_mm']:.2f} | {data['thin_area_mm2']:.1f} | "
                    f"{', '.join(f'{v:.1f}' for v in point) if point else '—'} |"
                )
            lines.append("")

    holes = part.get("cylinders_holes", [])
    if holes:
        lines.append("## 孔/圆柱特征")
        lines.append("")
        lines.append("| 特征 | 直径 (mm) | 深度 (mm) | 深径比 | 水平孔 | 判定 |")
        lines.append("|---|---|---|---|---|---|")
        for hole in holes[:20]:
            flag = "小孔" if hole.get("too_small") else ("深孔" if hole.get("deep") else "—")
            lines.append(
                f"| {hole.get('feature', '—')} | {hole['diameter_mm']:.2f} | {hole['depth_mm']:.2f} | "
                f"{hole.get('aspect_ratio') or '—'} | {'是' if hole.get('horizontal') else '否'} | {flag} |"
            )
        lines.append("")

    lines.append("## 特征树与关键尺寸" + (f"（示例零件：{part.get('name')}）" if meta.get("kind") == "assembly" else ""))
    lines.append("")
    lines.append("| 特征 | 类型 | 抑制 | 关键尺寸 (mm) | 包围盒 (mm) | 面数 |")
    lines.append("|---|---|---|---|---|---|")
    shown = 0
    for feature in features:
        if feature.get("triangle_count", 0) == 0 and not feature.get("dimensions"):
            continue
        dims = "、".join(
            f"{d['name']}={d['value_mm']:.2f}"
            for d in feature.get("dimensions", [])
            if d.get("value_mm") is not None
        )
        lines.append(
            f"| {feature['name']} | {feature.get('type', '')} | "
            f"{'是' if feature.get('suppressed') else '否'} | {dims or '—'} | "
            f"{_fmt_dims(feature['bbox_mm']) if feature.get('bbox_mm') else '—'} | "
            f"{feature.get('face_count', 0)} |"
        )
        shown += 1
        if shown >= 40:
            break
    if len(features) > shown:
        lines.append(f"| … | 其余 {len(features) - shown} 个特征见 JSON | | | | |")
    lines.append("")
    lines.append(f"<details><summary>完整特征树（{len(features)} 项，按建模顺序）</summary>")
    lines.append("")
    for index, feature in enumerate(features, 1):
        suppressed = "（抑制）" if feature.get("suppressed") else ""
        lines.append(f"{index}. {feature['name']} — {feature.get('type', '')}{suppressed}")
    lines.append("")
    lines.append("</details>")
    lines.append("")

    lines.append("## 打印建议")
    lines.append("")
    if analysis and analysis["up_axis"] != "z":
        lines.append(f"- 当前按 **{analysis['up_axis'].upper()} 轴向上** 分析；导出 STL 后请在切片软件中确认摆放方向一致。")
    lines.append("- 优先调整摆放方向，让主要受力方向沿层线方向，避免层间受拉。")
    lines.append("- 45° 以上悬空开启支撑；支撑接触面建议留 0.2 mm 间隙或使用可溶界面。")
    lines.append("- 小孔、深孔打印后钻孔/铰孔修整；配合面预留 0.2 mm 余量。")
    lines.append("- 薄壁处加厚或加筋；大面积平板增加防翘边裙边/圆角。")
    lines.append("- 最终以切片软件预览（逐层检查支撑、空腔、细丝）为准。")
    lines.append("")

    lines.append("## 局限与复核")
    lines.append("")
    lines.append("- 本报告为几何启发式检查，不替代切片仿真、力学分析或打印测试。")
    lines.append("- 壁厚由三角网格射线估计，圆角/曲面处存在离散误差；极小特征可能漏检。")
    lines.append("- 悬空判断基于当前向上方向与 45° 阈值；更换摆放后结论会变化。")
    lines.append("- 装配体按零件分别分析，未检查零件之间的装配干涉与打印后组装公差。")
    lines.append("- 涉及密封、承力、配合的零件，必须由工程师复核并做首件验证。")
    lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def _load_config(path: str | None) -> dict[str, Any]:
    config = dict(DEFAULT_CONFIG)
    if path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        config.update(data)
    return config


def _merge_scope_issues(part_results: list[tuple[str, dict, list[Issue]]], config) -> list[Issue]:
    merged: list[Issue] = []
    for name, _part, issues in part_results:
        for issue in issues:
            if name:
                issue.feature = f"{name} / {issue.feature}"
            merged.append(issue)
    order = {"high": 0, "medium": 1, "low": 2}
    merged.sort(key=lambda item: (order.get(item.severity, 9), item.category, item.feature))

    def code_for(category: str) -> str:
        if "尺寸" in category:
            return "SIZE"
        if "壁厚" in category:
            return "WALL"
        if "悬空" in category:
            return "OVERHANG"
        if "孔" in category:
            return "HOLE"
        if "细小" in category:
            return "FEATURE"
        return "ISSUE"

    counters: dict[str, int] = {}
    for issue in merged:
        code = code_for(issue.category)
        counters[code] = counters.get(code, 0) + 1
        issue.id = f"{code}-{counters[code]:02d}"
    return merged


def run(args: argparse.Namespace) -> int:
    config = _load_config(args.printer)
    if getattr(args, "max_rays", None):
        config["max_rays"] = int(args.max_rays)
    output_dir = Path(args.out).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    images_dir = output_dir / "images"
    images_dir.mkdir(exist_ok=True)

    if args.model:
        model_path = str(Path(args.model).resolve())
    else:
        model_path = ""

    sw = connect_solidworks()
    if model_path:
        model, already_open = open_document(sw, model_path)
    else:
        model = sw.ActiveDoc
        already_open = True
        if model is None:
            raise RuntimeError("没有活动文档，请用 --model 指定模型路径")
        model_path = str(model.GetPathName)

    try:
        sw.Visible = True
    except Exception:
        pass

    model_name = str(model.GetTitle)
    stem = Path(model_name).stem
    doc_type = int(model.GetType)
    if doc_type not in (1, 2):
        raise ValueError(f"仅支持零件/装配体，当前文档类型：{doc_type}")

    print(f"[INFO] 模型：{model_name}")
    print(f"[INFO] 路径：{model_path}")
    print(f"[INFO] 已打开：{'是' if already_open else '否'}")

    up_axis = args.up_axis
    if up_axis == "auto":
        up_axis = "y"  # 装配体默认按 SolidWorks 世界坐标 Y 向上
    meta: dict[str, Any] = {
        "kind": "assembly" if doc_type == 2 else "part",
        "up_axis": up_axis,
        "model_path": model_path,
        "model_name": model_name,
        "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "config": config,
    }

    collected: dict[str, Any]
    part_results: list[tuple[str, dict, list[Issue]]] = []
    analysis_by_part: dict[str, Any] = {}

    if doc_type == 1:
        part = extract_part(model, int(config["max_rays"]))
        if args.up_axis == "auto":
            chosen, candidates = choose_up_axis(part["mesh"], config)
            up_axis = chosen
            meta["up_axis"] = up_axis
            meta["up_axis_auto"] = True
            meta["axis_candidates"] = candidates
            print(f"[INFO] 自动选择向上轴：{up_axis.upper()}（候选：{json.dumps(candidates, ensure_ascii=False)}）")
        part["cylinders_holes"] = _detect_holes(part.get("cylinders", []), up_axis, config)
        analysis = analyze_mesh(part["mesh"], config, up_axis) if part.get("mesh") else None
        issues = build_issues(part, analysis, config, stem) if analysis else build_issues(part, {}, config, stem)
        part_results.append((stem, part, issues))
        collected = part
        analysis_by_part[stem] = analysis
    else:
        assembly = collect_assembly(model, config, up_axis)
        collected = assembly
        for path, part in assembly["unique_parts"].items():
            if part.get("error"):
                continue
            part["cylinders_holes"] = _detect_holes(part.get("cylinders", []), up_axis, config)
            analysis = analyze_mesh(part["mesh"], config, up_axis) if part.get("mesh") else None
            issues = build_issues(part, analysis, config, part.get("name", Path(path).stem)) if analysis else []
            part_results.append((part.get("name", Path(path).stem), part, issues))
            analysis_by_part[part.get("name", Path(path).stem)] = analysis
        meta["components"] = assembly["components"]
        meta["bbox_mm"] = assembly["bbox_mm"]
        meta["unique_part_count"] = len(assembly["unique_parts"])
        summaries = []
        for name, part, issues in part_results:
            analysis = analysis_by_part.get(name)
            mesh = part.get("mesh")
            summaries.append(
                {
                    "name": name,
                    "bbox_mm": mesh["bbox_mm"] if mesh else None,
                    "triangles": len(mesh["areas"]) if mesh else 0,
                    "analysis": analysis,
                    "high": sum(1 for i in issues if i.severity == "high"),
                    "medium": sum(1 for i in issues if i.severity == "medium"),
                    "low": sum(1 for i in issues if i.severity == "low"),
                    "error": part.get("error"),
                }
            )
        meta["part_summaries"] = summaries

    # 截图
    images: dict[str, str | None] = {}
    extra_images: list[str] = []
    if not args.no_screenshots:
        images = capture_views(model, sw, images_dir, stem)
        if doc_type == 1 and analysis_by_part.get(stem):
            heatmap = render_overhang_map(
                collected["mesh"], analysis_by_part[stem], up_axis,
                images_dir / f"{stem}_overhang_map.png",
                angle_deg=float(config["max_overhang_deg"]),
            )
            if heatmap:
                extra_images.append(heatmap)

    # 汇总问题（装配体加零件名前缀）
    if doc_type == 2:
        all_issues = _merge_scope_issues(part_results, config)
        # 装配整体尺寸单独检查
        assembly_dims = assembly.get("bbox_mm")
        if assembly_dims:
            build = [float(v) for v in config["build_volume_mm"]]
            assembly_fit = all(a <= b for a, b in zip(sorted(assembly_dims), sorted(build)))
            if not assembly_fit:
                all_issues.insert(
                    0,
                    Issue(
                        id="SIZE-00",
                        severity="high",
                        category="装配整体超限",
                        feature="装配体整体",
                        measured=_fmt_dims(assembly_dims) + " mm",
                        threshold=_fmt_dims(build) + " mm",
                        evidence="装配体整体尺寸超出打印空间；整机打印必须拆分或大幅缩放。",
                        suggestion="按零件分别打印并设计装配结构；或整体缩放（会改变壁厚与配合）。",
                    ),
                )
    else:
        all_issues = part_results[0][2]

    # 单零件主分析写入报告；装配体取最严重零件做示例
    primary_part = part_results[0][1] if part_results else collected
    primary_analysis = analysis_by_part.get(part_results[0][0]) if part_results else None

    report_path = output_dir / f"{stem}_print_check.md"
    write_markdown(
        report_path, model_name, model_path, primary_part, primary_analysis,
        all_issues, config, images, extra_images, meta,
    )

    payload = {
        "meta": meta,
        "verdict": verdict_for(all_issues)[0],
        "summary": {
            "high": sum(1 for i in all_issues if i.severity == "high"),
            "medium": sum(1 for i in all_issues if i.severity == "medium"),
            "low": sum(1 for i in all_issues if i.severity == "low"),
        },
        "issues": [i.__dict__ for i in all_issues],
        "images": images,
        "extra_images": extra_images,
        "parts": [
            {
                "name": name,
                "path": part.get("path"),
                "bodies": part.get("bodies"),
                "features": part.get("features"),
                "cylinders_holes": part.get("cylinders_holes"),
                "analysis": analysis_by_part.get(name),
                "bbox_mm": part.get("mesh", {}).get("bbox_mm") if part.get("mesh") else None,
            }
            for name, part, _issues in part_results
        ],
        "assembly": (
            {
                "bbox_mm": assembly.get("bbox_mm"),
                "components": assembly.get("components"),
            }
            if doc_type == 2
            else None
        ),
    }
    json_path = output_dir / f"{stem}_print_check.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    verdict, _ = verdict_for(all_issues)
    print("")
    print(f"[RESULT] {verdict}")
    print(f"[RESULT] 高风险 {payload['summary']['high']} / 中风险 {payload['summary']['medium']} / 低风险 {payload['summary']['low']}")
    print(f"[OK] Markdown 报告：{report_path}")
    print(f"[OK] JSON 数据：{json_path}")
    if images:
        print(f"[OK] 截图目录：{images_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="SolidWorks 3D 打印可打印性检查（呼吸检查）",
    )
    parser.add_argument("--model", help="SLDPRT/SLDASM 路径；省略时使用当前活动文档")
    parser.add_argument("--out", required=True, help="输出目录")
    parser.add_argument("--printer", help="打印配置 JSON 路径")
    parser.add_argument(
        "--up-axis", choices=["auto", "x", "y", "z"], default="y",
        help="打印向上轴；默认 Y（SolidWorks 建模约定），auto 自动比较 X/Y/Z，STL 已按 Z 向上摆放时用 z",
    )
    parser.add_argument("--no-screenshots", action="store_true", help="跳过截图")
    parser.add_argument("--max-rays", type=int, default=None, help="壁厚射线采样上限")
    args = parser.parse_args(argv)

    try:
        return run(args)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
