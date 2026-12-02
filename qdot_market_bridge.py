import asyncio
import json
import os
import sys
import tempfile
import time
import types
from typing import Any, Callable, Dict, List, Optional, Tuple

import flet as ft


# ==============================================================================
# 1. FLET 1.1.4+ UNIVERSAL COMPATIBILITY SHIELD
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

    if not hasattr(ft.Page, "show_dialog"):
        def _show_dialog(self: ft.Page, ctrl: Any) -> None:
            if hasattr(self, "open"):
                self.open(ctrl)
            else:
                setattr(self, "dialog", ctrl)
                ctrl.open = True
                self.update()

        ft.Page.show_dialog = _show_dialog  # type: ignore[attr-defined]

    if not hasattr(ft.Page, "pop_dialog"):
        def _pop_dialog(self: ft.Page) -> None:
            dlg = getattr(self, "dialog", None)
            if dlg is not None and hasattr(self, "close"):
                self.close(dlg)
            elif dlg is not None:
                dlg.open = False
                self.update()

        ft.Page.pop_dialog = _pop_dialog  # type: ignore[attr-defined]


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
# 2. RICH MODULE MOCK INJECTION (ANDROID / WEB CRASH SHIELD)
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

    for sub in (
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
    ):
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
    sys.modules["rich"] = rich_mod


_install_rich_mock()


# ==============================================================================
# 3. DYNAMIC ENGINE PATH RESOLUTION & IMPORTS (games/QDotMarket/)
# ==============================================================================
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_MARKET_ENGINE_DIR = os.path.join(_BASE_DIR, "games", "QDotMarket")
if os.path.isdir(_MARKET_ENGINE_DIR) and _MARKET_ENGINE_DIR not in sys.path:
    sys.path.insert(0, _MARKET_ENGINE_DIR)

_ENGINE_IMPORT_ERROR: Optional[str] = None
try:
    from engine.core.market_data import generate_market
    from engine.math.math_engine import (
        accrue_loan_interest,
        advance_market,
        apply_skip_cooldown,
        can_time_skip,
        evaluate_court_trigger,
        get_dynamic_apr,
        net_worth,
        portfolio_value,
        repay_loan,
        resolve_court_case,
        take_loan,
    )
except Exception as _imp_ex:
    _ENGINE_IMPORT_ERROR = f"{type(_imp_ex).__name__}: {_imp_ex}"
    generate_market = None  # type: ignore[assignment]


# ==============================================================================
# 4. CONSOLE THEME CONSTANTS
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


def _default_state() -> Dict[str, Any]:
    return {
        "day": 1,
        "cash": 10000.0,
        "debt": 0.0,
        "portfolio": {},
        "skip_unlock_ts": 0.0,
        "lawyer_tier": 1,
        "stocks": None,
    }


def _iter_stocks(stocks: Any) -> List[Tuple[str, Dict[str, Any]]]:
    if isinstance(stocks, dict):
        result: List[Tuple[str, Dict[str, Any]]] = []
        for k, v in stocks.items():
            if isinstance(v, dict):
                t = str(v.get("ticker") or v.get("symbol") or k)
                result.append((t, v))
        return result
    if isinstance(stocks, list):
        result = []
        for idx, v in enumerate(stocks):
            if isinstance(v, dict):
                t = str(v.get("ticker") or v.get("symbol") or f"STK{idx}")
                result.append((t, v))
        return result
    return []


def _find_stock(stocks: Any, ticker: str) -> Optional[Dict[str, Any]]:
    if isinstance(stocks, dict):
        if ticker in stocks and isinstance(stocks[ticker], dict):
            return stocks[ticker]
    for t, item in _iter_stocks(stocks):
        if t == ticker:
            return item
    return None


def _stock_pct_change(stock: Dict[str, Any]) -> float:
    price = float(stock.get("price", 0.0))
    history = stock.get("history") or []
    prev = stock.get("prev_price")
    if prev is None:
        if isinstance(history, list) and len(history) >= 2:
            prev = history[-2]
        else:
            prev = price
    prev_f = float(prev or 0.0)
    if prev_f <= 0.0:
        return 0.0
    return ((price - prev_f) / prev_f) * 100.0


