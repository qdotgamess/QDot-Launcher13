import asyncio
import json
import os
import sys
import tempfile
import types
from typing import Any, Callable, Dict, List, Optional

import flet as ft


# ==============================================================================
# FLET 1.1.4 UNIVERSAL COMPATIBILITY SHIELD
# ==============================================================================
def _apply_flet_compat_shield() -> None:
    if hasattr(ft, "Button"):
        for legacy_btn in ("ElevatedButton", "FilledButton", "OutlinedButton", "TextButton"):
            if not hasattr(ft, legacy_btn):
                setattr(ft, legacy_btn, ft.Button)

    if not hasattr(ft, "border") and hasattr(ft, "Border"):
        ft.border = ft.Border
    if not hasattr(ft, "alignment") and hasattr(ft, "Alignment"):
        ft.alignment = ft.Alignment
    if not hasattr(ft, "padding") and hasattr(ft, "Padding"):
        ft.padding = ft.Padding
    if not hasattr(ft, "margin") and hasattr(ft, "Margin"):
        ft.margin = ft.Margin

    if not hasattr(ft.Page, "open"):
        def _page_open(self: ft.Page, ctrl: Any) -> None:
            if hasattr(self, "show_dialog"):
                self.show_dialog(ctrl)
            else:
                setattr(self, "dialog", ctrl)
                ctrl.open = True
                self.update()

        ft.Page.open = _page_open  # type: ignore[attr-defined]

    if not hasattr(ft.Page, "close"):
        def _page_close(self: ft.Page, ctrl: Any = None) -> None:
            if hasattr(self, "pop_dialog"):
                self.pop_dialog()
            elif ctrl is not None:
                ctrl.open = False
                self.update()

        ft.Page.close = _page_close  # type: ignore[attr-defined]


_apply_flet_compat_shield()


class _DummyPicker(ft.Container):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(visible=False)
        self.on_result: Optional[Callable[[Any], None]] = None

    def pick_files(self, *args: Any, **kwargs: Any) -> None:
        pass

    def save_file(self, *args: Any, **kwargs: Any) -> None:
        pass


# ==============================================================================
# ANDROID-SAFE RICH MOCK (MUST RUN BEFORE IMPORTING market_data.py)
# ==============================================================================
def _install_rich_mock() -> None:
    if "rich" in sys.modules:
        return

    class _DummyRichObj:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __call__(self, *args: Any, **kwargs: Any) -> "_DummyRichObj":
            return self

        def __getattr__(self, name: str) -> Any:
            return _DummyRichObj()

        def __enter__(self) -> "_DummyRichObj":
            return self

        def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
            return None

        def print(self, *args: Any, **kwargs: Any) -> None:
            pass

        def add_row(self, *args: Any, **kwargs: Any) -> None:
            pass

        def add_column(self, *args: Any, **kwargs: Any) -> None:
            pass

    rich_mod = types.ModuleType("rich")
    rich_mod.print = lambda *a, **k: None
    rich_mod.box = _DummyRichObj()

    submodules = [
        "rich.console",
        "rich.table",
        "rich.panel",
        "rich.text",
        "rich.layout",
        "rich.live",
        "rich.progress",
        "rich.align",
        "rich.box",
        "rich.prompt",
        "rich.columns",
        "rich.rule",
    ]
    sys.modules["rich"] = rich_mod
    for sub in submodules:
        mod = types.ModuleType(sub)
        for attr in (
            "Console",
            "Table",
            "Panel",
            "Text",
            "Layout",
            "Live",
            "Progress",
            "Align",
            "Prompt",
            "Columns",
            "Rule",
            "ROUNDED",
            "DOUBLE",
            "SIMPLE",
            "MINIMAL",
        ):
            setattr(mod, attr, _DummyRichObj)
        sys.modules[sub] = mod


_install_rich_mock()

try:
    from games.QDotMarket.engine.core import market_data as _market_data
except Exception:
    _market_data = None

try:
    from games.QDotMarket.engine.math import math_engine as _math_engine
except Exception:
    _math_engine = None


# ==============================================================================
# CONSOLE THEME CONSTANTS (OBSIDIAN + NEON EMERALD / CYAN)
# ==============================================================================
BG_OBSIDIAN = "#06080C"
BG_SURFACE = "#0D1117"
BG_CARD = "#111622"
BG_ELEVATED = "#161D2E"
NEON_EMERALD = "#00FF88"
NEON_CYAN = "#00E5FF"
NEON_AMBER = "#FFB300"
NEON_ROSE = "#FF4D6D"
TEXT_PRIMARY = "#F0F4F8"
TEXT_MUTED = "#8B98A9"
BORDER_SUBTLE = "#1E293B"


