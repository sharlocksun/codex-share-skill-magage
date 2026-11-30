"""DPI-aware light-tech precision widgets for the standalone skill manager."""

from __future__ import annotations

import math
import sys
import time
import tkinter as tk
from tkinter import font as tkfont, ttk

import app_icon


PALETTE = {
    "bg": "#f1f5fb",
    "sidebar": "#e9eff8",
    "recessed": "#eaf0f9",
    "panel": "#ffffff",
    "panel_alt": "#f7faff",
    "panel_hover": "#f4f8ff",
    "panel_selected": "#ebf3ff",
    "header": "#f7faff",
    "input": "#ffffff",
    "line": "#dce4f2",
    "line_soft": "#edf2fa",
    "line_strong": "#c6d2e6",
    "shadow": "#dfe7f4",
    "top_sheen": "#ffffff",
    "text": "#0f172a",
    "text_soft": "#334155",
    "muted": "#52607a",
    "faint": "#8190ab",
    "cyan": "#0284c7",
    "cyan_bright": "#06b6d4",
    "cyan_dark": "#e0f2fe",
    "indigo": "#4f46e5",
    "primary": "#2563eb",
    "primary_hover": "#1d4ed8",
    "primary_press": "#1e40af",
    "green": "#059669",
    "red": "#e11d48",
    "yellow": "#b45309",
}


def prepare_dpi() -> None:
    """Ask Windows to render the window directly at the display's DPI."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def apply_light_titlebar(window: tk.Misc) -> None:
    """Blend the Windows 11/10 native title bar seamlessly into the cool arctic-porcelain canvas."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes
    try:
        if not window.winfo_exists():
            return
        user32 = ctypes.windll.user32
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        handle = user32.GetParent(window.winfo_id()) or window.winfo_id()
        dark_off = ctypes.c_int(0)
        for attribute in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(handle), attribute, ctypes.byref(dark_off), ctypes.sizeof(dark_off)
            ) == 0:
                break
        # DWM uses COLORREF (0x00BBGGRR): #f1f5fb -> 0xFBF5F1, #0f172a -> 0x2A170F, #dce4f2 -> 0xF2E4DC
        for attribute, rgb in ((35, 0xFBF5F1), (36, 0x2A170F), (34, 0xF2E4DC)):
            color = wintypes.DWORD(rgb)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(handle), attribute, ctypes.byref(color), ctypes.sizeof(color)
            )
    except (AttributeError, OSError, tk.TclError):
        pass


apply_dark_titlebar = apply_light_titlebar


def _mix_hex(start: str, end: str, amount: float) -> str:
    a, b = start.lstrip("#"), end.lstrip("#")
    values = [round(int(a[i:i + 2], 16) + (int(b[i:i + 2], 16) - int(a[i:i + 2], 16)) * amount) for i in (0, 2, 4)]
    return "#" + "".join(f"{v:02x}" for v in values)


