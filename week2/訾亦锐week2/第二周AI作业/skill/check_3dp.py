#!/usr/bin/env python
"""SolidWorks 零件 3D 打印可行性检查。

通过 COM 读取后台打开的零件：外包尺寸、特征树、圆柱面关键尺寸、平面壁厚证据，
导出多视角截图，并输出包含具体特征名与修改建议的 JSON / Markdown 报告。

用法：
  python check_3dp.py --file "C:\\path\\to\\part.SLDPRT" --output "C:\\path\\to\\report"
  python check_3dp.py --doc tractor --output "C:\\path\\to\\report"
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import win32com.client as win32com_client
import pythoncom
from win32com.client import VARIANT

# 复用官方 solidworks-automation Skill 的已验证底层模块
AUTOMATION_ROOT = Path.home() / ".workbuddy" / "skills" / "solidworks-automation"
sys.path.insert(0, str(AUTOMATION_ROOT))

from scripts.sw_connect import get_com_member  # noqa: E402
from scripts import sw_measure  # noqa: E402
from scripts import sw_review  # noqa: E402

MM = 1000.0  # SolidWorks API 用米，报告用毫米


def find_skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def connect_sw():
    sw = win32com_client.Dispatch("SldWorks.Application")
    return sw


def doc_list(sw):
    try:
        docs = sw.GetDocuments
        if callable(docs):
            docs = docs()
        return list(docs or [])
    except Exception:
        try:
            return list(get_com_member(sw, "GetDocuments") or [])
        except Exception:
            return []


def pick_document(sw, doc_keyword: str | None, file_path: str | None):
    """按 --file 打开或按 --doc 关键字匹配已打开文档；否则用活动文档。"""
    docs = doc_list(sw)
    if file_path:
        target = Path(file_path).resolve()
        for doc in docs:
            try:
                path = Path(get_com_member(doc, "GetPathName") or "").resolve()
                if path == target:
                    print(f"使用已打开文档: {get_com_member(doc, 'GetTitle')}")
                    return doc
            except Exception:
                pass
        errors = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        warnings = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        sw.Visible = False
        doc = sw.OpenDoc6(str(target), 1, 0, "", errors, warnings)
        if doc is None:
            raise RuntimeError(f"打开文档失败: {target} (errors={errors.value})")
        print(f"已后台打开: {target}")
        return doc

    if doc_keyword:
        key = doc_keyword.lower()
        for doc in docs:
            title = str(get_com_member(doc, "GetTitle") or "")
            path = str(get_com_member(doc, "GetPathName") or "")
            if key in title.lower() or key in path.lower():
                print(f"匹配文档: {title}")
                return doc
        raise RuntimeError(f"没有找到标题/路径含 '{doc_keyword}' 的已打开文档")

    active = get_com_member(sw, "ActiveDoc")
    if active is not None:
        return active
    if docs:
        return docs[0]
    raise RuntimeError("SolidWorks 中没有可用文档，请用 --file 指定零件")


def feature_name_of_face(face) -> str:
    try:
        feat = get_com_member(face, "GetFeature")
        if feat is not None:
            return str(get_com_member(feat, "Name") or "未知特征")
    except Exception:
        pass
    return "未知特征"


def collect_planar_faces(doc):
    """读取所有平面面片：法向轴、位置、另两轴范围、来源特征。"""
    faces_out = []
    try:
        bodies = get_com_member(doc, "GetBodies", 0) or []
    except Exception:
        bodies = []
    for body_index, body in enumerate(bodies):
        try:
            faces = get_com_member(body, "GetFaces") or []
        except Exception:
            continue
        for face_index, face in enumerate(faces):
            try:
                box = get_com_member(face, "GetBox")
                if not box or len(box) != 6:
                    continue
                x1, y1, z1, x2, y2, z2 = [float(v) * MM for v in box]
            except Exception:
                continue
            extents = [abs(x2 - x1), abs(y2 - y1), abs(z2 - z1)]
            normal_axis = None
            for axis, value in enumerate(extents):
                if value <= 0.05:  # 平面
                    normal_axis = axis
                    break
            if normal_axis is None:
                continue
            lows = [min(x1, x2), min(y1, y2), min(z1, z2)]
            highs = [max(x1, x2), max(y1, y2), max(z1, z2)]
            faces_out.append({
                "body_index": body_index,
                "face_index": face_index,
                "normal_axis": normal_axis,
                "position_mm": (lows[normal_axis] + highs[normal_axis]) / 2.0,
                "low_mm": lows,
                "high_mm": highs,
                "feature": feature_name_of_face(face),
                "face_object": face,
            })
    return faces_out


def detect_thin_walls(planar_faces, min_wall_mm: float, min_overlap_mm: float = 12.0):
    """在平行平面之间寻找间距很小且重叠面积明显的配对，作为薄壁证据。"""
    groups = {}
    for f in planar_faces:
        key = (f["normal_axis"], round(f["position_mm"], 1))
        groups.setdefault(key, []).append(f)

    by_axis = {}
    for (axis, pos), items in groups.items():
        by_axis.setdefault(axis, []).append((pos, items))

    results = []
    for axis, entries in by_axis.items():
        entries.sort(key=lambda item: item[0])
        for i in range(len(entries) - 1):
            pos_a, items_a = entries[i]
            pos_b, items_b = entries[i + 1]
            gap = pos_b - pos_a
            if gap <= 0.05 or gap > min_wall_mm:
                continue
            other_axes = [a for a in range(3) if a != axis]
            best = None
            for fa in items_a:
                for fb in items_b:
                    overlaps = []
                    for a in other_axes:
                        low = max(fa["low_mm"][a], fb["low_mm"][a])
                        high = min(fa["high_mm"][a], fb["high_mm"][a])
                        overlaps.append(high - low)
                    if min(overlaps) >= min_overlap_mm:
                        area = overlaps[0] * overlaps[1]
                        if best is None or area > best["overlap_area_mm2"]:
                            best = {
                                "axis": "XYZ"[axis],
                                "thickness_mm": round(gap, 2),
                                "overlap_area_mm2": round(area, 1),
                                "overlap_extents_mm": [round(v, 1) for v in overlaps],
                                "feature_names": sorted({fa["feature"], fb["feature"]}),
                                "same_feature": fa["feature"] == fb["feature"],
                                "face_indices": [fa["face_index"], fb["face_index"]],
                                "body_index": fa["body_index"],
                            }
            if best:
                results.append(best)
    # 按厚度升序，去重
    dedup = []
    for item in results:
        signature = (tuple(item["feature_names"]), item["axis"], item["thickness_mm"])
        if signature not in [(tuple(d["feature_names"]), d["axis"], d["thickness_mm"]) for d in dedup]:
            dedup.append(item)
    return dedup


def cylindrical_face_features(doc, measurements):
    """把圆柱面测量数据映射回特征名。"""
    try:
        bodies = get_com_member(doc, "GetBodies", 0) or []
    except Exception:
        bodies = []
    mapping = {}
    for item in measurements.get("cylindrical_faces", []):
        bi = item.get("body_index", 0)
        fi = item.get("face_index")
        if bi < len(bodies) and fi is not None:
            try:
                faces = get_com_member(bodies[bi], "GetFaces") or []
                if fi < len(faces):
                    mapping[id(item)] = feature_name_of_face(faces[fi])
            except Exception:
                pass
    return mapping


def build_report(doc, args):
    title = str(get_com_member(doc, "GetTitle") or "未命名")
    path = str(get_com_member(doc, "GetPathName") or "")

    envelope = sw_measure.collect_exact_part_bounding_box(doc)
    summary = sw_review.collect_model_summary(doc)
    measurements = sw_review.collect_geometry_measurements(doc)
    mass = sw_measure.collect_mass_properties(doc)
    planar = collect_planar_faces(doc)
    thin_walls = detect_thin_walls(planar, args.min_wall)
    cyl_features = cylindrical_face_features(doc, measurements)

    findings = []

    def add(rule, severity, title_text, feature_names, evidence, suggestion):
        findings.append({
            "rule": rule,
            "severity": severity,
            "title": title_text,
            "feature_names": feature_names,
            "evidence": evidence,
            "suggestion": suggestion,
        })

    size = envelope.get("size_mm", [0, 0, 0])
    if size and max(size) > args.max_size:
        add("OVERSIZE", "高", "外包尺寸超出常见打印成型范围",
            ["整个零件"],
            {"size_mm": size, "limit_mm": args.max_size},
            f"最长边 {max(size):.0f} mm 超过设定上限 {args.max_size:.0f} mm；建议沿长轴分件打印后用定位榫/螺柱拼接，或整体等比缩小。")

    for wall in thin_walls[:8]:
        same = wall.get("same_feature", False)
        severity = "高" if same else "中"
        title_text = "壁厚过薄" if same else "疑似薄壁（特征交叠，需人工复核）"
        suffix = ("该薄壁由同一特征形成，建议加厚" if same else
                  "两处特征在此处交叠形成薄区，先确认是否为外露壁；若外露则建议加厚")
        add("THIN_WALL", severity, title_text,
            wall["feature_names"],
            {"thickness_mm": wall["thickness_mm"], "axis": wall["axis"],
             "overlap_area_mm2": wall["overlap_area_mm2"],
             "overlap_extents_mm": wall["overlap_extents_mm"],
             "same_feature": same},
            f"在 {wall['axis']} 方向检测到约 {wall['thickness_mm']:.1f} mm 的薄区，重叠面积 {wall['overlap_area_mm2']:.0f} mm²。"
            f"{suffix}至 ≥ {max(args.min_wall * 2, 2.4):.1f} mm（至少 2~3 倍喷嘴直径），或改为加强筋结构。")

    feature_types = {f["name"]: f["type"] for f in summary.get("features", [])}
    for cyl in measurements.get("cylindrical_faces", []):
        diameter = cyl.get("diameter_mm", 0)
        length = cyl.get("axial_length_mm", 0)
        fname = cyl_features.get(id(cyl), "未知特征")
        axis = cyl.get("axis", [])
        if diameter < args.min_feature:
            add("THIN_FEATURE", "中", "细小圆柱特征",
                [fname],
                {"diameter_mm": diameter, "axial_length_mm": length, "origin_mm": cyl.get("origin_mm")},
                f"圆柱面直径仅 {diameter:.1f} mm，低于建议下限 {args.min_feature:.1f} mm；"
                "FDM 打印易断或尺寸失真，建议加粗，或改为独立打印后装配。")
        horizontal = len(axis) == 3 and abs(axis[2]) < 0.3
        if diameter > 0 and length / diameter >= 5:
            if horizontal:
                add("SLENDER_OVERHANG", "中", "水平细长特征，悬空风险",
                    [fname],
                    {"diameter_mm": diameter, "axial_length_mm": length,
                     "slenderness": round(length / diameter, 1), "axis": axis},
                    f"长径比约 {length / diameter:.1f}，水平悬空打印需要支撑；建议缩短跨距、加支撑或改为分件。")
            else:
                add("SLENDER_COLUMN", "中", "细长立柱，打印稳定性风险",
                    [fname],
                    {"diameter_mm": diameter, "axial_length_mm": length,
                     "slenderness": round(length / diameter, 1), "axis": axis},
                    f"长径比约 {length / diameter:.1f}，打印时易抖动或折断；"
                    "建议加粗根部、缩短高度、增加支撑或改为独立打印后装配。")

    for feat in summary.get("features", []):
        name = str(feat.get("name", ""))
        if any(k in name for k in ("顶棚", "Roof", "悬挑", "Overhang", "挡泥板", "Fender")):
            add("LARGE_OVERHANG", "中", "悬挑/薄板类特征需确认支撑",
                [name],
                {"feature_type": feat.get("type"), "health_status": feat.get("health_status")},
                "该特征名称表明存在悬挑或薄板；建议在切片软件中开启支撑并检查首层附着，必要时减小悬挑量或增加过渡圆角。")

    body_count = len(get_com_member(doc, "GetBodies", 0) or [])
    if body_count > 1:
        add("MULTI_BODY", "中", "零件含多个实体",
            ["整个零件"], {"body_count": body_count},
            "多实体模型在切片时会被视为多个独立零件；建议分件导出 STL 并逐一检查连接面与装配间隙。")

    if not mass.get("material_assigned"):
        add("NO_MATERIAL", "低", "未指定材料",
            ["整个零件"], {"density_kg_m3": mass.get("density_kg_m3")},
            "未指定材料，质量与收缩补偿不可靠；建议在 SolidWorks 中指定实际打印材料后复核尺寸补偿。")

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "document": {"title": title, "path": path},
        "envelope_mm": envelope,
        "body_count": body_count,
        "feature_count": summary.get("feature_count"),
        "features": summary.get("features", []),
        "cylindrical_faces": measurements.get("cylindrical_faces", []),
        "thin_wall_evidence": thin_walls,
        "mass_properties": mass,
        "findings": findings,
        "rules_checked": ["OVERSIZE", "THIN_WALL", "THIN_FEATURE",
                          "SLENDER_OVERHANG", "SLENDER_COLUMN", "LARGE_OVERHANG",
                          "MULTI_BODY", "NO_MATERIAL"],
    }


def write_markdown(report, output_dir, screenshots):
    lines = ["# SolidWorks 模型 3D 打印可行性检查报告", ""]
    doc = report["document"]
    lines += [f"- 文档：**{doc['title']}**", f"- 路径：`{doc['path']}`",
              f"- 生成时间：{report['generated_at']}", ""]
    size = report["envelope_mm"].get("size_mm", [])
    lines += ["## 1. 模型概况", "",
              f"- 外包尺寸：**{size[0]:.0f} × {size[1]:.0f} × {size[2]:.0f} mm**" if len(size) == 3 else f"- 外包尺寸：{size}",
              f"- 实体数：{report['body_count']}",
              f"- 特征数：{report['feature_count']}",
              f"- 体积：{report['mass_properties'].get('volume_mm3', 0):.0f} mm³", ""]
    if screenshots:
        lines += ["## 2. 多视角截图", ""]
        for shot in screenshots:
            lines.append(f"- `{shot}`")
        lines.append("")

    findings = report["findings"]
    lines += ["## 3. 风险清单", ""]
    if not findings:
        lines.append("未发现明显 3D 打印风险。")
    for index, item in enumerate(findings, 1):
        lines += [f"### {index}. [{item['severity']}] {item['title']} ({item['rule']})", "",
                  f"- **相关特征**：{', '.join(item['feature_names'])}",
                  f"- **证据**：`{json.dumps(item['evidence'], ensure_ascii=False)}`",
                  f"- **修改建议**：{item['suggestion']}", ""]

    triggered = {f["rule"] for f in findings}
    lines += ["## 4. 规则覆盖情况", ""]
    for rule in report["rules_checked"]:
        lines.append(f"- {rule}：{'已触发' if rule in triggered else '通过 / 未发现'}")
    lines.append("")
    target = output_dir / "report_3dp.md"
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description="SolidWorks 零件 3D 打印可行性检查")
    parser.add_argument("--file", help="零件文件路径；若未打开则后台打开")
    parser.add_argument("--doc", help="已打开文档的标题/路径关键字")
    parser.add_argument("--output", required=True, help="报告输出目录")
    parser.add_argument("--max-size", type=float, default=220.0, help="最大允许尺寸 mm")
    parser.add_argument("--min-wall", type=float, default=3.0, help="最小允许壁厚 mm")
    parser.add_argument("--min-feature", type=float, default=8.0, help="最小允许特征直径 mm")
    parser.add_argument("--no-screenshots", action="store_true", help="跳过多视角截图")
    args = parser.parse_args(argv)

    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    sw = connect_sw()
    doc = pick_document(sw, args.doc, args.file)
    report = build_report(doc, args)

    screenshots = []
    if not args.no_screenshots:
        views_dir = output_dir / "views"
        try:
            screenshots = sw_review.save_review_previews(
                doc, str(views_dir), basename="3dp_check",
                views=("isometric", "front", "top", "right"),
            )
        except Exception as exc:
            report["screenshot_error"] = str(exc)
            print("截图导出失败:", exc, file=sys.stderr)

    json_path = output_dir / "report_3dp.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    md_path = write_markdown(report, output_dir, screenshots)

    print(f"检查完成：{len(report['findings'])} 条风险")
    for finding in report["findings"]:
        print(f"  [{finding['severity']}] {finding['rule']}: {finding['title']} -> {', '.join(finding['feature_names'])}")
    print("JSON:", json_path)
    print("Markdown:", md_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
