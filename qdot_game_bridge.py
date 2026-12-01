import os, tempfile
_WDIR = os.environ.get("FLET_APP_STORAGE_DATA") or tempfile.gettempdir()
os.makedirs(_WDIR, exist_ok=True)
"""
qdot_game_bridge.py  -  QDotMarket native console viewport
QDot Games  |  Quantum Console OS v4.2

Connects the launcher to the existing multi-folder bundle:
    games/QDotMarket/engine/core/market_data.py
    games/QDotMarket/engine/math/math_engine.py
and persists to:
    games/QDotMarket/saves/qdot_market_save.json

ENGINE CONTRACT
---------------
The bridge OWNS the save-state schema, so it keeps working regardless of how
your engine files shape their internals. It opportunistically calls these
OPTIONAL hooks when they exist (each wrapped in try/except, with a built-in
fallback):

  market_data : get_all_stocks() | get_stocks() | STOCKS | STOCK_DB | COMPANIES
                -> records with ticker/symbol, name/company, sector,
                   price/base_price, mu/drift, sigma/volatility
  math_engine : can_time_skip(state) -> bool | (bool, reason)
                calculate_net_worth(state) / net_worth(state) -> float
                get_borrow_apr(state) / margin_apr(state)     -> float
                sec_win_probability(state)                    -> float 0..1

State handed to those hooks (dict):
  day, cash, debt, lawyer_tier, holdings{ticker:{qty,avg}},
  prices{ticker:float}, history{ticker:[float]}, sec_case{fine}|None, apr
"""

import importlib
import json
import math
import random
import sys
from pathlib import Path

import flet as ft

import qdot_theme as T

# --------------------------------------------------------------------------- #
#  PATHS & CONSTANTS
# --------------------------------------------------------------------------- #
BASE_DIR = Path(__file__).resolve().parent
GAME_DIR = BASE_DIR / "games" / "QDotMarket"
SAVE_PATH = GAME_DIR / "saves" / "qdot_market_save.json"

SECTORS = ["ALL", "Tech", "Pharma", "Energy", "Finance", "Retail", "Crypto"]
PAGE_SIZE = 12
SKIPS = [(1, "+1D"), (7, "+7D"), (30, "+30D"), (90, "+90D"), (180, "+180D")]
LAWYER_TIERS = ["PRO BONO", "JUNIOR ASSOCIATE", "SENIOR PARTNER", "SHARK", "THE FIXER"]
LIQ_THRESHOLD = 0.75       # debt / gross assets that triggers a margin call
START_CASH = 10_000.0
HISTORY_CAP = 120
HISTORY_SEED = 40

_DEMO = [
    ("MCHD", "Macrohard Corp", "Tech"), ("PHBK", "Phacebook Inc", "Tech"),
    ("NVDA2", "Nvidium Graphics", "Tech"), ("PFZR", "Pfizzle Pharma", "Pharma"),
    ("MDRN", "Moderately Bio", "Pharma"), ("EXXN", "ExxOn Petroleum", "Energy"),
    ("SHLL", "Shellfish Oil & Gas", "Energy"), ("GLDM", "Goldman Slacks", "Finance"),
    ("JPMG", "JP Morgue Chase", "Finance"), ("WLMT", "Walmarket Stores", "Retail"),
    ("AMZN2", "Amazonia Prime Retail", "Retail"), ("DOGX", "DogeCoin Holdings", "Crypto"),
    ("BTCX", "BitCorn Exchange", "Crypto"), ("ETHR", "Etherium Labs", "Crypto"),
]


# --------------------------------------------------------------------------- #
#  ENGINE LOADING / ADAPTERS
# --------------------------------------------------------------------------- #
def _load_engine():
    if str(GAME_DIR) not in sys.path:
        sys.path.insert(0, str(GAME_DIR))
    md = me = None
    notes = []
    try:
        md = importlib.import_module("engine.core.market_data")
    except Exception as e:  # noqa: BLE001
        notes.append(f"market_data not loaded ({type(e).__name__})")
    try:
        me = importlib.import_module("engine.math.math_engine")
    except Exception as e:  # noqa: BLE001
        notes.append(f"math_engine not loaded ({type(e).__name__})")
    return md, me, notes


def _g(o, *keys, default=None):
    for k in keys:
        if isinstance(o, dict):
            if k in o and o[k] is not None:
                return o[k]
        elif hasattr(o, k):
            v = getattr(o, k)
            if v is not None:
                return v
    return default


def _norm_sector(s) -> str:
    low = str(s or "").lower()
    for sec in SECTORS[1:]:
        if sec.lower()[:5] in low:
            return sec
    return str(s).title() if s else "Tech"


def _num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _extract_stocks(md) -> list:
    raw = None
    if md is not None:
        for name in ("get_all_stocks", "get_stocks", "load_stocks", "get_companies"):
            fn = getattr(md, name, None)
            if callable(fn):
                try:
                    raw = fn()
                    break
                except Exception:  # noqa: BLE001
                    pass
        if raw is None:
            for name in ("STOCKS", "STOCK_DB", "COMPANIES", "STOCK_LIST", "STOCK_DATA", "MARKET"):
                if hasattr(md, name):
                    raw = getattr(md, name)
                    break
    if isinstance(raw, dict):
        items = []
        for k, v in raw.items():
            if isinstance(v, dict):
                d = dict(v)
                d.setdefault("ticker", k)
                items.append(d)
            else:
                items.append(v)
        raw = items

    out = []
    for r in raw or []:
        if isinstance(r, (list, tuple)):
            r = dict(zip(("ticker", "name", "sector", "price", "mu", "sigma"), r))
        ticker = str(_g(r, "ticker", "symbol", "id", default="") or "")
        if not ticker:
            continue
        rng = random.Random(ticker)
        out.append(
            {
                "ticker": ticker,
                "name": str(_g(r, "name", "company", "company_name", default=ticker)),
                "sector": _norm_sector(_g(r, "sector", "industry", "category")),
                "base": _num(_g(r, "price", "base_price", "start_price", "initial_price"), rng.uniform(20, 300)),
                "mu": _num(_g(r, "mu", "drift"), rng.uniform(0.02, 0.18)),
                "sigma": _num(_g(r, "sigma", "volatility", "vol"), rng.uniform(0.15, 0.80)),
            }
        )
    if not out:  # standalone demo universe so the UI is always testable
        for t, n, s in _DEMO:
            rng = random.Random(t)
            out.append(
                {"ticker": t, "name": n, "sector": s, "base": rng.uniform(20, 300),
                 "mu": rng.uniform(0.02, 0.18), "sigma": rng.uniform(0.15, 0.80)}
            )
    return out


