"""Standalone Codex Skill Manager for Windows."""
from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable

import codex_files
import skill_manager


def open_directory(path: str) -> None:
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def show_delete_dialog(parent: Any, title: str, heading: str, details: str,
                       *, confirm: bool = False) -> bool:
    """Show every selected path or every deletion error in a light scrollable dialog."""
    import tkinter as tk
    from tkinter import ttk

    import skill_widgets as ui

    theme = getattr(parent, "_skill_theme", None) or ui.Theme(parent)
    p, colors = theme.p, theme.colors

    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.configure(bg=colors["bg"])
    dialog.transient(parent)
    dialog.minsize(p(520), p(340))
    dialog.after(0, lambda: ui.apply_light_titlebar(dialog))

    content = tk.Frame(dialog, bg=colors["bg"])
    content.pack(fill="both", expand=True, padx=p(22), pady=p(20))

    top_row = tk.Frame(content, bg=colors["bg"])
    top_row.pack(fill="x", pady=(0, p(14)))
    badge = tk.Canvas(top_row, bg=colors["bg"], width=p(36), height=p(36), bd=0, highlightthickness=0)
    badge.pack(side="left", padx=(0, p(12)))
    icon_bg = "#fff1f2" if confirm else "#eef2ff"
    icon_border = "#fecdd3" if confirm else "#c7d2fe"
    icon_fg = colors["red"] if confirm else colors["primary"]
    ui.rounded(badge, 1, 1, p(34), p(34), p(10), fill=icon_bg, outline=icon_border, width=1)
    ui.draw_icon(badge, "trash" if confirm else "report", p(9), p(9), p(18), icon_fg, max(1.2, p(1.5)))

    title_col = tk.Frame(top_row, bg=colors["bg"])
    title_col.pack(side="left", fill="x", expand=True)
    theme.label(title_col, title, size=15, bold=True).pack(anchor="w")
    heading_label = theme.label(title_col, heading, size=12, color="muted", justify="left")
    heading_label.pack(fill="x", pady=(p(3), 0))
    heading_label.bind("<Configure>", lambda e: heading_label.configure(wraplength=max(p(240), e.width)))

    body_card = ui.Card(content, theme, padding=10, surface="recessed", radius=10, auto_height=False, height=p(210))
    body_card.pack(fill="both", expand=True)
    text = tk.Text(
        body_card.body,
        wrap="word",
        width=62,
        height=11,
        bg=body_card.fill,
        fg=colors["text_soft"],
        insertbackground=colors["primary"],
        selectbackground="#dbe4ff",
        selectforeground="#111827",
        font=theme.font(11, mono=True),
        bd=0,
        relief="flat",
        highlightthickness=0,
        padx=p(6),
        pady=p(4),
    )
    scroll = ttk.Scrollbar(body_card.body, orient="vertical", command=text.yview, style="Dialog.Vertical.TScrollbar")
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    text.pack(side="left", fill="both", expand=True)
    text.insert("1.0", details)
    text.configure(state="disabled")

    accepted = False

    def accept() -> None:
        nonlocal accepted
        accepted = True
        dialog.destroy()

    buttons = tk.Frame(content, bg=colors["bg"])
    buttons.pack(fill="x", pady=(p(16), 0))
    if confirm:
        ui.Button(buttons, theme, "永久删除", accept, icon="trash",
                  variant="danger_solid", width=116, height=36).pack(side="right")
    cancel = ui.Button(buttons, theme, "取消" if confirm else "关闭", dialog.destroy,
                       variant="secondary", width=96, height=36)
    cancel.pack(side="right", padx=(0, p(10)) if confirm else 0)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())

    dialog.update_idletasks()
    w = max(p(560), dialog.winfo_reqwidth())
    h = max(p(370), dialog.winfo_reqheight())
    try:
        px = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        sw, sh = dialog.winfo_screenwidth(), dialog.winfo_screenheight()
        px = max(p(20), min(px, sw - w - p(20)))
        py = max(p(20), min(py, sh - h - p(40)))
        dialog.geometry(f"{w}x{h}+{px}+{py}")
    except tk.TclError:
        dialog.geometry(f"{w}x{h}")

    dialog.wait_visibility()
    ui.apply_light_titlebar(dialog)
    dialog.grab_set()
    cancel.focus_set()
    parent.wait_window(dialog)
    return accepted


