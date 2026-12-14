"""后台通过 SolidWorks COM 建模一台拖拉机（单零件、多实体）。

坐标约定（全局，单位 mm）：
  X = 车长方向（车头 +X，车尾 -X）
  Y = 车宽方向
  Z = 高度方向（地面 Z=0）

草图平面（经实测）：
  Front Plane 草图位于全局 XY，法向 -Z；direction=False + start_offset 可从指定 Z 向上拉伸。
  Top Plane   草图位于全局 XZ（局部 y 对应 -Z），法向 -Y；direction=False 向 +Y 拉伸。

运行： python build_tractor.py
"""
import sys
from pathlib import Path

import win32com.client as win32com_client

ROOT = Path(r"C:\Users\LEGION\.workbuddy\skills\solidworks-automation")
sys.path.insert(0, str(ROOT))
from scripts.sw_connect import mm, save_document, get_com_member
from scripts.sw_part import sketch, sketch_corner_rectangle, sketch_circle, extrude_boss
from scripts.sw_export import export_to_stl
from scripts import sw_measure

OUT = Path(r"C:\Users\LEGION\WorkBuddy\2026-12-14-11-36-57\output")
OUT.mkdir(parents=True, exist_ok=True)
PART = OUT / "tractor.sldprt"
TEMPLATE = r"C:\ProgramData\SolidWorks\SOLIDWORKS 2025\templates\gb_part.prtdot"


def box_xy(model, name, x1, y1, x2, y2, z0, height):
    """在全局 XY 平面上按给定 Z 高度生成长方体。"""
    with sketch(model, "Front Plane") as ref:
        sketch_corner_rectangle(model, mm(x1), mm(y1), mm(x2), mm(y2))
    feat = extrude_boss(model, ref, mm(height), direction=False, start_offset=mm(z0))
    if feat is None:
        raise RuntimeError(f"{name}: 拉伸失败")
    feat.Name = name
    print(f"  [OK] {name}: X{x1}..{x2} Y{y1}..{y2} Z{z0}..{z0 + height}")
    return feat


def cyl_y(model, name, x, z_center, radius, y0, thickness):
    """轴线沿 Y 的圆柱（车轮/车桥）。Top Plane 局部 y = -全局 Z。"""
    with sketch(model, "Top Plane") as ref:
        sketch_circle(model, mm(x), mm(-z_center), mm(radius))
    feat = extrude_boss(model, ref, mm(thickness), direction=False, start_offset=mm(y0))
    if feat is None:
        raise RuntimeError(f"{name}: 拉伸失败")
    feat.Name = name
    print(f"  [OK] {name}: center(X={x}, Z={z_center}) R={radius} Y{y0}..{y0 + thickness}")
    return feat


def cyl_z(model, name, x, y, radius, z0, height):
    """轴线沿 Z 的圆柱（排气管/灯）。"""
    with sketch(model, "Front Plane") as ref:
        sketch_circle(model, mm(x), mm(y), mm(radius))
    feat = extrude_boss(model, ref, mm(height), direction=False, start_offset=mm(z0))
    if feat is None:
        raise RuntimeError(f"{name}: 拉伸失败")
    feat.Name = name
    print(f"  [OK] {name}: center(X={x}, Y={y}) R={radius} Z{z0}..{z0 + height}")
    return feat


def main():
    sw = win32com_client.Dispatch("SldWorks.Application")
    try:
        sw.Visible = False
    except Exception:
        pass
    # 关闭本轮之前的拖拉机文档，避免同名文件冲突
    for doc in list(sw.GetDocuments or []):
        try:
            if "tractor" in str(doc.GetTitle).lower():
                sw.CloseDoc(doc.GetTitle)
        except Exception:
            pass
    model = sw.NewDocument(TEMPLATE, 0, 0, 0)
    if model is None:
        raise RuntimeError("新建零件失败")

    print("开始建模：")
    # 1. 底盘大梁
    box_xy(model, "底盘 Chassis", -110, -35, 110, 35, 40, 30)
    # 2. 发动机罩（车头）
    box_xy(model, "引擎罩 Hood", 25, -38, 115, 38, 70, 50)
    # 3. 驾驶室
    box_xy(model, "驾驶室 Cabin", -105, -42, 10, 42, 70, 105)
    # 4. 驾驶室顶棚（比车身宽，形成悬挑）
    box_xy(model, "顶棚 Roof", -115, -50, 20, 50, 175, 10)
    # 5. 后轮（大轮，左右各一）
    for side, y0 in [("左", 40), ("右", -70)]:
        cyl_y(model, f"后轮 RearWheel-{side}", -75, 55, 55, y0, 30)
    # 6. 前轮（小轮，左右各一）
    for side, y0 in [("左", 35), ("右", -55)]:
        cyl_y(model, f"前轮 FrontWheel-{side}", 95, 32, 32, y0, 20)
    # 7. 后桥
    cyl_y(model, "后桥 RearAxle", -75, 55, 12, -45, 90)
    # 8. 前桥（略低，避免与底盘底面相切导致布尔失败）
    cyl_y(model, "前桥 FrontAxle", 95, 30, 8, -40, 80)
    # 9. 排气管（细长特征）
    cyl_z(model, "排气管 Exhaust", 85, 25, 5, 120, 60)
    # 10. 前大灯（细小悬挑）
    for side, y in [("左", 25), ("右", -25)]:
        cyl_z(model, f"前大灯 Headlight-{side}", 118, y, 8, 100, 12)
    # 11. 后挡泥板薄壁（3 mm，3D 打印风险特征）
    box_xy(model, "挡泥板薄壁 FenderThinWall", -120, 42, -30, 45, 100, 40)

    print("回读包围盒：", sw_measure.collect_exact_part_bounding_box(model))

    if not save_document(model, str(PART)):
        raise RuntimeError("保存失败")

    try:
        stl = OUT / "tractor.stl"
        print("导出 STL:", export_to_stl(model, str(stl)))
    except Exception as exc:
        print("STL 导出跳过:", exc)

    print("特征树：")
    feat = model.FirstFeature
    names = []
    while feat is not None:
        try:
            name = get_com_member(feat, "Name")
            if name:
                names.append(name)
                print("  -", name)
        except Exception:
            pass
        try:
            feat = get_com_member(feat, "GetNextFeature")
        except Exception:
            break
    print("特征数:", len(names))
    print("模型仍后台打开，供后续检查 Skill 读取。零件路径:", PART)


if __name__ == "__main__":
    main()