def _gbm(price, mu, sigma, rng, dt=1 / 252):
    z = rng.gauss(0, 1)
    p = price * math.exp((mu - 0.5 * sigma ** 2) * dt + sigma * math.sqrt(dt) * z)
    if rng.random() < 0.004:  # jump-diffusion event
        p *= 1 + rng.choice((-1, 1)) * rng.uniform(0.05, 0.18)
    return max(0.5, p)


# --------------------------------------------------------------------------- #
#  FORMATTING
# --------------------------------------------------------------------------- #
def money(v: float, short: bool = True) -> str:
    sign = "-" if v < 0 else ""
    a = abs(v)
    if short and a >= 1_000_000_000:
        return f"{sign}${a / 1e9:.2f}B"
    if short and a >= 1_000_000:
        return f"{sign}${a / 1e6:.2f}M"
    return f"{sign}${a:,.2f}" if a < 1000 else f"{sign}${a:,.0f}"


# --------------------------------------------------------------------------- #
#  THE GAME VIEWPORT
# --------------------------------------------------------------------------- #
class QDotMarketGame:
    def __init__(self, page: ft.Page, on_exit=None):
        self.page = page
        self.on_exit = on_exit
        self.rng = random.Random()
        self.md, self.me, self.engine_notes = _load_engine()
        self.stocks = _extract_stocks(self.md)
        self.by_ticker = {s["ticker"]: s for s in self.stocks}

        self.state = self._load_or_new()

        # UI state
        self.tab = 0
        self.sector = "ALL"
        self.query = ""
        self.pg = 0
        self.selected = None
        self.note = None  # (message, color, icon)
        self._dlg = None
        self.qty_field = None
        self.amount_field = None

        self.header = ft.Container()
        self.telemetry = ft.Row(wrap=True, spacing=8, run_spacing=8)
        self.subnav = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8)
        self.note_box = ft.Container(visible=False)
        self.body = ft.Container(expand=True)

        self.root = ft.Column(
            [
                self._build_header(),
                self.telemetry,
                self.subnav,
                self.note_box,
                self.body,
            ],
            expand=True,
            spacing=10,
        )
        self._render()

    # ------------------------------------------------------------------ #
    #  state / persistence
    # ------------------------------------------------------------------ #
    def _new_state(self) -> dict:
        prices, history = {}, {}
        for s in self.stocks:
            rng = random.Random(s["ticker"] + "seed")
            p, h = s["base"], []
            for _ in range(HISTORY_SEED):
                p = _gbm(p, s["mu"], s["sigma"], rng, dt=1 / 60)
                h.append(round(p, 2))
            prices[s["ticker"]] = h[-1]
            history[s["ticker"]] = h
        return {
            "day": 1, "cash": START_CASH, "debt": 0.0, "lawyer_tier": 0,
            "holdings": {}, "prices": prices, "history": history,
            "sec_case": None, "apr": 0.06,
        }

    def _load_or_new(self) -> dict:
        state = self._new_state()
        try:
            if SAVE_PATH.exists():
                saved = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
                for k in ("day", "cash", "debt", "lawyer_tier", "holdings", "sec_case", "apr"):
                    if k in saved:
                        state[k] = saved[k]
                state["prices"].update({k: v for k, v in saved.get("prices", {}).items() if k in state["prices"]})
                for k, v in saved.get("history", {}).items():
                    if k in state["history"] and isinstance(v, list) and v:
                        state["history"][k] = v
        except Exception as e:  # noqa: BLE001
            self.engine_notes.append(f"save unreadable ({type(e).__name__}); started fresh")
        return state

    def save(self) -> None:
        try:
            SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
            SAVE_PATH.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            self._set_note(f"Save failed: {type(e).__name__}", T.DANGER, ft.Icons.ERROR_OUTLINE)

    # ------------------------------------------------------------------ #
    #  engine-backed calculations (hook first, fallback second)
    # ------------------------------------------------------------------ #
    def _hook(self, names, default):
        if self.me is None:
            return default
        for n in names:
            fn = getattr(self.me, n, None)
            if callable(fn):
                try:
                    r = fn(self.state)
                    if r is not None:
                        return r
                except Exception:  # noqa: BLE001
                    pass
        return default

    def holdings_value(self) -> float:
        return sum(h["qty"] * self.state["prices"].get(t, 0) for t, h in self.state["holdings"].items())

    def net_worth(self) -> float:
        fallback = self.state["cash"] + self.holdings_value() - self.state["debt"]
        r = self._hook(("calculate_net_worth", "net_worth", "compute_net_worth"), fallback)
        return float(r) if isinstance(r, (int, float)) else fallback

    def risk_ratio(self) -> float:
        assets = self.state["cash"] + self.holdings_value()
        return self.state["debt"] / assets if assets > 0 else (1.0 if self.state["debt"] > 0 else 0.0)

    def apr(self) -> float:
        fallback = 0.06 + 0.12 * min(1.0, self.risk_ratio() / LIQ_THRESHOLD)
        r = self._hook(("get_borrow_apr", "margin_apr", "borrow_apr"), fallback)
        return float(r) if isinstance(r, (int, float)) else fallback

    def win_prob(self) -> float:
        fallback = 0.25 + 0.12 * self.state["lawyer_tier"]
        r = self._hook(("sec_win_probability", "litigation_win_probability"), fallback)
        r = float(r) if isinstance(r, (int, float)) else fallback
        return max(0.05, min(0.95, r))

    def can_time_skip(self):
        """Returns (ok, reason). Engine hook first, local rule always applies."""
        ok, reason = True, ""
        r = self._hook(("can_time_skip",), True)
        if isinstance(r, (tuple, list)):
            ok = bool(r[0])
            reason = str(r[1]) if len(r) > 1 and r[1] else ""
        else:
            ok = bool(r)
        if self.state.get("sec_case"):
            ok, reason = False, "An SEC case is pending. Resolve it in the Courtroom before skipping time."
        if not ok and not reason:
            reason = "Time skip is locked."
        return ok, reason

    def _pct_change(self, ticker: str) -> float:
        h = self.state["history"].get(ticker, [])
        if len(h) < 2 or h[-2] == 0:
            return 0.0
        return (h[-1] / h[-2] - 1) * 100

    # ------------------------------------------------------------------ #
    #  game actions
    # ------------------------------------------------------------------ #
    def _set_note(self, msg, color=T.ACCENT_SECONDARY, icon=ft.Icons.INFO_OUTLINE):
        self.note = (msg, color, icon)

    def _pay(self, amount: float):
        s = self.state
        if s["cash"] >= amount:
            s["cash"] -= amount
        else:
            s["debt"] += amount - s["cash"]
            s["cash"] = 0.0

    def _parse_int(self, field, default=1) -> int:
        try:
            return max(1, int(float((field.value or "").strip() or default)))
        except Exception:  # noqa: BLE001
            return default

    def _parse_amount(self, field) -> float:
        try:
            return max(0.0, float((field.value or "").replace(",", "").replace("$", "").strip()))
        except Exception:  # noqa: BLE001
            return 0.0

    def buy(self, ticker):
        qty = self._parse_int(self.qty_field)
        price = self.state["prices"][ticker]
        cost = price * qty
        if cost > self.state["cash"]:
            self._set_note(f"Insufficient liquid cash. Order needs {money(cost)}.", T.DANGER, ft.Icons.ERROR_OUTLINE)
        else:
            self.state["cash"] -= cost
            h = self.state["holdings"].setdefault(ticker, {"qty": 0, "avg": 0.0})
            h["avg"] = (h["avg"] * h["qty"] + cost) / (h["qty"] + qty)
            h["qty"] += qty
            self._set_note(f"BUY filled: {qty} x {ticker} @ {money(price)}", T.ACCENT_PRIMARY, ft.Icons.CHECK_CIRCLE)
            self.save()
        self._render()

    def sell(self, ticker):
        qty = self._parse_int(self.qty_field)
        h = self.state["holdings"].get(ticker)
        if not h or h["qty"] < qty:
            self._set_note("Not enough shares to sell.", T.DANGER, ft.Icons.ERROR_OUTLINE)
        else:
            price = self.state["prices"][ticker]
            self.state["cash"] += price * qty
            h["qty"] -= qty
            pl = (price - h["avg"]) * qty
            if h["qty"] == 0:
                del self.state["holdings"][ticker]
            self._set_note(
                f"SELL filled: {qty} x {ticker} @ {money(price)}  |  realized {money(pl)}",
                T.ACCENT_PRIMARY if pl >= 0 else T.WARNING,
                ft.Icons.CHECK_CIRCLE,
            )
            self.save()
        self._render()

    def skip_time(self, days: int):
        ok, reason = self.can_time_skip()
        if not ok:
            self._set_note(reason, T.DANGER, ft.Icons.LOCK)
            self._render()
            return
        s = self.state
        elapsed = 0
        events = []
        for _ in range(days):
            elapsed += 1
            s["day"] += 1
            for st in self.stocks:
                t = st["ticker"]
                p = _gbm(s["prices"][t], st["mu"], st["sigma"], self.rng)
                s["prices"][t] = round(p, 2)
                h = s["history"][t]
                h.append(round(p, 2))
                if len(h) > HISTORY_CAP:
                    del h[0]
            if s["debt"] > 0:
                s["debt"] *= 1 + self.apr() / 365
                assets = s["cash"] + self.holdings_value()
                if s["debt"] > LIQ_THRESHOLD * assets:
                    proceeds = self.holdings_value()
                    s["cash"] += proceeds
                    s["holdings"] = {}
                    repay = min(s["cash"], s["debt"])
                    s["cash"] -= repay
                    s["debt"] -= repay
                    events.append("MARGIN CALL: all positions liquidated")
                    break
            hv = self.holdings_value()
            if hv > 0 and not s["sec_case"] and self.rng.random() < 0.004:
                s["sec_case"] = {"fine": round(0.08 * hv + 500, 2)}
                events.append("SEC investigation opened")
                break
        s["apr"] = self.apr()
        msg = f"Advanced {elapsed} day(s). Now day {s['day']}."
        if events:
            msg += "  " + "  |  ".join(events)
        self._set_note(msg, T.DANGER if events else T.ACCENT_SECONDARY,
                       ft.Icons.WARNING_AMBER_ROUNDED if events else ft.Icons.FAST_FORWARD)
        self.save()
        self._render()

    def borrow(self):
        amt = self._parse_amount(self.amount_field)
        s = self.state
        capacity = max(0.0, 0.5 * (s["cash"] + self.holdings_value()) - s["debt"])
        if amt <= 0:
            self._set_note("Enter an amount.", T.WARNING, ft.Icons.INFO_OUTLINE)
        elif amt > capacity:
            self._set_note(f"Exceeds margin capacity ({money(capacity)}).", T.DANGER, ft.Icons.ERROR_OUTLINE)
        else:
            s["cash"] += amt
            s["debt"] += amt
            s["apr"] = self.apr()
            self._set_note(f"Borrowed {money(amt)} at {self.apr() * 100:.1f}% APR.", T.WARNING, ft.Icons.PAYMENTS)
            self.save()
        self._render()

    def repay(self):
        amt = self._parse_amount(self.amount_field)
        s = self.state
        amt = min(amt, s["debt"], s["cash"])
        if amt <= 0:
            self._set_note("Nothing to repay (check debt and cash).", T.WARNING, ft.Icons.INFO_OUTLINE)
        else:
            s["cash"] -= amt
            s["debt"] -= amt
            self._set_note(f"Repaid {money(amt)}.", T.ACCENT_PRIMARY, ft.Icons.CHECK_CIRCLE)
            self.save()
        self._render()

    def hire_lawyer(self):
        s = self.state
        tier = s["lawyer_tier"]
        if tier >= len(LAWYER_TIERS) - 1:
            self._set_note("Legal team already at maximum tier.", T.ACCENT_SECONDARY, ft.Icons.GAVEL)
        else:
            cost = 5000 * (tier + 1) ** 2
            if s["cash"] < cost:
                self._set_note(f"Retainer costs {money(cost)}. Insufficient cash.", T.DANGER, ft.Icons.ERROR_OUTLINE)
            else:
                s["cash"] -= cost
                s["lawyer_tier"] += 1
                self._set_note(f"Retained {LAWYER_TIERS[s['lawyer_tier']]}.", T.ACCENT_PRIMARY, ft.Icons.GAVEL)
                self.save()
        self._render()

    # ---- SEC courtroom -------------------------------------------------
    def open_court(self):
        case = self.state.get("sec_case")
        if not case:
            self._set_note("No active SEC case.", T.ACCENT_SECONDARY, ft.Icons.GAVEL)
            self._render()
            return
        wp = self.win_prob()
        fine = case["fine"]
        content = ft.Container(
            width=300,
            content=ft.Column(
                [
                    T.txt("The SEC alleges market manipulation. Choose your plea.", 12, T.TEXT_MUTED),
                    T.stat_gauge("Win probability", wp, T.ACCENT_PRIMARY if wp >= 0.5 else T.WARNING,
                                 f"{wp * 100:.0f}%", f"Legal team: {LAWYER_TIERS[self.state['lawyer_tier']]}"),
                    ft.Row([T.label("Settle cost"), T.txt(money(fine * 0.4), 13, T.WARNING, ft.FontWeight.W_800)],
                           alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    ft.Row([T.label("Loss penalty"), T.txt(money(fine * 1.5), 13, T.DANGER, ft.FontWeight.W_800)],
                           alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ],
                spacing=12,
                tight=True,
            ),
        )
        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=T.BG_SURFACE,
            shape=ft.RoundedRectangleBorder(radius=16),
            title=ft.Row([ft.Icon(ft.Icons.GAVEL, color=T.DANGER, size=22),
                          T.title("SEC COURTROOM", 16, T.DANGER)], spacing=8),
            content=content,
            actions=[
                T.neon_button("SETTLE", ft.Icons.HANDSHAKE, T.WARNING, lambda e: self._resolve_case("settle")),
                T.neon_button("FIGHT IN COURT", ft.Icons.BALANCE, T.DANGER, lambda e: self._resolve_case("fight"),
                              filled=True),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._dlg = dlg
        self.page.overlay.append(dlg)
        dlg.open = True
        self.page.update()

    def _close_dialog(self):
        if self._dlg is not None:
            self._dlg.open = False
            self.page.update()
            try:
                self.page.overlay.remove(self._dlg)
            except ValueError:
                pass
            self._dlg = None

    def _resolve_case(self, choice: str):
        case = self.state.get("sec_case")
        self._close_dialog()
        if not case:
            return
        fine = case["fine"]
        if choice == "settle":
            self._pay(fine * 0.4)
            self._set_note(f"Settled for {money(fine * 0.4)}. Case closed.", T.WARNING, ft.Icons.HANDSHAKE)
        elif self.rng.random() < self.win_prob():
            self._set_note("VERDICT: Case dismissed. No penalty.", T.ACCENT_PRIMARY, ft.Icons.CHECK_CIRCLE)
        else:
            self._pay(fine * 1.5)
            self._set_note(f"VERDICT: Guilty. Penalty {money(fine * 1.5)} applied.", T.DANGER, ft.Icons.GAVEL)
        self.state["sec_case"] = None
        self.save()
        self._render()

    # ------------------------------------------------------------------ #
    #  navigation
    # ------------------------------------------------------------------ #
    def goto(self, tab: int, ticker: str = None):
        self.tab = tab
        if ticker:
            self.selected = ticker
        self.note = None
        self._render()

    def exit_game(self):
        self.save()
        if self.on_exit:
            self.on_exit()

    # ------------------------------------------------------------------ #
    #  rendering
    # ------------------------------------------------------------------ #
    def _build_header(self) -> ft.Control:
        return ft.Row(
            [
                ft.Row(
                    [
                        T.icon_badge(ft.Icons.CANDLESTICK_CHART, T.ACCENT_PRIMARY, 40),
                        ft.Column(
                            [T.title("QDOT MARKET", 16), T.label("Quant Exchange", T.ACCENT_SECONDARY, 9)],
                            spacing=0, tight=True,
                        ),
                    ],
                    spacing=10,
                ),
                T.neon_button("EXIT TO CONSOLE", ft.Icons.EXIT_TO_APP, T.DANGER,
                              lambda e: self.exit_game(), height=38),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _render_telemetry(self):
        s = self.state
        w = 112
        debt_color = T.DANGER if s["debt"] > 0 else T.TEXT_MUTED
        self.telemetry.controls = [
            T.stat_tile(ft.Icons.CALENDAR_TODAY, "Day", str(s["day"]), T.ACCENT_SECONDARY, width=w),
            T.stat_tile(ft.Icons.PAYMENTS, "Liquid Cash", money(s["cash"]), T.ACCENT_PRIMARY, width=w + 14),
            T.stat_tile(ft.Icons.ACCOUNT_BALANCE, "Net Worth", money(self.net_worth()), T.ACCENT_PRIMARY, width=w + 14),
            T.stat_tile(ft.Icons.MONEY_OFF, "Debt", money(s["debt"]), debt_color, width=w),
            T.stat_tile(ft.Icons.GAVEL, "Lawyer Tier", f"T{s['lawyer_tier']}", T.WARNING, width=w),
        ]

    def _render_subnav(self):
        tabs = [
            ("EXCHANGE", ft.Icons.STOREFRONT),
            ("INSPECTOR", ft.Icons.SHOW_CHART),
            ("PORTFOLIO", ft.Icons.PIE_CHART),
            ("BANK & TIME", ft.Icons.ACCOUNT_BALANCE),
        ]
        pills = []
        for i, (name, icon) in enumerate(tabs):
            active = i == self.tab
            c = T.ACCENT_PRIMARY if active else T.TEXT_MUTED
            pills.append(
                ft.Container(
                    content=ft.Row(
                        [ft.Icon(icon, color=T.BG_VOID if active else c, size=16),
                         T.txt(name, 11, T.BG_VOID if active else c, ft.FontWeight.W_700, ls=1)],
                        spacing=6, tight=True,
                    ),
                    padding=pad_h(12, 9),
                    bgcolor=T.ACCENT_PRIMARY if active else T.BG_ELEVATED,
                    border=T.border_all(1, T.alpha(T.ACCENT_PRIMARY, 0.9) if active else T.BORDER_SUBTLE),
                    border_radius=T.radius(10),
                    shadow=T.glow(T.ACCENT_PRIMARY, 0.4, 12) if active else None,
                    on_click=lambda e, i=i: self.goto(i),
                    ink=True,
                )
            )
        self.subnav.controls = pills

    def _render_note(self):
        if self.note:
            msg, color, icon = self.note
            self.note_box.content = T.alert_banner(msg, color, icon)
            self.note_box.visible = True
        else:
            self.note_box.content = None
            self.note_box.visible = False

    def _render(self):
        self._render_telemetry()
        self._render_subnav()
        self._render_note()
        views = [self._view_exchange, self._view_inspector, self._view_portfolio, self._view_bank]
        self.body.content = views[self.tab]()
        self.page.update()

    # ---- view 1: exchange floor ---------------------------------------
    def _filtered(self):
        q = self.query.strip().lower()
        out = []
        for s in self.stocks:
            if self.sector != "ALL" and s["sector"] != self.sector:
                continue
            if q and q not in s["name"].lower() and q not in s["ticker"].lower():
                continue
            out.append(s)
        return out

    def _stock_row(self, s) -> ft.Container:
        t = s["ticker"]
        price = self.state["prices"][t]
        owned = self.state["holdings"].get(t)
        left = [
            T.txt(s["name"], 14, T.TEXT_PRIMARY, ft.FontWeight.W_700),
            ft.Row(
                [T.txt(t, 11, T.ACCENT_SECONDARY, ft.FontWeight.W_700, ls=1),
                 T.badge(s["sector"], T.TEXT_MUTED)]
                + ([T.badge(f"{owned['qty']} held", T.ACCENT_PRIMARY, ft.Icons.INVENTORY_2)] if owned else []),
                spacing=6, wrap=True, run_spacing=4,
            ),
        ]
        return T.cyber_card(
            ft.Row(
                [
                    ft.Column(left, spacing=4, expand=True),
                    ft.Column(
                        [T.txt(money(price), 15, T.TEXT_PRIMARY, ft.FontWeight.W_800),
                         T.delta_pill(self._pct_change(t))],
                        spacing=4, horizontal_alignment=ft.CrossAxisAlignment.END,
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            border_color=T.ACCENT_PRIMARY if self._pct_change(t) >= 0 else T.DANGER,
            padding=12,
            glow_on=False,
            on_click=lambda e, t=t: self.goto(1, t),
        )

    def _view_exchange(self) -> ft.Control:
        search = ft.TextField(
            value=self.query,
            hint_text="Search company or ticker",
            prefix_icon=ft.Icons.SEARCH,
            bgcolor=T.BG_ELEVATED,
            border_color=T.BORDER_SUBTLE,
            focused_border_color=T.ACCENT_SECONDARY,
            color=T.TEXT_PRIMARY,
            border_radius=12,
            text_size=14,
            content_padding=T.pad_sym(12, 10),
            on_change=self._on_search,
        )

        chips = []
        for sec in SECTORS:
            active = sec == self.sector
            chips.append(
                ft.Container(
                    content=T.txt(sec.upper(), 11, T.BG_VOID if active else T.TEXT_MUTED, ft.FontWeight.W_700, ls=1),
                    padding=T.pad_sym(14, 7),
                    bgcolor=T.ACCENT_SECONDARY if active else T.BG_ELEVATED,
                    border=T.border_all(1, T.ACCENT_SECONDARY if active else T.BORDER_SUBTLE),
                    border_radius=T.radius(20),
                    on_click=lambda e, sec=sec: self._set_sector(sec),
                    ink=True,
                )
            )

        self.list_col = ft.Column(spacing=8)
        self.pager = ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=14)
        self._fill_list()
        return ft.Column(
            [search, ft.Row(chips, scroll=ft.ScrollMode.AUTO, spacing=8), self.list_col, self.pager],
            scroll=ft.ScrollMode.AUTO, expand=True, spacing=10,
        )

    def _fill_list(self):
        items = self._filtered()
        pages = max(1, math.ceil(len(items) / PAGE_SIZE))
        self.pg = max(0, min(self.pg, pages - 1))
        chunk = items[self.pg * PAGE_SIZE:(self.pg + 1) * PAGE_SIZE]
        if chunk:
            self.list_col.controls = [self._stock_row(s) for s in chunk]
        else:
            self.list_col.controls = [
                T.cyber_card(
                    ft.Column([ft.Icon(ft.Icons.SEARCH, color=T.TEXT_MUTED, size=28),
                               T.txt("No listings match this filter.", 13, T.TEXT_MUTED)],
                              horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    T.TEXT_MUTED, glow_on=False)
            ]
        prev_ok, next_ok = self.pg > 0, self.pg < pages - 1
        self.pager.controls = [
            T.neon_button("PREV", ft.Icons.CHEVRON_LEFT, T.ACCENT_SECONDARY, lambda e: self._page_to(-1),
                          disabled=not prev_ok, height=38),
            T.txt(f"{self.pg + 1} / {pages}   ({len(items)} listings)", 11, T.TEXT_MUTED, ft.FontWeight.W_600, ls=1),
            T.neon_button("NEXT", ft.Icons.CHEVRON_RIGHT, T.ACCENT_SECONDARY, lambda e: self._page_to(1),
                          disabled=not next_ok, height=38),
        ]

    def _on_search(self, e):
        self.query = e.control.value or ""
        self.pg = 0
        self._fill_list()
        self.page.update()

    def _set_sector(self, sec):
        self.sector = sec
        self.pg = 0
        self.note = None
        self._render()

    def _page_to(self, d):
        self.pg += d
        self._fill_list()
        self.page.update()

    # ---- view 2: stock deep-dive ---------------------------------------
    def _view_inspector(self) -> ft.Control:
        t = self.selected
        if not t or t not in self.by_ticker:
            return ft.Column(
                [T.cyber_card(
                    ft.Column(
                        [ft.Icon(ft.Icons.SHOW_CHART, color=T.ACCENT_SECONDARY, size=34),
                         T.txt("No company selected", 15, T.TEXT_PRIMARY, ft.FontWeight.W_700),
                         T.txt("Pick a listing on the Exchange floor to open its inspector.", 12, T.TEXT_MUTED),
                         T.neon_button("OPEN EXCHANGE", ft.Icons.STOREFRONT, T.ACCENT_PRIMARY,
                                       lambda e: self.goto(0))],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    T.ACCENT_SECONDARY)],
                expand=True,
            )
        s = self.by_ticker[t]
        price = self.state["prices"][t]
        hist = self.state["history"][t][-30:]
        held = self.state["holdings"].get(t)

        # --- bar chart built from Containers
        lo, hi = min(hist), max(hist)
        span = (hi - lo) or 1.0
        bars = []
        for i, p in enumerate(hist):
            up = i == 0 or p >= hist[i - 1]
            c = T.ACCENT_PRIMARY if up else T.DANGER
            bars.append(
                ft.Container(
                    expand=True,
                    height=10 + (p - lo) / span * 120,
                    bgcolor=T.alpha(c, 0.85),
                    border_radius=T.radius_top(3),
                    tooltip=money(p),
                )
            )
        chart = ft.Container(
            content=ft.Column(
                [
                    ft.Row([T.label(f"Last {len(hist)} sessions"),
                            T.txt(f"HI {money(hi)}   LO {money(lo)}", 10, T.TEXT_MUTED, ft.FontWeight.W_600)],
                           alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    ft.Row(bars, spacing=2, height=135, vertical_alignment=ft.CrossAxisAlignment.END),
                ],
                spacing=8,
            ),
        )

        mu_frac = (s["mu"] + 0.2) / 0.6
        sg_frac = s["sigma"] / 1.2
        self.qty_field = ft.TextField(
            value="1", label="Quantity", keyboard_type=ft.KeyboardType.NUMBER,
            bgcolor=T.BG_ELEVATED, border_color=T.BORDER_SUBTLE, focused_border_color=T.ACCENT_PRIMARY,
            color=T.TEXT_PRIMARY, border_radius=10, text_size=14, content_padding=T.pad_sym(12, 8),
            width=130,
        )

        def preset(n):
            return T.badge(f"x{n}", T.ACCENT_SECONDARY)

        presets = ft.Row(
            [ft.Container(content=preset(n), on_click=lambda e, n=n: self._set_qty(n), ink=True) for n in (1, 10, 100, 1000)],
            spacing=6,
        )

        pos_lines = [T.stat_tile(ft.Icons.INVENTORY_2, "Shares", str(held["qty"]) if held else "0",
                                 T.ACCENT_SECONDARY, expand=True)]
        if held:
            pl = (price - held["avg"]) * held["qty"]
            pos_lines.append(T.stat_tile(ft.Icons.INSIGHTS, "Unrealized P/L", money(pl),
                                         T.ACCENT_PRIMARY if pl >= 0 else T.DANGER, expand=True))

        return ft.Column(
            [
                ft.Row(
                    [
                        T.neon_button("BACK", ft.Icons.ARROW_BACK, T.ACCENT_SECONDARY, lambda e: self.goto(0), height=36),
                        T.badge(s["sector"], T.TEXT_MUTED),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                T.cyber_card(
                    ft.Column(
                        [
                            T.txt(s["name"], 20, T.TEXT_PRIMARY, ft.FontWeight.W_800),
                            ft.Row(
                                [T.txt(t, 12, T.ACCENT_SECONDARY, ft.FontWeight.W_700, ls=2),
                                 ft.Container(expand=True),
                                 T.txt(money(price), 24, T.TEXT_PRIMARY, ft.FontWeight.W_900),
                                 T.delta_pill(self._pct_change(t))],
                                vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8,
                            ),
                            chart,
                        ],
                        spacing=10,
                    ),
                    T.ACCENT_PRIMARY,
                ),
                T.cyber_card(
                    ft.Column(
                        [
                            T.stat_gauge("Drift (\u03bc)", mu_frac, T.ACCENT_PRIMARY, f"{s['mu'] * 100:+.1f}%",
                                         "Annualized expected return"),
                            T.stat_gauge("Volatility (\u03c3)", sg_frac,
                                         T.DANGER if s["sigma"] > 0.7 else (T.WARNING if s["sigma"] > 0.4 else T.ACCENT_SECONDARY),
                                         f"{s['sigma'] * 100:.0f}%", "Annualized standard deviation"),
                        ],
                        spacing=14,
                    ),
                    T.ACCENT_SECONDARY,
                ),
                ft.Row(pos_lines, spacing=8),
                T.cyber_card(
                    ft.Column(
                        [
                            T.section_header("Order Ticket", ft.Icons.BOLT, T.WARNING),
                            ft.Row([self.qty_field, presets], spacing=10, wrap=True,
                                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            ft.Row(
                                [
                                    T.neon_button("BUY", ft.Icons.TRENDING_UP, T.ACCENT_PRIMARY,
                                                  lambda e: self.buy(t), filled=True, expand=True),
                                    T.neon_button("SELL", ft.Icons.TRENDING_DOWN, T.DANGER,
                                                  lambda e: self.sell(t), filled=True, expand=True),
                                ],
                                spacing=10,
                            ),
                        ],
                        spacing=12,
                    ),
                    T.WARNING,
                ),
            ],
            scroll=ft.ScrollMode.AUTO, expand=True, spacing=10,
        )

    def _set_qty(self, n):
        if self.qty_field is not None:
            self.qty_field.value = str(n)
            self.page.update()

    # ---- view 3: portfolio & risk ----------------------------------------
    def _view_portfolio(self) -> ft.Control:
        s = self.state
        hv = self.holdings_value()
        invested = sum(h["qty"] * h["avg"] for h in s["holdings"].values())
        total_pl = hv - invested
        ratio = self.risk_ratio()
        gauge_frac = min(1.0, ratio / LIQ_THRESHOLD)
        zone, zc = ("SAFE", T.ACCENT_PRIMARY)
        if gauge_frac > 0.85:
            zone, zc = "CRITICAL", T.DANGER
        elif gauge_frac > 0.60:
            zone, zc = "ELEVATED", T.WARNING

        rows = []
        for t, h in sorted(s["holdings"].items()):
            info = self.by_ticker.get(t, {"name": t})
            p = s["prices"].get(t, 0)
            pl = (p - h["avg"]) * h["qty"]
            plp = (p / h["avg"] - 1) * 100 if h["avg"] else 0
            c = T.ACCENT_PRIMARY if pl >= 0 else T.DANGER
            rows.append(
                T.cyber_card(
                    ft.Row(
                        [
                            ft.Column(
                                [T.txt(info["name"], 14, T.TEXT_PRIMARY, ft.FontWeight.W_700),
                                 T.txt(f"{t}  |  {h['qty']} sh  |  avg {money(h['avg'])}  |  last {money(p)}",
                                       11, T.TEXT_MUTED)],
                                spacing=3, expand=True),
                            ft.Column(
                                [T.txt(money(pl), 14, c, ft.FontWeight.W_800), T.delta_pill(plp)],
                                spacing=4, horizontal_alignment=ft.CrossAxisAlignment.END),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    c, padding=12, glow_on=False, on_click=lambda e, t=t: self.goto(1, t),
                )
            )
        if not rows:
            rows = [T.cyber_card(
                ft.Column([ft.Icon(ft.Icons.PIE_CHART, color=T.TEXT_MUTED, size=30),
                           T.txt("No open positions. Buy a stock from the Exchange.", 12, T.TEXT_MUTED)],
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
                T.TEXT_MUTED, glow_on=False)]

        return ft.Column(
            [
                ft.Row(
                    [T.stat_tile(ft.Icons.INSIGHTS, "Holdings Value", money(hv), T.ACCENT_SECONDARY, expand=True),
                     T.stat_tile(ft.Icons.TRENDING_UP, "Unrealized P/L", money(total_pl),
                                 T.ACCENT_PRIMARY if total_pl >= 0 else T.DANGER, expand=True)],
                    spacing=8),
                T.cyber_card(
                    ft.Column(
                        [
                            T.section_header("Margin Liquidation Risk", ft.Icons.SECURITY, zc,
                                             trailing=T.badge(zone, zc)),
                            ft.ProgressBar(value=gauge_frac, color=zc, bgcolor=T.alpha(zc, 0.12), bar_height=14),
                            T.segmented_gauge(gauge_frac),
                            ft.Row(
                                [T.txt(f"Debt / assets: {ratio * 100:.1f}%", 11, T.TEXT_MUTED),
                                 T.txt(f"Margin call at {LIQ_THRESHOLD * 100:.0f}%", 11, T.TEXT_MUTED)],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        ],
                        spacing=10),
                    zc),
                T.section_header("Open Positions", ft.Icons.PIE_CHART, T.ACCENT_SECONDARY),
                *rows,
            ],
            scroll=ft.ScrollMode.AUTO, expand=True, spacing=10,
        )

    # ---- view 4: time-skip & banking --------------------------------------
    def _view_bank(self) -> ft.Control:
        s = self.state
        skip_buttons = [
            T.neon_button(lbl, ft.Icons.FAST_FORWARD, T.ACCENT_SECONDARY,
                          lambda e, d=d: self.skip_time(d), width=96, height=42)
            for d, lbl in SKIPS
        ]
        capacity = max(0.0, 0.5 * (s["cash"] + self.holdings_value()) - s["debt"])
        self.amount_field = ft.TextField(
            hint_text="Amount (USD)", prefix_icon=ft.Icons.PAYMENTS, keyboard_type=ft.KeyboardType.NUMBER,
            bgcolor=T.BG_ELEVATED, border_color=T.BORDER_SUBTLE, focused_border_color=T.WARNING,
            color=T.TEXT_PRIMARY, border_radius=10, text_size=14, content_padding=T.pad_sym(12, 8),
        )
        case = s.get("sec_case")
        tier = s["lawyer_tier"]
        maxed = tier >= len(LAWYER_TIERS) - 1
        hire_label = "MAX TIER" if maxed else f"RETAIN NEXT TIER  ({money(5000 * (tier + 1) ** 2)})"

        court_body = [
            T.section_header("SEC Courtroom", ft.Icons.GAVEL, T.DANGER),
            ft.Row(
                [T.txt(f"Legal team: {LAWYER_TIERS[tier]}", 12, T.TEXT_PRIMARY, ft.FontWeight.W_700, expand=True),
                 T.badge("CASE ACTIVE" if case else "CLEAR", T.DANGER if case else T.ACCENT_PRIMARY,
                         ft.Icons.WARNING_AMBER_ROUNDED if case else ft.Icons.CHECK_CIRCLE)]),
            T.stat_gauge("Court win probability", self.win_prob(), T.ACCENT_PRIMARY,
                         f"{self.win_prob() * 100:.0f}%"),
            ft.Row(
                [T.neon_button("OPEN COURTROOM", ft.Icons.BALANCE, T.DANGER, lambda e: self.open_court(),
                               filled=True, expand=True, disabled=not case),
                 T.neon_button(hire_label, ft.Icons.GAVEL, T.WARNING, lambda e: self.hire_lawyer(),
                               expand=True, disabled=maxed)],
                spacing=10, wrap=True),
        ]

        return ft.Column(
            [
                T.cyber_card(
                    ft.Column(
                        [T.section_header("Time Skip", ft.Icons.SCHEDULE, T.ACCENT_SECONDARY),
                         ft.Row(skip_buttons, spacing=8, run_spacing=8, wrap=True)],
                        spacing=12),
                    T.ACCENT_SECONDARY),
                T.cyber_card(
                    ft.Column(
                        [
                            T.section_header("Margin Bank", ft.Icons.ACCOUNT_BALANCE, T.WARNING),
                            ft.Row(
                                [T.stat_tile(ft.Icons.MONEY_OFF, "Debt", money(s["debt"]),
                                             T.DANGER if s["debt"] > 0 else T.TEXT_MUTED, expand=True),
                                 T.stat_tile(ft.Icons.SPEED, "Dynamic APR", f"{self.apr() * 100:.1f}%",
                                             T.WARNING, expand=True)],
                                spacing=8),
                            T.txt(f"Borrow capacity: {money(capacity)}", 11, T.TEXT_MUTED),
                            self.amount_field,
                            ft.Row(
                                [T.neon_button("BORROW", ft.Icons.ADD, T.WARNING, lambda e: self.borrow(),
                                               filled=True, expand=True),
                                 T.neon_button("REPAY", ft.Icons.REMOVE, T.ACCENT_PRIMARY,
                                               lambda e: self.repay(), expand=True)],
                                spacing=10),
                        ],
                        spacing=12),
                    T.WARNING),
                T.cyber_card(ft.Column(court_body, spacing=12), T.DANGER),
            ],
            scroll=ft.ScrollMode.AUTO, expand=True, spacing=10,
        )


def pad_h(h, v):
    return T.pad_sym(h, v)


# --------------------------------------------------------------------------- #
#  PUBLIC ENTRY POINTS
# --------------------------------------------------------------------------- #
def build_game_view(page: ft.Page, on_exit=None) -> ft.Control:
    """Return the full native game viewport. The launcher mounts this control."""
    game = QDotMarketGame(page, on_exit=on_exit)
    return ft.SafeArea(
        content=ft.Container(content=game.root, padding=T.pad_all(12), expand=True, bgcolor=T.BG_VOID),
        expand=True,
    )


# --------------------------------------------------------------------------- #
#  STANDALONE TEST:  python qdot_game_bridge.py   |   flet run qdot_game_bridge.py
# --------------------------------------------------------------------------- #
async def main(page: ft.Page):
    T.apply_console_theme(page, "QDotMarket")
    await T.play_studio_boot(page)

    def show_game():
        page.controls.clear()
        page.add(build_game_view(page, on_exit=show_exit))
        page.update()

    def show_exit():
        page.controls.clear()
        page.add(
            ft.SafeArea(
                content=ft.Container(
                    content=ft.Column(
                        [T.title("RETURNED TO CONSOLE"),
                         T.neon_button("RELAUNCH QDOTMARKET", ft.Icons.PLAY_ARROW, T.ACCENT_PRIMARY,
                                       lambda e: show_game(), filled=True)],
                        alignment=ft.MainAxisAlignment.CENTER,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=16),
                    expand=True, alignment=T.CENTER),
                expand=True)
        )
        page.update()

    show_game()


if __name__ == "__main__":
    ft.run(main)