def _arc_points(cx: float, cy: float, r: float, start_deg: float, end_deg: float, steps: int = 6) -> list[float]:
    points: list[float] = []
    for step in range(steps + 1):
        angle = math.radians(start_deg + (end_deg - start_deg) * (step / steps))
        points.extend((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return points


def rounded(canvas: tk.Canvas, x: float, y: float, w: float, h: float,
            radius: float, **options) -> int:
    """Draw a crisp true-circular rounded rectangle without spline wobble."""
    if w <= 0 or h <= 0:
        return canvas.create_rectangle(x, y, x + max(1, w), y + max(1, h), **options)
    r = max(0.0, min(radius, w / 2.0, h / 2.0))
    if r < 1.0:
        return canvas.create_rectangle(x, y, x + w, y + h, **options)
    steps = 5 if r <= 6 else 7
    points = (
        _arc_points(x + w - r, y + r, r, -90, 0, steps)
        + _arc_points(x + w - r, y + h - r, r, 0, 90, steps)
        + _arc_points(x + r, y + h - r, r, 90, 180, steps)
        + _arc_points(x + r, y + r, r, 180, 270, steps)
    )
    return canvas.create_polygon(*points, smooth=False, **options)


def draw_gradient_bar(canvas: tk.Canvas, x: float, y: float, w: float, h: float,
                      c1: str, c2: str, c3: str | None = None, *, steps: int = 36, tags=()) -> None:
    """Draw a smooth horizontal spectral line/bar across a Tk Canvas."""
    if w <= 0 or h <= 0:
        return
    seg = w / steps
    for idx in range(steps):
        t = idx / max(1, steps - 1)
        if c3 is None:
            color = _mix_hex(c1, c2, t)
        elif t < 0.5:
            color = _mix_hex(c1, c2, t * 2.0)
        else:
            color = _mix_hex(c2, c3, (t - 0.5) * 2.0)
        x0 = x + idx * seg
        canvas.create_rectangle(x0, y, x0 + seg + 1, y + h, fill=color, outline="", tags=tags)


def draw_icon(canvas: tk.Canvas, name: str, x: float, y: float,
              size: float, color: str, width: float = 1.6, tags=()) -> None:
    def line(*points):
        canvas.create_line(
            *[v for i, n in enumerate(points) for v in ((x + n * size) if i % 2 == 0 else (y + n * size),)],
            fill=color, width=width, capstyle="round", joinstyle="round", tags=tags,
        )

    if name == "home":
        line(.1, .45, .5, .12, .9, .45)
        line(.22, .39, .22, .88, .78, .88, .78, .39)
        line(.42, .88, .42, .6, .59, .6, .59, .88)
    elif name in ("skills", "asset"):
        line(.1, .3, .5, .1, .9, .3, .5, .5, .1, .3)
        line(.1, .52, .5, .72, .9, .52)
        line(.1, .72, .5, .92, .9, .72)
    elif name == "folder":
        line(.12, .27, .40, .27, .49, .37, .88, .37, .88, .81, .12, .81, .12, .27)
    elif name == "plug":
        line(.36, .08, .36, .32)
        line(.64, .08, .64, .32)
        line(.23, .32, .77, .32, .77, .48, .68, .66, .5, .75, .32, .66, .23, .48, .23, .32)
        line(.5, .75, .5, .92)
    elif name == "report":
        line(.22, .09, .62, .09, .83, .31, .83, .91, .22, .91, .22, .09)
        line(.62, .09, .62, .31, .83, .31)
        line(.36, .49, .67, .49)
        line(.36, .67, .67, .67)
    elif name in ("play", "stop"):
        if name == "play":
            canvas.create_polygon(
                x + size * .30, y + size * .18,
                x + size * .82, y + size * .50,
                x + size * .30, y + size * .82,
                fill=color, outline="", tags=tags,
            )
        else:
            rounded(canvas, x + size * .24, y + size * .24, size * .52, size * .52,
                    max(2.0, size * .14), fill=color, outline="", tags=tags)
    elif name == "refresh":
        canvas.create_arc(
            x + size * .16, y + size * .16, x + size * .84, y + size * .84,
            start=45, extent=280, style="arc", outline=color, width=width, tags=tags,
        )
        line(.82, .16, .82, .38, .60, .38)
    elif name == "exit":
        line(.4, .14, .15, .14, .15, .86, .4, .86)
        line(.4, .5, .92, .5)
        line(.71, .29, .92, .5, .71, .71)
    elif name == "shield":
        line(.5, .1, .85, .23, .82, .61, .69, .8, .5, .92, .31, .8, .18, .61, .15, .23, .5, .1)
        line(.33, .5, .45, .62, .68, .38)
    elif name == "search":
        canvas.create_oval(
            x + size * .15, y + size * .13, x + size * .67, y + size * .65,
            outline=color, width=width, tags=tags,
        )
        line(.61, .59, .86, .84)
    elif name == "copy":
        line(.33, .15, .84, .15, .84, .68, .72, .68)
        line(.16, .32, .67, .32, .67, .86, .16, .86, .16, .32)
    elif name == "trash":
        line(.16, .27, .84, .27)
        line(.37, .27, .37, .15, .63, .15, .63, .27)
        line(.25, .27, .30, .86, .70, .86, .75, .27)
        line(.43, .43, .44, .72)
        line(.57, .43, .56, .72)
    elif name == "sliders":
        bg = canvas.cget("bg")
        line(.14, .28, .86, .28)
        line(.14, .52, .86, .52)
        line(.14, .76, .86, .76)
        for cx, cy in ((.36, .28), (.66, .52), (.42, .76)):
            r = size * .10
            canvas.create_oval(x + cx * size - r, y + cy * size - r,
                               x + cx * size + r, y + cy * size + r,
                               fill=bg, outline=color, width=width, tags=tags)
    elif name == "chevron_down":
        line(.22, .36, .50, .64, .78, .36)
    elif name == "chevron_up":
        line(.22, .64, .50, .36, .78, .64)
    elif name == "check":
        line(.20, .52, .42, .74, .80, .28)
    elif name == "close":
        line(.24, .24, .76, .76)
        line(.24, .76, .76, .24)
    elif name == "spark":
        line(.45, .06, .55, .34, .84, .45, .55, .56, .45, .88, .35, .56, .06, .45, .35, .34, .45, .06)
        line(.81, .03, .81, .23)
        line(.71, .13, .91, .13)
    else:
        canvas.create_oval(x + size * .2, y + size * .2, x + size * .8, y + size * .8,
                           fill=color, outline="", tags=tags)


class Theme:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.colors = PALETTE.copy()
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        families = set(tkfont.families(root))
        self.family = next(
            (f for f in ("Microsoft YaHei UI", "Segoe UI", "Microsoft YaHei", "Noto Sans CJK SC")
             if f in families),
            "TkDefaultFont",
        )
        self.mono_family = next(
            (f for f in ("Cascadia Mono", "Consolas", "JetBrains Mono", "Courier New")
             if f in families),
            self.family,
        )
        self._font_cache: dict[tuple[str, int, bool], tkfont.Font] = {}
        root.configure(bg=self.colors["bg"])
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(name).configure(family=self.family, size=-self.p(13))
        root.option_add("*Font", self.font(13))
        style = ttk.Style(root)
        style.theme_use("clam")
        c = self.colors
        style.configure("TFrame", background=c["bg"])
        style.configure("TLabel", background=c["bg"], foreground=c["text"], font=self.font(13))
        style.configure("Muted.TLabel", background=c["bg"], foreground=c["muted"], font=self.font(12))
        style.configure("Title.TLabel", background=c["bg"], foreground=c["text"], font=self.font(22, True))
        style.configure(
            "TEntry",
            fieldbackground=c["input"],
            foreground=c["text"],
            bordercolor=c["line_strong"],
            lightcolor=c["line_strong"],
            darkcolor=c["line_strong"],
            borderwidth=1,
            insertcolor=c["primary"],
            selectbackground="#dbeafe",
            selectforeground="#0f172a",
            padding=(self.p(10), self.p(5)),
        )
        style.map(
            "TEntry",
            bordercolor=[("focus", c["primary"]), ("hover", "#93b4e8")],
            lightcolor=[("focus", c["primary"])],
            darkcolor=[("focus", c["primary"])],
            fieldbackground=[("disabled", "#f4f7fc")],
            foreground=[("disabled", c["faint"])],
        )
        style.configure(
            "TCombobox",
            fieldbackground=c["input"],
            background="#f6f9fe",
            foreground=c["text"],
            arrowcolor=c["muted"],
            arrowsize=self.p(11),
            bordercolor=c["line_strong"],
            lightcolor=c["line_strong"],
            darkcolor=c["line_strong"],
            borderwidth=1,
            padding=(self.p(10), self.p(5)),
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", c["input"]), ("disabled", "#f4f7fc")],
            foreground=[("readonly", c["text"]), ("disabled", c["faint"])],
            selectbackground=[("readonly", c["input"])],
            selectforeground=[("readonly", c["text"])],
            background=[("active", "#e8f1fe"), ("pressed", "#dbeafe")],
            arrowcolor=[("active", c["primary"]), ("disabled", c["faint"])],
            bordercolor=[("focus", c["primary"]), ("hover", "#93b4e8")],
            lightcolor=[("focus", c["primary"])],
            darkcolor=[("focus", c["primary"])],
        )
        root.option_add("*TCombobox*Listbox.background", "#ffffff")
        root.option_add("*TCombobox*Listbox.foreground", c["text"])
        root.option_add("*TCombobox*Listbox.selectBackground", "#ebf3ff")
        root.option_add("*TCombobox*Listbox.selectForeground", c["primary"])
        root.option_add("*TCombobox*Listbox.borderWidth", 0)
        root.option_add("*TCombobox*Listbox.highlightThickness", 0)
        arrowless_vscroll = [
            ("Vertical.Scrollbar.trough", {
                "sticky": "ns",
                "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
            })
        ]
        style.layout("Vertical.TScrollbar", arrowless_vscroll)
        style.layout("Dialog.Vertical.TScrollbar", arrowless_vscroll)
        style.configure(
            "Vertical.TScrollbar",
            background="#c8d5ea",
            troughcolor=c["panel"],
            lightcolor="#c8d5ea",
            darkcolor="#c8d5ea",
            bordercolor=c["panel"],
            borderwidth=0,
            gripcount=0,
            width=self.p(7),
        )
        style.map(
            "Vertical.TScrollbar",
            background=[("active", "#93b4e8"), ("pressed", "#60a5fa")],
        )
        style.configure(
            "Dialog.Vertical.TScrollbar",
            background="#c8d5ea",
            troughcolor="#f5f8fd",
            lightcolor="#c8d5ea",
            darkcolor="#c8d5ea",
            bordercolor="#f5f8fd",
            borderwidth=0,
            gripcount=0,
            width=self.p(7),
        )
        style.map(
            "Dialog.Vertical.TScrollbar",
            background=[("active", "#93b4e8"), ("pressed", "#60a5fa")],
        )
        self._window_icons: list[tk.PhotoImage] = []
        try:
            self._window_icons = [
                app_icon.make_photo_image(root, 48),
                app_icon.make_photo_image(root, 32),
                app_icon.make_photo_image(root, 20),
            ]
            root.iconphoto(True, *self._window_icons)
        except tk.TclError:
            pass
        root.after(0, self._titlebar)
        root.bind("<Map>", lambda event: root.after(50, self._titlebar) if event.widget == root else None, add="+")

    def _titlebar(self):
        apply_light_titlebar(self.root)

    def p(self, value: float) -> int:
        return round(value * self.scale)

    def font(self, size: int = 13, bold: bool = False, mono: bool = False):
        family = self.mono_family if mono else self.family
        return (family, -self.p(size), "bold" if bold else "normal")

    def font_obj(self, size: int = 13, bold: bool = False, mono: bool = False) -> tkfont.Font:
        family = self.mono_family if mono else self.family
        key = (family, size, bold)
        cached = self._font_cache.get(key)
        if cached is None:
            cached = tkfont.Font(root=self.root, font=(family, -self.p(size), "bold" if bold else "normal"))
            self._font_cache[key] = cached
        return cached

    def label(self, parent, text=None, *, variable=None, size=13, color="text",
              bold=False, mono=False, **options):
        bg = parent.cget("bg")
        return tk.Label(
            parent,
            text=text,
            textvariable=variable,
            bg=bg,
            fg=self.colors.get(color, color),
            font=self.font(size, bold, mono=mono),
            anchor="w",
            bd=0,
            padx=0,
            pady=0,
            **options,
        )


class TechAccentBar(tk.Canvas):
    """Razor-thin cyan-to-indigo spectral ribbon crowning the window."""
    def __init__(self, parent, theme: Theme):
        self.theme = theme
        super().__init__(parent, bg=theme.colors["bg"], height=max(2, theme.p(2.5)), bd=0, highlightthickness=0)
        self.bind("<Configure>", self._draw)

    def _draw(self, event):
        self.delete("all")
        draw_gradient_bar(self, 0, 0, event.width, event.height, "#06b6d4", "#2563eb", "#6366f1", steps=48)


class HeaderBackdrop(tk.Canvas):
    """Subtle architectural dot-matrix surface behind the top studio header."""
    def __init__(self, parent, theme: Theme):
        self.theme = theme
        super().__init__(parent, bg=theme.colors["bg"], bd=0, highlightthickness=0, height=1)
        self.body = tk.Frame(self, bg=theme.colors["bg"])
        self.window = self.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._fit)
        self.bind("<Configure>", self._draw)

    def _fit(self, _event=None):
        h = self.body.winfo_reqheight()
        if int(float(self.cget("height"))) != h:
            self.configure(height=h)

    def _draw(self, event):
        self.delete("grid")
        p = self.theme.p
        step = p(14)
        # Subtle precision dot matrix along the right/top blueprint field
        for y in range(p(6), event.height - p(4), step):
            for x in range(p(12), event.width - p(8), step):
                self.create_rectangle(x, y, x + 1, y + 1, fill="#d4deef", outline="", tags="grid")
        self.tag_lower("grid")
        self.itemconfigure(self.window, width=max(1, event.width))
        self._fit()


class TechTag(tk.Canvas):
    """Compact monospace HUD badge (e.g., LOCAL NODE / STATUS)."""
    def __init__(self, parent, theme: Theme, text: str, *, dot_color: str = "cyan_bright"):
        self.theme = theme
        self._text = text
        self._dot_color = dot_color
        super().__init__(parent, bg=parent.cget("bg"), bd=0, highlightthickness=0, width=10, height=theme.p(20))
        self._draw()

    def set_text(self, text: str, dot_color: str | None = None) -> None:
        self._text = text
        if dot_color is not None:
            self._dot_color = dot_color
        self._draw()

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        c, p = self.theme.colors, self.theme.p
        font = self.theme.font_obj(9, True, mono=True)
        tw = font.measure(self._text)
        h = p(19)
        w = p(18) + tw + p(8)
        rounded(self, 0.5, 0.5, w - 1, h - 1, p(9.5), fill="#e6f4fe", outline="#bae6fd", width=1)
        dot_x = p(9)
        self.create_oval(dot_x - p(4.5), h / 2 - p(4.5), dot_x + p(4.5), h / 2 + p(4.5),
                         fill="#bae6fd", outline="")
        self.create_oval(dot_x - p(2.4), h / 2 - p(2.4), dot_x + p(2.4), h / 2 + p(2.4),
                         fill=c.get(self._dot_color, self._dot_color), outline="")
        self.create_text(p(16), h / 2, text=self._text, font=font, fill="#0369a1", anchor="w")
        self.configure(width=w, height=h)


class Card(tk.Canvas):
    def __init__(self, parent, theme: Theme, *, padding=16, accent=False,
                 surface="panel", radius=14, hud_corners=False, accent_bar=None,
                 auto_height=True, **kwargs):
        self.theme = theme
        self.auto_height = auto_height
        self.radius = radius
        self.hud_corners = hud_corners
        self.accent_bar = accent_bar
        self.pad = theme.p(padding)
        self.elevated = surface != "recessed"
        if accent:
            self.fill = "#f3f7ff"
            self.border_color = "#bfdbfe"
        elif surface == "recessed":
            self.fill = "#f5f8fd"
            self.border_color = "#d8e1f0"
        else:
            self.fill = theme.colors["panel"]
            self.border_color = theme.colors["line"]
        kwargs.setdefault("width", 1)
        kwargs.setdefault("height", 1)
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0, **kwargs)
        self.body = tk.Frame(self, bg=self.fill)
        self.window = self.create_window(self.pad, self.pad, window=self.body, anchor="nw")
        self.bind("<Configure>", self._draw)
        self._sync_job = None
        if self.auto_height:
            self.body.bind("<Configure>", self._request)
            self.bind("<Destroy>", self._cancel_sync, add="+")
            self._sync_job = self.after(40, self._sync)

    def set_accent_bar(self, color: str | None) -> None:
        if color != self.accent_bar:
            self.accent_bar = color
            if self.winfo_exists() and self.winfo_width() > 2:
                self._draw(tk.Event())

    def _sync(self):
        # A StringVar can change a label's requested height without changing
        # the canvas-assigned body size, so Configure alone is insufficient.
        self._sync_job = None
        if self.auto_height and self.winfo_exists():
            self._request()
            self._sync_job = self.after(120, self._sync)

    def _cancel_sync(self, event):
        if event.widget is self and self._sync_job is not None:
            self.after_cancel(self._sync_job)
            self._sync_job = None

    def _request(self, _event=None):
        if not self.auto_height or not self.winfo_exists():
            return
        extra = 1 if self.elevated else 0
        desired = self.body.winfo_reqheight() + 2 * self.pad + extra
        if int(float(self.cget("height"))) != desired:
            self.configure(height=desired)

    def _draw(self, event):
        w = getattr(event, "width", 0) or self.winfo_width()
        h = getattr(event, "height", 0) or self.winfo_height()
        if w < 2 or h < 2:
            return
        self.delete("surface")
        p = self.theme.p
        r = p(self.radius)
        if self.elevated and h > 4:
            rounded(self, 1, 2, w - 2, h - 3, r,
                    fill=self.theme.colors["shadow"], outline="", tags="surface")
            rounded(self, 1, 1, w - 2, h - 3, r,
                    fill=self.fill, outline=self.border_color, width=1, tags="surface")
        else:
            rounded(self, 1, 1, w - 2, h - 2, r,
                    fill=self.fill, outline=self.border_color, width=1, tags="surface")

        # Subtle precision cyan-blue corner ticks on flagship HUD cards
        if self.hud_corners and w > 40 and h > 24:
            tick = p(10)
            inset = p(1)
            col = "#93c5fd"
            # Top-left & top-right delicate precision hairlines along straight edge
            self.create_line(r + p(2), inset + 1, r + p(2) + tick * 2.2, inset + 1,
                             fill=col, width=1.5, tags="surface")
            self.create_line(w - r - p(2) - tick * 2.2, inset + 1, w - r - p(2), inset + 1,
                             fill="#a5b4fc", width=1.5, tags="surface")

        if self.accent_bar and h > 16:
            bar_col = self.theme.colors.get(self.accent_bar, self.accent_bar)
            rounded(self, 2, p(10), p(3), h - p(20), p(1.5), fill=bar_col, outline="", tags="surface")

        self.tag_lower("surface")
        if self.auto_height:
            self.itemconfigure(self.window, width=max(1, w - 2 * self.pad))
            self._request()
        else:
            self.itemconfigure(
                self.window,
                width=max(1, w - 2 * self.pad),
                height=max(1, h - 2 * self.pad - (1 if self.elevated else 0)),
            )


