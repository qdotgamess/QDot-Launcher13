"""
QDot Launcher - console platform hub by QDot Games.  Operator: LoyalWQ
Flet >= 0.80  |  entry: ft.run(main)

Platform only: no in-game data (cash, debt, formulas) is ever shown here.
Games are plugged in through games_registry.json. Each installed game names an
entry_module exposing build_game_view(page, on_exit=None).
"""
import importlib
import json
import os
import platform
import sys
import tempfile
import time
import traceback

import flet as ft

LAUNCHER_VERSION = "1.0.0"
PROFILE_NAME = "qdot_launcher_profile.json"

BG = "#06080C"
CARD = "#0D1219"
CARD2 = "#121A24"
LINE = "#1B2735"
EM = "#00FF88"
CY = "#00E5FF"
RED = "#FF2A5F"
AMB = "#FFB020"
TXT = "#E8F0F7"
DIM = "#7B8CA0"

DEFAULT_REGISTRY = {
    "games": [
        {"id": "qdot_market", "title": "QDotMarket", "subtitle": "Quant Equity & Litigation Sim",
         "genre": "Simulation / Strategy", "version": "v1.2", "folder": "games/QDotMarket",
         "entry_module": "qdot_game_bridge", "entry_function": "build_game_view", "installed": True,
         "icon": "CANDLESTICK_CHART", "accent": EM, "status_label": "INSTALLED",
         "required_files": ["games/QDotMarket/engine/core/market_data.py",
                            "games/QDotMarket/engine/math/math_engine.py"]},
        {"id": "shadow_syndicate", "title": "Shadow Syndicate", "subtitle": "Tactical Heist & Underground Ops",
         "genre": "Stealth / RPG", "version": "v0.9-DEV", "folder": "games/ShadowSyndicate",
         "entry_module": None, "installed": False, "icon": "VISIBILITY_OFF", "accent": CY,
         "status_label": "READY FOR DEPLOYMENT", "required_files": []},
        {"id": "expansion_slot_3", "title": "Expansion Slot #3",
         "subtitle": "Drop a folder into games/ and add an entry here", "genre": "Open Slot",
         "version": "-", "entry_module": None, "installed": False, "icon": "ADD_BOX", "accent": DIM,
         "status_label": "OPEN SLOT", "required_files": []},
    ]
}


# ---------------------------------------------------------------- helpers
def _ic(name):
    return getattr(ft.Icons, name, ft.Icons.CIRCLE)


def _a(color, op):
    try:
        return ft.Colors.with_opacity(op, color)
    except Exception:
        return color


def _border(color, width=1):
    try:
        return ft.Border.all(width, color)
    except Exception:
        return ft.border.all(width, color)


def _upd(c):
    try:
        c.update()
    except Exception:
        pass


def _t(value, size=13, color=TXT, bold=False, **kw):
    return ft.Text(str(value), size=size, color=color,
                   weight=ft.FontWeight.BOLD if bold else ft.FontWeight.NORMAL, **kw)


def _card(content, accent=None, padding=14, **kw):
    return ft.Container(content=content, bgcolor=CARD, border_radius=18, padding=padding,
                        border=_border(_a(accent, 0.45) if accent else LINE), **kw)


def _btn(label, icon=None, color=EM, on_click=None, solid=True, expand=False):
    fg = BG if solid else color
    items = ([ft.Icon(_ic(icon), color=fg, size=18)] if icon else []) + [_t(label, 13, fg, True)]
    return ft.Container(
        content=ft.Row(items, alignment=ft.MainAxisAlignment.CENTER, spacing=8, tight=not expand),
        bgcolor=color if solid else _a(color, 0.10), border=None if solid else _border(_a(color, 0.5)),
        border_radius=14, padding=ft.Padding(left=18, top=12, right=18, bottom=12),
        on_click=on_click, ink=True, expand=expand)


def _badge(label, color):
    return ft.Container(content=_t(label, 10, color, True), bgcolor=_a(color, 0.14), border_radius=10,
                        padding=ft.Padding(left=9, top=4, right=9, bottom=4))


def _icon_tile(icon, color, size=46):
    return ft.Container(content=ft.Icon(_ic(icon), color=color, size=size * 0.55), width=size, height=size,
                        bgcolor=_a(color, 0.12), border_radius=14, alignment=ft.Alignment(0, 0))


