"""无窗口自检：构建界面、模拟选择、端到端生成，打印结果。

不依赖游戏本体，也不需要人盯着点——用于发版前与 CI 的冒烟。
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from ..models import KIND_AIR, WING_SPLIT


def run() -> int:
    from .app import SwapApp

    app = SwapApp()
    app.update_idletasks()
    app._boot()
    app.update_idletasks()

    print("pack =", app.pack_var.get())
    print("missions =", len(app.missions))
    if not app.missions:
        print("FAIL: 没有任务")
        app.destroy()
        return 1
    if any(row.kind != KIND_AIR for row in app.missions):
        print("FAIL: 列表里出现了坦克/舰船任务")
        app.destroy()
        return 1

    rows = app.mission_tree.get_children()
    print("tree rows =", len(rows))
    if not rows:
        print("FAIL: 任务列表为空")
        app.destroy()
        return 1

    # 选一个多机任务，覆盖 split 分支
    target = next((iid for iid, row in app._mission_rows.items() if row.count > 1), rows[0])
    app.mission_tree.selection_set(target)
    app._on_mission()
    app.update_idletasks()
    mission = app._mission_rows[target]
    print("mission =", mission.name_cn, "|", mission.file, "|", mission.model)

    vehicles = app.vehicle_tree.get_children()
    print("vehicles =", len(vehicles))
    if not vehicles:
        print("FAIL: 没有候选载具")
        app.destroy()
        return 1
    app.vehicle_tree.selection_set(vehicles[0])
    app._on_vehicle()
    app.update_idletasks()

    labels = list(app._loadout_rows)
    print("loadouts =", len(labels), labels[:3])
    if len(labels) > 1:
        app.loadout_var.set(labels[-1])
        app._on_loadout()
        app.update_idletasks()
    print("preview name =", app.name_var.get())
    print("preview file =", app.file_hint.get().replace("\n", " / "))

    # 切僚机模式：未手改过名字时，显示名要跟着变（整队 / 僚机原机）
    if mission.count > 1:
        app.wing_var.set("keep")
        app._refresh_preview()
        app.update_idletasks()
        if "整队" not in app.name_var.get():
            print("FAIL: 切换僚机模式后显示名没有更新")
            app.destroy()
            return 1
        app.wing_var.set("split")
        app._refresh_preview()
        app.update_idletasks()

    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        app.out_mode.set("custom")
        app.out_entry.delete(0, "end")
        app.out_entry.insert(0, str(out))
        app.update_idletasks()
        app._refresh_preview(reset_name=True)
        before = set(out.glob("*.blk"))
        app._generate()
        app.update_idletasks()
        created = list(set(out.glob("*.blk")) - before)
        print("generated =", [p.name for p in created])
        if not created:
            print("FAIL: 没有生成文件")
            app.destroy()
            return 1
        written = created[0]
        text = written.read_text(encoding="utf-8")
        if "unit_class:t=\"%s\"" % app._current_vehicle().model not in text:
            print("FAIL: 生成结果里没有新机型")
            app.destroy()
            return 1
        print("size =", written.stat().st_size)

        # 原样导出：不选载具
        app.vehicle_tree.selection_remove(*app.vehicle_tree.selection())
        app._on_vehicle()
        app.update_idletasks()
        app._refresh_preview(reset_name=True)
        app._generate()
        app.update_idletasks()
        copies = list(out.glob("*_copy.blk"))
        print("copy =", [p.name for p in copies])
        if not copies:
            print("FAIL: 原样导出没有产物")
            app.destroy()
            return 1

    print("name widget editable =", str(app.name_entry.cget("state")))
    print("output mode =", app.out_mode.get())
    print("GUI OK")
    app.destroy()
    return 0