class SegmentedBar(tk.Canvas):
    """Recessed light-tech pill container hosting segmented tab Buttons."""
    def __init__(self, parent, theme: Theme, *, padding=3, radius=10, **kwargs):
        self.theme = theme
        self.pad = theme.p(padding)
        self.radius = radius
        self.fill = "#e7eef8"
        super().__init__(parent, bg=parent.cget("bg"), bd=0, highlightthickness=0, **kwargs)
        self.body = tk.Frame(self, bg=self.fill)
        self.window = self.create_window(self.pad, self.pad, window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._fit)
        self.bind("<Configure>", self._draw)

    def _fit(self, _event=None):
        w = self.body.winfo_reqwidth() + 2 * self.pad
        h = self.body.winfo_reqheight() + 2 * self.pad
        if int(float(self.cget("width"))) != w or int(float(self.cget("height"))) != h:
            self.configure(width=w, height=h)

    def _draw(self, event):
        self.delete("track")
        rounded(self, 1, 1, event.width - 2, event.height - 2, self.theme.p(self.radius),
                fill=self.fill, outline="#d5dfee", width=1, tags="track")
        self.tag_lower("track")


class AppBadge(tk.Canvas):
    """Anti-aliased high-DPI cyan-to-indigo emblem for the window header."""
    def __init__(self, parent, theme: Theme, size=40):
        s = theme.p(size)
        super().__init__(parent, bg=parent.cget("bg"), width=s, height=s, bd=0, highlightthickness=0)
        self._photo = app_icon.make_photo_image(self, s)
        self.create_image(s / 2, s / 2, image=self._photo, anchor="center")


class StatStrip(tk.Canvas):
    """Precision telemetry metric pills with monospace numerals and active ratio micro-bar."""
    def __init__(self, parent, theme: Theme):
        self.theme = theme
        self._items: list[tuple[str, str, str | None, float | None]] = []
        super().__init__(parent, bg=parent.cget("bg"), height=theme.p(34), width=theme.p(10),
                         bd=0, highlightthickness=0)

    def set_items(self, items: list[tuple[str, str, str | None] | tuple[str, str, str | None, float | None]]) -> None:
        normalized: list[tuple[str, str, str | None, float | None]] = []
        for entry in items:
            if len(entry) == 3:
                normalized.append((entry[0], entry[1], entry[2], None))
            else:
                normalized.append((entry[0], entry[1], entry[2], entry[3]))
        self._items = normalized
        self._draw()

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        c, p = self.theme.colors, self.theme.p
        label_font = self.theme.font_obj(11, False)
        val_font = self.theme.font_obj(12, True, mono=True)
        h = p(32)
        x = 0
        gap = p(8)
        for label, value, dot_color, ratio in self._items:
            lw = label_font.measure(label)
            vw = val_font.measure(value)
            dot_space = p(12) if dot_color else 0
            bar_space = p(30) if ratio is not None else 0
            w = p(11) + dot_space + lw + p(6) + vw + bar_space + p(11)
            rounded(self, x + 0.5, 2, w - 1, h - 3, p(10), fill=c["shadow"], outline="")
            rounded(self, x + 0.5, 1, w - 1, h - 3, p(10), fill=c["panel"], outline=c["line"], width=1)
            cursor = x + p(10)
            cy = h / 2 - 0.5
            if dot_color:
                col = c.get(dot_color, dot_color)
                halo = "#d1fae5" if dot_color == "green" else "#ffe4e6" if dot_color == "red" else "#e0f2fe"
                self.create_oval(cursor - p(1.5), cy - p(4.5), cursor + p(7.5), cy + p(4.5), fill=halo, outline="")
                self.create_oval(cursor + p(0.5), cy - p(2.5), cursor + p(5.5), cy + p(2.5), fill=col, outline="")
                cursor += p(12)
            self.create_text(cursor, cy, text=label, font=label_font, fill=c["faint"], anchor="w")
            cursor += lw + p(6)
            self.create_text(cursor, cy, text=value, font=val_font, fill=c["text"], anchor="w")
            if ratio is not None:
                bx = cursor + vw + p(8)
                bw, bh = p(22), p(4)
                rounded(self, bx, cy - bh / 2, bw, bh, p(2), fill="#e2e8f0", outline="")
                fill_w = max(p(3), round(bw * max(0.0, min(1.0, ratio)))) if ratio > 0 else 0
                if fill_w:
                    rounded(self, bx, cy - bh / 2, fill_w, bh, p(2),
                            fill=c.get(dot_color or "cyan_bright", "#06b6d4"), outline="")
            x += w + gap
        total_w = max(1, x - gap) if self._items else 1
        self.configure(width=total_w, height=h)


