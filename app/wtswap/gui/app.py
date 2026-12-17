"""图形界面。

只做三件事：选任务、选载具/挂载、确认任务名后生成。
数据包与游戏的交互都在 BuildService / export 里，界面不碰 BLK。
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import APP_NAME, APP_SUBTITLE, __version__, paths
from ..blkio import has_zstandard
from ..console import force_utf8
from ..errors import OutputExists, SwapError
from ..models import KIND_AIR, WING_KEEP, WING_SPLIT, BuildRequest
from ..service import BuildService
from ..sources.snapshot import SnapshotSource

APP_DIR = Path(__file__).resolve().parents[1]
FONT = ("Microsoft YaHei UI", 9)


class SwapApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} {__version__}")
        self.geometry("1360x880")
        self.minsize(1180, 760)
        self.option_add("*Font", FONT)
        self._set_window_icon()
        style = ttk.Style(self)
        style.configure("Treeview", rowheight=22)
        style.configure("Treeview.Heading", font=(FONT[0], 9, "bold"))

        self.settings = paths.load_settings()
        self.service: BuildService | None = None
        self.data_dir: Path | None = None
        self.game_dir: Path | None = None
        self.missions: list = []
        self._mission_rows: dict[str, object] = {}
        self._vehicle_rows: dict[str, object] = {}
        self._loadout_rows: dict[str, object] = {}
        self._last_default_name = ""
        self._exporting = False

        self._build_ui()
        self.after(60, self._boot)

    def _set_window_icon(self) -> None:
        icon = paths.resource_root() / "assets" / "icon.ico"
        try:
            if icon.is_file():
                self.iconbitmap(str(icon))
        except Exception:
            pass

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        top = ttk.Frame(self, padding=(12, 10, 12, 4))
        top.pack(fill="x")
        self.pack_var = tk.StringVar(value="数据：读取中…")
        ttk.Label(top, textvariable=self.pack_var, foreground="#0F6E56").pack(side="left")
        ttk.Button(top, text="已生成文件", command=self._open_generated).pack(side="right", padx=(8, 0))
        ttk.Button(top, text="打开输出目录", command=self._open_output).pack(side="right", padx=(8, 0))
        ttk.Button(top, text="同步数据包", command=self._sync_pack).pack(side="right")

        game = ttk.Frame(self, padding=(12, 0, 12, 6))
        game.pack(fill="x")
        self.game_var = tk.StringVar(value="游戏目录：未选择")
        ttk.Label(game, textvariable=self.game_var, foreground="#55534E").pack(side="left")
        ttk.Button(game, text="选择游戏目录", command=self._pick_game).pack(side="right")

        output = ttk.Frame(self, padding=(12, 0, 12, 6))
        output.pack(fill="x")
        ttk.Label(output, text="输出位置：").pack(side="left")
        self.out_mode = tk.StringVar(value=self.settings.get("out_mode") or "game")
        self.radio_game = ttk.Radiobutton(output, text="游戏目录 UserMissions",
                                           variable=self.out_mode, value="game",
                                           command=self._on_out_mode)
        self.radio_game.pack(side="left", padx=(4, 12))
        ttk.Radiobutton(output, text="自选目录", variable=self.out_mode, value="custom",
                        command=self._on_out_mode).pack(side="left")
        self.out_entry = ttk.Entry(output, width=58)
        self.out_entry.pack(side="left", padx=(8, 4), fill="x", expand=True)
        ttk.Button(output, text="浏览…", command=self._pick_out).pack(side="left")
        self.out_entry.insert(0, str(self.settings.get("out_dir") or paths.default_out_dir()))

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=12, pady=(2, 0))

        left = ttk.Frame(body)
        body.add(left, weight=3)
        ttk.Label(left, text="单机任务（空战，含礼包战役）").pack(anchor="w")
        self.mission_filter = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.mission_filter)
        entry.pack(fill="x", pady=(4, 4))
        self.mission_filter.trace_add("write", lambda *_: self._fill_missions())
        wrap = ttk.Frame(left)
        wrap.pack(fill="both", expand=True)
        self.mission_tree = ttk.Treeview(
            wrap, columns=("title", "chapter", "model", "wing"),
            show="headings", selectmode="browse")
        for key, title, width in (("title", "任务", 210), ("chapter", "战役章节", 190),
                                  ("model", "原玩家机", 150), ("wing", "僚机", 50)):
            self.mission_tree.heading(key, text=title)
            self.mission_tree.column(key, width=width, anchor="w")
        bar = ttk.Scrollbar(wrap, orient="vertical", command=self.mission_tree.yview)
        self.mission_tree.configure(yscrollcommand=bar.set)
        self.mission_tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.mission_tree.bind("<<TreeviewSelect>>", self._on_mission)

        right = ttk.Frame(body)
        body.add(right, weight=2)
        ttk.Label(right, text="替换为（不选则原样导出）").pack(anchor="w")
        self.vehicle_filter = tk.StringVar()
        ttk.Entry(right, textvariable=self.vehicle_filter).pack(fill="x", pady=(4, 4))
        self.vehicle_filter.trace_add("write", lambda *_: self._fill_vehicles())
        vwrap = ttk.Frame(right)
        vwrap.pack(fill="both", expand=True)
        self.vehicle_tree = ttk.Treeview(vwrap, columns=("cn", "model"), show="headings",
                                          selectmode="browse")
        self.vehicle_tree.heading("cn", text="载具")
        self.vehicle_tree.column("cn", width=200, anchor="w")
        self.vehicle_tree.heading("model", text="代号")
        self.vehicle_tree.column("model", width=180, anchor="w")
        vbar = ttk.Scrollbar(vwrap, orient="vertical", command=self.vehicle_tree.yview)
        self.vehicle_tree.configure(yscrollcommand=vbar.set)
        self.vehicle_tree.pack(side="left", fill="both", expand=True)
        vbar.pack(side="right", fill="y")
        self.vehicle_tree.bind("<<TreeviewSelect>>", self._on_vehicle)
        self.vehicle_tree.bind("<Double-1>", lambda _e: self._generate())

        loadout = ttk.LabelFrame(right, text="挂载（★ 为默认，可改选其它组合）", padding=(6, 4))
        loadout.pack(fill="x", pady=(8, 0))
        self.loadout_var = tk.StringVar()
        self.loadout_box = ttk.Combobox(loadout, textvariable=self.loadout_var,
                                        state="readonly", height=16)
        self.loadout_box.pack(fill="x")
        self.loadout_box.bind("<<ComboboxSelected>>", self._on_loadout)
        self.loadout_hint = tk.StringVar(value="选中载具后列出可用挂载。")
        ttk.Label(loadout, textvariable=self.loadout_hint, foreground="#55534E",
                  wraplength=380, justify="left").pack(anchor="w", pady=(4, 0))

        name = ttk.LabelFrame(right, text="任务显示名（游戏里看到的名字，可改）",
                              padding=(6, 4))
        name.pack(fill="x", pady=(8, 0))
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(name, textvariable=self.name_var)
        self.name_entry.pack(fill="x")
        self.name_var.trace_add("write", lambda *_: self._update_file_hint())
        self.file_hint = tk.StringVar(value="选好任务与载具后自动填。")
        ttk.Label(name, textvariable=self.file_hint, foreground="#7A7772",
                  wraplength=380, justify="left").pack(anchor="w", pady=(4, 0))
        ttk.Button(name, text="恢复默认名", command=self._reset_name).pack(anchor="e", pady=(4, 0))

        actions = ttk.Frame(self, padding=(12, 8, 12, 4))
        actions.pack(fill="x")
        self.status_var = tk.StringVar(value="选左侧任务 → 右侧选载具 → 确认任务名 → 生成。")
        ttk.Label(actions, textvariable=self.status_var, foreground="#444441").pack(side="left")
        ttk.Button(actions, text="生成", command=self._generate).pack(side="right")
        self.upgraded_var = tk.BooleanVar(
            value=bool(self.settings.get("fully_upgraded", True)))
        ttk.Checkbutton(actions, text="完全体（全部改装）", variable=self.upgraded_var,
                        command=self._on_upgraded).pack(side="right", padx=(0, 12))
        self.wing_var = tk.StringVar(value=self.settings.get("wing") or WING_SPLIT)
        ttk.Radiobutton(actions, text="僚机一起换", variable=self.wing_var,
                        value=WING_KEEP, command=self._refresh_preview).pack(side="right", padx=(0, 10))
        ttk.Radiobutton(actions, text="僚机保持原机", variable=self.wing_var,
                        value=WING_SPLIT, command=self._refresh_preview).pack(side="right", padx=(12, 2))

        log_wrap = ttk.Frame(self, padding=(12, 0, 12, 10))
        log_wrap.pack(fill="both")
        self.log = tk.Text(log_wrap, height=8, wrap="word", state="disabled",
                           background="#F7F7F5", relief="flat")
        self.log.pack(fill="both", expand=True)

    # ---------------- 启动 ----------------
    def _boot(self) -> None:
        saved_game = self.settings.get("game_dir")
        if saved_game and paths.looks_like_game(Path(saved_game)):
            self._set_game(Path(saved_game), persist=False)
        self._on_out_mode()
        data = paths.find_data_dir()
        if data is None:
            self.pack_var.set("数据：缺失")
            self._append("首次使用：先点右上角「同步数据包」，选择游戏目录生成一份。")
            return
        self._load_data(data)
        self._append(f"工具版本 {__version__}｜输出：{self._current_out()}")

    def _load_data(self, data: Path) -> None:
        try:
            self.data_dir = Path(data)
            self.service = BuildService(SnapshotSource(self.data_dir),
                                        default_out=paths.default_out_dir())
            info = self.service.source.info()
            self.missions = self.service.missions()
        except SwapError as error:
            self.pack_var.set("数据：不可用")
            self._append(f"{error.title}：{error.message}")
            if error.detail:
                self._append(f"   {error.detail}")
            return
        except Exception:
            self.pack_var.set("数据：读取失败")
            self._append(traceback.format_exc())
            return
        self.pack_var.set(f"数据：{info.version_text}"
                          f"（{info.missions} 任务 · {info.vehicles.get(KIND_AIR, 0)} 载具）")
        self._append(f"[数据] {self.data_dir}")
        self._fill_missions()

    # ---------------- 游戏目录 / 输出 ----------------
    def _pick_game(self) -> None:
        folder = filedialog.askdirectory(title="选择游戏根目录（里面有 mis.vromfs.bin）")
        if not folder:
            return
        path = Path(folder)
        if not paths.looks_like_game(path):
            messagebox.showerror("目录无效",
                                 "该目录下没有 mis.vromfs.bin。\n"
                                 "请选到 War Thunder 根目录（里面有 mis.vromfs.bin）。")
            return
        self._set_game(path)

    def _set_game(self, path: Path, *, persist: bool = True) -> None:
        self.game_dir = Path(path).resolve()
        self.game_var.set(f"游戏目录：{self.game_dir}")
        self.radio_game.configure(state="normal")
        if persist:
            self.settings["game_dir"] = str(self.game_dir)
            paths.save_settings(self.settings)
        if not self.out_mode.get() == "custom":
            self.out_mode.set("game")
        self._on_out_mode()

    def _on_out_mode(self) -> None:
        game_mode = self.out_mode.get() == "game"
        if game_mode and self.game_dir is None:
            self.out_mode.set("custom")
            game_mode = False
        state = "disabled" if game_mode else "normal"
        self.out_entry.configure(state=state)
        self.radio_game.configure(state="normal" if self.game_dir else "disabled")
        self.settings["out_mode"] = "game" if game_mode else "custom"
        paths.save_settings(self.settings)

    def _pick_out(self) -> None:
        folder = filedialog.askdirectory(title="选择输出目录",
                                         initialdir=self.out_entry.get() or None)
        if folder:
            self.out_entry.delete(0, "end")
            self.out_entry.insert(0, folder)
            self.out_mode.set("custom")
            self._on_out_mode()
            self.settings["out_dir"] = folder
            paths.save_settings(self.settings)

    def _current_out(self) -> Path:
        if self.out_mode.get() == "game" and self.game_dir:
            return paths.game_user_missions(self.game_dir)
        text = self.out_entry.get().strip()
        return Path(text) if text else paths.default_out_dir()

    def _open_output(self) -> None:
        target = self._current_out()
        try:
            target.mkdir(parents=True, exist_ok=True)
            os.startfile(str(target))
        except Exception:
            self._append(f"打开失败：{target}")

    # ---------------- 同步数据包 ----------------
    def _sync_pack(self) -> None:
        if self._exporting:
            messagebox.showinfo("正在同步", "上一轮还没结束，请稍候。")
            return
        if self.game_dir is None:
            self._pick_game()
            if self.game_dir is None:
                return
        target = paths.writable_data_dir()
        if not messagebox.askyesno(
                "同步数据包",
                f"从\n{self.game_dir}\n重新生成数据包？\n\n"
                f"会写入 {target}，约 1~3 分钟。\n"
                "完成后列表会按新版本刷新。"):
            return
        self._exporting = True
        self.status_var.set("正在同步数据包，约 1~3 分钟…")
        self._append(f"[同步] {self.game_dir} → {target}")
        threading.Thread(target=self._export_worker, args=(self.game_dir, target),
                         daemon=True).start()

    def _export_worker(self, game: Path, target: Path) -> None:
        try:
            if has_zstandard():
                from ..export import export_pack

                meta = export_pack(game, target, log=lambda m: self.after(0, self._append, m))
                self.after(0, lambda: self._export_done(True, meta, ""))
                return

            python = self._find_zstd_python(game)
            if python is None:
                self.after(0, lambda: self._export_done(
                    False, None,
                    "本机没有能读游戏归档的运行时（缺 zstandard）。\n"
                    "请使用发布版 exe，或在源码环境安装 zstandard。"))
                return
            env = dict(os.environ)
            env["PYTHONPATH"] = str(APP_DIR) + os.pathsep + env.get("PYTHONPATH", "")
            env["PYTHONUTF8"] = "1"
            command = [str(python), "-m", "wtswap.cli", "--export-snapshot", str(target),
                       "--root", str(game)]
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            done = subprocess.run(command, cwd=str(APP_DIR), env=env, capture_output=True,
                                  creationflags=flags, timeout=3600)
            ok = done.returncode == 0
            text = (done.stderr or b"").decode("utf-8", "replace")
            if not ok:
                text += (done.stdout or b"").decode("utf-8", "replace")
            self.after(0, lambda: self._export_done(ok, None, text))
        except Exception:
            detail = traceback.format_exc()
            self.after(0, lambda: self._export_done(False, None, detail))

    def _find_zstd_python(self, game: Path) -> Path | None:
        candidates = [Path(sys.executable)]
        # 游戏目录自带解释器时优先用它（部分整合版带一个装了 zstandard 的 Python）
        if (game / ".wtx" / "python" / "python.exe").is_file():
            candidates.insert(0, game / ".wtx" / "python" / "python.exe")
        import shutil

        found = shutil.which("python")
        if found:
            candidates.append(Path(found))
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for candidate in candidates:
            try:
                if not candidate.is_file():
                    continue
                probe = subprocess.run([str(candidate), "-c", "import zstandard"],
                                       capture_output=True, timeout=10, creationflags=flags)
                if probe.returncode == 0:
                    return candidate
            except Exception:
                continue
        return None

    def _export_done(self, ok: bool, meta: dict | None, text: str) -> None:
        self._exporting = False
        for line in [item for item in text.splitlines() if item.strip()][-8:]:
            self._append("   " + line)
        if not ok:
            self.status_var.set("同步失败，详见日志。")
            messagebox.showerror("同步数据包失败", "详见下方日志。")
            return
        data = paths.find_data_dir()
        if data is not None:
            self._load_data(data)
        self.status_var.set("数据包已更新。")
        if meta:
            version = " ".join(part for part in (
                str(meta.get("version_name") or "").strip(),
                str(meta.get("version_number") or "").strip()) if part)
            version = version or str(meta.get("pack_version") or "")
            self._append(f"[完成] 数据：{version}｜"
                         f"{meta.get('missions')} 任务｜"
                         f"{meta.get('bytes', 0) / 1024 / 1024:.1f}MB")

    # ---------------- 列表 ----------------
    def _fill_missions(self) -> None:
        self.mission_tree.delete(*self.mission_tree.get_children())
        self._mission_rows.clear()
        keyword = self.mission_filter.get().strip().casefold()
        for row in self.missions:
            haystack = (f"{row.name_cn} {row.file} {row.chapter} {row.chapter_cn} "
                        f"{row.model} {row.model_cn}").casefold()
            if keyword and keyword not in haystack:
                continue
            iid = self.mission_tree.insert("", "end", values=(
                row.name_cn, row.chapter_cn or row.chapter, row.model_cn,
                "3 架" if row.count > 1 else "—"))
            self._mission_rows[iid] = row

    def _current_mission(self):
        selection = self.mission_tree.selection()
        return self._mission_rows.get(selection[0]) if selection else None

    def _current_vehicle(self):
        selection = self.vehicle_tree.selection()
        return self._vehicle_rows.get(selection[0]) if selection else None

    def _on_mission(self, _event=None) -> None:
        row = self._current_mission()
        if not row or not self.service:
            return
        self._fill_vehicles()
        self.status_var.set(f"已选：{row.name_cn}（原机 {row.model_cn}）")
        self._refresh_preview(reset_name=True)

    def _on_vehicle(self, _event=None) -> None:
        row, mission = self._current_vehicle(), self._current_mission()
        if not row:
            self._refresh_preview(reset_name=True)
            return
        if mission:
            self.status_var.set(f"{mission.model_cn} → {row.cn or row.model}")
        self._fill_loadouts(row)
        self._refresh_preview(reset_name=True)

    def _fill_vehicles(self) -> None:
        self.vehicle_tree.delete(*self.vehicle_tree.get_children())
        self._vehicle_rows.clear()
        self._loadout_rows.clear()
        self.loadout_box["values"] = ()
        self.loadout_var.set("")
        self.loadout_hint.set("选中载具后列出可用挂载。")
        mission = self._current_mission()
        if not mission or not self.service:
            return
        keyword = self.vehicle_filter.get().strip().casefold()
        for row in self.service.vehicles(mission.kind):
            if keyword and keyword not in f"{row.model} {row.cn}".casefold():
                continue
            iid = self.vehicle_tree.insert("", "end",
                                           values=(row.cn or row.model, row.model))
            self._vehicle_rows[iid] = row

    # ---------------- 挂载 ----------------
    def _fill_loadouts(self, vehicle) -> None:
        self._loadout_rows.clear()
        self.loadout_box["values"] = ()
        self.loadout_var.set("")
        if not vehicle or not self.service:
            return
        self.loadout_box.configure(state="readonly")
        self.loadout_hint.set("读取挂载…")
        self.update_idletasks()
        try:
            rows = self.service.loadouts(vehicle.model)
        except Exception:
            self._append(traceback.format_exc())
            self.loadout_hint.set("挂载读取失败。")
            return
        if not rows:
            self.loadout_box.configure(state="disabled")
            self.loadout_hint.set("该机型没有登记挂载预设，只能使用默认挂载。")
            return
        labels = []
        for index, row in enumerate(rows):
            label = ("★ " if row.default else "   ") + row.label
            while label in self._loadout_rows:
                label = f"{label}  #{index}"
            self._loadout_rows[label] = row
            labels.append(label)
        self.loadout_box["values"] = labels
        self.loadout_box.current(0)
        self._on_loadout()

    def _on_loadout(self, _event=None) -> None:
        row = self._loadout_rows.get(self.loadout_var.get())
        if not row:
            self.loadout_hint.set("选中载具后列出可用挂载。")
        else:
            slots = f"{len(row.slots)} 个挂点" if row.slots else "无独立挂点"
            self.loadout_hint.set(f"{'默认挂载' if row.default else '自定义挂载'}"
                                  f"｜{row.name}｜{slots}")
        self._refresh_preview(reset_name=True)

    def _picked_preset(self) -> str | None:
        row = self._loadout_rows.get(self.loadout_var.get())
        return None if not row or row.default else row.name

    # ---------------- 预览与生成 ----------------
    def _request(self, *, out_dir: Path | None, locname: str | None,
                 overwrite: bool = False) -> BuildRequest | None:
        mission, vehicle = self._current_mission(), self._current_vehicle()
        if not mission:
            return None
        return BuildRequest(
            mission=mission.path, vehicle=vehicle.model if vehicle else None,
            preset=self._picked_preset(), wing=self.wing_var.get(),
            locname=locname, out_dir=out_dir, overwrite=overwrite,
            fully_upgraded=bool(self.upgraded_var.get()))

    def _on_upgraded(self) -> None:
        self.settings["fully_upgraded"] = bool(self.upgraded_var.get())
        paths.save_settings(self.settings)
        self._refresh_preview()

    def _refresh_preview(self, *, reset_name: bool = False) -> None:
        if not self.service:
            return
        request = self._request(out_dir=self._current_out(), locname=None)
        if request is None:
            self.name_var.set("")
            self.file_hint.set("选好任务与载具后自动填。")
            return
        try:
            result = self.service.preview(request)
        except SwapError as error:
            self.file_hint.set(f"{error.title}：{error.message}")
            return
        except Exception:
            self.file_hint.set("预览失败，详见日志。")
            self._append(traceback.format_exc())
            return
        previous_default = self._last_default_name
        current = self.name_var.get().strip()
        untouched = (not current) or current == previous_default
        self._last_default_name = result.display
        if reset_name or untouched:
            self.name_var.set(result.display)
        self._update_file_hint(result.name)

    def _update_file_hint(self, name: str | None = None) -> None:
        if not self.service:
            return
        request = self._request(out_dir=self._current_out(), locname=None)
        if request is None:
            return
        try:
            result = self.service.preview(request)
        except Exception:
            return
        file_name = name or result.name
        self.file_hint.set(f"{file_name}.blk")

    def _reset_name(self) -> None:
        if self._last_default_name:
            self.name_var.set(self._last_default_name)
            self._update_file_hint()

    def _generate(self) -> None:
        if not self.service:
            messagebox.showinfo("还没有数据包", "先点「同步数据包」选择游戏目录。")
            return
        mission = self._current_mission()
        if not mission:
            messagebox.showinfo("还差一步", "先在左侧选一个任务。\n"
                                            "（右侧载具不选就是原样导出。）")
            return
        out_dir = self._current_out()
        entered = self.name_var.get().strip()
        locname = entered if entered and entered != self._last_default_name else None
        request = self._request(out_dir=out_dir, locname=locname)
        if request is None:
            return
        try:
            result = self.service.build(request)
        except OutputExists as error:
            if not messagebox.askyesno("同名文件已存在",
                                       f"{Path(error.path).name} 已存在，覆盖吗？"):
                return
            request = self._request(out_dir=out_dir, locname=locname, overwrite=True)
            try:
                result = self.service.build(request)
            except Exception:
                self._append(traceback.format_exc())
                messagebox.showerror("生成失败", "详见下方日志。")
                return
        except SwapError as error:
            self._append(f"{error.title}：{error.message}")
            messagebox.showerror(error.title, error.message)
            return
        except Exception:
            self._append(traceback.format_exc())
            messagebox.showerror("生成失败", "详见下方日志。")
            return

        if result.copy:
            self.status_var.set(f"已原样导出：{result.display}")
            self._append(f"[导出] {Path(result.mission).name}  机型与挂载未改"
                         f"（{result.original_model}）")
            self._append(f"       显示名：{result.display}")
        else:
            wing_note = (f"僚机保留 {result.wingmen} 架原机" if result.wing == WING_SPLIT
                         else "整组换型")
            self.status_var.set(f"已生成：{result.display}")
            self._append(f"[生成] {result.original_model} → {result.model}  {wing_note}")
            self._append(f"       挂载：{result.weapons}"
                         f"（{'自定义' if result.custom_loadout else '默认'}）")
            self._append(f"       状态：{'完全体（全部改装）' if result.fully_upgraded else '白板（无改装）'}")
            self._append(f"       显示名：{result.display}")
        if result.mission_type:
            self._append("       任务类型：campaign → singleMission")
        self._append(f"       文件：{result.output}")
        self._append("       游戏里「单人任务 → 用户任务」刷新即可，不用重启。")

    def _append(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", message.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    # ---------------- 生成清单（还原） ----------------
    def _open_generated(self) -> None:
        """列出工具产出过的 .blk：删掉它们就等于还原，游戏本体从没被改过。"""
        if self.service is None:
            messagebox.showerror("数据包未就绪", "先同步或载入数据包再看生成清单。")
            return
        window = tk.Toplevel(self)
        window.title("已生成的文件（删除即还原）")
        window.geometry("900x460")
        window.transient(self)

        head = ttk.Frame(window, padding=(10, 8, 10, 4))
        head.pack(fill="x")
        note = tk.StringVar(value="只列本工具写过的文件；被外部改过的默认保留。")
        ttk.Label(head, textvariable=note, foreground="#55534E").pack(side="left")

        wrap = ttk.Frame(window, padding=(10, 0, 10, 6))
        wrap.pack(fill="both", expand=True)
        tree = ttk.Treeview(wrap, columns=("state", "time", "model", "output"),
                            show="headings", selectmode="extended")
        for key, title, width in (("state", "状态", 70), ("time", "生成时间", 150),
                                  ("model", "机型", 170), ("output", "文件", 470)):
            tree.heading(key, text=title)
            tree.column(key, width=width, anchor="w")
        bar = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        tree.tag_configure("gone", foreground="#9A9A94")

        rows: dict[str, str] = {}

        def reload_rows() -> None:
            tree.delete(*tree.get_children())
            rows.clear()
            items = self.service.generated()
            for index, row in enumerate(items):
                state = ("缺失" if not row["exists"]
                         else ("已改动" if row["modified"] else "完好"))
                iid = f"g{index}"
                rows[iid] = str(row.get("output") or "")
                tree.insert("", "end", iid=iid, tags=("gone",) if state == "缺失" else (),
                            values=(state, row.get("created_at", ""),
                                    row.get("model", ""), row.get("output", "")))
            note.set(f"共 {len(items)} 条；完好＝与生成时 sha256 一致。")

        def delete(selected: list[str]) -> None:
            targets = [rows[iid] for iid in selected if iid in rows]
            if not targets:
                messagebox.showinfo("没选文件", "先在列表里选中要删除的行。", parent=window)
                return
            if not messagebox.askyesno(
                    "确认删除", f"删除 {len(targets)} 个文件？\n"
                                "删掉就等于还原，游戏里的原任务不受影响。", parent=window):
                return
            result = self.service.clean_generated(targets)
            self._append(f"[还原] 删除 {len(result['removed'])} 个，"
                        f"保留 {len(result['skipped'])} 个")
            reload_rows()

        def delete_all() -> None:
            if not messagebox.askyesno(
                    "确认删除全部", "删除清单里所有仍存在的文件？\n"
                                   "被外部改过的会保留。", parent=window):
                return
            result = self.service.clean_generated()
            self._append(f"[还原] 删除 {len(result['removed'])} 个，"
                        f"保留 {len(result['skipped'])} 个")
            reload_rows()

        foot = ttk.Frame(window, padding=(10, 0, 10, 10))
        foot.pack(fill="x")
        ttk.Button(foot, text="关闭", command=window.destroy).pack(side="right")
        ttk.Button(foot, text="删除全部", command=delete_all).pack(side="right", padx=(0, 8))
        ttk.Button(foot, text="删除选中",
                   command=lambda: delete(list(tree.selection()))).pack(side="right", padx=(0, 8))
        ttk.Button(foot, text="刷新", command=reload_rows).pack(side="right")
        reload_rows()

    # ---------------- 演示（截图用） ----------------
    def demo(self) -> None:
        """分步选中任务/载具/挂载。分步是为了让 Treeview 的异步选择事件先跑完，
        否则后一次选择会被前一次的事件回调清掉。"""
        preferred = next((iid for iid, row in self._mission_rows.items()
                          if "channelbattles" in row.file), None)
        if preferred is None:
            preferred = next((iid for iid, row in self._mission_rows.items()
                              if row.count > 1), None)
        if not preferred:
            return
        self.mission_tree.selection_set(preferred)
        self.mission_tree.see(preferred)
        self._on_mission()
        self.after(350, self._demo_vehicle)

    def _demo_vehicle(self) -> None:
        target = next((iid for iid, row in self._vehicle_rows.items()
                       if row.model == "tornado_gr1"), None)
        if not target:
            return
        self.vehicle_tree.selection_set(target)
        self.vehicle_tree.see(target)
        self._on_vehicle()
        self.after(350, self._demo_loadout)

    def _demo_loadout(self) -> None:
        label = next((text for text, row in self._loadout_rows.items()
                      if row.name == "tornado_gr1_1000lb_default"), None)
        if label:
            self.loadout_var.set(label)
            self._on_loadout()
        self.status_var.set("选左侧任务 → 右侧选载具 → 确认任务名 → 生成。")


def main(argv: list[str] | None = None) -> int:
    force_utf8()
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        from .selftest import run

        return run()
    app = SwapApp()
    if "--demo" in argv:
        app.geometry("1280x800")
        app.after(700, app.demo)
    app.mainloop()
    return 0
