# -*- coding: utf-8 -*-
"""3D 打印可行性检查：读取活动 SolidWorks 零件，输出风险报告与多视角截图。

复用 solidworks-automation 技能中已验证的 COM 封装与审查模块。
只读模型，不修改几何。
"""
import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SOLIDWORKS_SKILL = Path(r"C:\Users\CHEMILUMINESCENCE\.workbuddy\skills\solidworks-automation")
PROJECT_ROOT = SKILL_DIR.parent
sys.path.insert(0, str(DEFAULT_SOLIDWORKS_SKILL / "scripts"))

from sw_connect import connect_solidworks  # noqa: E402
from sw_review import (  # noqa: E402
    collect_model_summary, collect_geometry_measurements,
    save_review_previews, zoom_to_fit, clear_selection_for_preview,
)


def _num(value, default=None):
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _com(obj, name, *args, default=None):
    try:
        val = getattr(obj, name)
        if args:
            val = val(*args)
        elif callable(val):
            # 动态 COM 下部分属性(如 GetBodyBox/Normal)表现为方法，需显式调用
            val = val()
        return val
    except Exception:
        return default


def analyze_model(model, args):
    """从 COM 读取证据并生成检查项。"""
    findings = []
    evidence = {}

    # --- 1. 包络尺寸 ---
    measurements = collect_geometry_measurements(model)
    env = measurements.get("envelope_mm") or {}
    evidence["measurements"] = measurements
    size = [env.get(k) for k in ("length", "width", "height")]
    size = [v for v in size if isinstance(v, (int, float))]
    if len(size) == 3:
        fits = all(size[i] <= args.build_volume[i] for i in range(3))
        findings.append({
            "id": "build_volume", "status": "pass" if fits else "fail", "severity": "critical",
            "feature": "整件包络",
            "message": ("外形包络在成型空间内。" if fits else
                        f"外形包络 {size} mm 超出成型空间 {args.build_volume} mm。"),
            "suggestion": ("无需调整尺寸。" if fits else
                           "拆分零件、缩小外形，或更换更大成型空间的打印机；优先沿最长轴切分。"),
            "evidence": {"envelope_mm": size, "build_volume_mm": args.build_volume},
        })
    else:
        findings.append({
            "id": "build_volume", "status": "warning", "severity": "critical",
            "feature": "整件包络", "message": "未能从 GetPartBox 读取完整包络尺寸。",
            "suggestion": "检查零件是否有有效实体，或手工核对尺寸。",
            "evidence": {"errors": measurements.get("errors", [])},
        })

    # --- 2. 特征树 ---
    summary = collect_model_summary(model)
    evidence["summary"] = {
        "title": summary.get("title"), "path": summary.get("path"),
        "feature_count": summary.get("feature_count"),
        "features": summary.get("features", []),
        "faulty_features": summary.get("faulty_features", []),
        "warning_features": summary.get("warning_features", []),
    }
    if summary.get("faulty_features"):
        names = [f.get("name") for f in summary["faulty_features"]]
        findings.append({
            "id": "feature_health", "status": "fail", "severity": "high",
            "feature": ", ".join(str(n) for n in names),
            "message": f"存在 {len(names)} 个错误状态特征。",
            "suggestion": "在 SolidWorks 中重建/修复这些特征后再评估打印。",
            "evidence": {"faulty_features": summary["faulty_features"]},
        })

    # --- 3. 逐实体：薄板 / 细长易断 ---
    bodies = _com(model, "GetBodies2", 0, False, default=[]) or []
    body_records = []
    for idx, body in enumerate(bodies):
        name = _com(body, "Name") or f"Body{idx + 1}"
        box = _com(body, "GetBodyBox", default=None)
        rec = {"name": name, "body_index": idx, "box_mm": None}
        if box and len(box) >= 6:
            dims = [abs(_num(box[i + 3], 0.0) - _num(box[i], 0.0)) * 1000.0 for i in range(3)]
            rec["box_mm"] = [round(d, 3) for d in dims]
            rec["min_dim_mm"] = round(min(dims), 3)
            rec["aspect"] = round(max(dims) / min(dims), 3) if min(dims) > 1e-6 else None
        body_records.append(rec)
    evidence["bodies"] = body_records

    for rec in body_records:
        dims = rec.get("box_mm")
        if dims and rec.get("min_dim_mm", 1e9) <= args.thin_feature:
            findings.append({
                "id": "thin_wall", "status": "fail" if rec["min_dim_mm"] < args.min_wall else "warning",
                "severity": "high", "feature": rec["name"],
                "message": f"实体 {rec['name']} 最小厚度仅 {rec['min_dim_mm']} mm，属于薄板/薄壁结构。",
                "suggestion": (f"将壁厚增至 ≥ {args.min_wall} mm（FDM 常用 ≥ 0.8~1.2 mm）；"
                               "或加筋、改成实体，避免打印中翘曲/断裂。"),
                "evidence": {"body": rec},
            })
        if dims and rec.get("aspect") and rec["aspect"] >= args.slender_aspect:
            small = sorted(dims)[:2]
            if max(small) <= args.slender_max_dia:
                findings.append({
                    "id": "slender_fragile", "status": "warning", "severity": "medium",
                    "feature": rec["name"],
                    "message": f"实体 {rec['name']} 长径比 {rec['aspect']}，横截面约 {small} mm，属细长易断结构。",
                    "suggestion": "加粗截面、增加支撑连接或改为分体打印后装配，避免搬运/使用中折断。",
                    "evidence": {"body": rec},
                })

    # --- 4. 面级证据：悬空面 + 薄板（不依赖 IsPlane 属性，动态 COM 常缺失） ---
    downward = []
    planar = []  # 平面候选：用于平行面配对求板厚
    for idx, body in enumerate(bodies):
        body_name = _com(body, "Name") or f"Body{idx + 1}"
        faces = _com(body, "GetFaces", default=[]) or []
        for fidx, face in enumerate(faces):
            normal = _com(face, "Normal", default=None)
            box = _com(face, "GetBox", default=None)
            area_mm2 = _num(_com(face, "GetArea", default=0.0), 0.0) * 1_000_000.0

            axis = None
            if box and len(box) >= 6:
                fdim = [abs(_num(box[i + 3], 0.0) - _num(box[i], 0.0)) * 1000.0 for i in range(3)]
                small = [i for i in range(3) if fdim[i] < 0.5]
                if len(small) == 1 and area_mm2 >= 100.0:
                    axis = small[0]
                    planar.append({
                        "body": body_name, "face_index": fidx, "axis": axis,
                        "plane_mm": (float(box[axis]) + float(box[axis + 3])) * 500.0,
                        "normal_sign": 1 if (_num((normal or [0, 0, 0])[axis], 0.0) >= 0) else -1,
                        "span": [[float(box[j]) * 1000.0, float(box[j + 3]) * 1000.0]
                                 for j in range(3) if j != axis],
                        "area_mm2": area_mm2,
                    })

            if not normal or len(normal) < 3:
                continue
            nz = _num(normal[2], 0.0)
            if nz >= -0.5:  # 朝下（含大角度悬垂）
                continue
            if area_mm2 < 25.0:
                continue
            downward.append({
                "body": body_name, "face_index": fidx, "area_mm2": round(area_mm2, 2),
                "normal_z": round(nz, 3),
            })
    evidence["downward_faces"] = downward[:40]

    # 平行反向面配对：两面法向轴相同、方向相反、投影重叠 -> 面间距即板厚
    thin_plates = []
    for i, a in enumerate(planar):
        for b in planar[i + 1:]:
            if a["axis"] != b["axis"] or a["normal_sign"] == b["normal_sign"]:
                continue
            gap = abs(a["plane_mm"] - b["plane_mm"])
            if not (0.05 < gap <= args.thin_feature):
                continue
            overlap = 1.0
            for sa, sb in zip(a["span"], b["span"]):
                lo, hi = max(sa[0], sb[0]), min(sa[1], sb[1])
                len_a = sa[1] - sa[0]
                len_b = sb[1] - sb[0]
                # 相对较小面计算覆盖率：小面被大面包含时仍判为重叠
                length = min(len_a, len_b)
                overlap *= max(0.0, hi - lo) / length if length > 0 else 0.0
            if overlap < 0.8:
                continue
            thin_plates.append({
                "body": a["body"], "thickness_mm": round(gap, 3),
                "overlap": round(overlap, 2),
                "min_area_mm2": round(min(a["area_mm2"], b["area_mm2"]), 2),
                "faces": [a["face_index"], b["face_index"]], "axis": a["axis"],
            })
    evidence["thin_plates"] = thin_plates[:40]

    if thin_plates:
        sample = max(thin_plates, key=lambda d: d["min_area_mm2"])
        findings.append({
            "id": "thin_wall", "status": "fail" if sample["thickness_mm"] < args.min_wall else "warning",
            "severity": "high", "feature": sample["body"],
            "message": (f"检测到 {len(thin_plates)} 处薄板结构，最薄约 {sample['thickness_mm']} mm，"
                        f"位于 {sample['body']}（投影重叠 {int(sample['overlap'] * 100)}%）。"),
            "suggestion": (f"将壁厚增至 ≥ {args.min_wall} mm（FDM 常用 ≥ 0.8~1.2 mm）；"
                           "薄顶棚可加筋或加厚，避免翘曲与层间开裂。"),
            "evidence": {"count": len(thin_plates), "thinnest": sample},
        })
    if downward:
        total = round(sum(d["area_mm2"] for d in downward), 2)
        worst = max(downward, key=lambda d: d["area_mm2"])
        findings.append({
            "id": "overhang", "status": "warning", "severity": "medium",
            "feature": worst["body"],
            "message": (f"检测到 {len(downward)} 个朝下/悬垂平面，总面积约 {total} mm²；"
                        f"最大位于 {worst['body']}（约 {worst['area_mm2']} mm²）。"),
            "suggestion": "调整打印方向使该面朝上，或添加支撑/斜面（>45°）与桥接优化；大平面建议重新摆放。",
            "evidence": {"count": len(downward), "total_area_mm2": total, "largest": worst},
        })
    else:
        findings.append({
            "id": "overhang", "status": "warning", "severity": "low",
            "feature": "—", "message": "未检测到明显朝下大平面；悬垂角仍需结合截图人工确认。",
            "suggestion": "目视检查等轴测与右视图中的悬臂/桥接结构。",
            "evidence": {"count": 0},
        })

    # --- 5. 圆柱/孔信息（作为证据附入报告） ---
    holes = measurements.get("holes", [])
    cylinders = measurements.get("cylindrical_faces", [])
    evidence["holes"] = holes[:20]
    evidence["cylindrical_face_count"] = len(cylinders)
    if holes:
        too_small = [h for h in holes if _num(h.get("diameter_mm"), 99.0) < args.min_wall * 2]
        if too_small:
            findings.append({
                "id": "tiny_holes", "status": "warning", "severity": "medium",
                "feature": "内部孔壁", "message": f"存在 {len(too_small)} 个直径过小的孔，难以可靠打印。",
                "suggestion": "放大孔径到 ≥ 2×最小壁厚，或改为后加工/沉孔结构。",
                "evidence": {"holes": too_small[:10]},
            })

    # 细长外部圆柱面（如排气管）：直径小且轴向较长 -> 易断
    slender_cyl = []
    for cyl in cylinders:
        dia = _num(cyl.get("diameter_mm"), 0.0) or 0.0
        axial = _num(cyl.get("axial_length_mm"), 0.0) or 0.0
        if not cyl.get("internal") and 0 < dia <= args.slender_max_dia and dia > 0:
            if axial / dia >= args.slender_aspect:
                slender_cyl.append({"diameter_mm": round(dia, 2),
                                    "axial_length_mm": round(axial, 2),
                                    "aspect": round(axial / dia, 2),
                                    "origin_mm": cyl.get("origin_mm"), "axis": cyl.get("axis")})
    evidence["slender_cylinders"] = slender_cyl[:20]
    if slender_cyl:
        worst = max(slender_cyl, key=lambda d: d["aspect"])
        findings.append({
            "id": "slender_fragile", "status": "warning", "severity": "medium",
            "feature": f"细长圆柱面(直径{worst['diameter_mm']}mm)",
            "message": (f"检测到 {len(slender_cyl)} 个细长外部圆柱结构，"
                        f"最长径比 {worst['aspect']}（直径 {worst['diameter_mm']} mm，"
                        f"长约 {worst['axial_length_mm']} mm）。"),
            "suggestion": "加粗截面、缩短悬臂或增加支撑根部，避免打印/使用中折断；必要时分体打印后装配。",
            "evidence": {"count": len(slender_cyl), "worst": worst},
        })

    return findings, evidence