class Button(tk.Canvas):
    """Rounded mouse/keyboard control with refined light-tech variants and ttk-compatible state API."""
    def __init__(self, parent, theme: Theme, text: str, command=None, *, icon=None,
                 variant="secondary", width=132, height=36, radius=8, font_size=12, **kwargs):
        self.theme, self.text, self.command = theme, text, command
        self.icon, self.variant = icon, variant
        self.radius, self.font_size = radius, font_size
        self.disabled = False
        self.hover = False
        self.pressed = False
        self.active = variant == "nav_active"
        super().__init__(
            parent,
            bg=parent.cget("bg"),
            bd=0,
            highlightthickness=0,
            width=theme.p(width),
            height=theme.p(height),
            takefocus=True,
            cursor="hand2",
            **kwargs,
        )
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._leave())
        self.bind("<Button-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Return>", lambda e: self.invoke())
        self.bind("<space>", lambda e: self.invoke())
        self.bind("<FocusIn>", self._draw)
        self.bind("<FocusOut>", self._draw)

    def _press(self, _event):
        if self.disabled:
            return
        self.focus_set()
        self.pressed = True
        self._draw()

    def _release(self, event):
        was_pressed = self.pressed
        self.pressed = False
        self._draw()
        if was_pressed and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self.invoke()

    def _leave(self):
        self.hover = False
        self.pressed = False
        self._draw()

    def configure(self, cnf=None, **kwargs):
        state = kwargs.pop("state", None)
        style = kwargs.pop("style", None)
        if state is not None:
            self.disabled = state == "disabled"
            if self.disabled:
                self.pressed = False
            super().configure(cursor="arrow" if self.disabled else "hand2", takefocus=not self.disabled)
        if style:
            self.active = style == "NavActive.TButton"
        if "text" in kwargs:
            self.text = kwargs.pop("text")
        result = super().configure(cnf, **kwargs) if cnf is not None or kwargs else None
        self._draw()
        return result

    config = configure

    def invoke(self):
        if not self.disabled and self.command:
            return self.command()

    def _hover(self, value):
        self.hover = value
        self._draw()

    def _draw(self, _event=None):
        if not self.winfo_exists():
            return
        c, p = self.theme.colors, self.theme.p
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2 or h < 2:
            return
        nav = self.variant.startswith("nav")
        segment = self.variant == "segment"
        ghost = self.variant == "ghost"
        drop_shadow = False
        if segment:
            if self.active:
                fill, fg, border = "#ffffff", c["primary"], "#c7d8f5"
                drop_shadow = True
            elif self.hover:
                fill, fg, border = "#dce6f5", c["text"], "#dce6f5"
            else:
                fill, fg, border = self.cget("bg"), c["muted"], self.cget("bg")
        elif ghost:
            if self.active:
                fill, fg, border = "#e8f2ff", c["primary"], "#bfdbfe"
            elif self.pressed:
                fill, fg, border = "#dce6f5", c["text"], "#c7d6ec"
            elif self.hover:
                fill, fg, border = "#eaf1fb", c["text"], "#d7e2f2"
            else:
                fill, fg, border = self.cget("bg"), c["muted"], self.cget("bg")
        elif nav:
            fill = "#e8f2ff" if self.active else ("#edf3fc" if self.hover else self.cget("bg"))
            fg = c["primary"] if self.active else c["muted"]
            border = "#bfdbfe" if self.active else fill
        elif self.active:
            fill, fg, border = "#e8f2ff", c["primary"], "#93c5fd"
        elif self.variant == "primary":
            if self.pressed:
                fill, border = c["primary_press"], c["primary_press"]
            elif self.hover:
                fill, border = c["primary_hover"], c["primary_hover"]
            else:
                fill, border = c["primary"], "#1d4ed8"
            fg = "#ffffff"
            drop_shadow = not self.pressed
        elif self.variant == "danger":
            if self.pressed:
                fill, fg, border = "#ffe4e8", "#be123c", "#fda4af"
            elif self.hover:
                fill, fg, border = "#fff0f2", "#be123c", "#fda4af"
            else:
                fill, fg, border = "#fff7f8", c["red"], "#fecdd3"
        elif self.variant == "danger_solid":
            if self.pressed:
                fill, border = "#be123c", "#be123c"
            elif self.hover:
                fill, border = "#e11d48", "#be123c"
            else:
                fill, border = "#e11d48", "#be123c"
            fg = "#ffffff"
            drop_shadow = not self.pressed
        else:
            if self.pressed:
                fill, fg, border = "#ebf2fc", c["text"], "#a8c1e6"
            elif self.hover:
                fill, fg, border = "#f5f9ff", c["primary"], "#93b8ec"
            else:
                fill, fg, border = "#ffffff", c["text_soft"], c["line_strong"]
                drop_shadow = True

        if self.disabled:
            drop_shadow = False
            if segment or ghost:
                fill, fg, border = self.cget("bg"), "#aab6ca", self.cget("bg")
            else:
                fill, fg, border = "#f4f7fc", "#a6b2c7", "#e2e8f3"

        if self.focus_get() == self and not self.disabled:
            border = c["primary"]

        r = p(self.radius)
        if drop_shadow and h > 4:
            shadow_col = "#bfdbfe" if self.variant == "primary" else "#fecdd3" if self.variant == "danger_solid" else "#d6e0f0"
            rounded(self, 1, 2, w - 2, h - 3, r, fill=shadow_col, outline="")
            rounded(self, 1, 1, w - 2, h - 3, r, fill=fill, outline=border, width=1)
        else:
            rounded(self, 1, 1, w - 2, h - 2, r, fill=fill, outline=border, width=1)

        if not self.disabled and self.variant in ("primary", "danger_solid") and w > 2 * r + 6:
            sheen = "#60a5fa" if self.variant == "primary" else "#f43f5e"
            self.create_line(r + 2, 2, w - r - 2, 2, fill=sheen, width=1)

        # Crisp cyan-to-indigo indicator underline inside active segment pill
        if segment and self.active and not self.disabled and w > p(30):
            uw = min(p(28), w * 0.36)
            ux = (w - uw) / 2
            draw_gradient_bar(self, ux, h - p(4.5), uw, p(2), "#06b6d4", "#2563eb", "#6366f1", steps=10)

        bold = self.active or self.variant in ("primary", "danger_solid")
        font = self.theme.font_obj(self.font_size, bold)
        measure = font.measure(self.text) if self.text else 0
        icon_size = p(15 if self.font_size <= 12 else 17)
        icon_gap = p(7) if (self.icon and self.text) else 0
        total = measure + (icon_size if self.icon else 0) + icon_gap
        left = p(14) if nav else max(p(8), (w - total) / 2)
        y_center = h / 2 - (0.5 if drop_shadow else 0) - (p(0.8) if (segment and self.active) else 0)
        if self.icon:
            draw_icon(self, self.icon, left, y_center - icon_size / 2, icon_size, fg, max(1.1, p(1.35)))
        if self.text:
            text_x = left + (icon_size + icon_gap if self.icon else 0)
            self.create_text(text_x, y_center, text=self.text, font=font, fill=fg, anchor="w")


class Icon(tk.Canvas):
    def __init__(self, parent, theme, name, color="cyan", size=22):
        super().__init__(parent, bg=parent.cget("bg"), width=theme.p(size), height=theme.p(size),
                         bd=0, highlightthickness=0)
        draw_icon(self, name, 0, 0, theme.p(size), theme.colors.get(color, color), max(1, theme.p(1.5)))


