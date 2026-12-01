"""
qdot_launcher_app.py  -  QDot Launcher main console hub
QDot Games  |  Quantum Console OS v4.2

Run:   python qdot_launcher_app.py      (or: flet run qdot_launcher_app.py)
Needs: qdot_theme.py and qdot_game_bridge.py in the same folder.

Tabs: Command Hub | Game Library | Quant Architecture | Operator Profile | System Config
"""

import asyncio
import configparser
import json
import math
import random
import shutil
from datetime import datetime

import flet as ft

import qdot_game_bridge as G
import qdot_theme as T

# --------------------------------------------------------------------------- #
#  PATHS / CONSTANTS
# --------------------------------------------------------------------------- #
GAME_DIR = G.GAME_DIR
SAVE_PATH = G.SAVE_PATH
BACKUP_DIR = SAVE_PATH.parent / "backups"
INI_PATH = GAME_DIR / "config" / "engine_core.ini"
SETTINGS_PATH = G.BASE_DIR / "qdot_launcher_settings.json"

REQUIRED_FILES = [
    "engine/core/market_data.py",
    "engine/math/math_engine.py",
    "config/engine_core.ini",
]
SCAN_EXTS = (".pak", ".qdat", ".py", ".ini")

DEFAULT_INI = {
    "engine": {"tick_rate": "60", "simulation_seed": "0", "jump_intensity": "0.004", "risk_free_rate": "0.04"},
    "market": {"starting_cash": "10000", "margin_liq_threshold": "0.75", "max_leverage": "0.5"},
    "sec": {"base_case_chance": "0.004", "settle_multiplier": "0.4", "loss_multiplier": "1.5", "enabled": "true"},
}
DEFAULT_SETTINGS = {"reduced_glow": False, "show_boot": True}

RANKS = [(20_000, "ROOKIE TRADER"), (100_000, "FLOOR TRADER"), (1_000_000, "QUANT ANALYST"),
         (10_000_000, "MARKET MAKER"), (float("inf"), "WHALE")]

_ORIG_GLOW = T.glow


# --------------------------------------------------------------------------- #
#  DATA HELPERS
# --------------------------------------------------------------------------- #
def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    s.update(read_json(SETTINGS_PATH, {}) or {})
    return s