def _fmt_time(sec):
    sec = int(sec)
    h, m = sec // 3600, (sec % 3600) // 60
    if h:
        return f"{h}h {m:02d}m"
    return f"{m}m" if m else ("<1m" if sec else "0m")


def _storage_dir():
    base = os.environ.get("FLET_APP_STORAGE_DATA") or tempfile.gettempdir()
    try:
        os.makedirs(base, exist_ok=True)
    except Exception:
        base = tempfile.gettempdir()
    return base


def _app_dir():
    return os.path.dirname(os.path.abspath(__file__))


def _find(rel):
    for base in (_app_dir(), os.getcwd(), os.path.dirname(_app_dir())):
        p = os.path.join(base, rel)
        if os.path.exists(p):
            return p
    return os.path.join(_app_dir(), rel)


def load_registry():
    try:
        with open(_find("games_registry.json"), "r", encoding="utf-8") as f:
            data = json.load(f)
        games = [g for g in data.get("games", []) if isinstance(g, dict) and g.get("title")]
        if games:
            return games
    except Exception:
        pass
    return DEFAULT_REGISTRY["games"]


# ------------------------------------------------------------------ app
class QDotLauncher:
    def __init__(self, page):
        self.page = page
        self.games = load_registry()
        self.tab = 0
        self.profile = self._load_profile()
        self.session = None  # (game_id, start_time)
        self.verify_results = None
        self.body = ft.Container(expand=True)
        self.nav = ft.Row(spacing=6)

    # ------------------------------------------------------ profile
    def _profile_path(self):
        return os.path.join(_storage_dir(), PROFILE_NAME)

    def _load_profile(self):
        base = {"launches": {}, "playtime": {}, "verified": False}
        try:
            with open(self._profile_path(), "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                for k in base:
                    if k in raw:
                        base[k] = raw[k]
        except Exception:
            pass
        return base

    def _save_profile(self):
        try:
            p = self._profile_path()
            with open(p + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.profile, f)
            os.replace(p + ".tmp", p)
        except Exception:
            pass

    def playtime(self, gid):
        return float(self.profile["playtime"].get(gid, 0))

    def _game(self, gid):
        for g in self.games:
            if g.get("id") == gid:
                return g
        return None

    def _featured(self):
        for g in self.games:
            if g.get("installed"):
                return g
        return self.games[0]

    # ------------------------------------------------------ shell
    def start(self):
        self.page.title = "QDot Launcher"
        self.page.bgcolor = BG
        self.page.padding = 0
        try:
            self.page.theme_mode = ft.ThemeMode.DARK
        except Exception:
            pass
        self.show_hub()

    def show_hub(self):
        self.page.clean()
        header = ft.Row([
            _icon_tile("SPORTS_ESPORTS", EM, 40),
            ft.Column([_t("QDOT LAUNCHER", 17, TXT, True), _t("by QDot Games", 10, DIM)], spacing=0, expand=True),
            _badge(f"v{LAUNCHER_VERSION}", CY),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10)
        shell = ft.Container(
            bgcolor=BG, expand=True, padding=12,
            content=ft.Column([header, self.body, self.nav], spacing=10, expand=True))
        try:
            root = ft.SafeArea(content=shell, expand=True)
        except Exception:
            root = shell
        self.page.add(root)
        self._set_tab(self.tab)

    def _nav_controls(self):
        defs = [("Hub", "HOME"), ("Library", "VIDEO_LIBRARY"), ("Updates", "NEW_RELEASES"),
                ("Profile", "PERSON")]
        out = []
        for i, (label, icon) in enumerate(defs):
            on = i == self.tab
            col = EM if on else DIM
            out.append(ft.Container(
                content=ft.Column([ft.Icon(_ic(icon), color=col, size=22), _t(label, 10, col, on)],
                                  spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                expand=True, padding=ft.Padding(left=4, top=9, right=4, bottom=9), ink=True,
                bgcolor=_a(EM, 0.10) if on else CARD, border_radius=14,
                border=_border(_a(EM, 0.5) if on else LINE),
                on_click=lambda e, idx=i: self._set_tab(idx)))
        return out

    def _set_tab(self, idx):
        self.tab = idx
        self.nav.controls = self._nav_controls()
        builders = [self._hub_tab, self._library_tab, self._updates_tab, self._profile_tab]
        try:
            self.body.content = builders[idx]()
        except Exception as ex:
            self.body.content = self._err_card("This tab failed to render", ex)
        _upd(self.nav)
        _upd(self.body)

    def _err_card(self, title, ex):
        return _card(ft.Column([
            ft.Row([ft.Icon(_ic("WARNING_AMBER"), color=AMB), _t(title, 14, AMB, True)]),
            _t(f"{type(ex).__name__}: {ex}", 11, DIM, selectable=True)], spacing=6), accent=AMB)

    def _scroll(self, controls):
        return ft.Column(controls, spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)

    # ------------------------------------------------------ launching
    def launch(self, gid):
        g = self._game(gid)
        if not g or not g.get("installed") or not g.get("entry_module"):
            return
        self.page.clean()
        view = None
        try:
            mod = importlib.import_module(g["entry_module"])
            fn = getattr(mod, g.get("entry_function") or "build_game_view")
            view = fn(self.page, on_exit=self.exit_game)
        except Exception as ex:
            view = ft.Container(expand=True, bgcolor=BG, padding=16, content=ft.Column([
                ft.Row([ft.Icon(_ic("WARNING_AMBER"), color=AMB, size=28),
                        _t(f"{g['title']} could not start", 16, AMB, True)], spacing=10),
                _t(f"{type(ex).__name__}: {ex}", 12, TXT, selectable=True),
                _t(traceback.format_exc()[-700:], 9, DIM, selectable=True),
                _btn("BACK TO LAUNCHER", "ARROW_BACK", EM, lambda e: self.exit_game()),
            ], spacing=10, scroll=ft.ScrollMode.AUTO))
        else:
            self.session = (gid, time.time())
            l = self.profile["launches"]
            l[gid] = int(l.get(gid, 0)) + 1
            self._save_profile()
        self.page.add(view)

    def exit_game(self):
        if self.session:
            gid, t0 = self.session
            pt = self.profile["playtime"]
            pt[gid] = float(pt.get(gid, 0)) + max(0.0, time.time() - t0)
            self.session = None
            self._save_profile()
        self.show_hub()

    # ------------------------------------------------------ HUB
    def _hub_tab(self):
        g = self._featured()
        acc = g.get("accent", EM)
        installed = bool(g.get("installed"))
        hero = _card(ft.Column([
            ft.Row([_badge("FEATURED", acc), _badge(g.get("version", ""), CY)], spacing=8),
            ft.Row([_icon_tile(g.get("icon", "SPORTS_ESPORTS"), acc, 64),
                    ft.Column([_t(g["title"], 24, TXT, True), _t(g.get("subtitle", ""), 12, DIM),
                               _t(g.get("genre", ""), 11, acc, True)], spacing=2, expand=True)],
                   spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([ft.Icon(_ic("TIMER"), color=DIM, size=16),
                    _t(f"Playtime  {_fmt_time(self.playtime(g.get('id')))}", 12, DIM),
                    ft.Container(expand=True),
                    _t(f"Launches  {int(self.profile['launches'].get(g.get('id'), 0))}", 12, DIM)],
                   spacing=6),
            _btn("PLAY", "PLAY_ARROW", acc, (lambda e, i=g.get("id"): self.launch(i)), expand=True)
            if installed else _btn(g.get("status_label", "NOT INSTALLED"), "LOCK", DIM, None, False, True),
        ], spacing=14), accent=acc, padding=18)

        slots = [x for x in self.games if not x.get("installed")]
        deck = ft.ResponsiveRow([self._slot_card(x, col=6) for x in slots], spacing=10, run_spacing=10)
        return self._scroll([
            hero,
            ft.Row([ft.Icon(_ic("WIDGETS"), color=CY, size=18), _t("EXPANSION DECK", 12, CY, True)], spacing=8),
            deck,
        ])

    def _slot_card(self, g, col=12):
        acc = g.get("accent", DIM)
        return ft.Container(
            col=col, bgcolor=CARD, border_radius=16, padding=14,
            border=_border(_a(acc, 0.35)),
            content=ft.Column([
                _icon_tile(g.get("icon", "ADD_BOX"), acc, 40),
                _t(g["title"], 14, TXT, True),
                _t(g.get("subtitle", ""), 10, DIM, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                _badge(g.get("status_label", "OPEN SLOT"), acc),
            ], spacing=6))

    # ------------------------------------------------------ LIBRARY
    def _library_tab(self):
        cards = []
        for g in self.games:
            acc = g.get("accent", EM)
            inst = bool(g.get("installed"))
            right = (_btn("LAUNCH", "PLAY_ARROW", acc, lambda e, i=g.get("id"): self.launch(i))
                     if inst else _badge(g.get("status_label", "OPEN SLOT"), acc))
            cards.append(_card(ft.Row([
                _icon_tile(g.get("icon", "SPORTS_ESPORTS"), acc, 48),
                ft.Column([_t(g["title"], 14, TXT, True),
                           _t(f"{g.get('genre', '')}  |  {g.get('version', '')}", 10, DIM),
                           _t(g.get("subtitle", ""), 10, DIM, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                          spacing=1, expand=True),
                right], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                accent=acc if inst else None))

        verify = _card(ft.Column([
            ft.Row([ft.Icon(_ic("FACT_CHECK"), color=CY, size=20), _t("Verify Game Files", 14, TXT, True)], spacing=8),
            _t("Scans installed games and checks every required file is present.", 11, DIM),
            _btn("RUN SCAN", "SEARCH", CY, lambda e: self._run_verify(), solid=False),
        ] + self._verify_rows(), spacing=10), accent=CY)
        return self._scroll(cards + [verify])

    def _verify_rows(self):
        if self.verify_results is None:
            return []
        rows = []
        for ok, label, detail in self.verify_results:
            col = EM if ok else RED
            rows.append(ft.Row([
                ft.Icon(_ic("CHECK_CIRCLE" if ok else "CANCEL"), color=col, size=18),
                ft.Column([_t(label, 12, TXT, True), _t(detail, 10, DIM)], spacing=0, expand=True)],
                spacing=8, vertical_alignment=ft.CrossAxisAlignment.START))
        return rows

    def _run_verify(self):
        res = []
        try:
            for g in self.games:
                if not g.get("installed"):
                    continue
                folder = _find(g.get("folder", "games"))
                res.append((os.path.isdir(folder), f"{g['title']} folder", g.get("folder", "")))
                for rel in g.get("required_files", []):
                    p = _find(rel)
                    if os.path.isfile(p):
                        res.append((True, os.path.basename(rel), f"{os.path.getsize(p):,} bytes"))
                    else:
                        res.append((False, os.path.basename(rel), f"missing: {rel}"))
                mod = g.get("entry_module")
                if mod:
                    try:
                        importlib.import_module(mod)
                        res.append((True, f"Bridge module {mod}", "imports cleanly"))
                    except Exception as ex:
                        res.append((False, f"Bridge module {mod}", f"{type(ex).__name__}: {ex}"))
                    try:
                        m = sys.modules.get(mod)
                        rep = m.get_engine_report() if m and hasattr(m, "get_engine_report") else None
                        if rep:
                            res.append((True, "Game engine", f"source: {rep.get('source')}, "
                                        f"{rep.get('companies', 0)} companies, "
                                        f"rich stub {'on' if rep.get('rich_stubbed') else 'off'}"))
                            for n in rep.get("notes", [])[:3]:
                                res.append((False, "Engine note", str(n)[:120]))
                    except Exception:
                        pass
            if not res:
                res.append((False, "No installed games", "Nothing to verify"))
            self.profile["verified"] = all(r[0] for r in res)
            self._save_profile()
        except Exception as ex:
            res = [(False, "Scan failed", f"{type(ex).__name__}: {ex}")]
        self.verify_results = res
        self._set_tab(1)

    # ------------------------------------------------------ UPDATES
    def _updates_tab(self):
        notes = [
            ("Launcher 1.0.0", "Latest", EM, [
                "Rebuilt from scratch as a multi-game console platform.",
                "Plug-and-play games through games_registry.json.",
                "Crash-proof game launching with safe error screens.",
                "Verify Game Files scanner added to the Library.",
            ]),
            ("QDotMarket v1.2", "Installed", CY, [
                "Android-safe engine loading with no rich dependency.",
                "Saves moved to app storage so Android permissions never block them.",
                "New four-tab game viewport with SEC courtroom.",
            ]),
        ]
        cards = []
        for title, tag, col, items in notes:
            cards.append(_card(ft.Column([
                ft.Row([_t(title, 14, TXT, True), _badge(tag, col)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
            ] + [ft.Row([ft.Icon(_ic("CHEVRON_RIGHT"), color=col, size=16), _t(i, 11, DIM, expand=True)],
                        spacing=4, vertical_alignment=ft.CrossAxisAlignment.START) for i in items],
                spacing=6), accent=col))
        road = [("Shadow Syndicate", "In development", CY, "Tactical heist and underground ops."),
                ("Expansion Slot #3", "Open", DIM, "Your next QDot Games title."),
                ("Cloud profiles", "Planned", AMB, "Sync playtime and trophies across devices.")]
        rrows = [ft.Row([ft.Icon(_ic("FLAG"), color=c, size=18),
                         ft.Column([_t(n, 12, TXT, True), _t(d, 10, DIM)], spacing=0, expand=True),
                         _badge(s, c)], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
                 for n, s, c, d in road]
        return self._scroll([ft.Row([ft.Icon(_ic("NEW_RELEASES"), color=EM, size=18),
                                     _t("PATCH NOTES", 12, EM, True)], spacing=8)] + cards + [
            ft.Row([ft.Icon(_ic("MAP"), color=CY, size=18), _t("ROADMAP", 12, CY, True)], spacing=8),
            _card(ft.Column(rrows, spacing=12))])

    # ------------------------------------------------------ PROFILE
    def _profile_tab(self):
        total = sum(float(v) for v in self.profile["playtime"].values())
        launches = sum(int(v) for v in self.profile["launches"].values())
        card = _card(ft.Row([
            _icon_tile("MILITARY_TECH", EM, 60),
            ft.Column([_t("LoyalWQ", 20, TXT, True), _t("Operator  |  QDot Games", 11, DIM),
                       ft.Row([_badge(f"{_fmt_time(total)} played", CY), _badge(f"{launches} launches", EM)],
                              spacing=6)], spacing=4, expand=True)],
            spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER), accent=EM, padding=18)

        trophies = [
            ("First Boot", "Open QDot Launcher", "POWER_SETTINGS_NEW", True),
            ("Operator Online", "Launch any game", "PLAY_CIRCLE", launches >= 1),
            ("Hour One", "Play for one hour", "HOURGLASS_BOTTOM", total >= 3600),
            ("Marathon", "Play for ten hours", "LOCAL_FIRE_DEPARTMENT", total >= 36000),
            ("File Inspector", "Pass a full file scan", "VERIFIED", bool(self.profile.get("verified"))),
            ("Multi-Game Ready", "Register three or more slots", "WIDGETS", len(self.games) >= 3),
        ]
        trows = []
        for name, desc, icon, got in trophies:
            col = EM if got else DIM
            trows.append(ft.Row([
                _icon_tile(icon, col, 38),
                ft.Column([_t(name, 12, TXT if got else DIM, True), _t(desc, 10, DIM)], spacing=0, expand=True),
                ft.Icon(_ic("CHECK_CIRCLE" if got else "LOCK"), color=col, size=18)],
                spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        return self._scroll([
            card,
            ft.Row([ft.Icon(_ic("EMOJI_EVENTS"), color=AMB, size=18), _t("PLATFORM TROPHIES", 12, AMB, True)],
                   spacing=8),
            _card(ft.Column(trows, spacing=10)),
            ft.Row([ft.Icon(_ic("MEMORY"), color=CY, size=18), _t("SYSTEM STATUS", 12, CY, True)], spacing=8),
            self._system_card(),
        ])

    def _system_card(self):
        try:
            import flet_version  # noqa: F401
        except Exception:
            pass
        try:
            fv = getattr(ft, "__version__", None) or getattr(ft, "version", None)
            fv = str(getattr(fv, "version", fv) or "unknown")
        except Exception:
            fv = "unknown"
        mach = platform.machine() or "unknown"
        arm = any(k in mach.lower() for k in ("arm", "aarch"))
        try:
            plat = str(self.page.platform).split(".")[-1].upper()
        except Exception:
            plat = sys.platform.upper()
        rows = [
            ("Device platform", plat, CY),
            ("CPU architecture", f"{mach}" + ("  (ARM64)" if arm and "64" in mach else ""), EM if arm else DIM),
            ("Python runtime", platform.python_version(), TXT),
            ("Flet", fv, TXT),
            ("Game storage", "App storage" if os.environ.get("FLET_APP_STORAGE_DATA") else "Temp (dev mode)",
             EM if os.environ.get("FLET_APP_STORAGE_DATA") else AMB),
            ("Registered slots", str(len(self.games)), TXT),
        ]
        return _card(ft.Column([ft.Row([_t(k, 12, DIM), _t(v, 12, c, True)],
                                       alignment=ft.MainAxisAlignment.SPACE_BETWEEN) for k, v, c in rows],
                               spacing=8), accent=CY)


def main(page: ft.Page):
    try:
        QDotLauncher(page).start()
    except Exception as ex:
        page.clean()
        page.bgcolor = BG
        page.add(ft.Container(padding=20, content=ft.Column([
            ft.Row([ft.Icon(_ic("WARNING_AMBER"), color=AMB, size=28),
                    _t("QDot Launcher recovered from an error", 16, AMB, True)], spacing=10),
            _t(f"{type(ex).__name__}: {ex}", 12, TXT, selectable=True),
            _t(traceback.format_exc()[-800:], 9, DIM, selectable=True)], spacing=10)))


if __name__ == "__main__":
    ft.run(main)


# --- QDOT_LAUNCHER_CINEMATIC_V2 ---
import asyncio as _qdot_asyncio
import inspect as _qdot_inspect
import math as _qdot_math
import flet as _qdot_ft


def _qdot_build_launcher_cinematic_overlay(on_skip):
    shockwave_ring = _qdot_ft.Container(
        width=26,
        height=26,
        bgcolor="transparent",
        border=_qdot_ft.Border.all(2, "#00E5FF"),
        border_radius=_qdot_ft.BorderRadius.all(200),
        scale=0.3,
        opacity=0.0,
        animate_scale=_qdot_ft.Animation(750, _qdot_ft.AnimationCurve.EASE_OUT),
        animate_opacity=_qdot_ft.Animation(750, _qdot_ft.AnimationCurve.EASE_OUT),
    )

    cyan_core = _qdot_ft.Container(
        width=18,
        height=18,
        bgcolor="#00E5FF",
        border_radius=_qdot_ft.BorderRadius.all(200),
        scale=0.1,
        opacity=0.0,
        shadow=_qdot_ft.BoxShadow(
            spread_radius=4,
            blur_radius=26,
            color="#00E5FF",
        ),
        animate_scale=_qdot_ft.Animation(420, _qdot_ft.AnimationCurve.EASE_OUT_BACK),
        animate_opacity=_qdot_ft.Animation(320, _qdot_ft.AnimationCurve.EASE_OUT),
    )

    emerald_ring = _qdot_ft.Container(
        width=92,
        height=92,
        bgcolor="transparent",
        border=_qdot_ft.Border.all(4, "#00FF88"),
        border_radius=_qdot_ft.BorderRadius.all(200),
        scale=1.65,
        opacity=0.0,
        shadow=_qdot_ft.BoxShadow(
            spread_radius=2,
            blur_radius=22,
            color="#00FF88",
        ),
        animate_scale=_qdot_ft.Animation(480, _qdot_ft.AnimationCurve.EASE_OUT_BACK),
        animate_opacity=_qdot_ft.Animation(340, _qdot_ft.AnimationCurve.EASE_OUT),
    )

    q_slash = _qdot_ft.Container(
        width=40,
        height=5,
        bgcolor="#00FF88",
        border_radius=_qdot_ft.BorderRadius.all(3),
        rotate=_qdot_ft.Rotate(angle=_qdot_math.radians(45)),
        offset=_qdot_ft.Offset(0.58, 0.58),
        scale=0.1,
        opacity=0.0,
        shadow=_qdot_ft.BoxShadow(
            spread_radius=1,
            blur_radius=14,
            color="#00FF88",
        ),
        animate_scale=_qdot_ft.Animation(380, _qdot_ft.AnimationCurve.EASE_OUT_BACK),
        animate_opacity=_qdot_ft.Animation(260, _qdot_ft.AnimationCurve.EASE_OUT),
    )

    emblem_stack = _qdot_ft.Stack(
        width=150,
        height=150,
        controls=[
            _qdot_ft.Container(width=150, height=150, alignment=_qdot_ft.Alignment(0, 0), content=shockwave_ring),
            _qdot_ft.Container(width=150, height=150, alignment=_qdot_ft.Alignment(0, 0), content=emerald_ring),
            _qdot_ft.Container(width=150, height=150, alignment=_qdot_ft.Alignment(0, 0), content=cyan_core),
            _qdot_ft.Container(width=150, height=150, alignment=_qdot_ft.Alignment(0, 0), content=q_slash),
        ],
    )

    brand_title = _qdot_ft.Text(
        "QDOT GAMES",
        size=28,
        weight=_qdot_ft.FontWeight.BOLD,
        color="#F1F5F9",
        style=_qdot_ft.TextStyle(letter_spacing=10),
        opacity=0.0,
        scale=0.92,
        animate_opacity=_qdot_ft.Animation(420, _qdot_ft.AnimationCurve.EASE_OUT),
        animate_scale=_qdot_ft.Animation(420, _qdot_ft.AnimationCurve.EASE_OUT),
    )

    brand_sub = _qdot_ft.Text(
        "INTERACTIVE ENTERTAINMENT",
        size=11,
        weight=_qdot_ft.FontWeight.W_600,
        color="#00E5FF",
        style=_qdot_ft.TextStyle(letter_spacing=4),
        opacity=0.0,
        animate_opacity=_qdot_ft.Animation(420, _qdot_ft.AnimationCurve.EASE_OUT),
    )

    telemetry_status = _qdot_ft.Text(
        "BOOTING QDOT CONSOLE OS...",
        size=11,
        weight=_qdot_ft.FontWeight.W_600,
        color="#94A3B8",
        style=_qdot_ft.TextStyle(letter_spacing=2),
        opacity=0.0,
        animate_opacity=_qdot_ft.Animation(200, _qdot_ft.AnimationCurve.EASE_OUT),
    )

    bar_fill = _qdot_ft.Container(
        width=0,
        height=4,
        bgcolor="#00FF88",
        border_radius=_qdot_ft.BorderRadius.all(2),
        shadow=_qdot_ft.BoxShadow(
            spread_radius=0,
            blur_radius=12,
            color="#00FF88",
        ),
        animate=_qdot_ft.Animation(420, _qdot_ft.AnimationCurve.EASE_OUT),
    )

    bar_track = _qdot_ft.Container(
        expand=True,
        height=4,
        bgcolor="#111827",
        border_radius=_qdot_ft.BorderRadius.all(2),
        alignment=_qdot_ft.Alignment(-1, 0),
        opacity=0.0,
        animate_opacity=_qdot_ft.Animation(240, _qdot_ft.AnimationCurve.EASE_OUT),
        content=bar_fill,
    )

    skip_hint = _qdot_ft.Text(
        "TAP TO SKIP",
        size=10,
        color="#475569",
        style=_qdot_ft.TextStyle(letter_spacing=2),
    )

    overlay = _qdot_ft.Container(
        expand=True,
        left=0,
        top=0,
        right=0,
        bottom=0,
        bgcolor="#04060A",
        padding=_qdot_ft.Padding.symmetric(horizontal=32, vertical=28),
        opacity=1.0,
        animate_opacity=_qdot_ft.Animation(260, _qdot_ft.AnimationCurve.EASE_OUT),
        on_click=on_skip,
        content=_qdot_ft.Column(
            expand=True,
            alignment=_qdot_ft.MainAxisAlignment.SPACE_BETWEEN,
            horizontal_alignment=_qdot_ft.CrossAxisAlignment.CENTER,
            controls=[
                _qdot_ft.Container(height=16),
                _qdot_ft.Column(
                    alignment=_qdot_ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=_qdot_ft.CrossAxisAlignment.CENTER,
                    spacing=20,
                    controls=[
                        emblem_stack,
                        _qdot_ft.Column(
                            horizontal_alignment=_qdot_ft.CrossAxisAlignment.CENTER,
                            spacing=8,
                            controls=[brand_title, brand_sub],
                        ),
                    ],
                ),
                _qdot_ft.Column(
                    horizontal_alignment=_qdot_ft.CrossAxisAlignment.CENTER,
                    spacing=10,
                    controls=[
                        telemetry_status,
                        _qdot_ft.Row(controls=[bar_track]),
                        skip_hint,
                    ],
                ),
            ],
        ),
    )

    return {
        "overlay": overlay,
        "shockwave_ring": shockwave_ring,
        "cyan_core": cyan_core,
        "emerald_ring": emerald_ring,
        "q_slash": q_slash,
        "brand_title": brand_title,
        "brand_sub": brand_sub,
        "telemetry_status": telemetry_status,
        "bar_track": bar_track,
        "bar_fill": bar_fill,
    }


def _qdot_mount_controls_into_container(page: _qdot_ft.Page, target_container: _qdot_ft.Container, stack: _qdot_ft.Stack):
    captured = [c for c in list(page.controls) if c is not stack]
    if captured:
        if len(captured) == 1:
            target_container.content = captured[0]
        else:
            target_container.content = _qdot_ft.Column(expand=True, controls=captured)
        page.controls.clear()
        page.controls.append(stack)


def _qdot_wrap_launcher_entry(orig_entry):
    def _wrapped_entry(page: _qdot_ft.Page, *args, **kwargs):
        state = {"skipped": False}
        main_content_container = _qdot_ft.Container(expand=True)
        stack_ref = {"stack": None}
        ui = {}

        def _finish_overlay():
            overlay = ui.get("overlay")
            if overlay is not None:
                overlay.visible = False
                stack = stack_ref.get("stack")
                if stack is not None and overlay in stack.controls:
                    stack.controls.remove(overlay)
                if overlay in page.overlay:
                    page.overlay.remove(overlay)
            try:
                page.update()
            except Exception:
                pass

        def _on_skip(_e):
            state["skipped"] = True
            _finish_overlay()

        ui.update(_qdot_build_launcher_cinematic_overlay(_on_skip))
        fullscreen_intro_overlay = ui["overlay"]
        stack = _qdot_ft.Stack(
            expand=True,
            controls=[main_content_container, fullscreen_intro_overlay],
        )
        stack_ref["stack"] = stack

        page.bgcolor = "#04060A"
        page.controls.clear()
        page.controls.append(stack)
        page.update()

        async def _run_boot_sequence():
            try:
                res = orig_entry(page, *args, **kwargs)
                if _qdot_inspect.isawaitable(res):
                    await res
                _qdot_mount_controls_into_container(page, main_content_container, stack)
                page.update()

                if state["skipped"]:
                    return

                # Stage 1 (0.0s - 1.0s): Pinpoint cyan core spark + expanding shockwave ring
                ui["cyan_core"].opacity = 1.0
                ui["cyan_core"].scale = 1.15
                ui["shockwave_ring"].opacity = 0.85
                ui["shockwave_ring"].scale = 4.6
                page.update()
                await _qdot_asyncio.sleep(0.55)
                if state["skipped"]:
                    return

                ui["shockwave_ring"].opacity = 0.0
                ui["cyan_core"].scale = 0.95
                page.update()
                await _qdot_asyncio.sleep(0.45)
                if state["skipped"]:
                    return

                # Stage 2 (1.0s - 2.4s): Emerald reactor ring + slash lock + QDOT GAMES reveal
                ui["cyan_core"].scale = 1.05
                ui["emerald_ring"].opacity = 1.0
                ui["emerald_ring"].scale = 1.0
                page.update()
                await _qdot_asyncio.sleep(0.35)
                if state["skipped"]:
                    return

                ui["q_slash"].opacity = 1.0
                ui["q_slash"].scale = 1.0
                page.update()
                await _qdot_asyncio.sleep(0.35)
                if state["skipped"]:
                    return

                ui["brand_title"].opacity = 1.0
                ui["brand_title"].scale = 1.0
                ui["brand_sub"].opacity = 1.0
                page.update()
                await _qdot_asyncio.sleep(0.70)
                if state["skipped"]:
                    return

                # Stage 3 (2.4s - 3.8s): Neon telemetry progress bar + status cycle
                bar_w = max(260, int((getattr(page, "width", None) or 360) - 64))
                ui["telemetry_status"].opacity = 1.0
                ui["bar_track"].opacity = 1.0
                ui["bar_fill"].width = int(bar_w * 0.34)
                page.update()
                await _qdot_asyncio.sleep(0.45)
                if state["skipped"]:
                    return

                ui["telemetry_status"].value = "VERIFYING CARTRIDGE REGISTRY..."
                ui["bar_fill"].width = int(bar_w * 0.76)
                page.update()
                await _qdot_asyncio.sleep(0.50)
                if state["skipped"]:
                    return

                ui["telemetry_status"].value = "SYSTEM READY"
                ui["telemetry_status"].color = "#00FF88"
                ui["bar_fill"].width = bar_w
                page.update()
                await _qdot_asyncio.sleep(0.25)
                if state["skipped"]:
                    return

                fullscreen_intro_overlay.opacity = 0.0
                page.update()
                await _qdot_asyncio.sleep(0.20)
            except Exception:
                pass
            finally:
                _finish_overlay()

        page.run_task(_run_boot_sequence)

    return _wrapped_entry

main = _qdot_wrap_launcher_entry(main)