class TextField(tk.Canvas):
    """Rounded single-line text input matching SearchField & Select."""
    def __init__(self, parent, theme: Theme, variable: tk.StringVar, *,
                 placeholder: str = "", width: int = 180, height: int = 34):
        self.theme, self.variable = theme, variable
        self.focused = False
        self.disabled = False
        super().__init__(parent, bg=parent.cget("bg"), height=theme.p(height), width=theme.p(width),
                         bd=0, highlightthickness=0)
        self.entry = tk.Entry(
            self,
            textvariable=variable,
            font=theme.font(12),
            bg=theme.colors["input"],
            fg=theme.colors["text"],
            disabledbackground="#f4f7fc",
            disabledforeground=theme.colors["faint"],
            insertbackground=theme.colors["primary"],
            selectbackground="#dbeafe",
            selectforeground="#0f172a",
            bd=0,
            relief="flat",
            highlightthickness=0,
        )
        self.entry_window = self.create_window(theme.p(12), theme.p(height / 2), window=self.entry, anchor="w")
        self.placeholder = tk.Label(
            self,
            text=placeholder,
            anchor="w",
            font=theme.font(12),
            bg=theme.colors["input"],
            fg=theme.colors["faint"],
            bd=0,
            padx=0,
            pady=0,
        )
        self.placeholder.bind("<Button-1>", lambda e: self.focus_set())
        self.bind("<Configure>", self._draw)
        self.bind("<Button-1>", lambda e: self.focus_set())
        self.entry.bind("<FocusIn>", lambda e: self._focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._focus(False))
        self.trace_id = variable.trace_add("write", self._draw)
        self.bind("<Destroy>", self._destroy, add="+")

    def focus_set(self):
        if not self.disabled:
            return self.entry.focus_set()

    def configure(self, cnf=None, **kwargs):
        state = kwargs.pop("state", None)
        if state is not None:
            self.disabled = state == "disabled"
            self.entry.configure(state="disabled" if self.disabled else "normal")
        result = super().configure(cnf, **kwargs) if cnf is not None or kwargs else None
        self._draw()
        return result

    config = configure

    def _focus(self, value: bool):
        self.focused = value
        self._draw()

    def _destroy(self, event):
        if event.widget is self:
            self.variable.trace_remove("write", self.trace_id)

    def _draw(self, *_args):
        if not self.winfo_exists():
            return
        c, p = self.theme.colors, self.theme.p
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        self.delete("field_surface")
        if self.focused and not self.disabled:
            rounded(self, 0.5, 0.5, w - 1, h - 1, p(9), fill="#dbeafe", outline="", tags="field_surface")
        inset = p(2) if (self.focused and not self.disabled) else 1
        fill = "#f4f7fc" if self.disabled else c["input"]
        border = "#e2e8f3" if self.disabled else (c["primary"] if self.focused else c["line_strong"])
        rounded(self, inset, inset, w - 2 * inset, h - 2 * inset, p(8),
                fill=fill, outline=border, width=1, tags="field_surface")
        self.tag_lower("field_surface")
        self.coords(self.entry_window, p(12), h / 2)
        self.itemconfigure(self.entry_window, width=max(1, w - p(24)), height=p(21))
        has_text = bool(self.variable.get())
        if self.placeholder.cget("text") and not has_text and not self.focused and not self.disabled:
            self.placeholder.configure(bg=fill)
            self.placeholder.place(x=p(12), rely=.5, anchor="w", width=max(1, w - p(24)))
            self.placeholder.lift()
        else:
            self.placeholder.place_forget()