def verdict(findings):
    statuses = [f["status"] for f in findings]
    if "fail" in statuses:
        return "需修改后打印", "存在尺寸超限或关键结构风险，建议按报告修改后再打印。"
    if "warning" in statuses:
        return "可打印但需人工复核", "未发现硬性失败项，但有悬空/薄壁等提示，需结合截图与工艺确认。"
    return "可打印", "检查项均通过；仍需按实际设备与材料做最终确认。"


def write_report(out_dir, findings, evidence, screenshots, args, model_info):
    out_dir.mkdir(parents=True, exist_ok=True)
    conclusion, reason = verdict(findings)
    report = {
        "schemaVersion": "1.0",
        "tool": "sw-3dprint-check",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "model": model_info,
        "parameters": {
            "build_volume_mm": args.build_volume, "min_wall_mm": args.min_wall,
            "thin_feature_mm": args.thin_feature, "slender_aspect": args.slender_aspect,
            "slender_max_dia_mm": args.slender_max_dia,
        },
        "summary": {"status": conclusion, "reason": reason,
                    "fail": sum(f["status"] == "fail" for f in findings),
                    "warning": sum(f["status"] == "warning" for f in findings),
                    "pass": sum(f["status"] == "pass" for f in findings)},
        "findings": findings,
        "evidence": evidence,
        "screenshots": screenshots,
    }
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# SolidWorks 3D 打印可行性检查报告", "",
             f"- 模型：{model_info.get('path') or model_info.get('title')}",
             f"- 结论：**{conclusion}** — {reason}",
             f"- 统计：fail {report['summary']['fail']} / warning {report['summary']['warning']} / pass {report['summary']['pass']}",
             f"- 成型空间：{args.build_volume} mm；最小建议壁厚：{args.min_wall} mm", "",
             "## 风险与建议", ""]
    if findings:
        for f in findings:
            lines += [f"### [{f['status'].upper()}] {f['id']} — {f['feature']}", "",
                      f"- 问题：{f['message']}", f"- 建议：{f['suggestion']}", ""]
    else:
        lines += ["未生成检查项。", ""]
    lines += ["## 多视角截图", ""]
    for p in screenshots:
        lines.append(f"- {Path(p).name}")
    lines += ["", "> 说明：检查依据为实时 COM 读取的几何证据与经验阈值，属于风险提示；"
                    "最终可打印性需结合设备、材料、打印方向与实际工艺确认。"]
    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out-dir", required=True)
    p.add_argument("--file", default=None)
    p.add_argument("--build-volume", default="220,220,250")
    p.add_argument("--min-wall", type=float, default=1.2)
    p.add_argument("--thin-feature", type=float, default=3.0)
    p.add_argument("--slender-aspect", type=float, default=5.0)
    p.add_argument("--slender-max-dia", type=float, default=20.0)
    p.add_argument("--version", type=int, default=2026)
    args = p.parse_args()
    args.build_volume = [float(x) for x in args.build_volume.split(",")][:3]
    if len(args.build_volume) != 3:
        raise SystemExit("成型空间需为 X,Y,Z 三个数值")

    out_dir = Path(args.out_dir).expanduser().resolve()
    shots_dir = out_dir / "screenshots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    sw, model, meta = connect_solidworks(version=args.version, wait_seconds=15,
                                         visible=True, return_metadata=True)
    if args.file:
        from sw_connect import open_document
        model = open_document(sw, args.file, raise_on_error=True)
    if model is None:
        raise SystemExit("没有可用的活动文档，请在 SolidWorks 中打开零件或传 --file")
    model.ForceRebuild3(False)
    zoom_to_fit(model)
    clear_selection_for_preview(model)

    findings, evidence = analyze_model(model, args)
    shots = save_review_previews(model, str(shots_dir), basename="3dprint",
                                 views=("isometric", "front", "top", "right"))
    model_info = {        "title": _com(model, "GetTitle"), "path": _com(model, "GetPathName"),
        "sw_version": meta.get("actual_version"), "process_id": meta.get("process_id"),
    }
    report = write_report(out_dir, findings, evidence, shots, args, model_info)
    print("CHECK_OK")
    print(json.dumps(report["summary"], ensure_ascii=False))
    print("REPORT:", out_dir / "report.json")
    print("MARKDOWN:", out_dir / "report.md")


if __name__ == "__main__":
    main()
