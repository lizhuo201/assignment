# -*- coding: utf-8 -*-
"""后台 SolidWorks 建模拖拉机：X 车长、Y 向上、Z 车宽，单位 mm。"""
import sys, os
sys.path.insert(0, r"D:\solidworks-automation-skill\scripts")
from sw_connect import connect_solidworks, new_document, mm, get_com_member, create_empty_dispatch_variant, save_document
from sw_part import sketch, sketch_rectangle, sketch_circle, extrude_boss, extrude_midplane, mirror_feature

sw, _, meta = connect_solidworks(version=2025, wait_seconds=60, visible=False, return_metadata=True)
m = new_document(sw, doc_type="part")
print("SW pid:", meta.get("process_id"), "visible:", sw.Visible)

def sel_plane(name):
    m.ClearSelection2(True)
    ok = m.Extension.SelectByID2(name, "PLANE", 0, 0, 0, False, 0, create_empty_dispatch_variant(), 0)
    if not ok:
        raise RuntimeError(f"无法选择基准面 {name}")
    return ok

def offset_plane(base, off_mm, tag):
    sel_plane(base)
    f = m.FeatureManager.InsertRefPlane(8, mm(off_mm), 0, 0, 0, 0)
    if f is None:
        raise RuntimeError(f"创建偏置基准面失败: {base} {off_mm} {tag}")
    name = get_com_member(f, "Name")
    f.Name = "PL_" + tag
    return "PL_" + tag

def box_on_top_plane(off_mm, tag, cx, cy, w, h, depth, direction=False):
    pl = offset_plane("上视基准面", off_mm, tag)
    with sketch(m, pl) as sk:
        sketch_rectangle(m, mm(cx), mm(cy), mm(w), mm(h))
    f = extrude_boss(m, sk, mm(depth), direction=direction, merge=True)
    if f is None:
        raise RuntimeError(f"拉伸失败 {tag}")
    f.Name = "FT_" + tag
    print("  ok", tag)
    b = get_com_member(m, "GetPartBox", True)
    print("    bbox:", [round(v*1000,1) for v in b])

def cyl_on_top_plane(off_mm, tag, cx, cy, r, depth, direction=False):
    pl = offset_plane("上视基准面", off_mm, tag)
    with sketch(m, pl) as sk:
        sketch_circle(m, mm(cx), mm(cy), mm(r))
    f = extrude_boss(m, sk, mm(depth), direction=direction, merge=True)
    if f is None:
        raise RuntimeError(f"顶面圆柱拉伸失败 {tag}")
    f.Name = "FT_" + tag
    print("  ok", tag)
    b = get_com_member(m, "GetPartBox", True)
    print("    bbox:", [round(v*1000,1) for v in b])

def cyl_on_front_plane(z_off, tag, cx, cy, r, depth, direction=False):
    pl = offset_plane("前视基准面", z_off, tag)
    with sketch(m, pl) as sk:
        sketch_circle(m, mm(cx), mm(cy), mm(r))
    f = extrude_boss(m, sk, mm(depth), direction=direction, merge=True)
    if f is None:
        raise RuntimeError(f"前视圆柱拉伸失败 {tag}")
    f.Name = "FT_" + tag
    print("  ok", tag)
    b = get_com_member(m, "GetPartBox", True)
    print("    bbox:", [round(v*1000,1) for v in b])

def cyl_front_start(z_start_mm, tag, cx, cy, r, depth):
    """在 Front Plane 草图，用 start_offset 定位到任意 z（可负）。"""
    with sketch(m, "前视基准面") as sk:
        sketch_circle(m, mm(cx), mm(cy), mm(r))
    f = extrude_boss(m, sk, mm(depth), direction=False, merge=True, start_offset=mm(z_start_mm))
    if f is None:
        raise RuntimeError(f"前视偏移拉伸失败 {tag}")
    f.Name = "FT_" + tag
    print("  ok", tag)

print("== 底盘 ==")
box_on_top_plane(28, "底盘", 5, 0, 200, 56, 12)

print("== 机罩 ==")
box_on_top_plane(39, "机罩", 52.5, 0, 85, 48, 36)

print("== 驾驶室 ==")
box_on_top_plane(39, "驾驶室_后壁", -88.5, 0, 3, 52, 76)
box_on_top_plane(39, "驾驶室_前壁", -6, 0, 2, 52, 76)
box_on_top_plane(39, "驾驶室_左壁", -47.5, 24.5, 85, 3, 76)
box_on_top_plane(39, "驾驶室_右壁", -47.5, -24.5, 85, 3, 76)

print("== 车顶 ==")
box_on_top_plane(114, "车顶", -47.5, 0, 95, 64, 8)

print("== 排气管 ==")
cyl_on_top_plane(74, "排气管", 60, 0, 3, 36)
cyl_on_top_plane(109, "排气管帽", 60, 0, 4.5, 4)

print("== 警示灯 ==")
cyl_on_top_plane(121, "警示灯", -25, 0, 5, 9)
cyl_on_top_plane(121, "灯座", -25, 0, 6.5, 2)

print("== 后轮（半径45，宽20，外缘 z=±50）==")
cyl_on_front_plane(30, "后轮右", -55, 45, 45, 20)
cyl_front_start(-50, "后轮左", -55, 45, 45, 20)

print("== 前轮（半径28，宽14，外缘 z=±44）==")
cyl_on_front_plane(30, "前轮右", 75, 28, 28, 14)
cyl_front_start(-44, "前轮左", 75, 28, 28, 14)

print("== 车轴（中间面拉伸）==")
with sketch(m, "前视基准面") as sk:
    sketch_circle(m, mm(-55), mm(45), mm(6))
f = extrude_midplane(m, sk, mm(62)); print("  rear axle ok:", f is not None); f.Name = "FT_后轴"
with sketch(m, "前视基准面") as sk:
    sketch_circle(m, mm(75), mm(28), mm(5))
f = extrude_midplane(m, sk, mm(62)); print("  front axle ok:", f is not None); f.Name = "FT_前轴"

print("== 后视镜（细杆 r1.5，长14；镜面 r5，厚3）==")
cyl_on_front_plane(25, "右镜杆", -10, 95, 1.5, 14)
cyl_on_front_plane(37.5, "右镜面", -10, 95, 5, 3)
cyl_front_start(-39, "左镜杆", -10, 95, 1.5, 14)
cyl_front_start(-40.5, "左镜面", -10, 95, 5, 3)

b = get_com_member(m, "GetPartBox", True)
print("BBOX(mm):", [round(v * 1000, 2) for v in b])

out = r"D:\李数数week2\model\tractor.sldprt"
print("save:", save_document(m, out))

# ---- exports ----
from sw_export import export_to_step, export_to_stl
print("STEP:", export_to_step(m, r"D:\李数数week2\model\tractor.step"))
print("STL :", export_to_stl(m, r"D:\李数数week2\model\tractor.stl", quality="fine"))
from sw_review import save_review_previews
try:
    paths = save_review_previews(m, r"D:\李数数week2\images", basename="tractor", views=("isometric","front","top","right","left","back"))
    print("previews:", paths)
except Exception as e:
    print("preview error:", e)