class Select(tk.Canvas):
    """Custom rounded dropdown trigger + floating popover menu replacing boxy ttk.Combobox."""
    def __init__(self, parent, theme: Theme, variable: tk.StringVar, *,
                 values: tuple[str, ...] = (), placeholder: str = "",
                 width: int = 136, height: int = 36, radius: int = 9):
        self.theme = theme
        self.variable = variable
        self.values: tuple[str, ...] = tuple(values)
        self.placeholder = placeholder
        self.radius = radius
        self.disabled = False
        self.hover = False
        self.menu_open = False
        self._popup: tk.Toplevel | None = None
        self._hover_idx: int | None = None
        self._row_rects: list[int] = []
        self._row_texts: list[int] = []
        self._scroll_offset = 0
        self._menu_canvas: tk.Canvas | None = None
        super().__init__(
            parent,
            bg=parent.cget("bg"),
            width=theme.p(width),
            height=theme.p(height),
            bd=0,
            highlightthickness=0,
            takefocus=True,
            cursor="hand2",
        )
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Button-1>", self._toggle)
        self.bind("<Return>", self._toggle)
        self.bind("<space>", self._toggle)
        self.bind("<Down>", self._toggle)
        self.bind("<FocusIn>", self._draw)
        self.bind("<FocusOut>", self._draw)
        self.trace_id = variable.trace_add("write", self._draw)
        self.bind("<Destroy>", self._destroy, add="+")

    def configure(self, cnf=None, **kwargs):
        values = kwargs.pop("values", None)
        state = kwargs.pop("state", None)
        if values is not None:
            self.values = tuple(values)
            if self._popup is not None:
                self._close_popup()
        if state is not None:
            self.disabled = state == "disabled"
            if self.disabled:
                self._close_popup()
            super().configure(cursor="arrow" if self.disabled else "hand2", takefocus=not self.disabled)
        result = super().configure(cnf, **kwargs) if cnf is not None or kwargs else None
        self._draw()
        return result

    config = configure

    def _set_hover(self, value: bool):
        self.hover = value
        self._draw()

    def _destroy(self, event):
        if event.widget is self:
            self._close_popup()
            self.variable.trace_remove("write", self.trace_id)

    def _toggle(self, _event=None):
        if self.disabled:
            return "break"
        self.focus_set()
        if self.menu_open:
            self._close_popup()
        else:
            self._open_popup()
        return "break"

    def _close_popup(self, _event=None):
        popup = self._popup
        self._popup = None
        self._menu_canvas = None
        self.menu_open = False
        self._hover_idx = None
        if popup is not None:
            try:
                popup.grab_release()
            except tk.TclError:
                pass
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except tk.TclError:
                pass
        if self.winfo_exists():
            self._draw()

    def _select_value(self, value: str):
        self._close_popup()
        self.variable.set(value)
        if self.winfo_exists():
            self.event_generate("<<ComboboxSelected>>")

    def _open_popup(self):
        if not self.values or self.disabled:
            return
        self._close_popup()
        c, p = self.theme.colors, self.theme.p
        popup = tk.Toplevel(self)
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        popup.configure(bg="#c6d5ec")
        self._popup = popup
        self.menu_open = True
        self._draw()

        item_h = p(34)
        pad_y = p(6)
        pad_x = p(6)
        max_visible = min(8, len(self.values))
        content_h = len(self.values) * item_h
        view_h = max_visible * item_h
        font = self.theme.font_obj(12, False)
        bold_font = self.theme.font_obj(12, True)
        max_text_w = max((bold_font.measure(v) for v in self.values), default=p(80))
        pop_w = max(self.winfo_width(), max_text_w + p(54))
        pop_h = view_h + 2 * pad_y + 2

        # Outer subtle hairline container
        inner = tk.Frame(popup, bg="#ffffff")
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        canvas = tk.Canvas(
            inner,
            bg="#ffffff",
            width=pop_w - 2,
            height=view_h + 2 * pad_y,
            bd=0,
            highlightthickness=0,
            yscrollincrement=item_h,
        )
        canvas.pack(side="left", fill="both", expand=True)
        self._menu_canvas = canvas
        if len(self.values) > max_visible:
            sb = ttk.Scrollbar(inner, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y", pady=pad_y)
            pop_w += p(9)

        current = self.variable.get()
        self._row_rects = []
        self._row_texts = []
        inner_w = pop_w - 2 - (p(9) if len(self.values) > max_visible else 0)
        for idx, val in enumerate(self.values):
            y0 = pad_y + idx * item_h
            cy = y0 + item_h / 2
            selected = val == current
            rect = rounded(
                canvas, pad_x, y0 + p(2), inner_w - 2 * pad_x, item_h - p(4), p(7),
                fill="#ebf3ff" if selected else "#ffffff", outline="",
            )
            txt = canvas.create_text(
                pad_x + p(11), cy, text=val,
                font=bold_font if selected else font,
                fill=c["primary"] if selected else c["text"],
                anchor="w",
            )
            if selected:
                draw_icon(canvas, "check", inner_w - pad_x - p(22), cy - p(7), p(14),
                          c["primary"], max(1.3, p(1.6)))
            self._row_rects.append(rect)
            self._row_texts.append(txt)
        canvas.configure(scrollregion=(0, 0, inner_w, content_h + 2 * pad_y))

        def index_at(event_y: float) -> int | None:
            cy_pos = canvas.canvasy(event_y) - pad_y
            idx = int(cy_pos // item_h)
            return idx if 0 <= idx < len(self.values) else None

        def on_motion(event):
            idx = index_at(event.y)
            if idx == self._hover_idx:
                return
            prev = self._hover_idx
            self._hover_idx = idx
            for i in (prev, idx):
                if i is None or not (0 <= i < len(self.values)):
                    continue
                is_sel = self.values[i] == current
                is_hov = i == idx
                fill = "#e0eeff" if (is_sel and is_hov) else "#ebf3ff" if is_sel else "#f3f7fe" if is_hov else "#ffffff"
                fg = c["primary"] if (is_sel or is_hov) else c["text"]
                canvas.itemconfigure(self._row_rects[i], fill=fill)
                canvas.itemconfigure(self._row_texts[i], fill=fg)

        def on_leave(_event):
            prev = self._hover_idx
            self._hover_idx = None
            if prev is not None and 0 <= prev < len(self.values):
                is_sel = self.values[prev] == current
                canvas.itemconfigure(self._row_rects[prev], fill="#ebf3ff" if is_sel else "#ffffff")
                canvas.itemconfigure(self._row_texts[prev], fill=c["primary"] if is_sel else c["text"])

        def on_popup_click(event):
            # If clicked outside popup bounds, dismiss cleanly.
            rx, ry = event.x_root, event.y_root
            px, py = popup.winfo_rootx(), popup.winfo_rooty()
            pw, ph = popup.winfo_width(), popup.winfo_height()
            if not (px <= rx <= px + pw and py <= ry <= py + ph):
                self._close_popup()
                return
            if event.widget is canvas:
                idx = index_at(event.y)
                if idx is not None:
                    self._select_value(self.values[idx])

        def on_wheel(event):
            if len(self.values) > max_visible:
                delta = -1 if event.delta > 0 else 1
                canvas.yview_scroll(delta, "units")
                return "break"

        canvas.bind("<Motion>", on_motion)
        canvas.bind("<Leave>", on_leave)
        canvas.bind("<MouseWheel>", on_wheel)
        popup.bind("<Button-1>", on_popup_click)
        popup.bind("<Escape>", self._close_popup)
        popup.bind("<FocusOut>", lambda e: self.after(10, self._check_focus_close))

        # Position cleanly below (or above if near bottom of screen)
        self.update_idletasks()
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + p(5)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if x + pop_w > sw - p(12):
            x = max(p(12), self.winfo_rootx() + self.winfo_width() - pop_w)
        if y + pop_h > sh - p(24):
            y = max(p(12), self.winfo_rooty() - pop_h - p(5))
        popup.geometry(f"{pop_w}x{pop_h}+{x}+{y}")
        popup.deiconify()
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                pref = ctypes.c_int(2)  # DWMWCP_ROUND
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(popup.winfo_id()), 33, ctypes.byref(pref), ctypes.sizeof(pref)
                )
            except (AttributeError, OSError, tk.TclError):
                pass
        popup.grab_set()
        popup.focus_set()

    def _check_focus_close(self):
        if self._popup is not None and self._popup.winfo_exists():
            focused = self.focus_get()
            if focused is None or focused.winfo_toplevel() is not self._popup:
                self._close_popup()

    def _fit_text(self, value: str, max_w: float, font: tkfont.Font) -> str:
        if max_w <= 0:
            return ""
        if font.measure(value) <= max_w:
            return value
        low, high = 0, len(value)
        while low < high:
            mid = (low + high + 1) // 2
            if font.measure(value[:mid] + "…") <= max_w:
                low = mid
            else:
                high = mid - 1
        return value[:low] + "…" if max_w > font.measure("…") else ""

    def _draw(self, *_args):
        if not self.winfo_exists():
            return
        c, p = self.theme.colors, self.theme.p
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        self.delete("all")
        r = p(self.radius)
        active = self.menu_open or (self.focus_get() == self and not self.disabled)
        if active:
            rounded(self, 0.5, 0.5, w - 1, h - 1, r + 1, fill="#dbeafe", outline="")
        inset = p(2) if active else 1
        if self.disabled:
            fill, border, fg, chev = "#f4f7fc", "#e2e8f3", "#a6b2c7", "#b8c3d6"
        else:
            fill = "#ffffff"
            border = c["primary"] if active else ("#93b8ec" if self.hover else c["line_strong"])
            raw = self.variable.get()
            is_placeholder = (raw == self.placeholder) or (not raw)
            fg = c["faint"] if is_placeholder else c["text"]
            chev = c["primary"] if (active or self.hover) else c["muted"]
            if not active and h > 4:
                rounded(self, 1, 2, w - 2, h - 3, r, fill="#d6e0f0", outline="")
        rounded(self, inset, inset, w - 2 * inset, h - 2 * inset - (1 if (not active and not self.disabled and h > 4) else 0),
                r, fill=fill, outline=border, width=1)

        raw = self.variable.get() or self.placeholder
        is_placeholder = raw == self.placeholder
        font = self.theme.font_obj(12, not is_placeholder and not self.disabled)
        text_avail = w - p(36)
        label = self._fit_text(raw, text_avail, font)
        cy = h / 2 - (0.5 if (not active and not self.disabled and h > 4) else 0)
        self.create_text(p(12), cy, text=label, font=font, fill=fg, anchor="w")
        icon_s = p(13)
        draw_icon(self, "chevron_up" if self.menu_open else "chevron_down",
                  w - p(11) - icon_s, cy - icon_s / 2, icon_s, chev, max(1.2, p(1.5)))


class SearchField(tk.Canvas):
    """Precision light-tech search input with electric blue focus ring and monospace shortcut keycap."""
    def __init__(self, parent, theme: Theme, variable: tk.StringVar,
                 placeholder="搜索 Skill 名称、用途、路径或分组…"):
        self.theme, self.variable = theme, variable
        self.focused = False
        self._hover_clear = False
        super().__init__(parent, bg=parent.cget("bg"), height=theme.p(36), width=theme.p(280),
                         bd=0, highlightthickness=0)
        self.entry = tk.Entry(
            self,
            textvariable=variable,
            font=theme.font(12),
            bg=theme.colors["input"],
            fg=theme.colors["text"],
            insertbackground=theme.colors["primary"],
            selectbackground="#dbeafe",
            selectforeground="#0f172a",
            bd=0,
            relief="flat",
            highlightthickness=0,
        )
        self.entry_window = self.create_window(theme.p(38), theme.p(18), window=self.entry, anchor="w")
        self.placeholder = tk.Label(
            self,
            text=placeholder,
            anchor="w",
            font=theme.font(12),
            bg=theme.colors["input"],
            fg=theme.colors["faint"],
            bd=0,
            padx=0,
            pady=0,
        )
        self.placeholder.bind("<Button-1>", lambda e: self.focus_set())
        self.bind("<Configure>", self._draw)
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover_clear(False))
        self.entry.bind("<FocusIn>", lambda e: self._focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._focus(False))
        self.entry.bind("<Escape>", self._clear)
        self.trace_id = variable.trace_add("write", self._draw)
        self.bind("<Destroy>", self._destroy, add="+")
        parent.winfo_toplevel().bind("<Control-f>", self._shortcut, add="+")

    def focus_set(self):
        return self.entry.focus_set()

    def _focus(self, value):
        self.focused = value
        self._draw()

    def _motion(self, event):
        over = bool(self.variable.get()) and event.x > self.winfo_width() - self.theme.p(36)
        self._set_hover_clear(over)

    def _set_hover_clear(self, value: bool):
        if value != self._hover_clear:
            self._hover_clear = value
            self.configure(cursor="hand2" if value else "xterm")
            self._draw()

    def _clear(self, _event=None):
        self.variable.set("")
        self.focus_set()
        return "break"

    def _shortcut(self, _event=None):
        if self.winfo_exists() and self.winfo_ismapped():
            self.focus_set()
            self.entry.selection_range(0, "end")
            return "break"

    def _click(self, event):
        if self.variable.get() and event.x > self.winfo_width() - self.theme.p(36):
            self._clear()
        else:
            self.focus_set()

    def _destroy(self, event):
        if event.widget == self:
            self.variable.trace_remove("write", self.trace_id)

    def _draw(self, *_args):
        if not self.winfo_exists():
            return
        c, p = self.theme.colors, self.theme.p
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        self.delete("search_surface")
        self.delete("search_adornment")
        if self.focused:
            rounded(self, 0.5, 0.5, w - 1, h - 1, p(10), fill="#dbeafe", outline="", tags="search_surface")
        inset = p(2) if self.focused else 1
        rounded(
            self, inset, inset, w - 2 * inset, h - 2 * inset, p(9),
            fill=c["input"],
            outline=c["primary"] if self.focused else c["line_strong"],
            width=1,
            tags="search_surface",
        )
        self.tag_lower("search_surface")
        icon_s = p(15)
        draw_icon(self, "search", p(14), (h - icon_s) / 2, icon_s,
                  c["primary"] if self.focused else c["faint"], max(1.1, p(1.4)), tags="search_adornment")
        self.coords(self.entry_window, p(38), h / 2)
        right_reserve = p(40) if self.variable.get() else p(66)
        self.itemconfigure(self.entry_window, width=max(1, w - p(38) - right_reserve), height=p(22))
        has_text = bool(self.variable.get())
        if not has_text and not self.focused:
            self.placeholder.place(x=p(38), rely=.5, anchor="w", width=max(1, w - p(38) - right_reserve))
            self.placeholder.lift()
        else:
            self.placeholder.place_forget()
        if has_text:
            cx, cy = w - p(20), h / 2
            if self._hover_clear:
                rounded(self, cx - p(10), cy - p(10), p(20), p(20), p(6),
                        fill="#e8f1fe", outline="", tags="search_adornment")
            r = p(4)
            col = c["primary"] if self._hover_clear else c["muted"]
            for points in ((cx - r, cy - r, cx + r, cy + r), (cx - r, cy + r, cx + r, cy - r)):
                self.create_line(*points, fill=col, width=max(1.1, p(1.4)), tags="search_adornment")
        elif not self.focused and w > p(180):
            kw, kh = p(48), p(20)
            kx, ky = w - kw - p(9), (h - kh) / 2
            rounded(self, kx, ky, kw, kh, p(5), fill="#f1f5fb", outline="#d4deef", width=1,
                    tags="search_adornment")
            self.create_text(kx + kw / 2, h / 2, text="CTRL+F", font=self.theme.font_obj(9, True, mono=True),
                             fill=c["faint"], anchor="center", tags="search_adornment")


