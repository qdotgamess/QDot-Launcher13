import math, os, sys, time
import flet as ft

for a, b in [("ElevatedButton","Button"),("FilledButton","Button"),("OutlinedButton","Button"),("TextButton","Button")]:
    if not hasattr(ft, a): setattr(ft, a, getattr(ft, b))
for a, b in [("border","Border"),("alignment","Alignment"),("padding","Padding")]:
    if not hasattr(ft, a) and hasattr(ft, b): setattr(ft, a, getattr(ft, b))

GAME_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "games", "QDotMarket")
if GAME_DIR not in sys.path: sys.path.insert(0, GAME_DIR)
from engine.core import market_data
from engine.math import math_engine

BG_OBSIDIAN, BG_SURFACE, BG_CARD, BG_ELEVATED = "#080B10", "#0F141D", "#141B26", "#1B2433"
NEON_EMERALD, NEON_CYAN, NEON_AMBER, NEON_ROSE = "#00FF88", "#00E5FF", "#FFB020", "#FF3B6B"
TEXT_PRIMARY, TEXT_MUTED, BORDER_SUBTLE = "#F0F4F8", "#7B8CA0", "#232F42"
class QDotMarketBridge:
    def __init__(self, page, friend_id, on_exit, on_cloud_save=None, on_cloud_load=None):
        self.page, self.friend_id, self.on_exit, self.on_cloud_save, self.on_cloud_load = page, friend_id, on_exit, on_cloud_save, on_cloud_load
        self.sub_tab, self.search_q, self.sector_filter, self.page_idx, self.per_page, self.active_case = "market", "", "ALL", 0, 12, None
        stocks = market_data.generate_market()
        for s in stocks: s.setdefault("prev_price", s["price"])
        self.state = {"cash": 10000.0, "debt": 0.0, "day": 1, "lawyer_tier": 1, "portfolio": {}, "skip_unlock_ts": 0.0, "stocks": stocks, "headline": "100+ equities live."}
        self.root = ft.Container(expand=True, bgcolor=BG_OBSIDIAN)
        if self.on_cloud_load: self.page.run_task(self._load_cloud)

    async def _load_cloud(self):
        try:
            saved = await self.on_cloud_load("qdot_market")
            if isinstance(saved, dict) and "stocks" in saved: self.state = saved; self._refresh_ui()
        except Exception: pass

    def _sync_cloud(self):
        if self.on_cloud_save:
            try: self.page.run_task(self.on_cloud_save, "qdot_market", self.state)
            except Exception: pass

    def _toast(self, msg):
        self.state["headline"] = msg
        try:
            sb = ft.SnackBar(content=ft.Text(msg, color=TEXT_PRIMARY), bgcolor=BG_ELEVATED)
            if hasattr(self.page, "show_dialog"): self.page.show_dialog(sb)
            else: self.page.overlay.append(sb); sb.open = True; self.page.update()
        except Exception: pass
    def _trade(self, ticker, qty):
        st = next((s for s in self.state["stocks"] if s["ticker"] == ticker), None)
        if not st: return
        price, port = float(st["price"]), self.state["portfolio"]
        if qty > 0:
            if self.state["cash"] < price * qty: return self._toast("Low cash!")
            self.state["cash"] -= price * qty
            cur = port.get(ticker, {"qty": 0, "avg": 0.0})
            cur["avg"] = ((cur["qty"] * cur["avg"]) + price * qty) / (cur["qty"] + qty)
            cur["qty"] += qty; port[ticker] = cur; self._toast(f"Bought {qty} {ticker}")
        else:
            cur = port.get(ticker)
            if not cur or cur["qty"] < abs(qty): return self._toast("No shares!")
            self.state["cash"] += price * abs(qty); cur["qty"] -= abs(qty)
            if cur["qty"] <= 0: del port[ticker]
            self._toast(f"Sold {abs(qty)} {ticker}")
        self._sync_cloud(); self._refresh_ui()

    def _skip_days(self, days):
        if days > 1 and time.time() < float(self.state.get("skip_unlock_ts", 0)):
            self._toast(f"Locked! Wait {int(self.state['skip_unlock_ts'] - time.time())}s"); return self._refresh_ui()
        nw1 = math_engine.net_worth(self.state, self.state["stocks"])
        self.state["headline"] = math_engine.advance_market(self.state["stocks"], days)
        self.state["day"] = int(self.state.get("day", 1)) + days
        if self.state.get("debt", 0) > 0: math_engine.accrue_loan_interest(self.state, days, math_engine.net_worth(self.state, self.state["stocks"]), self.state["stocks"])
        if days >= 7: math_engine.apply_skip_cooldown(self.state, days)
        nw2 = math_engine.net_worth(self.state, self.state["stocks"])
        self.active_case = math_engine.evaluate_court_trigger(self.state, (nw2 - nw1) / max(nw1, 1.0), days, nw2)
        self._sync_cloud(); self._refresh_ui()

    def _handle_court(self, choice):
        if self.active_case: self._toast(str(math_engine.resolve_court_case(self.state, self.active_case, choice))); self.active_case = None; self._sync_cloud(); self._refresh_ui()

    def _borrow(self, amt):
        got = math_engine.take_loan(self.state, amt, math_engine.net_worth(self.state, self.state["stocks"]))
        self._toast(f"Borrowed ${got:,.0f}" if got > 0 else "Credit limit hit!"); self._sync_cloud(); self._refresh_ui()

    def _repay(self, amt):
        paid = math_engine.repay_loan(self.state, amt)
        self._toast(f"Repaid ${paid:,.0f}" if paid > 0 else "Nothing repaid."); self._sync_cloud(); self._refresh_ui()

    def _upgrade_lawyer(self):
        t = int(self.state.get("lawyer_tier", 1))
        if t >= 5 or self.state["cash"] < 5000.0 * t: return self._toast("Max tier or low cash!")
        self.state["cash"] -= 5000.0 * t; self.state["lawyer_tier"] = t + 1; self._toast(f"Lawyer Tier {t+1}!"); self._sync_cloud(); self._refresh_ui()
    def _build_market_view(self):
        q = self.search_q.strip().lower()
        filt = [s for s in self.state["stocks"] if (self.sector_filter == "ALL" or s.get("sector") == self.sector_filter) and (not q or q in s["ticker"].lower() or q in s["name"].lower())]
        tp = max(1, math.ceil(len(filt) / self.per_page)); self.page_idx = max(0, min(self.page_idx, tp - 1))
        items = filt[self.page_idx * self.per_page : (self.page_idx + 1) * self.per_page]
        chips = [ft.ElevatedButton(sc, bgcolor=NEON_CYAN if self.sector_filter == sc else BG_ELEVATED, color=BG_OBSIDIAN if self.sector_filter == sc else TEXT_PRIMARY, on_click=lambda e, x=sc: self._set_sec(x)) for sc in ["ALL", "Tech", "Pharma", "Energy", "Finance", "Retail"]]
        cards = [ft.Container(bgcolor=BG_CARD, border=ft.Border.all(1, BORDER_SUBTLE), border_radius=10, padding=10, content=ft.Column(spacing=6, controls=[
            ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, controls=[ft.Text(f"{s['ticker']} • {s['name']} ({s['sector']}) | Owned: {self.state['portfolio'].get(s['ticker'], {}).get('qty', 0)}", size=12, color=TEXT_PRIMARY), ft.Text(f"${s['price']:,.2f}", size=13, weight=ft.FontWeight.BOLD, color=NEON_EMERALD)]),
            ft.Row(spacing=6, wrap=True, controls=[ft.OutlinedButton("BUY 1", on_click=lambda e, tk=s['ticker']: self._trade(tk, 1)), ft.OutlinedButton("BUY 10", on_click=lambda e, tk=s['ticker']: self._trade(tk, 10)), ft.OutlinedButton("SELL 1", on_click=lambda e, tk=s['ticker']: self._trade(tk, -1)), ft.OutlinedButton("SELL 10", on_click=lambda e, tk=s['ticker']: self._trade(tk, -10))])
        ])) for s in items]
        return ft.Column(spacing=8, controls=[ft.TextField(value=self.search_q, hint_text="Search 100+ companies...", on_submit=lambda e: self._set_q(e.control.value or "")), ft.Row(spacing=6, scroll=ft.ScrollMode.AUTO, controls=chips), *cards, ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[ft.OutlinedButton("PREV", on_click=lambda e: self._pg(-1)), ft.Text(f"{self.page_idx+1}/{tp} ({len(filt)})", size=12, color=TEXT_MUTED), ft.OutlinedButton("NEXT", on_click=lambda e: self._pg(1))])])

    def _build_bank_view(self):
        nw, debt, t = math_engine.net_worth(self.state, self.state["stocks"]), float(self.state.get("debt", 0)), int(self.state.get("lawyer_tier", 1))
        return ft.Column(spacing=10, controls=[ft.Container(bgcolor=BG_CARD, border_radius=12, padding=14, content=ft.Column(spacing=8, controls=[
            ft.Text(f"DEBT: ${debt:,.2f} | APR: {math_engine.get_dynamic_apr(debt, nw)*100:.1f}% | LAWYER TIER: {t}/5", size=12, color=NEON_CYAN),
            ft.Row(spacing=8, wrap=True, controls=[ft.ElevatedButton("BORROW $5K", bgcolor=NEON_AMBER, color=BG_OBSIDIAN, on_click=lambda e: self._borrow(5000)), ft.ElevatedButton("BORROW $25K", bgcolor=NEON_AMBER, color=BG_OBSIDIAN, on_click=lambda e: self._borrow(25000)), ft.OutlinedButton("REPAY $5K", on_click=lambda e: self._repay(5000)), ft.OutlinedButton("REPAY ALL", on_click=lambda e: self._repay(debt)), ft.ElevatedButton(f"UPGRADE LAWYER (${5000*t:,.0f})", bgcolor=NEON_CYAN, color=BG_OBSIDIAN, on_click=lambda e: self._upgrade_lawyer())])
        ]))])

    def _set_sec(self, x): self.sector_filter, self.page_idx = x, 0; self._refresh_ui()
    def _set_q(self, q): self.search_q, self.page_idx = q, 0; self._refresh_ui()
    def _pg(self, d): self.page_idx += d; self._refresh_ui()
    def _sub(self, tab): self.sub_tab = tab; self._refresh_ui()

    def _refresh_ui(self):
        nw, cash, debt, day = math_engine.net_worth(self.state, self.state["stocks"]), float(self.state["cash"]), float(self.state["debt"]), int(self.state["day"])
        rem = max(0, int(float(self.state.get("skip_unlock_ts", 0)) - time.time()))
        hdr = ft.Container(bgcolor=BG_SURFACE, border_radius=12, padding=12, content=ft.Column(spacing=6, controls=[
            ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[ft.IconButton(icon=ft.Icons.ARROW_BACK, on_click=lambda e: self.on_exit()), ft.Text(f"DAY {day} • SKIP: {'LOCKED '+str(rem)+'s' if rem>0 else 'READY'}", size=12, weight=ft.FontWeight.BOLD, color=NEON_ROSE if rem>0 else NEON_EMERALD)]),
            ft.Text(f"CASH: ${cash:,.2f} | NW: ${nw:,.2f} | DEBT: ${debt:,.2f}", size=12, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
            ft.Row(spacing=6, wrap=True, controls=[ft.ElevatedButton("+1D", on_click=lambda e: self._skip_days(1)), ft.ElevatedButton("+7D", on_click=lambda e: self._skip_days(7)), ft.ElevatedButton("+30D", on_click=lambda e: self._skip_days(30)), ft.ElevatedButton("+90D", on_click=lambda e: self._skip_days(90))]),
            ft.Text(self.state.get("headline", ""), size=11, color=NEON_CYAN)
        ]))
        nav = ft.Row(spacing=6, controls=[ft.ElevatedButton("EXCHANGE (100+)", expand=True, on_click=lambda e: self._sub("market")), ft.ElevatedButton("BANK & LAWYER", expand=True, on_click=lambda e: self._sub("bank"))])
        body = [hdr, nav]
        if self.active_case: body.append(ft.Container(bgcolor=BG_ELEVATED, border=ft.Border.all(2, NEON_ROSE), border_radius=10, padding=12, content=ft.Column(spacing=6, controls=[ft.Text(f"⚖️ SEC CASE: {self.active_case.get('charge')} (${self.active_case.get('fine',0):,.0f})", color=NEON_ROSE), ft.Row(spacing=8, controls=[ft.ElevatedButton("FIGHT", on_click=lambda e: self._handle_court("fight")), ft.ElevatedButton("SETTLE", on_click=lambda e: self._handle_court("settle"))])])))
        body.append(self._build_market_view() if self.sub_tab == "market" else self._build_bank_view())
        self.root.content = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=10, controls=body); self.page.update()

    def build(self): self._refresh_ui(); return self.root

def build_game_view(page, on_exit=None): return QDotMarketBridge(page, "OFFLINE", on_exit or (lambda: None)).build()
