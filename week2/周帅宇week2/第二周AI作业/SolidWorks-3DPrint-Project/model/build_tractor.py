# -*- coding: utf-8 -*-
"""后台自动建模一台细节较丰富的拖拉机，保存 SLDPRT/STEP/STL 并导出多视角预览。

侧视轮廓在 Front Plane (X=车长, Y=高度)，沿 Z 拉伸出车宽；
排气管在 Top Plane 画圆沿 Y 竖直拉伸。

包含细节：斜鼻引擎盖、前格栅、灯条、带车窗的空心驾驶室、外伸顶棚、
竖直排气管、大小车轮+轮毂、前后挡泥板、前保险杠、踏板、后牵引钩、座椅。
同时保留 3D 打印风险特征：2.5~3 mm 薄顶棚、薄壁驾驶室、细排气管、超长包络。
"""
import sys
from pathlib import Path

SK = Path(r"C:\Users\CHEMILUMINESCENCE\.workbuddy\skills\solidworks-automation")
sys.path.insert(0, str(SK / "scripts"))

from sw_connect import mm
from sw_session import SolidWorksSession
from sw_part import (
    sketch, sketch_line, sketch_corner_rectangle, sketch_circle,
    extrude_boss, extrude_midplane, extrude_cut_midplane,
)
from sw_review import run_review

HERE = Path(__file__).resolve().parent
PRT = HERE / "tractor_detailed.sldprt"
STEP = HERE / "tractor_detailed.step"
STL = HERE / "tractor_detailed.stl"
REVIEW_DIR = HERE.parent / "verification" / "tractor_detailed_preview"

LOG = []


def step(name, fn):
    """执行一个特征步骤，单个细节失败不阻断整体。"""
    try:
        result = fn()
        LOG.append((name, "OK" if result is not None else "NONE"))
        return result
    except Exception as exc:  # noqa: BLE001
        LOG.append((name, f"SKIP: {exc}"))
        return None


def rect_z(model, x1, y1, x2, y2, width, cut=False):
    """在 Front Plane 画矩形并沿 Z 中面拉伸/切除。"""
    with sketch(model, "Front Plane") as s:
        sketch_corner_rectangle(model, mm(x1), mm(y1), mm(x2), mm(y2))
    if cut:
        return extrude_cut_midplane(model, s, mm(width))
    return extrude_midplane(model, s, mm(width))


def circle_z(model, x, y, r, width, offset=0.0):
    """在 Front Plane 画圆并沿 Z 中面拉伸。"""
    with sketch(model, "Front Plane") as s:
        sketch_circle(model, mm(x), mm(y), mm(r))
    if offset:
        return extrude_boss(model, s, mm(width), start_offset=mm(offset))
    return extrude_midplane(model, s, mm(width))


def build(session):
    model = session.new_part()

    # 1. 底盘主框架
    step("底盘", lambda: rect_z(model, -130, 45, 130, 105, 94))

    # 2. 斜鼻引擎盖（梯形轮廓）
    def hood():
        with sketch(model, "Front Plane") as s:
            pts = [(-215, 100), (-215, 140), (-185, 170), (-35, 170), (-35, 100)]
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                sketch_line(model, mm(x1), mm(y1), mm(x2), mm(y2))
        return extrude_midplane(model, s, mm(88))
    step("引擎盖", hood)

    # 3. 前格栅
    step("前格栅", lambda: rect_z(model, -219, 112, -213, 165, 64))

    # 4. 灯条
    step("灯条", lambda: rect_z(model, -223, 145, -217, 160, 80))

    # 5. 驾驶室外壳
    step("驾驶室外壳", lambda: rect_z(model, 5, 105, 120, 235, 92))

    # 6. 驾驶室挖空（约 8 mm 薄壁）
    step("驾驶室挖空", lambda: rect_z(model, 14, 114, 111, 228, 76, cut=True))

    # 7. 侧车窗（贯穿两侧壁）
    step("侧车窗", lambda: rect_z(model, 30, 160, 108, 205, 100, cut=True))

    # 8. 外伸薄顶棚（2.5 mm + 大悬臂）
    step("顶棚", lambda: rect_z(model, 112, 232, 180, 235, 100))

    # 9. 座椅（透过车窗可见）
    step("座椅", lambda: rect_z(model, 35, 118, 85, 140, 50))

    # 10. 竖直排气管（Top Plane 画圆沿 Y 向上，direction=False 沿草图法向 +Y）
    def exhaust():
        with sketch(model, "Top Plane") as s:
            sketch_circle(model, mm(-175), mm(0), mm(7))
        return extrude_boss(model, s, mm(97), direction=False, start_offset=mm(158))
    step("排气管", exhaust)

    # 11~14. 车轮与轮毂
    step("后轮", lambda: circle_z(model, -75, 65, 58, 150))
    step("后轮轮毂", lambda: circle_z(model, -75, 65, 22, 160))
    step("前轮", lambda: circle_z(model, 100, 48, 36, 130))
    step("前轮轮毂", lambda: circle_z(model, 100, 48, 14, 138))

    # 15~16. 挡泥板
    step("后挡泥板", lambda: rect_z(model, -140, 118, -10, 124, 158))
    step("前挡泥板", lambda: rect_z(model, 62, 80, 138, 86, 140))

    # 17. 前保险杠（与引擎盖下沿相接，不再悬空）
    step("前保险杠", lambda: rect_z(model, -238, 100, -210, 128, 100))

    # 18. 侧踏板
    step("侧踏板", lambda: rect_z(model, 8, 62, 48, 70, 120))

    # 19. 后牵引钩
    step("后牵引钩", lambda: rect_z(model, 122, 58, 158, 70, 44))

    model.ForceRebuild3(False)
    model.ViewZoomtofit2()
    return model


def main():
    # visible=True 保证 SaveBMP 多视角截图可用；全程脚本驱动，无需人工干预
    with SolidWorksSession(version=2026, wait_seconds=15, visible=True) as session:
        model = build(session)
        if not session.save(model, str(PRT)):
            raise RuntimeError("SLDPRT 保存失败")
        if not session.export(model, str(STEP)):
            raise RuntimeError("STEP 导出失败")
        if not session.export(model, str(STL)):
            raise RuntimeError("STL 导出失败")

        report, report_path = run_review(
            model, str(REVIEW_DIR), basename="tractor_detailed",
            expected_outputs=[str(PRT), str(STEP), str(STL)],
        )
        print("BUILD_OK")
        for name, status in LOG:
            print(f"  {name}: {status}")
        print("PRT:", PRT, PRT.exists(), PRT.stat().st_size if PRT.exists() else 0)
        print("REVIEW:", report_path)
        print("EVAL:", report.get("evaluation"))


if __name__ == "__main__":
    main()