class SkillTable(tk.Frame):
    """Fixed header and per-cell rendering with light-tech telemetry badges and shared column geometry.

    The selection/row API matches the launcher callbacks previously backed by Treeview.
    """
    STATUS_LIGHTS = {
        "enabled": (("#059669", "#10b981"), ("#d1fae5", "#a7f3d0"), ("#a7f3d0", "#6ee7b7")),
        "disabled": (("#e11d48", "#fb7185"), ("#ffe4e6", "#fecdd3"), ("#fecdd3", "#fda4af")),
        "unknown": (("#d97706", "#f59e0b"), ("#fef3c7", "#fde68a"), ("#fde68a", "#fcd34d")),
    }

    def __init__(self, parent, theme: Theme):
        super().__init__(parent, bg=theme.colors["panel"], takefocus=True)
        self.theme = theme
        self.rows = {}
        self.order = []
        self.selected = None
        self.hovered = None
        self.checked = set()
        self._wheel_remainder = 0
        self.row_height = theme.p(54)
        self.text_font = theme.font_obj(13, False)
        self.name_font = theme.font_obj(13, True)
        self.desc_font = theme.font_obj(12, False)
        self.heading_font = theme.font_obj(11, True)
        self.badge_font = theme.font_obj(11, True)
        self.pill_font = theme.font_obj(11, False)
        self.index_font = theme.font_obj(10, False, mono=True)
        self.header = tk.Canvas(self, bg=theme.colors["header"], height=theme.p(38), bd=0, highlightthickness=0)
        self.header.pack(fill="x")
        self.header.bind("<Button-1>", self._check_all)
        self.body = tk.Canvas(self, bg=theme.colors["panel"], bd=0, highlightthickness=0,
                              height=theme.p(220), yscrollincrement=self.row_height)
        self.body.pack(fill="both", expand=True)
        self.body.bind("<Configure>", self._draw)
        self.body.bind("<Button-1>", self._click)
        self.body.bind("<Double-1>", self._double)
        self.body.bind("<MouseWheel>", self._wheel)
        self.body.bind("<Motion>", self._motion)
        self.body.bind("<Leave>", self._leave)
        self.bind("<Up>", lambda e: self._move(-1))
        self.bind("<Down>", lambda e: self._move(1))
        self.bind("<Home>", lambda e: self._move(-len(self.order)))
        self.bind("<End>", lambda e: self._move(len(self.order)))
        self.bind("<Return>", self._double)
        self._double_callback = None
        self._draw_job = None
        self._disposed = False
        self._pulse_items = []
        self._row_rects: dict[str, int] = {}
        self._pulse_job = self.after(50, self._pulse)
        self.bind("<Destroy>", self._destroy, add="+")

    def _destroy(self, event):
        if event.widget is self:
            self._disposed = True
            for attr in ("_draw_job", "_pulse_job"):
                job = getattr(self, attr)
                if job is not None:
                    self.after_cancel(job)
                    setattr(self, attr, None)

    @staticmethod
    def _mix(start, end, amount):
        return _mix_hex(start, end, amount)

    def _pulse(self):
        self._pulse_job = None
        if self._disposed or not self.winfo_exists():
            return
        if self.winfo_ismapped() and self._pulse_items:
            amount = .5 - .5 * math.cos(time.monotonic() * math.tau / 2.6)
            colors = {tag: tuple(self._mix(*pair, amount) for pair in palette)
                      for tag, palette in self.STATUS_LIGHTS.items()}
            top = self.body.canvasy(0)
            bottom = self.body.canvasy(self.body.winfo_height())
            for dot, glow, rim, center, tag in self._pulse_items:
                if not top <= center <= bottom:
                    continue
                dot_color, glow_color, rim_color = colors[tag]
                self.body.itemconfigure(dot, fill=dot_color)
                self.body.itemconfigure(glow, fill=glow_color)
                self.body.itemconfigure(rim, outline=rim_color)
        delay = 60 if self.winfo_ismapped() and self._pulse_items else 300
        self._pulse_job = self.after(delay, self._pulse)

    def _motion(self, event):
        if self._disposed or not self.order:
            return
        row = int(self.body.canvasy(event.y) // self.row_height)
        target = self.order[row] if 0 <= row < len(self.order) else None
        self.body.configure(cursor="hand2" if (target is not None and event.x < self.theme.p(38)) else "arrow")
        if target != self.hovered:
            self._update_hover(target)

    def _leave(self, _event=None):
        self.body.configure(cursor="arrow")
        if self.hovered is not None:
            self._update_hover(None)

    def _update_hover(self, target: str | None):
        c = self.theme.colors
        previous = self.hovered
        self.hovered = target
        for iid in (previous, target):
            if iid is None or iid == self.selected:
                continue
            rect = self._row_rects.get(iid)
            if rect is not None:
                self.body.itemconfigure(rect, fill=c["panel_hover"] if iid == target else c["panel"])

    def bind(self, sequence=None, func=None, add=None):
        if sequence == "<Double-1>" and func is not None:
            self._double_callback = func
            return None
        return super().bind(sequence, func, add)

    def configure(self, cnf=None, **kwargs):
        scroll = kwargs.pop("yscrollcommand", None)
        if scroll is not None:
            self.body.configure(yscrollcommand=scroll)
        return super().configure(cnf, **kwargs) if cnf is not None or kwargs else None

    config = configure

    def selection(self):
        return (self.selected,) if self.selected in self.rows else ()

    def select_item(self, item):
        if item in self.rows:
            self.selected = item
            index = self.order.index(item)
            if index * self.row_height >= self.body.winfo_height():
                self.body.yview_moveto(index / len(self.order))
            self._draw()

    def get_children(self):
        return tuple(self.order)

    def get_checked(self):
        return tuple(item for item in self.order if item in self.checked)

    def set_checked(self, items):
        self.checked = set(items) & set(self.order)
        self._draw()

    def _check_all(self, event):
        if event.x > self.theme.p(38) or not self.order:
            return
        if all(item in self.checked for item in self.order):
            self.checked.difference_update(self.order)
        else:
            self.checked.update(self.order)
        self._draw()
        self.event_generate("<<SkillChecksChanged>>")

    def delete(self, *items):
        for item in items:
            self.rows.pop(item, None)
        self.order = [item for item in self.order if item in self.rows]
        self.checked.intersection_update(self.order)
        if self.selected not in self.rows:
            self.selected = None
        if self.hovered not in self.rows:
            self.hovered = None
        self.body.yview_moveto(0)
        self._draw()

    def insert(self, parent, index, *, iid, values, tags=()):
        self.rows[iid] = (values, tags)
        self.order.append(iid)
        self._schedule_draw()

    def _schedule_draw(self):
        if self._draw_job is None and not self._disposed:
            self._draw_job = self.after_idle(self._flush_draw)

    def _flush_draw(self):
        self._draw_job = None
        self._draw()

    def yview(self, *args):
        return self.body.yview(*args)

    def _wheel(self, event):
        if self._wheel_remainder * event.delta < 0:
            self._wheel_remainder = 0
        self._wheel_remainder += event.delta
        units = int(self._wheel_remainder / 120)
        if units:
            self._wheel_remainder -= units * 120
            self.body.yview_scroll(-units, "units")
        return "break"

    def _click(self, event):
        self.focus_set()
        row = int(self.body.canvasy(event.y) // self.row_height)
        if 0 <= row < len(self.order):
            self.selected = self.order[row]
            if event.x < self.theme.p(38):
                if self.selected in self.checked:
                    self.checked.remove(self.selected)
                else:
                    self.checked.add(self.selected)
                self.event_generate("<<SkillChecksChanged>>")
            self._draw()
            self.event_generate("<<TreeviewSelect>>")

    def _double(self, event):
        if event.widget == self.body:
            if event.x < self.theme.p(38):
                return
            self._click(event)
        if self.selection() and self._double_callback:
            self._double_callback(event)

    def _move(self, delta):
        if not self.order:
            return "break"
        current = self.order.index(self.selected) if self.selected in self.order else -1
        index = max(0, min(len(self.order) - 1, current + delta))
        self.selected = self.order[index]
        top = self.body.canvasy(0)
        bottom = top + self.body.winfo_height()
        if index * self.row_height < top or (index + 1) * self.row_height > bottom:
            self.body.yview_moveto(index / max(1, len(self.order)))
        self._draw()
        self.event_generate("<<TreeviewSelect>>")
        return "break"

    def _columns(self, width):
        p = self.theme.p
        name = min(p(255), int(width * .29))
        status = p(114)
        source = max(p(182), min(p(270), int(width * .24)))
        description = max(p(90), width - name - status - source)
        return (0, name, name + status, name + status + description, width)

    def _fit(self, value, width, font=None):
        font = font or self.text_font
        text = str(value).replace("\n", " ")
        if width <= 0:
            return ""
        if font.measure(text) <= width:
            return text
        low, high = 0, len(text)
        while low < high:
            mid = (low + high + 1) // 2
            if font.measure(text[:mid] + "…") <= width:
                low = mid
            else:
                high = mid - 1
        return text[:low] + "…" if width > font.measure("…") else ""

    def _draw_pills(self, x_start: float, x_end: float, center: float, raw: str) -> None:
        """Render source and group labels as crisp light-tech capsule tags."""
        p = self.theme.p
        parts = [chunk.strip() for chunk in raw.split(" · ", 1)]
        source_text = parts[0] if parts else ""
        groups = [g.strip() for g in parts[1].split(" / ") if g.strip()] if len(parts) > 1 else []
        pills: list[tuple[str, str, str, str, str | None]] = []
        if source_text:
            if source_text == "共享技能目录":
                pills.append(("共享目录", "#e6f6fe", "#bae6fd", "#0369a1", "#06b6d4"))
            elif source_text == "链接 · 只读":
                pills.append(("只读链接", "#fffbeb", "#fde68a", "#b45309", "#d97706"))
            elif source_text == "官方 skill":
                pills.append(("官方", "#f3f0ff", "#ddd6fe", "#6d28d9", "#7c3aed"))
            else:
                pills.append(("个人", "#f1f5fb", "#dce4f2", "#475569", None))
        for group in groups:
            pills.append((group, "#ebf3ff", "#bfdbfe", "#1d4ed8", "#3b82f6"))

        cursor = x_start
        max_x = x_end - p(10)
        pill_h = p(22)
        gap = p(6)
        for idx, (label, fill, outline, fg, dot) in enumerate(pills):
            remaining = max_x - cursor
            if remaining < p(34):
                left_count = len(pills) - idx
                if left_count > 0 and remaining >= p(24):
                    overflow = f"+{left_count}"
                    ow = self.pill_font.measure(overflow) + p(12)
                    rounded(self.body, cursor, center - pill_h / 2, ow, pill_h, p(11),
                            fill="#f1f5fb", outline="#d8e1f0", width=1)
                    self.body.create_text(cursor + ow / 2, center, text=overflow,
                                          fill="#64748b", font=self.pill_font, anchor="center")
                break
            dot_w = p(9) if dot else 0
            reserve = p(32) if idx < len(pills) - 1 else 0
            text_budget = remaining - p(14) - dot_w - (reserve if remaining > p(76) else 0)
            fitted = self._fit(label, max(p(20), text_budget), font=self.pill_font)
            if not fitted:
                break
            pw = self.pill_font.measure(fitted) + p(14) + dot_w
            if cursor + pw > max_x:
                fitted = self._fit(label, max(p(14), max_x - cursor - p(14) - dot_w), font=self.pill_font)
                if not fitted:
                    break
                pw = self.pill_font.measure(fitted) + p(14) + dot_w
            rounded(self.body, cursor, center - pill_h / 2, pw, pill_h, p(11),
                    fill=fill, outline=outline, width=1)
            if dot:
                dx = cursor + p(9)
                self.body.create_oval(dx - p(2.2), center - p(2.2), dx + p(2.2), center + p(2.2),
                                      fill=dot, outline="")
                self.body.create_text(cursor + p(15), center, text=fitted,
                                      fill=fg, font=self.pill_font, anchor="w")
            else:
                self.body.create_text(cursor + pw / 2, center, text=fitted,
                                      fill=fg, font=self.pill_font, anchor="center")
            cursor += pw + gap

    def _draw(self, _event=None):
        if self._disposed or not self.winfo_exists() or not self.body.winfo_exists():
            return
        c, p = self.theme.colors, self.theme.p
        width = self.body.winfo_width()
        if width < 2:
            return
        self.header.delete("all")
        self.body.delete("all")
        self._pulse_items.clear()
        self._row_rects.clear()
        bounds = self._columns(width)
        header_h = self.header.winfo_height() or p(38)
        header_y = header_h / 2

        def checkbox(canvas, y, checked):
            x, r = p(20), p(7)
            rounded(
                canvas, x - r, y - r, 2 * r, 2 * r, p(4),
                fill=c["primary"] if checked else "#ffffff",
                outline=c["primary"] if checked else "#bfd0e8",
                width=max(1, p(1.2)),
            )
            if checked:
                canvas.create_line(
                    x - p(3.2), y + p(0.2), x - p(0.8), y + p(2.6), x + p(3.6), y - p(2.6),
                    fill="#ffffff", width=max(1.3, p(1.5)), capstyle="round", joinstyle="round",
                )

        # Precision header strip with subtle vertical column ticks
        self.header.create_rectangle(0, 0, width, header_h, fill=c["header"], outline="")
        self.header.create_line(0, header_h - 1, width, header_h - 1, fill=c["line"])
        for col_x in bounds[1:4]:
            self.header.create_line(col_x, p(11), col_x, header_h - p(11), fill="#dde6f4")
        checkbox(self.header, header_y, bool(self.order) and all(item in self.checked for item in self.order))
        for i, title in enumerate(("Skill 名称", "状态", "用途说明", "来源与分组")):
            if i == 1:
                x, anchor = (bounds[i] + bounds[i + 1]) / 2, "center"
            else:
                x, anchor = bounds[i] + p(62 if i == 0 else 14), "w"
            self.header.create_text(x, header_y, text=title, fill=c["faint"],
                                    font=self.heading_font, anchor=anchor)

        for index, iid in enumerate(self.order):
            values, tags = self.rows[iid]
            y = index * self.row_height
            center = y + self.row_height / 2
            is_selected = iid == self.selected
            is_hovered = iid == self.hovered
            row_fill = c["panel_selected"] if is_selected else (c["panel_hover"] if is_hovered else c["panel"])
            rect = self.body.create_rectangle(0, y, width, y + self.row_height, fill=row_fill, outline="")
            self._row_rects[iid] = rect
            if is_selected:
                # Dual-tone cyan -> indigo precision indicator bar + subtle glow lines
                mid_y = y + self.row_height / 2
                self.body.create_rectangle(0, y + p(6), p(3), mid_y, fill=c["cyan_bright"], outline="")
                self.body.create_rectangle(0, mid_y, p(3), y + self.row_height - p(6), fill=c["indigo"], outline="")
                self.body.create_line(p(3), y, width, y, fill="#cfe0fc")
                self.body.create_line(p(3), y + self.row_height - 1, width, y + self.row_height - 1, fill="#cfe0fc")
            else:
                self.body.create_line(p(14), y + self.row_height - 1, width - p(14), y + self.row_height - 1,
                                      fill=c["line_soft"])
            checkbox(self.body, center, iid in self.checked)

            # Monospace tabular index for telemetry precision
            idx_text = f"{index + 1:02d}"
            self.body.create_text(p(40), center, text=idx_text,
                                  fill=c["primary"] if is_selected else "#b0bdd3",
                                  font=self.index_font, anchor="w")

            # Column 0: Skill Name
            name_inset = p(62)
            name_avail = bounds[1] - bounds[0] - name_inset - p(10)
            name_text = self._fit(values[0], name_avail, font=self.name_font)
            self.body.create_text(bounds[0] + name_inset, center, text=name_text,
                                  fill=c["text"], font=self.name_font, anchor="w")

            # Column 1: Radar-pulse status capsule badge
            tag = tags[0] if tags else "enabled"
            if tag == "unknown":
                label, fg, fill, line = "状态未知", c["yellow"], "#fffbeb", "#fde68a"
            elif tag == "disabled":
                label, fg, fill, line = "已停用", c["red"], "#fff1f2", "#fecdd3"
            else:
                label, fg, fill, line = "已启用", c["green"], "#ecfdf5", "#a7f3d0"
            badge_w, badge_h = p(84), p(26)
            badge_x = (bounds[1] + bounds[2] - badge_w) / 2
            badge_y = center - badge_h / 2
            rim = rounded(self.body, badge_x, badge_y, badge_w, badge_h, p(13),
                          fill=fill, outline=line, width=1)
            dot_x, dot_r = badge_x + p(15), p(3)
            light_tag = tag if tag in self.STATUS_LIGHTS else "enabled"
            halo_r = p(6)
            glow = self.body.create_oval(
                dot_x - halo_r, center - halo_r, dot_x + halo_r, center + halo_r,
                fill=self.STATUS_LIGHTS[light_tag][1][0], outline="",
            )
            dot = self.body.create_oval(
                dot_x - dot_r, center - dot_r, dot_x + dot_r, center + dot_r,
                fill=fg, outline="",
            )
            self._pulse_items.append((dot, glow, rim, center, light_tag))
            self.body.create_text(badge_x + p(27), center, text=label, fill=fg,
                                  font=self.badge_font, anchor="w")

            # Column 2: Description
            desc_inset = p(14)
            desc_avail = bounds[3] - bounds[2] - desc_inset - p(14)
            desc_text = self._fit(values[2] or "暂无用途说明", desc_avail, font=self.desc_font)
            self.body.create_text(bounds[2] + desc_inset, center, text=desc_text,
                                  fill=c["muted"] if values[2] else c["faint"],
                                  font=self.desc_font, anchor="w")

            # Column 3: Inline capsule pills for source & groups
            self._draw_pills(bounds[3] + p(12), bounds[4], center, str(values[3]))

        height = len(self.order) * self.row_height
        self.body.configure(scrollregion=(0, 0, width, max(height, self.body.winfo_height())))
        if not self.order:
            cy = max(p(72), self.body.winfo_height() / 2 - p(12))
            draw_icon(self.body, "search", width / 2 - p(14), cy - p(36), p(28), c["line_strong"], max(1.3, p(1.6)))
            self.body.create_text(width / 2, cy + p(8), text="当前分类或搜索条件下没有 Skill",
                                  fill=c["muted"], font=self.name_font)
            self.body.create_text(width / 2, cy + p(30), text="可切换顶部分类、清空搜索词或清除分组筛选",
                                  fill=c["faint"], font=self.desc_font)
