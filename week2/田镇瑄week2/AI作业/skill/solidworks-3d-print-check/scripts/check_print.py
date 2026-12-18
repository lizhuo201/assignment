"""检查 SolidWorks 当前打开零件的 3D 打印可行性。

通过 COM 读取外包尺寸与特征树，导出多视角截图，生成检查报告.md。
用法: python check_print.py [--out 检查报告] [--printer 220x220x250] [--min-wall 1.2]
"""
import argparse
import os
import sys

# SolidWorks 标准视图 ID: 前视=1, 右视=4, 等轴测=7
VIEWS = [("正面", 1), ("侧面", 4), ("等轴测", 7)]
# 名称里出现这些词的特征，通常细长、易悬挑断裂
THIN_KEYWORDS = ["排气管", "方向盘", "座椅", "扶手", "天线", "把手", "支架", "杆", "管"]


def connect():
    try:
        import win32com.client
    except ImportError:
        sys.exit("报错: 没装 pywin32。先运行 pip install pywin32 再重试。")
    try:
        sw = win32com.client.GetActiveObject("SldWorks.Application")
    except Exception:
        try:
            sw = win32com.client.Dispatch("SldWorks.Application")
            sw.Visible = True
        except Exception as e:
            sys.exit(f"报错: 连不上 SolidWorks（{e}）。先打开 SolidWorks 并打开零件再运行。")
    doc = sw.ActiveDoc
    if doc is None:
        sys.exit("报错: SolidWorks 里没有打开的文档。先打开拖拉机零件（.SLDPRT）。")
    return sw, doc


def bounding_box_mm(doc):
    """返回 (长, 宽, 高) mm；读不到返回 None。"""
    try:
        bodies = doc.GetBodies2(0, True)  # 0 = solid body
        if not bodies:
            return None
        box = bodies[0].GetBodyBox  # 米: xmin,ymin,zmin,xmax,ymax,zmax
        if callable(box):
            box = box()
        return tuple(round((box[i + 3] - box[i]) * 1000, 1) for i in range(3))
    except Exception:
        return None


def feature_tree(doc):
    """返回 [(特征名, 类型), ...]。"""
    feats = []
    try:
        feat = doc.FirstFeature
        while feat is not None:
            feats.append((feat.Name, feat.GetTypeName2))
            feat = feat.GetNextFeature
    except Exception:
        pass
    return feats


def export_views(doc, out_dir):
    saved = []
    for name, view_id in VIEWS:
        try:
            doc.ShowNamedView2("", view_id)
            doc.ViewZoomtofit2()
            path = os.path.join(out_dir, f"{name}.png")
            doc.SaveAs3(path, 0, 0)
            if os.path.exists(path):
                saved.append(path)
        except Exception:
            pass
    return saved


def check(size, feats, printer, min_wall):
    issues = []  # (特征/对象, 风险, 建议)
    if size:
        for axis, v, limit in zip("长宽高", size, printer):
            if v > limit:
                issues.append((f"整体{axis}", f"{v}mm 超过打印机成型尺寸 {limit}mm",
                               "等比例缩小模型，或拆件打印后拼接"))
        if min(size) < min_wall:
            issues.append(("整体", f"最小方向尺寸 {min(size)}mm 小于最小壁厚参考 {min_wall}mm",
                           "加厚薄壁，或换 0.2mm 层高以下精细打印"))
    else:
        issues.append(("整体", "没读到外包尺寸（可能不是实体零件）",
                       "确认零件是实体建模，不是曲面/草图"))
    for name, _type in feats:
        if any(k in name for k in THIN_KEYWORDS):
            issues.append((name, "细长/悬挑结构，打印时易悬空、易断",
                           "加支撑、加粗，或单独打印后粘接"))
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="检查报告")
    ap.add_argument("--printer", default="220x220x250")
    ap.add_argument("--min-wall", type=float, default=1.2)
    args = ap.parse_args()
    printer = tuple(float(x) for x in args.printer.lower().split("x"))
    os.makedirs(args.out, exist_ok=True)

    _sw, doc = connect()
    title = doc.GetTitle
    if callable(title):
        title = title()
    size = bounding_box_mm(doc)
    feats = feature_tree(doc)
    shots = export_views(doc, args.out)
    issues = check(size, feats, printer, args.min_wall)

    lines = [f"# 3D 打印可行性检查报告：{title}", ""]
    lines.append(f"- 外包尺寸（长×宽×高）: {size} mm" if size else "- 外包尺寸: 未读到")
    lines.append(f"- 打印机成型尺寸: {printer} mm，最小壁厚参考: {args.min_wall} mm")
    lines.append(f"- 多视角截图: {', '.join(os.path.basename(s) for s in shots) or '导出失败'}")
    lines += ["", "## 特征树", ""]
    lines += [f"- {n}（{t}）" for n, t in feats] or ["- 未读到特征"]
    lines += ["", "## 检查结果", ""]
    if issues:
        for obj, risk, fix in issues:
            lines.append(f"- **{obj}**：{risk}。建议：{fix}。")
    else:
        lines.append("未发现明显打印风险。")
    lines += ["", "> 说明：壁厚和悬空角度的精确判断需在切片软件中确认，"
                  "本报告基于外包尺寸与特征树的初步检查。"]
    report = os.path.join(args.out, "检查报告.md")
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"完成。报告: {report}，截图 {len(shots)} 张，问题 {len(issues)} 条。")


if __name__ == "__main__":
    main()