def run_gui(codex_dir: str) -> int:
    import tkinter as tk
    from tkinter import ttk

    import skill_widgets as ui

    ui.prepare_dpi()
    root = tk.Tk()
    theme = ui.Theme(root)
    root._skill_theme = theme  # type: ignore[attr-defined]
    p, colors = theme.p, theme.colors
    root.title("Codex Skill 管理器")
    width = min(p(1160), root.winfo_screenwidth() - p(48))
    height = min(p(810), root.winfo_screenheight() - p(80))
    root.geometry(f"{width}x{height}")
    root.minsize(min(width, p(820)), min(height, p(620)))

    completed: queue.Queue = queue.Queue()
    busy_state = False
    closing_requested = False
    closed = False

    def close() -> None:
        nonlocal closing_requested, closed
        if busy_state:
            closing_requested = True
        else:
            closed = True
            root.destroy()

    def run_async(label: str, task: Callable[[], dict], callback: Callable[[dict], None]) -> None:
        nonlocal busy_state
        if busy_state or closing_requested:
            return
        busy_state = True
        set_status(label + "…", "muted")
        update_buttons()

        def worker() -> None:
            try:
                result = task()
            except Exception as exc:
                result = {"ok": False, "message": f"{label}失败：{exc}"}
            completed.put((callback, result))

        threading.Thread(target=worker, daemon=True).start()

    def poll_workers() -> None:
        nonlocal busy_state
        try:
            callback, result = completed.get_nowait()
            busy_state = False
            if closing_requested:
                close()
                return
            update_buttons()
            callback(result)
        except queue.Empty:
            pass
        except Exception as exc:
            if not closed:
                set_status(f"无法更新操作结果：{exc}", "red")
        finally:
            if not closed:
                root.after(40, poll_workers)

    root.protocol("WM_DELETE_WINDOW", close)

    # ── Top Spectral Ribbon & Precision Tech Header ──────────────────────────
    ui.TechAccentBar(root, theme).pack(fill="x")
    header_backdrop = ui.HeaderBackdrop(root, theme)
    header_backdrop.pack(fill="x")
    header = tk.Frame(header_backdrop.body, bg=colors["bg"])
    header.pack(fill="x", padx=p(24), pady=(p(14), p(12)))
    header_left = tk.Frame(header, bg=colors["bg"])
    header_left.pack(side="left", fill="x", expand=True)
    ui.AppBadge(header_left, theme, size=40).pack(side="left", padx=(0, p(12)))
    title_stack = tk.Frame(header_left, bg=colors["bg"])
    title_stack.pack(side="left", fill="x", expand=True)
    title_row = tk.Frame(title_stack, bg=colors["bg"])
    title_row.pack(anchor="w")
    theme.label(title_row, "Codex Skill 管理器", size=17, bold=True).pack(side="left")
    tech_tag = ui.TechTag(title_row, theme, "SKILL MATRIX")
    tech_tag.pack(side="left", padx=(p(10), 0), pady=(p(2), 0))
    home_label = theme.label(title_stack, codex_dir, size=11, color="faint", mono=True)
    home_label.pack(fill="x", pady=(p(2), 0))
    home_label.bind("<Configure>", lambda e: home_label.configure(wraplength=max(p(160), e.width)))

    header_right = tk.Frame(header, bg=colors["bg"])
    header_right.pack(side="right", padx=(p(14), 0))
    stat_strip = ui.StatStrip(header_right, theme)
    stat_strip.pack(side="left", padx=(0, p(10)))
    refresh_button = ui.Button(header_right, theme, "刷新", lambda: refresh(),
                               icon="refresh", variant="secondary", width=84, height=34, radius=9)
    refresh_button.pack(side="right")

    # ── Main Content Grid ────────────────────────────────────────────────────
    manager_window = tk.Frame(root, bg=colors["bg"])
    manager_window.pack(fill="both", expand=True, padx=p(24), pady=(0, p(20)))
    manager_window.grid_columnconfigure(0, weight=1)
    manager_window.grid_rowconfigure(2, weight=1)

    search_var = tk.StringVar()
    # Show readable Chinese labels while keeping internal category keys unchanged.
    category_labels = {
        "个人 skill": "personal",
        "官方 skill": "official",
        "全部 skill": "all",
    }
    category_var = tk.StringVar(value="个人 skill")
    group_var = tk.StringVar(value="选择分组")
    summary_var = tk.StringVar(value="正在读取…")
    manager_status_var = tk.StringVar(value="正在读取 skill 列表…")
    selection_var = tk.StringVar(value="选择一个可管理的 Skill 查看详情")
    selection_meta_var = tk.StringVar()
    delete_hint_var = tk.StringVar()
    records: list[dict[str, Any]] = []
    visible: dict[str, dict[str, Any]] = {}
    group_names: list[str] = []
    checked_paths: set[str] = set()
    editor_open = False
    delete_group_pending: str | None = None

    # ── Filter & Group Control Card ──────────────────────────────────────────
    filter_card = ui.Card(manager_window, theme, padding=14, radius=13, hud_corners=True)
    filter_card.grid(row=0, column=0, sticky="ew", pady=(0, p(10)))

    toolbar_row = tk.Frame(filter_card.body, bg=filter_card.fill)
    toolbar_row.pack(fill="x")

    segment_bar = ui.SegmentedBar(toolbar_row, theme, padding=3, radius=10)
    segment_bar.pack(side="left", padx=(0, p(12)))
    category_buttons = {}
    for idx, (title, key) in enumerate(category_labels.items()):
        def choose(value=title):
            category_var.set(value)
            group_var.set("选择分组")
            render()
        tab = ui.Button(
            segment_bar.body, theme, title, choose,
            variant="segment", width=90, height=30, radius=7, font_size=12,
        )
        tab.pack(side="left", padx=(0 if idx == 0 else p(2), 0))
        category_buttons[title] = tab

    search_entry = ui.SearchField(toolbar_row, theme, search_var)
    search_entry.pack(side="left", fill="x", expand=True)

    group_picker = tk.Frame(toolbar_row, bg=filter_card.fill)
    group_picker.pack(side="right", padx=(p(12), 0))
    theme.label(group_picker, "分组", size=12, color="faint").pack(side="left", padx=(0, p(6)))
    group_filter = ui.Select(
        group_picker, theme, group_var,
        values=("未分组",), placeholder="选择分组", width=132, height=36, radius=9,
    )
    group_filter.pack(side="left")

    def filter_group(_event=None):
        if group_var.get() in group_names:
            editor_target_var.set(group_var.get())
            sync_editor_target()
        render()

    group_filter.bind("<<ComboboxSelected>>", filter_group)

    def clear_group_filter() -> None:
        group_var.set("选择分组")
        render()

    clear_group_button = ui.Button(group_picker, theme, "清除", clear_group_filter,
                                   variant="ghost", width=48, height=32, radius=7, font_size=11)
    clear_group_button.pack(side="left", padx=(p(4), 0))

    # Row 2: Contextual Group Controls
    group_row = tk.Frame(filter_card.body, bg=filter_card.fill)
    group_row.pack(fill="x", pady=(p(10), 0))
    group_edit_button = ui.Button(group_row, theme, "整理分组", lambda: edit_groups(),
                                  icon="sliders", variant="secondary", width=98, height=30, radius=7, font_size=12)
    group_edit_button.pack(side="left")
    group_enable_button = ui.Button(group_row, theme, "启用整组", lambda: toggle_group(True),
                                    icon="play", variant="secondary", width=94, height=30, radius=7, font_size=12)
    group_enable_button.pack(side="left", padx=(p(8), 0))
    group_disable_button = ui.Button(group_row, theme, "停用整组", lambda: toggle_group(False),
                                     icon="stop", variant="danger", width=94, height=30, radius=7, font_size=12)
    group_disable_button.pack(side="left", padx=(p(6), 0))

    group_count_var = tk.StringVar(value="勾选复选框可整理分组，选择分组可整组启停")
    group_count_label = theme.label(group_row, variable=group_count_var, size=11, color="faint")
    group_count_label.pack(side="left", fill="x", expand=True, padx=(p(14), p(10)))
    group_count_label.bind("<Configure>", lambda e: group_count_label.configure(wraplength=max(80, e.width)))

    summary_label = theme.label(group_row, variable=summary_var, size=11, color="muted", mono=True)
    summary_label.pack(side="right")

    # Collapsible Recessed Group Editor Drawer
    editor = ui.Card(filter_card.body, theme, padding=12, surface="recessed", radius=10)
    editor_target_var = tk.StringVar(value="新建分组")
    editor_name_var = tk.StringVar()
    editor_notice_var = tk.StringVar(value="勾选表格中的 Skill，可跨分类、跨搜索保留选择。同一 Skill 可加入多个组。")

    editor_first = tk.Frame(editor.body, bg=editor.fill)
    editor_first.pack(fill="x")
    editor_target = ui.Select(
        editor_first, theme, editor_target_var,
        values=("新建分组",), placeholder="新建分组", width=136, height=34, radius=8,
    )
    editor_target.pack(side="left")
    editor_target.bind("<<ComboboxSelected>>", lambda e: sync_editor_target())
    theme.label(editor_first, "组名", size=12, color="faint").pack(side="left", padx=(p(12), p(6)))
    name_entry = ui.TextField(editor_first, theme, editor_name_var, placeholder="输入分组名称…", width=180, height=34)
    name_entry.pack(side="left", fill="x", expand=True, padx=(0, p(10)))
    editor_create = ui.Button(editor_first, theme, "创建分组", lambda: group_action("create"),
                              variant="secondary", width=88, height=34, radius=8, font_size=12)
    editor_create.pack(side="left")
    editor_rename = ui.Button(editor_first, theme, "保存名称", lambda: group_action("rename"),
                              variant="secondary", width=88, height=34, radius=8, font_size=12)
    editor_rename.pack(side="left", padx=(p(6), 0))

    editor_second = tk.Frame(editor.body, bg=editor.fill)
    editor_second.pack(fill="x", pady=(p(8), 0))
    editor_add = ui.Button(editor_second, theme, "加入分组", lambda: group_action("add"),
                           variant="primary", width=88, height=30, radius=7, font_size=12)
    editor_add.pack(side="left")
    editor_remove = ui.Button(editor_second, theme, "移出此组", lambda: group_action("remove"),
                              variant="secondary", width=88, height=30, radius=7, font_size=12)
    editor_remove.pack(side="left", padx=(p(6), 0))
    editor_delete = ui.Button(editor_second, theme, "删除分组", lambda: group_action("delete"),
                              variant="danger", width=88, height=30, radius=7, font_size=12)
    editor_delete.pack(side="left", padx=(p(6), 0))
    editor_clear = ui.Button(editor_second, theme, "清空勾选", lambda: clear_checks(),
                             variant="ghost", width=82, height=30, radius=7, font_size=12)
    editor_clear.pack(side="left", padx=(p(6), 0))
    ui.Button(editor_second, theme, "收起", lambda: edit_groups(),
              variant="ghost", width=62, height=30, radius=7, font_size=12).pack(side="right")

    editor_notice = theme.label(editor.body, variable=editor_notice_var, size=11, color="muted", justify="left")
    editor_notice.pack(fill="x", pady=(p(8), 0))
    editor_notice.bind("<Configure>", lambda e: editor_notice.configure(wraplength=max(p(150), e.width)))

    # ── Live Status Strip ────────────────────────────────────────────────────
    status_row = tk.Frame(manager_window, bg=colors["bg"])
    status_row.grid(row=1, column=0, sticky="ew", pady=(0, p(10)))
    status_dot = tk.Canvas(status_row, bg=colors["bg"], width=p(10), height=p(18), bd=0, highlightthickness=0)
    status_dot.pack(side="left", padx=(p(2), p(6)))
    status_dot_item = status_dot.create_oval(p(1), p(6), p(8), p(13), fill=colors["faint"], outline="")
    manager_status_label = theme.label(status_row, variable=manager_status_var, size=12, color="muted")
    theme.label(status_row, "启停修改写入 config.toml · 重启 Codex 生效", size=11, color="faint").pack(
        side="right", padx=(p(12), p(2))
    )
    manager_status_label.pack(side="left", fill="x", expand=True)
    manager_status_label.bind("<Configure>", lambda e: manager_status_label.configure(wraplength=max(p(120), e.width)))

    def set_status(message: str, color: str) -> None:
        manager_status_var.set(message)
        fg = colors[color]
        manager_status_label.configure(fg=fg)
        status_dot.itemconfigure(status_dot_item, fill=fg)

    # ── Skill Table Card ─────────────────────────────────────────────────────
    table_card = ui.Card(manager_window, theme, padding=8, radius=13, hud_corners=True, auto_height=False, height=1)
    table_card.grid(row=2, column=0, sticky="nsew", pady=(0, p(10)))
    tree_frame = table_card.body
    tree = ui.SkillTable(tree_frame, theme)
    y_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=y_scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    y_scroll.pack(side="right", fill="y", padx=(p(4), 0))

    # ── Inspector Detail Card ────────────────────────────────────────────────
    detail_card = ui.Card(manager_window, theme, padding=14, radius=13, accent_bar="line_strong")
    detail_card.grid(row=3, column=0, sticky="ew", pady=(0, p(12)))
    detail_inner = tk.Frame(detail_card.body, bg=detail_card.fill)
    detail_inner.pack(fill="x", padx=(p(6), 0))
    detail_top = tk.Frame(detail_inner, bg=detail_card.fill)
    detail_top.pack(fill="x")
    theme.label(detail_top, variable=selection_var, size=13, bold=True).pack(side="left")
    theme.label(detail_top, variable=selection_meta_var, size=11, color="cyan", bold=True).pack(side="right", padx=(p(10), 0))
    description_var = tk.StringVar(value="选择一项查看完整用途。选择后可以启用、停用或打开目录。")
    selected_description = theme.label(detail_inner, variable=description_var, size=12,
                                       color="muted", justify="left")
    selected_description.pack(fill="x", pady=(p(6), 0))
    path_chip = tk.Frame(detail_inner, bg=colors["recessed"], highlightthickness=1,
                         highlightbackground=colors["line"], highlightcolor=colors["line"])
    path_chip.pack(fill="x", pady=(p(8), 0))
    theme.label(path_chip, "PATH", size=9, color="cyan", bold=True, mono=True).pack(
        side="left", padx=(p(8), p(8)), pady=p(4)
    )
    detail_path_var = tk.StringVar(value="—")
    detail_path = theme.label(path_chip, variable=detail_path_var, size=11, color="muted", mono=True)
    detail_path.pack(side="left", fill="x", expand=True, padx=(0, p(8)), pady=p(4))

    def wrap_details(event: Any) -> None:
        selected_description.configure(wraplength=max(p(200), event.width - p(8)))
        detail_path.configure(wraplength=max(p(160), event.width - p(64)))
        detail_card.after_idle(detail_card._request)

    detail_card.body.bind("<Configure>", wrap_details, add="+")

    def selected_record() -> dict[str, Any] | None:
        selected = tree.selection()
        if not selected:
            return None
        return visible.get(selected[0])

    def deletion_targets() -> list[dict[str, Any]]:
        if checked_paths:
            # Checks persist across search and category changes. A row highlight
            # has no effect on the delete target when any boxes are checked.
            return [item for item in records if str(item["path"]) in checked_paths]
        record = selected_record()
        return [record] if record else []

    enable_button: Any
    disable_button: Any
    open_button: Any
    delete_button: Any

    def update_buttons(*_event: Any) -> None:
        record = selected_record()
        multiple = len(checked_paths) > 1
        enabled_state = record.get("enabled") if record else None
        can_toggle = bool(record and record["toggleable"] and not multiple and not busy_state)
        enable_button.configure(state="normal" if can_toggle and enabled_state is False else "disabled")
        disable_button.configure(state="normal" if can_toggle and enabled_state is True else "disabled")
        open_button.configure(state="normal" if record and not multiple else "disabled")
        targets = deletion_targets()
        blocked = any(not item.get("deletable") for item in targets)
        delete_button.configure(
            text=f"删除已勾选 ({len(targets)})" if checked_paths else "删除当前 Skill",
            state="normal" if targets and not blocked and not busy_state else "disabled",
        )
        hidden = len(checked_paths - visible.keys())
        if checked_paths and blocked:
            delete_hint_var.set("勾选项含不可删除的 Skill")
            delete_hint_label.configure(fg=colors["yellow"])
        elif hidden:
            delete_hint_var.set(f"有 {hidden} 个勾选项未显示")
            delete_hint_label.configure(fg=colors["muted"])
        else:
            delete_hint_var.set("")
        refresh_button.configure(state="disabled" if busy_state else "normal")
        group_filter.configure(state="disabled" if busy_state else "readonly")
        clear_group_button.configure(state="disabled" if busy_state or group_var.get() == "选择分组" else "normal")
        group_members = [item for item in records if item["toggleable"] and group_var.get() in item.get("groups", [])]
        group_enable_button.configure(
            state="normal" if not busy_state and any(not item["enabled"] for item in group_members) else "disabled"
        )
        group_disable_button.configure(
            state="normal" if not busy_state and any(item["enabled"] for item in group_members) else "disabled"
        )
        group_edit_button.configure(state="disabled" if busy_state else "normal")
        target_exists = editor_target_var.get() in group_names
        for button, allowed in (
            (editor_create, True),
            (editor_rename, target_exists),
            (editor_delete, target_exists),
            (editor_add, bool(checked_paths)),
            (editor_remove, target_exists and bool(checked_paths)),
            (editor_clear, bool(checked_paths)),
        ):
            button.configure(state="normal" if allowed and not busy_state else "disabled")
        editor_target.configure(state="disabled" if busy_state else "readonly")
        name_entry.configure(state="disabled" if busy_state else "normal")
        if group_members:
            on = sum(item["enabled"] for item in group_members)
            group_count_var.set(
                f"已勾选 {len(checked_paths)} · 组内可切换 {len(group_members)} · 启用 {on} / 停用 {len(group_members) - on}"
            )
        elif checked_paths:
            group_count_var.set(f"已勾选 {len(checked_paths)} 个 Skill · 点击「整理分组」或右侧删除按钮批量操作")
        else:
            group_count_var.set("勾选复选框可批量分组或删除，选择分组可整组启停")
        detail_path_var.set(str(record["path"]) if record else "未选择 Skill")
        description_var.set(
            str(record.get("description") or "暂无用途说明")
            if record else "选择一项查看完整用途。仅个人 Skill 可永久删除；官方 Skill 与只读链接不可删除。"
        )
        if not record:
            selection_var.set("选择一个可管理的 Skill 查看详情")
            selection_meta_var.set("")
            detail_card.set_accent_bar("line_strong")
        else:
            state_label = "状态未知" if enabled_state is None else "已启用" if enabled_state else "已停用"
            meta_parts = [state_label, record.get("group") or "未分组"]
            loc = record.get("location")
            if loc in ("共享技能目录", "链接 · 只读"):
                meta_parts.append(loc)
            selection_var.set(str(record.get("name") or record.get("id") or ""))
            selection_meta_var.set(" · ".join(meta_parts))
            detail_card.set_accent_bar("yellow" if enabled_state is None else "green" if enabled_state else "red")
        detail_card.after_idle(detail_card._request)

    def render() -> None:
        query_text = search_var.get().strip().casefold()
        selected_category = category_labels.get(category_var.get(), "personal")
        for label, tab in category_buttons.items():
            tab.configure(style="NavActive.TButton" if label == category_var.get() else "Nav.TButton")
        previous = tree.selection()
        tree.delete(*tree.get_children())
        visible.clear()
        filtered = []
        for record in records:
            haystack = " ".join(
                str(record.get(key, "")) for key in
                ("id", "name", "description", "source", "group", "location", "path")
            ).casefold()
            category_match = selected_category == "all" or record.get("category") == selected_category
            group_match = (
                group_var.get() == "选择分组"
                or (group_var.get() == "未分组" and not record.get("groups"))
                or group_var.get() in record.get("groups", [])
            )
            if category_match and group_match and (not query_text or query_text in haystack):
                filtered.append(record)
        for record in filtered:
            item_id = str(record["path"])
            visible[item_id] = record
            state = record.get("enabled")
            status = "状态未知" if state is None else "已启用" if state else "已停用"
            description = str(record.get("description", ""))
            tag = "unknown" if state is None else "enabled" if state else "disabled"
            source_and_groups = record.get("location", "")
            if record.get("groups"):
                source_and_groups += " · " + " / ".join(record["groups"])
            tree.insert(
                "", "end", iid=item_id,
                values=(record.get("name", ""), "● " + status, description, source_and_groups),
                tags=(tag,),
            )
        tree.set_checked(checked_paths)
        if previous and previous[0] in visible:
            tree.select_item(previous[0])
        personal = sum(item["category"] == "personal" for item in records)
        official = len(records) - personal
        enabled_total = sum(item.get("enabled") is True for item in records)
        disabled_total = sum(item.get("enabled") is False for item in records)
        total_known = enabled_total + disabled_total
        active_ratio = (enabled_total / total_known) if total_known else 0.0
        stat_strip.set_items([
            ("个人", str(personal), None, None),
            ("官方", str(official), None, None),
            ("启用", str(enabled_total), "green", active_ratio),
            ("停用", str(disabled_total), "red" if disabled_total else None, None),
        ])
        tech_tag.set_text(f"ONLINE · {len(records):02d}", "green" if records else "cyan_bright")
        summary_var.set(f"VIEW {len(filtered):02d} / {len(records):02d}")
        update_buttons()

    def after_list(result: dict[str, Any], notice: str = "", notice_color: str = "green") -> None:
        if result.get("ok"):
            records[:] = list(result.get("skills", []))
            checked_paths.intersection_update(str(item["path"]) for item in records)
            group_names[:] = [item["name"] for item in result.get("groups", [])]
            groups = group_names
            group_filter.configure(values=("未分组", *groups))
            editor_target.configure(values=("新建分组", *groups))
            if editor_target_var.get() not in ("新建分组", *groups):
                editor_target_var.set("新建分组")
                sync_editor_target()
            if group_var.get() not in ("选择分组", "未分组", *groups):
                group_var.set("选择分组")
            render()
            warning = "；".join(
                str(result[key]) for key in ("config_warning", "group_warning", "scan_warning") if result.get(key)
            )
            status = " · ".join(filter(None, (notice, warning))) or "已刷新列表"
            set_status(status, "red" if notice_color == "red" else "yellow" if warning else notice_color)
        else:
            records.clear()
            group_names.clear()
            checked_paths.clear()
            group_filter.configure(values=("未分组",))
            editor_target.configure(values=("新建分组",))
            group_var.set("选择分组")
            editor_target_var.set("新建分组")
            render()
            error = str(result.get("error") or result.get("message") or "读取 Skill 列表失败")
            set_status(" · ".join(filter(None, (notice, error))), "red")

    def refresh(notice: str = "", notice_color: str = "green") -> None:
        summary_var.set("正在读取…")
        set_status("正在读取 skill 列表…", "muted")
        run_async(
            "读取 skill 列表",
            lambda: skill_manager.list_skills(codex_dir),
            lambda result: after_list(result, notice, notice_color),
        )

    def after_toggle(result: dict[str, Any]) -> None:
        message = str(result.get("message") or "Skill 开关操作失败")
        if result.get("ok"):
            refresh(message)
        else:
            set_status(message, "red")

    def toggle(enabled: bool) -> None:
        record = selected_record()
        if busy_state or len(checked_paths) > 1 or not record or not record["toggleable"]:
            return
        run_async(
            ("启用" if enabled else "停用") + " skill",
            lambda: skill_manager.set_enabled(str(record["path"]), enabled, codex_dir),
            after_toggle,
        )

    def after_group_action(result: dict[str, Any]) -> None:
        nonlocal delete_group_pending
        message = str(result.get("message") or result.get("error") or "分组操作失败")
        editor_notice_var.set(message)
        editor_notice.configure(fg=colors["green"] if result.get("ok") else colors["red"])
        delete_group_pending = None
        editor_delete.configure(text="删除分组")
        if result.get("ok"):
            if result.get("action") == "delete":
                if group_var.get() == result.get("group"):
                    group_var.set("选择分组")
                editor_target_var.set("新建分组")
                editor_name_var.set("")
            elif result.get("group"):
                editor_target_var.set(result["group"])
                editor_name_var.set(result["group"])
                if result.get("action") == "rename" and group_var.get() == result.get("previous_group"):
                    group_var.set(result["group"])
            refresh(message)
        else:
            set_status(message, "red")

    def toggle_group(enabled: bool) -> None:
        name = group_var.get()
        if busy_state or closing_requested or name not in group_names:
            return
        # Operate on the entire group, independent of text/category filters.
        run_async(
            ("启用" if enabled else "停用") + "「" + name + "」整组",
            lambda: skill_manager.set_group_enabled(name, enabled, codex_dir),
            after_group_action,
        )

    def edit_groups() -> None:
        nonlocal editor_open, delete_group_pending
        if busy_state or closing_requested:
            return
        editor_open = not editor_open
        if editor_open:
            editor.pack(fill="x", pady=(p(10), 0))
            detail_card.grid_remove()
            group_edit_button.configure(text="整理中", style="NavActive.TButton")
            if group_var.get() in group_names:
                editor_target_var.set(group_var.get())
                sync_editor_target()
        else:
            editor.pack_forget()
            detail_card.grid()
            group_edit_button.configure(text="整理分组", style="Nav.TButton")
            delete_group_pending = None
            editor_delete.configure(text="删除分组")
        update_buttons()

    def sync_editor_target() -> None:
        nonlocal delete_group_pending
        name = editor_target_var.get()
        editor_name_var.set(name if name in group_names else "")
        delete_group_pending = None
        editor_delete.configure(text="删除分组")
        editor_notice_var.set("勾选可跨分类、跨搜索保留；加入一个组不会移出其他组。")
        editor_notice.configure(fg=colors["muted"])
        update_buttons()

    def name_changed(*_args) -> None:
        nonlocal delete_group_pending
        delete_group_pending = None
        editor_delete.configure(text="删除分组")

    def checks_changed(_event=None) -> None:
        checked_paths.difference_update(visible)
        checked_paths.update(tree.get_checked())
        update_buttons()

    def clear_checks() -> None:
        checked_paths.clear()
        tree.set_checked(())
        update_buttons()

    def group_action(action: str) -> None:
        nonlocal delete_group_pending
        if busy_state or closing_requested:
            return
        name = editor_target_var.get()
        if action == "create" or (action == "add" and name == "新建分组"):
            name = editor_name_var.get()
        if action == "delete" and delete_group_pending != name:
            delete_group_pending = name
            editor_delete.configure(text="确认删组")
            editor_notice_var.set(
                f"再次点击确认删除「{name}」分组。只移除组及其关联，Skill 文件、启停状态和其他组均保持不变。"
            )
            editor_notice.configure(fg=colors["yellow"])
            return
        paths, new_name = list(checked_paths), editor_name_var.get()
        run_async(
            "整理 Skill 分组",
            lambda: skill_manager.edit_group(action, name, paths, new_name, codex_dir),
            after_group_action,
        )

    def open_selected() -> None:
        record = selected_record()
        if record:
            try:
                open_directory(str(record["directory"]))
            except OSError as exc:
                set_status(f"打开目录失败：{exc}", "red")

    def after_delete(result: dict[str, Any]) -> None:
        message = str(result.get("message") or result.get("error") or "删除 Skill 失败。")
        warnings = result.get("warnings", [])
        if result.get("started") is False or "results" not in result:
            show_delete_dialog(root, "删除未开始", "没有删除任何 Skill。", message)
        else:
            errors = [item for item in result["results"] if not item["ok"] or item.get("warning")]
            if errors or warnings:
                details = "\n\n".join([f"{item['path']}\n{item['message']}" for item in errors] + warnings)
                show_delete_dialog(root, "删除结果", message, details)
        refresh(message, "red" if not result.get("ok") else "yellow" if warnings else "green")

    def delete_selected() -> None:
        targets = deletion_targets()
        if busy_state or closing_requested or not targets or any(not item.get("deletable") for item in targets):
            return
        # Freeze the exact targets shown in the confirmation dialog.
        paths = [str(item["path"]) for item in targets]
        details = "\n\n".join(f"{item['id']}\n{item['directory']}" for item in targets)
        confirmed = show_delete_dialog(
            root, "永久删除个人 Skill",
            f"确定永久删除这 {len(paths)} 个个人 Skill？目录和其中的文件将被删除，且不会进入回收站。",
            details, confirm=True,
        )
        if confirmed and not busy_state and not closing_requested:
            run_async(
                f"永久删除 {len(paths)} 个个人 Skill",
                lambda: skill_manager.delete_skills(paths, codex_dir),
                after_delete,
            )

    search_var.trace_add("write", lambda *_args: render())
    editor_name_var.trace_add("write", name_changed)
    tree.bind("<<TreeviewSelect>>", update_buttons)
    tree.bind("<<SkillChecksChanged>>", checks_changed)

    # ── Bottom Action Dock (Routine left, Destructive right) ─────────────────
    button_row = tk.Frame(manager_window, bg=colors["bg"])
    button_row.grid(row=4, column=0, sticky="ew")
    enable_button = ui.Button(button_row, theme, "启用所选", lambda: toggle(True),
                              icon="play", variant="primary", width=116, height=36, radius=9)
    enable_button.pack(side="left")
    disable_button = ui.Button(button_row, theme, "停用所选", lambda: toggle(False),
                               icon="stop", variant="danger", width=116, height=36, radius=9)
    disable_button.pack(side="left", padx=p(8))
    open_button = ui.Button(button_row, theme, "打开目录", open_selected,
                            icon="folder", variant="secondary", width=116, height=36, radius=9)
    open_button.pack(side="left")

    delete_button = ui.Button(button_row, theme, "删除当前 Skill", delete_selected,
                              icon="trash", variant="danger", width=152, height=36, radius=9)
    delete_button.pack(side="right")
    delete_hint_label = theme.label(button_row, variable=delete_hint_var, size=11, color="muted")
    delete_hint_label.pack(side="right", padx=(0, p(12)))

    update_buttons()
    refresh()
    root.after(40, poll_workers)
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Codex Skill 管理器")
    parser.add_argument("--codex-home", help="覆盖自动检测的 Codex 目录")
    parser.add_argument("--scan-json", metavar="FILE", type=Path, help="只扫描，将扫描结果保存为 JSON")
    args = parser.parse_args(argv)
    home = str(codex_files.codex_home_from(args.codex_home))
    if args.scan_json is not None:
        snapshot = skill_manager.list_skills(home)
        args.scan_json.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0 if snapshot.get("ok") else 1
    return run_gui(home)


if __name__ == "__main__":
    raise SystemExit(main())