def get_storage_dir() -> str:
    base = os.environ.get("FLET_APP_STORAGE_DATA") or tempfile.gettempdir()
    path = os.path.join(base, "qdot_cloud_cache")
    os.makedirs(path, exist_ok=True)
    return path


class QDotMarketBridge:
    """
    Mobile-first (360px+ zero overflow), Android-safe QDotMarket Bridge
    with automatic cloud-save sync.
    """

    def __init__(
        self,
        page: ft.Page,
        friend_id: str,
        on_exit: Callable[[], None],
        on_cloud_save: Optional[Callable[[str, Dict[str, Any], float, int], Any]] = None,
        on_cloud_load: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self.page = page
        self.friend_id = friend_id
        self.on_exit = on_exit
        self.on_cloud_save = on_cloud_save
        self.on_cloud_load = on_cloud_load

        self.game_id = "QDotMarket"
        self.local_save_path = os.path.join(
            get_storage_dir(), f"{self.friend_id}_{self.game_id}_save.json"
        )

        self.day = 1
        self.cash = 10000.0
        self.holdings: Dict[str, int] = {}
        self.avg_cost: Dict[str, float] = {}
        self.assets: Dict[str, Dict[str, Any]] = self._init_assets()
        self.news_feed: List[str] = ["Market floor open. All terminals calibrated."]

        self.cash_text = ft.Text(size=16, weight=ft.FontWeight.BOLD, color=NEON_EMERALD)
        self.net_worth_text = ft.Text(size=16, weight=ft.FontWeight.BOLD, color=NEON_CYAN)
        self.day_text = ft.Text(size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
        self.sync_badge = ft.Text("LOCAL", size=10, color=NEON_CYAN, weight=ft.FontWeight.W_600)
        self.market_list = ft.Column(spacing=8)
        self.news_text = ft.Text(size=11, color=TEXT_MUTED, max_lines=2)

    def _init_assets(self) -> Dict[str, Dict[str, Any]]:
        if _market_data and hasattr(_market_data, "INITIAL_ASSETS"):
            try:
                raw = getattr(_market_data, "INITIAL_ASSETS")
                if isinstance(raw, dict) and raw:
                    parsed: Dict[str, Dict[str, Any]] = {}
                    for sym, info in raw.items():
                        parsed[str(sym)] = {
                            "name": str(info.get("name", sym)),
                            "price": float(info.get("price", 100.0)),
                            "volatility": float(info.get("volatility", 0.04)),
                            "prev_price": float(info.get("price", 100.0)),
                        }
                    return parsed
            except Exception:
                pass

        return {
            "QDOT": {"name": "QDot Core Systems", "price": 142.50, "prev_price": 142.50, "volatility": 0.045},
            "OBSD": {"name": "Obsidian Compute", "price": 88.20, "prev_price": 88.20, "volatility": 0.055},
            "NEON": {"name": "Neon Grid Energy", "price": 64.10, "prev_price": 64.10, "volatility": 0.035},
            "CYBR": {"name": "Cybernetic Freight", "price": 215.00, "prev_price": 215.00, "volatility": 0.060},
        }

    def _compute_net_worth(self) -> float:
        equity_val = sum(
            self.holdings.get(sym, 0) * data["price"]
            for sym, data in self.assets.items()
        )
        return round(self.cash + equity_val, 2)

    def _export_state(self) -> Dict[str, Any]:
        return {
            "day": self.day,
            "cash": round(self.cash, 2),
            "holdings": self.holdings,
            "avg_cost": self.avg_cost,
            "prices": {k: round(v["price"], 2) for k, v in self.assets.items()},
        }

    def _apply_state(self, state: Dict[str, Any]) -> None:
        if not state:
            return
        self.day = int(state.get("day", self.day))
        self.cash = float(state.get("cash", self.cash))
        self.holdings = {str(k): int(v) for k, v in (state.get("holdings") or {}).items()}
        self.avg_cost = {str(k): float(v) for k, v in (state.get("avg_cost") or {}).items()}
        prices = state.get("prices") or {}
        for sym, p in prices.items():
            if sym in self.assets:
                self.assets[sym]["prev_price"] = self.assets[sym]["price"]
                self.assets[sym]["price"] = float(p)

    def _save_local(self) -> None:
        try:
            with open(self.local_save_path, "w", encoding="utf-8") as f:
                json.dump(self._export_state(), f)
        except Exception:
            pass

    def _load_local(self) -> bool:
        try:
            if os.path.exists(self.local_save_path):
                with open(self.local_save_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._apply_state(data)
                return True
        except Exception:
            pass
        return False

    async def initialize_save_state(self) -> None:
        loaded_cloud = False
        if self.on_cloud_load:
            try:
                cloud_data = await self.on_cloud_load(self.game_id)
                if cloud_data:
                    self._apply_state(cloud_data)
                    self._save_local()
                    loaded_cloud = True
                    self.sync_badge.value = "CLOUD SYNCED"
                    self.sync_badge.color = NEON_EMERALD
            except Exception:
                loaded_cloud = False

        if not loaded_cloud:
            if self._load_local():
                self.sync_badge.value = "OFFLINE CACHE"
                self.sync_badge.color = NEON_AMBER
            else:
                self.sync_badge.value = "NEW SESSION"
                self.sync_badge.color = NEON_CYAN

        self._refresh_ui()

    async def _sync_cloud(self, xp_delta: int = 0) -> None:
        self._save_local()
        if self.on_cloud_save:
            self.sync_badge.value = "SYNCING..."
            self.sync_badge.color = NEON_CYAN
            self.page.update()
            ok = await self.on_cloud_save(
                self.game_id, self._export_state(), self._compute_net_worth(), xp_delta
            )
            if ok:
                self.sync_badge.value = "CLOUD SYNCED"
                self.sync_badge.color = NEON_EMERALD
            else:
                self.sync_badge.value = "OFFLINE SAVED"
                self.sync_badge.color = NEON_AMBER
            self.page.update()

    def _step_market_prices(self, days: int) -> None:
        import random

        for _ in range(days):
            self.day += 1
            for sym, info in self.assets.items():
                info["prev_price"] = info["price"]
                vol = info.get("volatility", 0.04)
                if _math_engine and hasattr(_math_engine, "step_price"):
                    try:
                        info["price"] = max(
                            1.0, round(float(_math_engine.step_price(info["price"], vol)), 2)
                        )
                        continue
                    except Exception:
                        pass
                pct = random.uniform(-vol, vol * 1.05)
                info["price"] = max(1.0, round(info["price"] * (1.0 + pct), 2))

        self.news_feed.insert(0, f"Day {self.day}: Session ticks settled across all exchanges.")
        self.news_feed = self.news_feed[:5]

    def _skip_days(self, days: int) -> None:
        self._step_market_prices(days)
        self._refresh_ui()
        self.page.run_task(self._sync_cloud, days * 15)

    def _trade(self, sym: str, qty: int) -> None:
        price = self.assets[sym]["price"]
        if qty > 0:
            cost = price * qty
            if self.cash >= cost:
                prev_qty = self.holdings.get(sym, 0)
                prev_cost = self.avg_cost.get(sym, price) * prev_qty
                new_qty = prev_qty + qty
                self.cash = round(self.cash - cost, 2)
                self.holdings[sym] = new_qty
                self.avg_cost[sym] = round((prev_cost + cost) / new_qty, 2)
                self.news_feed.insert(0, f"Bought {qty} {sym} at ${price:.2f}")
                self._refresh_ui()
                self.page.run_task(self._sync_cloud, 10)
        elif qty < 0:
            sell_qty = abs(qty)
            owned = self.holdings.get(sym, 0)
            if owned >= sell_qty:
                self.cash = round(self.cash + price * sell_qty, 2)
                self.holdings[sym] = owned - sell_qty
                if self.holdings[sym] == 0:
                    self.holdings.pop(sym, None)
                    self.avg_cost.pop(sym, None)
                self.news_feed.insert(0, f"Sold {sell_qty} {sym} at ${price:.2f}")
                self._refresh_ui()
                self.page.run_task(self._sync_cloud, 10)

    def _refresh_ui(self) -> None:
        self.cash_text.value = f"${self.cash:,.2f}"
        self.net_worth_text.value = f"${self._compute_net_worth():,.2f}"
        self.day_text.value = f"DAY {self.day}"
        self.news_text.value = self.news_feed[0] if self.news_feed else ""

        rows: List[ft.Control] = []
        for sym, info in self.assets.items():
            price = info["price"]
            prev = info["prev_price"]
            delta = price - prev
            delta_pct = (delta / prev * 100.0) if prev else 0.0
            delta_color = NEON_EMERALD if delta >= 0 else NEON_ROSE
            delta_sign = "+" if delta >= 0 else ""
            owned = self.holdings.get(sym, 0)

            rows.append(
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=10,
                    padding=10,
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        controls=[
                            ft.Column(
                                spacing=2,
                                controls=[
                                    ft.Row(
                                        spacing=6,
                                        controls=[
                                            ft.Text(sym, size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                            ft.Text(info["name"], size=11, color=TEXT_MUTED),
                                        ],
                                    ),
                                    ft.Text(f"Owned: {owned} | ${price:,.2f} ({delta_sign}{delta_pct:.2f}%)", size=11, color=delta_color),
                                ],
                            ),
                            ft.Row(
                                spacing=6,
                                wrap=True,
                                controls=[
                                    ft.Button(
                                        "BUY 1",
                                        bgcolor=BG_ELEVATED,
                                        color=NEON_EMERALD,
                                        style=ft.ButtonStyle(
                                            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                            side=ft.BorderSide(1, NEON_EMERALD),
                                            shape=ft.RoundedRectangleBorder(radius=8),
                                        ),
                                        on_click=lambda e, s=sym: self._trade(s, 1),
                                    ),
                                    ft.Button(
                                        "SELL 1",
                                        bgcolor=BG_ELEVATED,
                                        color=NEON_ROSE,
                                        style=ft.ButtonStyle(
                                            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                            side=ft.BorderSide(1, NEON_ROSE),
                                            shape=ft.RoundedRectangleBorder(radius=8),
                                        ),
                                        on_click=lambda e, s=sym: self._trade(s, -1),
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )
        self.market_list.controls = rows
        self.page.update()

    def build(self) -> ft.Control:
        header = ft.Container(
            bgcolor=BG_SURFACE,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=12,
            padding=12,
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                wrap=True,
                spacing=10,
                run_spacing=8,
                controls=[
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.IconButton(
                                icon=ft.Icons.ARROW_BACK,
                                icon_color=TEXT_PRIMARY,
                                tooltip="Exit to Hub",
                                on_click=lambda e: self.on_exit(),
                            ),
                            ft.Column(
                                spacing=1,
                                controls=[
                                    ft.Text("QDOT MARKET", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    self.sync_badge,
                                ],
                            ),
                        ],
                    ),
                    ft.Row(
                        spacing=14,
                        wrap=True,
                        controls=[
                            ft.Column(
                                spacing=1,
                                controls=[
                                    ft.Text("AVAILABLE CASH", size=9, color=TEXT_MUTED),
                                    self.cash_text,
                                ],
                            ),
                            ft.Column(
                                spacing=1,
                                controls=[
                                    ft.Text("NET WORTH", size=9, color=TEXT_MUTED),
                                    self.net_worth_text,
                                ],
                            ),
                        ],
                    ),
                ],
            ),
        )

        time_skip_panel = ft.Container(
            bgcolor=BG_SURFACE,
            border=ft.Border.all(1, NEON_CYAN),
            border_radius=12,
            padding=10,
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                wrap=True,
                spacing=8,
                run_spacing=8,
                controls=[
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Icon(ft.Icons.SCHEDULE, color=NEON_CYAN, size=18),
                            self.day_text,
                        ],
                    ),
                    ft.Row(
                        spacing=6,
                        wrap=True,
                        controls=[
                            ft.Button(
                                "+1D",
                                icon=ft.Icons.FAST_FORWARD,
                                bgcolor=BG_ELEVATED,
                                color=NEON_EMERALD,
                                style=ft.ButtonStyle(
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                    side=ft.BorderSide(1, NEON_EMERALD),
                                    shape=ft.RoundedRectangleBorder(radius=8),
                                ),
                                on_click=lambda e: self._skip_days(1),
                            ),
                            ft.Button(
                                "+7D",
                                icon=ft.Icons.DOUBLE_ARROW,
                                bgcolor=BG_ELEVATED,
                                color=NEON_CYAN,
                                style=ft.ButtonStyle(
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                    side=ft.BorderSide(1, NEON_CYAN),
                                    shape=ft.RoundedRectangleBorder(radius=8),
                                ),
                                on_click=lambda e: self._skip_days(7),
                            ),
                            ft.Button(
                                "+30D",
                                icon=ft.Icons.CALENDAR_MONTH,
                                bgcolor=BG_ELEVATED,
                                color=NEON_AMBER,
                                style=ft.ButtonStyle(
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                    side=ft.BorderSide(1, NEON_AMBER),
                                    shape=ft.RoundedRectangleBorder(radius=8),
                                ),
                                on_click=lambda e: self._skip_days(30),
                            ),
                        ],
                    ),
                ],
            ),
        )

        ticker_bar = ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=10,
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            content=ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.CAMPAIGN, color=NEON_EMERALD, size=16),
                    ft.Container(expand=True, content=self.news_text),
                ],
            ),
        )

        self.page.run_task(self.initialize_save_state)

        return ft.Container(
            expand=True,
            bgcolor=BG_OBSIDIAN,
            padding=ft.Padding.only(left=12, right=12, top=12, bottom=24),
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=10,
                controls=[
                    header,
                    time_skip_panel,
                    ticker_bar,
                    self.market_list,
                ],
            ),
        )