class QDotMarketBridge:
    """
    Full-featured Flet 1.1.4+ mobile-first bridge wired directly into
    games/QDotMarket/engine/core/market_data.py and math_engine.py.
    """

    def __init__(
        self,
        page: ft.Page,
        friend_id: str,
        on_exit: Callable[[], None],
        on_cloud_save: Optional[Callable[[str, Dict[str, Any], float, int], Any]] = None,
        on_cloud_load: Optional[Callable[[str], Any]] = None,
        initial_save: Optional[Dict[str, Any]] = None,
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

        self.state: Dict[str, Any] = _default_state()
        if initial_save:
            self._merge_state(initial_save)

        self.stocks: Any = self.state.get("stocks")
        if not self.stocks and generate_market is not None:
            self.stocks = generate_market()
            self.state["stocks"] = self.stocks

        self.active_tab = "market"
        self.search_query = ""
        self.selected_sector = "All"
        self.countdown_running = False
        self.disposed = False

        # Live header indicators
        self.cash_lbl = ft.Text("$10,000.00", size=13, weight=ft.FontWeight.BOLD, color=NEON_EMERALD)
        self.nw_lbl = ft.Text("$10,000.00", size=13, weight=ft.FontWeight.BOLD, color=NEON_CYAN)
        self.debt_lbl = ft.Text("$0.00", size=13, weight=ft.FontWeight.BOLD, color=NEON_ROSE)
        self.day_lbl = ft.Text("DAY 1", size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
        self.sync_lbl = ft.Text("LOCAL", size=10, color=NEON_CYAN, weight=ft.FontWeight.W_600)

        self.tab_body = ft.Container(expand=True)
        self.nav_row = ft.Row(alignment=ft.MainAxisAlignment.SPACE_AROUND)

    def _merge_state(self, loaded: Dict[str, Any]) -> None:
        base = _default_state()
        for k in base:
            if k in loaded and loaded[k] is not None:
                base[k] = loaded[k]
        base["day"] = int(base.get("day", 1))
        base["cash"] = float(base.get("cash", 10000.0))
        base["debt"] = float(base.get("debt", 0.0))
        base["skip_unlock_ts"] = float(base.get("skip_unlock_ts", 0.0))
        base["lawyer_tier"] = int(base.get("lawyer_tier", 1))
        if not isinstance(base.get("portfolio"), dict):
            base["portfolio"] = {}
        self.state = base

    def _save_local(self) -> None:
        try:
            self.state["stocks"] = self.stocks
            with open(self.local_save_path, "w", encoding="utf-8") as f:
                json.dump(self.state, f)
        except Exception:
            pass

    def _load_local(self) -> bool:
        try:
            if os.path.exists(self.local_save_path):
                with open(self.local_save_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self._merge_state(data)
                    if self.state.get("stocks"):
                        self.stocks = self.state["stocks"]
                    return True
        except Exception:
            pass
        return False

    async def initialize_save_state(self) -> None:
        loaded_cloud = False
        if self.on_cloud_load:
            try:
                cloud_data = await self.on_cloud_load(self.game_id)
                if isinstance(cloud_data, dict) and cloud_data:
                    self._merge_state(cloud_data)
                    if self.state.get("stocks"):
                        self.stocks = self.state["stocks"]
                    elif generate_market is not None:
                        self.stocks = generate_market()
                        self.state["stocks"] = self.stocks
                    self._save_local()
                    loaded_cloud = True
                    self.sync_lbl.value = "CLOUD SYNCED"
                    self.sync_lbl.color = NEON_EMERALD
            except Exception:
                loaded_cloud = False

        if not loaded_cloud:
            if self._load_local():
                self.sync_lbl.value = "OFFLINE CACHE"
                self.sync_lbl.color = NEON_AMBER
            else:
                self.sync_lbl.value = "NEW SESSION"
                self.sync_lbl.color = NEON_CYAN

        self._refresh_all()

    async def _sync_cloud(self, xp_delta: int = 0) -> None:
        self.state["stocks"] = self.stocks
        self._save_local()
        if self.on_cloud_save:
            self.sync_lbl.value = "SYNCING..."
            self.sync_lbl.color = NEON_CYAN
            self.page.update()
            nw = float(net_worth(self.state, self.stocks))
            ok = await self.on_cloud_save(self.game_id, self.state, nw, xp_delta)
            if ok:
                self.sync_lbl.value = "CLOUD SYNCED"
                self.sync_lbl.color = NEON_EMERALD
            else:
                self.sync_lbl.value = "OFFLINE SAVED"
                self.sync_lbl.color = NEON_AMBER
            self.page.update()

    def _notify(self, msg: str, color: str = NEON_EMERALD) -> None:
        snack = ft.SnackBar(
            content=ft.Text(msg, color=TEXT_PRIMARY, weight=ft.FontWeight.W_500),
            bgcolor=BG_ELEVATED,
            duration=2500,
        )
        self.page.show_dialog(snack)

    def _exit_bridge(self) -> None:
        self.disposed = True
        self.on_exit()

    def _update_header_metrics(self) -> None:
        nw = float(net_worth(self.state, self.stocks)) if self.stocks else float(self.state["cash"])
        self.cash_lbl.value = f"${float(self.state['cash']):,.2f}"
        self.nw_lbl.value = f"${nw:,.2f}"
        self.debt_lbl.value = f"${float(self.state['debt']):,.2f}"
        self.day_lbl.value = f"DAY {int(self.state['day'])}"

    def _refresh_all(self) -> None:
        self._update_header_metrics()
        self._render_nav()
        self._render_active_tab()
        self.page.update()

    def _switch_tab(self, tab_key: str) -> None:
        self.active_tab = tab_key
        self._render_nav()
        self._render_active_tab()
        self.page.update()

    def _render_nav(self) -> None:
        tabs = [
            ("market", "Market", ft.Icons.SHOW_CHART),
            ("portfolio", "Portfolio", ft.Icons.PIE_CHART),
            ("timeskip", "Time-Skip", ft.Icons.FAST_FORWARD),
            ("bank", "Bank & Legal", ft.Icons.ACCOUNT_BALANCE),
        ]
        items: List[ft.Control] = []
        for key, label, icon in tabs:
            sel = self.active_tab == key
            col = NEON_EMERALD if sel else TEXT_MUTED
            items.append(
                ft.GestureDetector(
                    on_tap=lambda e, k=key: self._switch_tab(k),
                    content=ft.Container(
                        expand=True,
                        padding=ft.Padding(4, 6, 4, 6),
                        border_radius=8,
                        bgcolor=BG_ELEVATED if sel else "transparent",
                        content=ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=2,
                            controls=[
                                ft.Icon(icon, size=18, color=col),
                                ft.Text(
                                    label,
                                    size=10,
                                    weight=ft.FontWeight.BOLD if sel else ft.FontWeight.W_500,
                                    color=col,
                                ),
                            ],
                        ),
                    ),
                )
            )
        self.nav_row.controls = items

    def _render_active_tab(self) -> None:
        if self.active_tab == "market":
            self.tab_body.content = self._build_market_tab()
        elif self.active_tab == "portfolio":
            self.tab_body.content = self._build_portfolio_tab()
        elif self.active_tab == "timeskip":
            self.tab_body.content = self._build_timeskip_tab()
        else:
            self.tab_body.content = self._build_bank_legal_tab()

    # ==========================================================================
    # TAB 1: MARKET (115+ COMPANIES, SEARCH, SECTOR FILTER, TRADE MODAL)
    # ==========================================================================
    def _build_market_tab(self) -> ft.Control:
        all_stocks = _iter_stocks(self.stocks)
        sectors = ["All"] + sorted({str(s.get("sector") or "General") for _, s in all_stocks})

        list_view = ft.ListView(expand=True, spacing=8, padding=ft.Padding(0, 4, 0, 12))

        def populate_list() -> None:
            q = self.search_query.strip().lower()
            sec = self.selected_sector
            portfolio = self.state.get("portfolio") or {}
            rows: List[ft.Control] = []

            for ticker, info in all_stocks:
                name = str(info.get("name") or info.get("company") or ticker)
                sector = str(info.get("sector") or "General")
                if sec != "All" and sector != sec:
                    continue
                if q and q not in ticker.lower() and q not in name.lower():
                    continue

                price = float(info.get("price", 0.0))
                pct = _stock_pct_change(info)
                pct_col = NEON_EMERALD if pct >= 0 else NEON_ROSE
                sign = "+" if pct >= 0 else ""
                owned_qty = int((portfolio.get(ticker) or {}).get("qty", 0))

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
                            spacing=6,
                            run_spacing=6,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    controls=[
                                        ft.Row(
                                            spacing=6,
                                            wrap=True,
                                            controls=[
                                                ft.Text(ticker, size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                                ft.Container(
                                                    bgcolor=BG_ELEVATED,
                                                    border_radius=6,
                                                    padding=ft.Padding(6, 2, 6, 2),
                                                    content=ft.Text(sector, size=9, color=NEON_CYAN),
                                                ),
                                                ft.Text(f"Owned: {owned_qty}", size=10, color=NEON_AMBER)
                                                if owned_qty > 0
                                                else ft.Container(),
                                            ],
                                        ),
                                        ft.Text(name, size=11, color=TEXT_MUTED, max_lines=1),
                                    ],
                                ),
                                ft.Row(
                                    spacing=8,
                                    controls=[
                                        ft.Column(
                                            horizontal_alignment=ft.CrossAxisAlignment.END,
                                            spacing=1,
                                            controls=[
                                                ft.Text(f"${price:,.2f}", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                                ft.Text(f"{sign}{pct:.2f}%", size=11, color=pct_col),
                                            ],
                                        ),
                                        ft.Button(
                                            "TRADE",
                                            bgcolor=BG_ELEVATED,
                                            color=NEON_EMERALD,
                                            style=ft.ButtonStyle(
                                                padding=ft.Padding(10, 6, 10, 6),
                                                side=ft.BorderSide(1, NEON_EMERALD),
                                                shape=ft.RoundedRectangleBorder(radius=8),
                                            ),
                                            on_click=lambda e, t=ticker: self._open_trade_modal(t),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    )
                )

            if not rows:
                rows.append(ft.Text("No matching companies found.", size=12, color=TEXT_MUTED))
            list_view.controls = rows

        def on_search_change(e: Any) -> None:
            self.search_query = e.control.value or ""
            populate_list()
            self.page.update()

        def select_sector(sec_name: str) -> None:
            self.selected_sector = sec_name
            self._render_active_tab()
            self.page.update()

        search_tf = ft.TextField(
            hint_text="Search 115+ tickers or companies...",
            value=self.search_query,
            prefix_icon=ft.Icons.SEARCH,
            bgcolor=BG_SURFACE,
            border_color=BORDER_SUBTLE,
            focused_border_color=NEON_CYAN,
            color=TEXT_PRIMARY,
            on_change=on_search_change,
        )

        sector_chips = ft.Row(
            scroll=ft.ScrollMode.AUTO,
            spacing=6,
            controls=[
                ft.Button(
                    s,
                    bgcolor=NEON_CYAN if self.selected_sector == s else BG_ELEVATED,
                    color=BG_OBSIDIAN if self.selected_sector == s else TEXT_PRIMARY,
                    style=ft.ButtonStyle(
                        padding=ft.Padding(10, 4, 10, 4),
                        shape=ft.RoundedRectangleBorder(radius=8),
                    ),
                    on_click=lambda e, sec_name=s: select_sector(sec_name),
                )
                for s in sectors
            ],
        )

        populate_list()

        return ft.Column(
            expand=True,
            spacing=8,
            controls=[
                search_tf,
                sector_chips,
                list_view,
            ],
        )

    def _open_trade_modal(self, ticker: str) -> None:
        stock = _find_stock(self.stocks, ticker)
        if not stock:
            return

        name = str(stock.get("name") or ticker)
        sector = str(stock.get("sector") or "General")
        price = float(stock.get("price", 0.0))
        history = [float(p) for p in (stock.get("history") or [price])][-12:]
        max_h = max(history) if history else 1.0
        min_h = min(history) if history else 0.0
        span = max(max_h - min_h, 0.01)

        bars = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.END,
            spacing=4,
            controls=[
                ft.Container(
                    width=14,
                    height=max(8, int(((val - min_h) / span) * 44) + 10),
                    bgcolor=NEON_EMERALD if val >= history[max(0, i - 1)] else NEON_ROSE,
                    border_radius=3,
                )
                for i, val in enumerate(history)
            ],
        )

        portfolio = self.state.setdefault("portfolio", {})
        pos = portfolio.get(ticker) or {"qty": 0, "avg": 0.0}
        owned_txt = ft.Text(
            f"Owned: {pos['qty']} shares | Avg: ${float(pos['avg']):,.2f}",
            size=12,
            color=NEON_CYAN,
        )
        cash_txt = ft.Text(f"Cash: ${float(self.state['cash']):,.2f}", size=12, color=NEON_EMERALD)

        def execute_trade(delta_qty: int) -> None:
            cur_price = float(stock.get("price", 0.0))
            cur_pos = portfolio.get(ticker) or {"qty": 0, "avg": 0.0}
            cur_qty = int(cur_pos.get("qty", 0))
            cur_avg = float(cur_pos.get("avg", 0.0))

            if delta_qty > 0:
                max_buy = int(self.state["cash"] // cur_price) if cur_price > 0 else 0
                buy_qty = min(delta_qty, max_buy)
                if buy_qty <= 0:
                    self._notify("Insufficient cash.", NEON_ROSE)
                    return
                cost = buy_qty * cur_price
                new_qty = cur_qty + buy_qty
                new_avg = ((cur_qty * cur_avg) + cost) / new_qty
                self.state["cash"] = round(float(self.state["cash"]) - cost, 2)
                portfolio[ticker] = {"qty": new_qty, "avg": round(new_avg, 4)}
                self._notify(f"Bought {buy_qty} {ticker} @ ${cur_price:,.2f}", NEON_EMERALD)
            elif delta_qty < 0:
                sell_qty = min(abs(delta_qty), cur_qty)
                if sell_qty <= 0:
                    self._notify("No shares to sell.", NEON_AMBER)
                    return
                proceeds = sell_qty * cur_price
                self.state["cash"] = round(float(self.state["cash"]) + proceeds, 2)
                rem_qty = cur_qty - sell_qty
                if rem_qty <= 0:
                    portfolio.pop(ticker, None)
                else:
                    portfolio[ticker] = {"qty": rem_qty, "avg": cur_avg}
                self._notify(f"Sold {sell_qty} {ticker} @ ${cur_price:,.2f}", NEON_CYAN)

            new_pos = portfolio.get(ticker) or {"qty": 0, "avg": 0.0}
            owned_txt.value = f"Owned: {new_pos['qty']} shares | Avg: ${float(new_pos['avg']):,.2f}"
            cash_txt.value = f"Cash: ${float(self.state['cash']):,.2f}"
            self._refresh_all()
            self.page.run_task(self._sync_cloud, 10)

        max_affordable = int(self.state["cash"] // price) if price > 0 else 0
        cur_owned = int(pos.get("qty", 0))

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_CARD,
            title=ft.Column(
                spacing=2,
                controls=[
                    ft.Text(f"{ticker} - {name}", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text(f"{sector} | Live: ${price:,.2f}", size=12, color=NEON_CYAN),
                ],
            ),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    ft.Container(
                        bgcolor=BG_SURFACE,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=10,
                        padding=10,
                        content=bars,
                    ),
                    owned_txt,
                    cash_txt,
                    ft.Text("BUY SHARES", size=10, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                    ft.Row(
                        wrap=True,
                        spacing=6,
                        controls=[
                            ft.Button("BUY 1", bgcolor=BG_ELEVATED, color=NEON_EMERALD, on_click=lambda e: execute_trade(1)),
                            ft.Button("BUY 10", bgcolor=BG_ELEVATED, color=NEON_EMERALD, on_click=lambda e: execute_trade(10)),
                            ft.Button("BUY MAX", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda e: execute_trade(max(1, max_affordable))),
                        ],
                    ),
                    ft.Text("SELL SHARES", size=10, weight=ft.FontWeight.BOLD, color=NEON_ROSE),
                    ft.Row(
                        wrap=True,
                        spacing=6,
                        controls=[
                            ft.Button("SELL 1", bgcolor=BG_ELEVATED, color=NEON_ROSE, on_click=lambda e: execute_trade(-1)),
                            ft.Button("SELL 10", bgcolor=BG_ELEVATED, color=NEON_ROSE, on_click=lambda e: execute_trade(-10)),
                            ft.Button("SELL ALL", bgcolor=NEON_ROSE, color=TEXT_PRIMARY, on_click=lambda e: execute_trade(-max(1, cur_owned))),
                        ],
                    ),
                ],
            ),
            actions=[
                ft.Button("CLOSE", bgcolor=BG_ELEVATED, color=TEXT_MUTED, on_click=lambda e: self.page.pop_dialog()),
            ],
        )
        self.page.show_dialog(dlg)

    # ==========================================================================
    # TAB 2: PORTFOLIO
    # ==========================================================================
    def _build_portfolio_tab(self) -> ft.Control:
        p_val = float(portfolio_value(self.state, self.stocks))
        nw = float(net_worth(self.state, self.stocks))
        portfolio = self.state.get("portfolio") or {}

        total_cost = 0.0
        holding_cards: List[ft.Control] = []

        for ticker, pos in portfolio.items():
            qty = int(pos.get("qty", 0))
            if qty <= 0:
                continue
            avg = float(pos.get("avg", 0.0))
            stock = _find_stock(self.stocks, ticker) or {"price": avg, "name": ticker}
            cur_price = float(stock.get("price", avg))
            mkt_val = qty * cur_price
            cost_basis = qty * avg
            total_cost += cost_basis
            pnl = mkt_val - cost_basis
            pnl_col = NEON_EMERALD if pnl >= 0 else NEON_ROSE
            sign = "+" if pnl >= 0 else ""

            def sell_all_pos(t: str = ticker, q: int = qty, p: float = cur_price) -> None:
                self.state["cash"] = round(float(self.state["cash"]) + (q * p), 2)
                portfolio.pop(t, None)
                self._notify(f"Liquidated {q} {t} for ${q * p:,.2f}", NEON_CYAN)
                self._refresh_all()
                self.page.run_task(self._sync_cloud, 10)

            holding_cards.append(
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=10,
                    padding=12,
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
                                    ft.Text(f"{ticker} ({qty} sh)", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text(f"Avg: ${avg:,.2f} | Now: ${cur_price:,.2f}", size=11, color=TEXT_MUTED),
                                    ft.Text(f"P&L: {sign}${pnl:,.2f}", size=11, weight=ft.FontWeight.BOLD, color=pnl_col),
                                ],
                            ),
                            ft.Row(
                                spacing=6,
                                controls=[
                                    ft.Button(
                                        "BUY MORE",
                                        bgcolor=BG_ELEVATED,
                                        color=NEON_EMERALD,
                                        on_click=lambda e, t=ticker: self._open_trade_modal(t),
                                    ),
                                    ft.Button(
                                        "SELL ALL",
                                        bgcolor=BG_ELEVATED,
                                        color=NEON_ROSE,
                                        on_click=lambda e, fn=sell_all_pos: fn(),
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )

        total_pnl = p_val - total_cost
        total_pnl_col = NEON_EMERALD if total_pnl >= 0 else NEON_ROSE
        pnl_sign = "+" if total_pnl >= 0 else ""

        summary = ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1, NEON_CYAN),
            border_radius=12,
            padding=14,
            content=ft.Column(
                spacing=6,
                controls=[
                    ft.Text("PORTFOLIO SUMMARY", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        wrap=True,
                        controls=[
                            ft.Text(f"Holdings: ${p_val:,.2f}", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Text(f"Net Worth: ${nw:,.2f}", size=14, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                        ],
                    ),
                    ft.Text(f"Unrealized P&L: {pnl_sign}${total_pnl:,.2f}", size=12, color=total_pnl_col),
                ],
            ),
        )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=10,
            controls=[
                summary,
                *(holding_cards or [ft.Text("No active stock positions. Visit Market to trade.", size=12, color=TEXT_MUTED)]),
            ],
        )

    # ==========================================================================
    # TAB 3: TIME-SKIP, COOLDOWN LOCK & SEC COURTROOM MODAL
    # ==========================================================================
    def _build_timeskip_tab(self) -> ft.Control:
        rem = max(0, int(float(self.state.get("skip_unlock_ts", 0.0)) - time.time()))
        unlocked = can_time_skip(self.state) and rem == 0

        mm, ss = divmod(rem, 60)
        lock_banner = ft.Container(
            visible=(rem > 0),
            bgcolor=BG_SURFACE,
            border=ft.Border.all(1, NEON_AMBER),
            border_radius=12,
            padding=14,
            content=ft.Row(
                spacing=10,
                controls=[
                    ft.Icon(ft.Icons.LOCK_CLOCK, color=NEON_AMBER, size=24),
                    ft.Text(
                        f"TIME-SKIP COOLDOWN ACTIVE: {mm:02d}:{ss:02d} remaining",
                        size=13,
                        weight=ft.FontWeight.BOLD,
                        color=NEON_AMBER,
                        expand=True,
                    ),
                ],
            ),
        )

        if rem > 0 and not self.countdown_running:
            self.page.run_task(self._run_cooldown_timer)

        def execute_skip(days: int) -> None:
            if days > 1 and not can_time_skip(self.state):
                self._notify("Time-skip is on cooldown.", NEON_AMBER)
                return

            prev_nw = float(net_worth(self.state, self.stocks))
            advance_market(self.stocks, days)
            self.state["day"] = int(self.state["day"]) + days

            cur_nw = float(net_worth(self.state, self.stocks))
            accrue_loan_interest(self.state, days, cur_nw, self.stocks)
            cur_nw = float(net_worth(self.state, self.stocks))

            if days >= 7:
                apply_skip_cooldown(self.state, days)

            profit_pct = ((cur_nw - prev_nw) / max(prev_nw, 1.0)) * 100.0
            case = evaluate_court_trigger(self.state, profit_pct, days, cur_nw)

            self._refresh_all()
            self.page.run_task(self._sync_cloud, days * 15)

            if case:
                self._open_sec_court_modal(case)

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, NEON_CYAN),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row(
                                spacing=8,
                                controls=[
                                    ft.Icon(ft.Icons.SCHEDULE, color=NEON_CYAN, size=22),
                                    ft.Text(f"MARKET CLOCK: DAY {int(self.state['day'])}", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                ],
                            ),
                            ft.Text(
                                "Advance market ticks across all 115+ equities. Multi-day skips accrue margin interest and enforce cooldown locks.",
                                size=12,
                                color=TEXT_MUTED,
                            ),
                        ],
                    ),
                ),
                lock_banner,
                ft.Container(
                    bgcolor=BG_SURFACE,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=14,
                    content=ft.Row(
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        controls=[
                            ft.Button(
                                "+1 Day",
                                icon=ft.Icons.PLAY_ARROW,
                                bgcolor=BG_ELEVATED,
                                color=NEON_EMERALD,
                                style=ft.ButtonStyle(side=ft.BorderSide(1, NEON_EMERALD)),
                                on_click=lambda e: execute_skip(1),
                            ),
                            ft.Button(
                                "+7 Days",
                                icon=ft.Icons.FAST_FORWARD,
                                bgcolor=BG_ELEVATED if unlocked else BG_CARD,
                                color=NEON_CYAN if unlocked else TEXT_MUTED,
                                disabled=not unlocked,
                                on_click=lambda e: execute_skip(7),
                            ),
                            ft.Button(
                                "+30 Days",
                                icon=ft.Icons.DOUBLE_ARROW,
                                bgcolor=BG_ELEVATED if unlocked else BG_CARD,
                                color=NEON_AMBER if unlocked else TEXT_MUTED,
                                disabled=not unlocked,
                                on_click=lambda e: execute_skip(30),
                            ),
                            ft.Button(
                                "+90 Days",
                                icon=ft.Icons.CALENDAR_MONTH,
                                bgcolor=BG_ELEVATED if unlocked else BG_CARD,
                                color=NEON_ROSE if unlocked else TEXT_MUTED,
                                disabled=not unlocked,
                                on_click=lambda e: execute_skip(90),
                            ),
                        ],
                    ),
                ),
            ],
        )

    async def _run_cooldown_timer(self) -> None:
        self.countdown_running = True
        try:
            while not self.disposed:
                rem = max(0, int(float(self.state.get("skip_unlock_ts", 0.0)) - time.time()))
                if self.active_tab == "timeskip":
                    self._render_active_tab()
                    self.page.update()
                if rem <= 0:
                    break
                await asyncio.sleep(1.0)
        finally:
            self.countdown_running = False

    def _open_sec_court_modal(self, case: Dict[str, Any]) -> None:
        charges = str(case.get("charge") or case.get("title") or "Abnormal Market Gains Investigation")
        severity = str(case.get("severity") or "HIGH")
        fine_est = float(case.get("fine") or case.get("penalty") or 0.0)
        verdict_txt = ft.Text("", size=12, color=NEON_CYAN)

        def choose_action(choice: str) -> None:
            result = resolve_court_case(self.state, case, choice)
            if isinstance(result, dict):
                verdict_txt.value = str(result.get("message") or result.get("verdict") or "Case resolved.")
            else:
                verdict_txt.value = str(result)
            self._refresh_all()
            self.page.run_task(self._sync_cloud, 25)
            self.page.pop_dialog()
            self._notify(verdict_txt.value, NEON_AMBER)

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_CARD,
            title=ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.GAVEL, color=NEON_ROSE),
                    ft.Text("SEC LITIGATION NOTICE", size=16, weight=ft.FontWeight.BOLD, color=NEON_ROSE),
                ],
            ),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    ft.Text(charges, size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text(f"Severity: {severity} | Est. Exposure: ${fine_est:,.2f}", size=12, color=NEON_AMBER),
                    verdict_txt,
                ],
            ),
            actions=[
                ft.Button("Settle", bgcolor=BG_ELEVATED, color=NEON_AMBER, on_click=lambda e: choose_action("settle")),
                ft.Button("Fight in Court", bgcolor=NEON_CYAN, color=BG_OBSIDIAN, on_click=lambda e: choose_action("fight")),
                ft.Button("Hire Elite Lawyer", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda e: choose_action("elite")),
            ],
        )
        self.page.show_dialog(dlg)

    # ==========================================================================
    # TAB 4: MARGIN BANK & LEGAL
    # ==========================================================================
    def _build_bank_legal_tab(self) -> ft.Control:
        nw = float(net_worth(self.state, self.stocks))
        debt = float(self.state.get("debt", 0.0))
        credit_limit = 3.0 * max(nw, 5000.0)
        apr_pct = float(get_dynamic_apr(debt, nw)) * 100.0
        tier = int(self.state.get("lawyer_tier", 1))

        tier_names = {1: "Public Defender", 2: "Corporate Counsel", 3: "Elite Firm"}
        tier_costs = {2: 15000.0, 3: 75000.0}

        def borrow(amt: float) -> None:
            res = take_loan(self.state, amt, nw)
            if isinstance(res, dict) and not res.get("ok", True):
                self._notify(str(res.get("message", "Loan denied.")), NEON_ROSE)
            else:
                self._notify(f"Borrowed ${amt:,.2f}", NEON_AMBER)
            self._refresh_all()
            self.page.run_task(self._sync_cloud, 0)

        def repay(amt: float) -> None:
            repay_loan(self.state, amt)
            self._notify("Loan payment processed.", NEON_EMERALD)
            self._refresh_all()
            self.page.run_task(self._sync_cloud, 5)

        def upgrade_lawyer() -> None:
            if tier >= 3:
                return
            next_tier = tier + 1
            cost = tier_costs[next_tier]
            if float(self.state["cash"]) < cost:
                self._notify(f"Need ${cost:,.2f} cash to retain {tier_names[next_tier]}.", NEON_ROSE)
                return
            self.state["cash"] = round(float(self.state["cash"]) - cost, 2)
            self.state["lawyer_tier"] = next_tier
            self._notify(f"Retained {tier_names[next_tier]}!", NEON_EMERALD)
            self._refresh_all()
            self.page.run_task(self._sync_cloud, 20)

        max_borrow = max(0.0, credit_limit - debt)

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, NEON_CYAN),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text("MARGIN BANK", size=14, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                            ft.Text(f"Current Debt: ${debt:,.2f}", size=15, weight=ft.FontWeight.BOLD, color=NEON_ROSE),
                            ft.Text(f"Max Credit Limit: ${credit_limit:,.2f}", size=12, color=TEXT_PRIMARY),
                            ft.Text(f"Live Dynamic APR: {apr_pct:.2f}%", size=12, color=NEON_AMBER),
                            ft.Row(
                                wrap=True,
                                spacing=6,
                                run_spacing=6,
                                controls=[
                                    ft.Button("+$5,000", bgcolor=BG_ELEVATED, color=NEON_AMBER, on_click=lambda e: borrow(5000.0)),
                                    ft.Button("+$25,000", bgcolor=BG_ELEVATED, color=NEON_AMBER, on_click=lambda e: borrow(25000.0)),
                                    ft.Button("MAX LOAN", bgcolor=NEON_AMBER, color=BG_OBSIDIAN, on_click=lambda e: borrow(max_borrow)),
                                ],
                            ),
                            ft.Row(
                                wrap=True,
                                spacing=6,
                                run_spacing=6,
                                controls=[
                                    ft.Button("-$5,000", bgcolor=BG_ELEVATED, color=NEON_EMERALD, on_click=lambda e: repay(5000.0)),
                                    ft.Button("PAY ALL DEBT", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda e: repay(debt)),
                                ],
                            ),
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, NEON_EMERALD),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text("LEGAL DEFENSE RETAINER", size=14, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                            ft.Text(f"Active Tier {tier}: {tier_names.get(tier, 'Public Defender')}", size=13, color=TEXT_PRIMARY),
                            ft.Button(
                                f"UPGRADE TO TIER {tier + 1} (${tier_costs[tier + 1]:,.0f})"
                                if tier < 3
                                else "MAX LEGAL TIER ACTIVE",
                                bgcolor=NEON_EMERALD if tier < 3 else BG_ELEVATED,
                                color=BG_OBSIDIAN if tier < 3 else TEXT_MUTED,
                                disabled=(tier >= 3),
                                on_click=lambda e: upgrade_lawyer(),
                            ),
                        ],
                    ),
                ),
            ],
        )

    # ==========================================================================
    # MAIN BUILD WITH CRASH-PROOF FALLBACK SHIELD
    # ==========================================================================
    def build(self) -> ft.Control:
        try:
            if _ENGINE_IMPORT_ERROR:
                raise RuntimeError(f"QDotMarket engine load error: {_ENGINE_IMPORT_ERROR}")

            header = ft.Container(
                bgcolor=BG_SURFACE,
                border=ft.Border.all(1, BORDER_SUBTLE),
                border_radius=12,
                padding=10,
                content=ft.Column(
                    spacing=6,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.IconButton(
                                            icon=ft.Icons.ARROW_BACK,
                                            icon_color=TEXT_PRIMARY,
                                            tooltip="Back to Launcher",
                                            on_click=lambda e: self._exit_bridge(),
                                        ),
                                        ft.Text("QDOT MARKET", size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ],
                                ),
                                ft.Row(
                                    spacing=8,
                                    controls=[
                                        self.day_lbl,
                                        self.sync_lbl,
                                    ],
                                ),
                            ],
                        ),
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            wrap=True,
                            spacing=10,
                            run_spacing=4,
                            controls=[
                                ft.Row(spacing=4, controls=[ft.Text("Cash:", size=11, color=TEXT_MUTED), self.cash_lbl]),
                                ft.Row(spacing=4, controls=[ft.Text("Net:", size=11, color=TEXT_MUTED), self.nw_lbl]),
                                ft.Row(spacing=4, controls=[ft.Text("Debt:", size=11, color=TEXT_MUTED), self.debt_lbl]),
                            ],
                        ),
                    ],
                ),
            )

            bottom_nav = ft.Container(
                bgcolor=BG_SURFACE,
                border=ft.Border.only(top=ft.BorderSide(1, BORDER_SUBTLE)),
                padding=ft.Padding(4, 6, 4, 24),
                content=self.nav_row,
            )

            self._update_header_metrics()
            self._render_nav()
            self._render_active_tab()
            self.page.run_task(self.initialize_save_state)

            return ft.Container(
                expand=True,
                bgcolor=BG_OBSIDIAN,
                padding=ft.Padding(10, 10, 10, 0),
                content=ft.Column(
                    expand=True,
                    spacing=8,
                    controls=[
                        header,
                        self.tab_body,
                        bottom_nav,
                    ],
                ),
            )

        except Exception as exc:
            return ft.Container(
                expand=True,
                bgcolor=BG_OBSIDIAN,
                alignment=ft.Alignment(0, 0),
                padding=20,
                content=ft.Container(
                    width=360,
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, NEON_ROSE),
                    border_radius=14,
                    padding=20,
                    content=ft.Column(
                        tight=True,
                        spacing=10,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.ERROR_OUTLINE, color=NEON_ROSE, size=38),
                            ft.Text("QDOT MARKET RECOVERY", size=16, weight=ft.FontWeight.BOLD, color=NEON_ROSE),
                            ft.Text(str(exc), size=12, color=TEXT_PRIMARY, text_align=ft.TextAlign.CENTER),
                            ft.Button(
                                "RETURN TO LAUNCHER",
                                bgcolor=NEON_EMERALD,
                                color=BG_OBSIDIAN,
                                on_click=lambda e: self._exit_bridge(),
                            ),
                        ],
                    ),
                ),
            )


def build_qdot_market_view(
    page: ft.Page,
    friend_id: str,
    on_exit: Callable[[], None],
    on_cloud_save: Optional[Callable[[str, Dict[str, Any], float, int], Any]] = None,
    on_cloud_load: Optional[Callable[[str], Any]] = None,
    initial_save: Optional[Dict[str, Any]] = None,
) -> ft.Control:
    bridge = QDotMarketBridge(
        page=page,
        friend_id=friend_id,
        on_exit=on_exit,
        on_cloud_save=on_cloud_save,
        on_cloud_load=on_cloud_load,
        initial_save=initial_save,
    )
    return bridge.build()


def launch_game(
    page: ft.Page,
    friend_id: str,
    on_exit: Callable[[], None],
    on_cloud_save: Optional[Callable[[str, Dict[str, Any], float, int], Any]] = None,
    on_cloud_load: Optional[Callable[[str], Any]] = None,
    initial_save: Optional[Dict[str, Any]] = None,
) -> ft.Control:
    return build_qdot_market_view(
        page=page,
        friend_id=friend_id,
        on_exit=on_exit,
        on_cloud_save=on_cloud_save,
        on_cloud_load=on_cloud_load,
        initial_save=initial_save,
    )