def store_settings(s: dict) -> None:
    try:
        SETTINGS_PATH.write_text(json.dumps(s, indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def apply_perf(s: dict) -> None:
    T.glow = (lambda *a, **k: None) if s.get("reduced_glow") else _ORIG_GLOW


def save_snapshot():
    """Parsed save + derived telemetry, or None."""
    st = read_json(SAVE_PATH)
    if not isinstance(st, dict):
        return None
    prices = st.get("prices", {})
    holdings = st.get("holdings", {})
    hv = sum(h.get("qty", 0) * prices.get(t, 0) for t, h in holdings.items())
    cash, debt = float(st.get("cash", 0)), float(st.get("debt", 0))
    try:
        mtime = datetime.fromtimestamp(SAVE_PATH.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    except OSError:
        mtime = "unknown"
    return {
        "day": st.get("day", 1), "cash": cash, "debt": debt, "holdings_value": hv,
        "net_worth": cash + hv - debt, "positions": len(holdings),
        "tier": int(st.get("lawyer_tier", 0)), "case": bool(st.get("sec_case")), "mtime": mtime,
    }


def rank_for(nw: float) -> str:
    for limit, name in RANKS:
        if nw < limit:
            return name
    return RANKS[-1][1]


def spark(values, color, height=54) -> ft.Row:
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    return ft.Row(
        [ft.Container(expand=True, height=6 + (v - lo) / span * (height - 6),
                      bgcolor=T.alpha(color, 0.85), border_radius=T.radius_top(2)) for v in values],
        spacing=2, height=height, vertical_alignment=ft.CrossAxisAlignment.END,
    )


def gbm_path(seed, n=28, mu=0.1, sigma=0.5, jumps=False):
    rng = random.Random(seed)
    p, out = 100.0, []
    for _ in range(n):
        p *= math.exp((mu - 0.5 * sigma ** 2) / 20 + sigma * math.sqrt(1 / 20) * rng.gauss(0, 1))
        if jumps and rng.random() < 0.12:
            p *= 1 + rng.choice((-1, 1)) * rng.uniform(0.12, 0.25)
        out.append(p)
    return out


# --------------------------------------------------------------------------- #
#  LAUNCHER
# --------------------------------------------------------------------------- #
class QDotLauncher:
    NAV = [
        ("HUB", ft.Icons.DASHBOARD),
        ("LIBRARY", ft.Icons.VIDEOGAME_ASSET),
        ("QUANT", ft.Icons.FUNCTIONS),
        ("PROFILE", ft.Icons.PERSON),
        ("SYSTEM", ft.Icons.TUNE),
    ]

    def __init__(self, page: ft.Page):
        self.page = page
        self.tab = 0
        self.note = None
        self.settings = load_settings()
        apply_perf(self.settings)
        self.scan = None            # last scan result
        self.scan_bar = None
        self.scan_status = None
        self.ini_fields = {}
        self._dlg = None

        self.content = ft.Container(expand=True, padding=T.pad(12, 8, 12, 0))
        self.nav = ft.Container()
        self.shell = ft.SafeArea(
            content=ft.Container(
                content=ft.Column([self._header(), self.content, self.nav], spacing=0, expand=True),
                expand=True, bgcolor=T.BG_VOID),
            expand=True,
        )
        self.render()

    # ------------------------------------------------------------------ #
    def _header(self) -> ft.Control:
        return ft.Container(
            content=ft.Row(
                [
                    ft.Row(
                        [T.icon_badge(ft.Icons.HEXAGON_OUTLINED, T.ACCENT_PRIMARY, 40),
                         ft.Column([T.title("QDOT LAUNCHER", 16),
                                    T.label(T.OS_NAME, T.ACCENT_SECONDARY, 9)], spacing=0, tight=True)],
                        spacing=10),
                    T.badge("ONLINE", T.ACCENT_PRIMARY, ft.Icons.CIRCLE),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=T.pad(14, 10, 14, 6),
        )

    def _nav_bar(self) -> ft.Control:
        items = []
        for i, (name, icon) in enumerate(self.NAV):
            active = i == self.tab
            c = T.ACCENT_PRIMARY if active else T.TEXT_MUTED
            items.append(
                ft.Container(
                    content=ft.Column(
                        [ft.Icon(icon, color=c, size=22),
                         T.txt(name, 9, c, ft.FontWeight.W_700, ls=1.2),
                         ft.Container(height=3, width=22 if active else 0, bgcolor=T.ACCENT_PRIMARY,
                                      border_radius=T.radius(2), shadow=T.glow(T.ACCENT_PRIMARY, 0.7, 8))],
                        spacing=3, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    expand=True, padding=T.pad_sym(0, 8), ink=True,
                    on_click=lambda e, i=i: self.goto(i),
                )
            )
        return ft.Container(
            content=ft.Row(items, spacing=0),
            bgcolor=T.BG_SURFACE,
            border=ft.Border(top=ft.BorderSide(1, T.alpha(T.ACCENT_PRIMARY, 0.25))),
        )

    def goto(self, i: int):
        self.tab = i
        self.note = None
        self.render()

    def render(self):
        views = [self.tab_hub, self.tab_library, self.tab_quant, self.tab_profile, self.tab_system]
        self.nav.content = self._nav_bar()
        self.content.content = views[self.tab]()
        self.page.update()

    def _scroll(self, controls):
        banner = []
        if self.note:
            m, c, ic = self.note
            banner = [T.alert_banner(m, c, ic)]
        return ft.Column(banner + controls, scroll=ft.ScrollMode.AUTO, expand=True, spacing=12)

    def _set_note(self, msg, color=T.ACCENT_SECONDARY, icon=ft.Icons.INFO_OUTLINE):
        self.note = (msg, color, icon)

    # ------------------------------------------------------------------ #
    #  launch / return
    # ------------------------------------------------------------------ #
    def launch_engine(self, e=None):
        self.page.controls.clear()
        self.page.add(G.build_game_view(self.page, on_exit=self.show_launcher))
        self.page.update()

    def show_launcher(self):
        self.page.controls.clear()
        self.page.add(self.shell)
        self.render()

    # ------------------------------------------------------------------ #
    #  TAB 1: COMMAND HUB
    # ------------------------------------------------------------------ #
    def tab_hub(self) -> ft.Control:
        snap = save_snapshot()
        hero = ft.Container(
            content=ft.Column(
                [
                    ft.Row([T.badge("FEATURED", T.WARNING, ft.Icons.BOLT, filled=True),
                            T.badge("INSTALLED", T.ACCENT_PRIMARY, ft.Icons.CHECK_CIRCLE)], spacing=8),
                    ft.Row(
                        [ft.Column([T.txt("QDOTMARKET", 30, T.TEXT_PRIMARY, ft.FontWeight.W_900, ls=3),
                                    T.txt("QUANT EXCHANGE", 13, T.ACCENT_SECONDARY, ft.FontWeight.W_700, ls=4)],
                                   spacing=2, expand=True),
                         T.icon_badge(ft.Icons.CANDLESTICK_CHART, T.ACCENT_SECONDARY, 64)],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    T.txt("Trade 115+ parody equities under real stochastic dynamics. Survive margin calls, "
                          "outlast the SEC, build an empire.", 12, T.TEXT_MUTED),
                    T.neon_button("LAUNCH ENGINE", ft.Icons.PLAY_ARROW, T.ACCENT_PRIMARY, self.launch_engine,
                                  filled=True, height=50),
                ],
                spacing=12),
            padding=T.pad_all(18),
            border_radius=T.radius(18),
            border=T.border_all(1, T.alpha(T.ACCENT_SECONDARY, 0.7)),
            gradient=ft.LinearGradient(begin=ft.Alignment(-1, -1), end=ft.Alignment(1, 1),
                                       colors=[T.alpha(T.ACCENT_SECONDARY, 0.20), T.BG_ELEVATED,
                                               T.alpha(T.ACCENT_PRIMARY, 0.14)]),
            shadow=T.glow(T.ACCENT_SECONDARY, 0.30, 26),
        )

        if snap:
            nw_c = T.ACCENT_PRIMARY if snap["net_worth"] >= G.START_CASH else T.WARNING
            tiles = ft.Row(
                [T.stat_tile(ft.Icons.CALENDAR_TODAY, "Day", str(snap["day"]), T.ACCENT_SECONDARY, width=160),
                 T.stat_tile(ft.Icons.ACCOUNT_BALANCE, "Net Worth", G.money(snap["net_worth"]), nw_c, width=160),
                 T.stat_tile(ft.Icons.PAYMENTS, "Cash", G.money(snap["cash"]), T.ACCENT_PRIMARY, width=160),
                 T.stat_tile(ft.Icons.MONEY_OFF, "Debt", G.money(snap["debt"]),
                             T.DANGER if snap["debt"] > 0 else T.TEXT_MUTED, width=160)],
                wrap=True, spacing=8, run_spacing=8)
            save_card = T.cyber_card(
                ft.Column(
                    [T.section_header("Active Save Snapshot", ft.Icons.SAVE, T.ACCENT_PRIMARY),
                     ft.Row([T.txt(f"{snap['positions']} open position(s)", 12, T.TEXT_PRIMARY, expand=True),
                             T.badge(f"Lawyer T{snap['tier']}", T.WARNING, ft.Icons.GAVEL)]),
                     T.txt(f"Last written {snap['mtime']}", 11, T.TEXT_MUTED)]
                    + ([T.alert_banner("SEC case pending. Resolve it in-game.", T.DANGER,
                                       ft.Icons.WARNING_AMBER_ROUNDED)] if snap["case"] else []),
                    spacing=10),
                T.ACCENT_PRIMARY)
        else:
            tiles = T.cyber_card(
                ft.Row([ft.Icon(ft.Icons.INFO_OUTLINE, color=T.ACCENT_SECONDARY, size=22),
                        T.txt("No save found. Launch the engine to start a new run.", 12, T.TEXT_MUTED, expand=True)],
                       spacing=10), T.ACCENT_SECONDARY)
            save_card = ft.Container()

        sys_ok = all((GAME_DIR / r).exists() for r in REQUIRED_FILES)
        status = T.cyber_card(
            ft.Row([T.icon_badge(ft.Icons.VERIFIED if sys_ok else ft.Icons.WARNING_AMBER_ROUNDED,
                                 T.ACCENT_PRIMARY if sys_ok else T.DANGER, 36),
                    ft.Column([T.label("Engine status"),
                               T.txt("All core files present" if sys_ok else "Core files missing. Open Library to scan.",
                                     12, T.TEXT_PRIMARY, ft.FontWeight.W_600)], spacing=2, expand=True)],
                   spacing=10),
            T.ACCENT_PRIMARY if sys_ok else T.DANGER, glow_on=False)

        return self._scroll([hero, T.section_header("Live Telemetry", ft.Icons.SPEED, T.ACCENT_SECONDARY),
                             tiles, save_card, status])

    # ------------------------------------------------------------------ #
    #  TAB 2: GAME LIBRARY
    # ------------------------------------------------------------------ #
    def tab_library(self) -> ft.Control:
        sc = self.scan
        frac = (sc["found"] / sc["total"]) if sc else 0.0
        color = T.ACCENT_PRIMARY if sc and frac >= 1 else (T.WARNING if sc and frac > 0 else T.TEXT_MUTED)
        if sc and frac < 1:
            color = T.DANGER if frac == 0 else T.WARNING
        self.scan_bar = ft.ProgressBar(value=frac, color=color, bgcolor=T.alpha(color, 0.12), bar_height=10)
        status_text = ("Not scanned yet" if not sc else
                       (f"INTEGRITY OK: {sc['found']}/{sc['total']} core files"
                        if frac >= 1 else f"MISSING: {', '.join(sc['missing'])}"))
        self.scan_status = T.txt(status_text, 11, color if sc else T.TEXT_MUTED, ft.FontWeight.W_600)

        counts = []
        if sc:
            counts = [T.badge(f"{ext} x{n}", T.ACCENT_SECONDARY) for ext, n in sorted(sc["ext"].items())]

        market = T.cyber_card(
            ft.Column(
                [
                    ft.Row([T.icon_badge(ft.Icons.CANDLESTICK_CHART, T.ACCENT_PRIMARY, 46),
                            ft.Column([T.txt("QDotMarket: Quant Exchange", 15, T.TEXT_PRIMARY, ft.FontWeight.W_800),
                                       T.txt("games/QDotMarket", 11, T.TEXT_MUTED)], spacing=2, expand=True),
                            T.badge("INSTALLED", T.ACCENT_PRIMARY, ft.Icons.CHECK_CIRCLE)],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    T.section_header("Package Integrity", ft.Icons.RADAR, T.ACCENT_SECONDARY),
                    self.scan_bar,
                    self.scan_status,
                    ft.Row(counts, wrap=True, spacing=6, run_spacing=6),
                    ft.Row(
                        [T.neon_button("SCAN FILES", ft.Icons.RADAR, T.ACCENT_SECONDARY, self._run_scan, expand=True),
                         T.neon_button("LAUNCH", ft.Icons.PLAY_ARROW, T.ACCENT_PRIMARY, self.launch_engine,
                                       filled=True, expand=True)],
                        spacing=10),
                ],
                spacing=12),
            T.ACCENT_PRIMARY)

        slot = ft.Container(
            content=ft.Column(
                [
                    ft.Row([T.icon_badge(ft.Icons.LOCK, T.TEXT_DIM, 46),
                            ft.Column([T.txt("Shadow Syndicate", 15, T.TEXT_MUTED, ft.FontWeight.W_800),
                                       T.txt("Expansion slot", 11, T.TEXT_DIM)], spacing=2, expand=True),
                            T.badge("COMING SOON", T.TEXT_DIM, ft.Icons.SCHEDULE)],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    T.txt("Underground trading syndicate expansion. Package not installed.", 12, T.TEXT_DIM),
                    T.neon_button("NOT AVAILABLE", ft.Icons.LOCK, T.TEXT_DIM, disabled=True),
                ],
                spacing=12),
            padding=T.pad_all(16), border_radius=T.radius(14),
            border=T.border_all(1, T.alpha(T.TEXT_DIM, 0.6)), bgcolor=T.alpha(T.BG_ELEVATED, 0.5))

        grid = ft.ResponsiveRow(
            [ft.Container(market, col={"xs": 12, "md": 6}), ft.Container(slot, col={"xs": 12, "md": 6})],
            run_spacing=12)
        return self._scroll([T.section_header("Installed Packages", ft.Icons.VIDEOGAME_ASSET, T.ACCENT_SECONDARY), grid])

    async def _run_scan(self, e):
        files = []
        if GAME_DIR.exists():
            files = [p for p in GAME_DIR.rglob("*") if p.is_file() and p.suffix.lower() in SCAN_EXTS]
        ext = {}
        n = max(1, len(files))
        self.scan_status.value = "SCANNING..."
        self.scan_status.color = T.ACCENT_SECONDARY
        self.scan_bar.color = T.ACCENT_SECONDARY
        for i, p in enumerate(files):
            ext[p.suffix.lower()] = ext.get(p.suffix.lower(), 0) + 1
            if i % 3 == 0 or i == len(files) - 1:
                self.scan_bar.value = (i + 1) / n
                self.scan_status.value = f"SCANNING  {p.name}"
                self.page.update()
                await asyncio.sleep(0.02)
        missing = [r for r in REQUIRED_FILES if not (GAME_DIR / r).exists()]
        self.scan = {"found": len(REQUIRED_FILES) - len(missing), "total": len(REQUIRED_FILES),
                     "missing": missing, "ext": ext}
        self.render()

    # ------------------------------------------------------------------ #
    #  TAB 3: QUANT ARCHITECTURE
    # ------------------------------------------------------------------ #
    def _arch_card(self, icon, name, color, formula, body, visual, steps) -> ft.Container:
        chips = []
        for i, s in enumerate(steps):
            if i:
                chips.append(ft.Icon(ft.Icons.CHEVRON_RIGHT, color=T.TEXT_DIM, size=16))
            chips.append(T.badge(s, color))
        return T.cyber_card(
            ft.Column(
                [
                    ft.Row([T.icon_badge(icon, color, 42), T.txt(name, 15, T.TEXT_PRIMARY, ft.FontWeight.W_800, expand=True)],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Container(content=T.txt(formula, 12, color, ft.FontWeight.W_600), padding=T.pad_all(10),
                                 bgcolor=T.alpha(color, 0.07), border_radius=T.radius(8),
                                 border=T.border_all(1, T.alpha(color, 0.3))),
                    T.txt(body, 12, T.TEXT_MUTED),
                    visual,
                    ft.Row(chips, wrap=True, spacing=4, run_spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ],
                spacing=12),
            color)

    def tab_quant(self) -> ft.Control:
        gbm = self._arch_card(
            ft.Icons.SHOW_CHART, "Geometric Brownian Motion", T.ACCENT_PRIMARY,
            "S(t+dt) = S(t) * exp((\u03bc - \u03c3\u00b2/2) dt + \u03c3 \u221adt * Z),   Z ~ N(0,1)",
            "Every stock drifts at its expected return \u03bc while volatility \u03c3 scales a random shock each "
            "step. Prices stay positive and compound multiplicatively.",
            spark(gbm_path(7), T.ACCENT_PRIMARY),
            ["Draw Z", "Apply drift", "Scale by \u03c3", "New price"])
        jump = self._arch_card(
            ft.Icons.BOLT, "Jump-Diffusion", T.WARNING,
            "dS/S = (\u03bc - \u03bb\u03ba) dt + \u03c3 dW + (J - 1) dN,   N ~ Poisson(\u03bb)",
            "Rare news shocks layer sudden gaps on top of the smooth GBM path: earnings busts, buyouts, "
            "scandals. Jump frequency is \u03bb, jump size is J.",
            spark(gbm_path(21, jumps=True, sigma=0.35), T.WARNING),
            ["GBM step", "Roll for jump", "Apply gap", "Close"])
        tiers = ft.Column(
            [ft.Row([T.txt(f"T{i}  {n}", 11, T.TEXT_MUTED, expand=True),
                     T.txt(f"{(0.25 + 0.12 * i) * 100:.0f}%", 11, T.DANGER, ft.FontWeight.W_800)])
             for i, n in enumerate(G.LAWYER_TIERS)] +
            [T.segmented_gauge(0.25 + 0.12 * 2, segments=10, color=T.DANGER)], spacing=6)
        lit = self._arch_card(
            ft.Icons.GAVEL, "Litigation Probability", T.DANGER,
            "P(win) = clamp(0.25 + 0.12 * tier, 0.05, 0.95)",
            "SEC cases open with small daily odds that scale with your holdings. Better counsel raises "
            "win probability. Settling costs 40% of the fine, losing costs 150%. "
            "(Values shown are the bridge defaults; your math_engine can override them.)",
            tiers, ["Case opens", "Pick plea", "Roll vs P(win)", "Verdict"])
        return self._scroll([T.section_header("Quant Architecture", ft.Icons.FUNCTIONS, T.ACCENT_SECONDARY),
                             ft.ResponsiveRow([ft.Container(gbm, col={"xs": 12, "md": 4}),
                                               ft.Container(jump, col={"xs": 12, "md": 4}),
                                               ft.Container(lit, col={"xs": 12, "md": 4})], run_spacing=12)])

    # ------------------------------------------------------------------ #
    #  TAB 4: OPERATOR PROFILE
    # ------------------------------------------------------------------ #
    def _backups(self):
        if not BACKUP_DIR.exists():
            return []
        return sorted(BACKUP_DIR.glob("qdot_market_save_*.json"), reverse=True)

    def tab_profile(self) -> ft.Control:
        snap = save_snapshot()
        backups = self._backups()
        if snap:
            rank = rank_for(snap["net_worth"])
            head = T.cyber_card(
                ft.Row([T.icon_badge(ft.Icons.MILITARY_TECH, T.WARNING, 56),
                        ft.Column([T.label("Operator rank"),
                                   T.txt(rank, 18, T.TEXT_PRIMARY, ft.FontWeight.W_900, ls=1.5),
                                   T.txt(f"Net worth {G.money(snap['net_worth'])}", 12, T.ACCENT_PRIMARY,
                                         ft.FontWeight.W_700)], spacing=2, expand=True)],
                       spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                T.WARNING)
            stats = ft.Row(
                [T.stat_tile(ft.Icons.CALENDAR_TODAY, "Day", str(snap["day"]), T.ACCENT_SECONDARY, width=160),
                 T.stat_tile(ft.Icons.PAYMENTS, "Cash", G.money(snap["cash"]), T.ACCENT_PRIMARY, width=160),
                 T.stat_tile(ft.Icons.INSIGHTS, "Holdings", G.money(snap["holdings_value"]), T.ACCENT_SECONDARY, width=160),
                 T.stat_tile(ft.Icons.MONEY_OFF, "Debt", G.money(snap["debt"]),
                             T.DANGER if snap["debt"] > 0 else T.TEXT_MUTED, width=160),
                 T.stat_tile(ft.Icons.INVENTORY_2, "Positions", str(snap["positions"]), T.ACCENT_PRIMARY, width=160),
                 T.stat_tile(ft.Icons.GAVEL, "Lawyer Tier", G.LAWYER_TIERS[min(snap["tier"], 4)], T.WARNING, width=160)],
                wrap=True, spacing=8, run_spacing=8)
        else:
            head = T.cyber_card(
                ft.Row([ft.Icon(ft.Icons.PERSON, color=T.TEXT_MUTED, size=28),
                        T.txt("No save data yet. Play a session to build your operator profile.", 12,
                              T.TEXT_MUTED, expand=True)], spacing=10), T.TEXT_MUTED, glow_on=False)
            stats = ft.Container()

        latest = backups[0].name if backups else "none"
        controls = T.cyber_card(
            ft.Column(
                [T.section_header("Save Controls", ft.Icons.STORAGE, T.ACCENT_SECONDARY),
                 T.txt(f"Backups stored: {len(backups)}   |   latest: {latest}", 11, T.TEXT_MUTED),
                 ft.Row([T.neon_button("BACKUP", ft.Icons.BACKUP, T.ACCENT_PRIMARY, self._backup,
                                       expand=True, disabled=snap is None),
                         T.neon_button("RESTORE", ft.Icons.RESTORE, T.ACCENT_SECONDARY, self._restore,
                                       expand=True, disabled=not backups)], spacing=10),
                 T.neon_button("RESET SAVE", ft.Icons.DELETE_FOREVER, T.DANGER, self._confirm_reset,
                               disabled=snap is None)],
                spacing=12),
            T.ACCENT_SECONDARY)
        return self._scroll([head, stats, controls])

    def _backup(self, e=None):
        try:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            dest = BACKUP_DIR / f"qdot_market_save_{datetime.now():%Y%m%d_%H%M%S}.json"
            shutil.copy2(SAVE_PATH, dest)
            self._set_note(f"Backup written: {dest.name}", T.ACCENT_PRIMARY, ft.Icons.CHECK_CIRCLE)
        except Exception as ex:  # noqa: BLE001
            self._set_note(f"Backup failed: {type(ex).__name__}", T.DANGER, ft.Icons.ERROR_OUTLINE)
        self.render()

    def _restore(self, e=None):
        b = self._backups()
        if not b:
            return
        try:
            shutil.copy2(b[0], SAVE_PATH)
            self._set_note(f"Restored from {b[0].name}", T.ACCENT_PRIMARY, ft.Icons.RESTORE)
        except Exception as ex:  # noqa: BLE001
            self._set_note(f"Restore failed: {type(ex).__name__}", T.DANGER, ft.Icons.ERROR_OUTLINE)
        self.render()

    def _confirm_reset(self, e=None):
        dlg = ft.AlertDialog(
            modal=True, bgcolor=T.BG_SURFACE, shape=ft.RoundedRectangleBorder(radius=16),
            title=ft.Row([ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=T.DANGER), T.title("RESET SAVE?", 16, T.DANGER)],
                         spacing=8),
            content=ft.Container(width=280, content=T.txt(
                "This deletes the current QDotMarket save. A backup is kept if you made one. This cannot be undone.",
                12, T.TEXT_MUTED)),
            actions=[T.neon_button("CANCEL", ft.Icons.CLOSE, T.TEXT_MUTED, lambda e: self._close_dialog()),
                     T.neon_button("RESET", ft.Icons.DELETE_FOREVER, T.DANGER, self._do_reset, filled=True)],
            actions_alignment=ft.MainAxisAlignment.END)
        self._dlg = dlg
        self.page.overlay.append(dlg)
        dlg.open = True
        self.page.update()

    def _do_reset(self, e=None):
        self._close_dialog()
        try:
            SAVE_PATH.unlink(missing_ok=True)
            self._set_note("Save deleted. A fresh run starts on next launch.", T.WARNING, ft.Icons.DELETE_FOREVER)
        except Exception as ex:  # noqa: BLE001
            self._set_note(f"Reset failed: {type(ex).__name__}", T.DANGER, ft.Icons.ERROR_OUTLINE)
        self.render()

    def _close_dialog(self):
        if self._dlg is not None:
            self._dlg.open = False
            self.page.update()
            try:
                self.page.overlay.remove(self._dlg)
            except ValueError:
                pass
            self._dlg = None

    # ------------------------------------------------------------------ #
    #  TAB 5: SYSTEM CONFIG
    # ------------------------------------------------------------------ #
    def _read_ini(self):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        if INI_PATH.exists():
            try:
                cp.read(INI_PATH, encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
        return cp

    def tab_system(self) -> ft.Control:
        # --- performance toggles
        def toggle(key):
            def handler(e):
                self.settings[key] = bool(e.control.value)
                store_settings(self.settings)
                apply_perf(self.settings)
                self.render()
            return handler

        def switch_row(key, name, desc):
            return ft.Row(
                [ft.Column([T.txt(name, 13, T.TEXT_PRIMARY, ft.FontWeight.W_700), T.txt(desc, 11, T.TEXT_MUTED)],
                           spacing=2, expand=True),
                 ft.Switch(value=self.settings[key], active_color=T.ACCENT_PRIMARY, on_change=toggle(key))],
                vertical_alignment=ft.CrossAxisAlignment.CENTER)

        perf = T.cyber_card(
            ft.Column(
                [T.section_header("UI Performance", ft.Icons.SPEED, T.ACCENT_SECONDARY),
                 switch_row("reduced_glow", "Reduced glow effects", "Removes neon shadows for smoother scrolling on low-end devices."),
                 switch_row("show_boot", "Show boot sequence", "Play the 2 second studio splash at startup.")],
                spacing=12),
            T.ACCENT_SECONDARY)

        # --- ini editor
        cp = self._read_ini()
        using_default = not INI_PATH.exists() or not cp.sections()
        data = {s: dict(cp.items(s)) for s in cp.sections()} if not using_default else DEFAULT_INI
        self.ini_fields = {}
        cards = []
        for section, kv in data.items():
            rows = []
            for k, v in kv.items():
                if str(v).strip().lower() in ("true", "false"):
                    ctl = ft.Switch(value=str(v).strip().lower() == "true", active_color=T.ACCENT_PRIMARY)
                    rows.append(ft.Row([T.txt(k, 12, T.TEXT_PRIMARY, ft.FontWeight.W_600, expand=True), ctl],
                                       vertical_alignment=ft.CrossAxisAlignment.CENTER))
                else:
                    ctl = ft.TextField(value=str(v), label=k, bgcolor=T.BG_ELEVATED, border_color=T.BORDER_SUBTLE,
                                       focused_border_color=T.ACCENT_PRIMARY, color=T.TEXT_PRIMARY,
                                       border_radius=10, text_size=13, content_padding=T.pad_sym(12, 8))
                    rows.append(ctl)
                self.ini_fields[(section, k)] = ctl
            cards.append(T.cyber_card(
                ft.Column([T.section_header(f"[{section}]", ft.Icons.MEMORY, T.ACCENT_PRIMARY)] + rows, spacing=10),
                T.ACCENT_PRIMARY, glow_on=False))

        banner = []
        if using_default:
            banner = [T.alert_banner("engine_core.ini not found. Showing defaults; SAVE will create it.",
                                     T.WARNING, ft.Icons.INFO_OUTLINE)]
        editor = ft.Column(
            [T.section_header("engine_core.ini", ft.Icons.TUNE, T.ACCENT_PRIMARY)] + banner + cards +
            [T.txt("Saving rewrites the file; inline comments are not preserved.", 10, T.TEXT_DIM),
             ft.Row([T.neon_button("SAVE CONFIG", ft.Icons.SAVE, T.ACCENT_PRIMARY, self._save_ini, filled=True, expand=True),
                     T.neon_button("RELOAD", ft.Icons.RESTORE, T.ACCENT_SECONDARY, lambda e: self.render(), expand=True)],
                    spacing=10)],
            spacing=12)
        return self._scroll([perf, editor])

    def _save_ini(self, e=None):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        for (section, key), ctl in self.ini_fields.items():
            if not cp.has_section(section):
                cp.add_section(section)
            if isinstance(ctl, ft.Switch):
                cp.set(section, key, "true" if ctl.value else "false")
            else:
                cp.set(section, key, (ctl.value or "").strip())
        try:
            INI_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(INI_PATH, "w", encoding="utf-8") as f:
                cp.write(f)
            self._set_note("Configuration saved to engine_core.ini.", T.ACCENT_PRIMARY, ft.Icons.CHECK_CIRCLE)
        except Exception as ex:  # noqa: BLE001
            self._set_note(f"Save failed: {type(ex).__name__}", T.DANGER, ft.Icons.ERROR_OUTLINE)
        self.render()


# --------------------------------------------------------------------------- #
#  ENTRY POINT
# --------------------------------------------------------------------------- #
async def main(page: ft.Page):
    T.apply_console_theme(page, "QDot Launcher")
    settings = load_settings()
    if settings.get("show_boot", True):
        await T.play_studio_boot(page)
    launcher = QDotLauncher(page)
    page.controls.clear()
    page.add(launcher.shell)
    page.update()


if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8550)
