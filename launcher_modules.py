import os, sys, json, time
import flet as ft

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GAME_DIR = os.path.join(BASE_DIR, "games", "QDotMarket")
if GAME_DIR not in sys.path: sys.path.insert(0, GAME_DIR)
from engine.core import market_data
from engine.math import math_engine

SAVE_PATH = os.path.join(GAME_DIR, "saves", "qdot_market_save.json")

def load_game_state():
    os.makedirs(os.path.dirname(SAVE_PATH), exist_ok=True)
    if os.path.exists(SAVE_PATH):
        try: return json.load(open(SAVE_PATH, "r", encoding="utf-8"))
        except Exception: pass
    st = {"cash": 10000.0, "debt": 0.0, "day": 1, "lawyer_tier": 1, "portfolio": {}, "skip_unlock_ts": 0, "stocks": market_data.generate_market(), "headline": "115 Equities Live."}
    save_game_state(st)
    return st

def save_game_state(st):
    os.makedirs(os.path.dirname(SAVE_PATH), exist_ok=True)
    json.dump(st, open(SAVE_PATH, "w", encoding="utf-8"), indent=2)

def scan_game_integrity():
    fc, kb, dirs = 0, 0, set()
    for r, d, files in os.walk(GAME_DIR):
        dirs.update(d)
        for fn in files:
            fc += 1
            try: kb += os.path.getsize(os.path.join(r, fn))
            except Exception: pass
    return fc, len(dirs), round(kb / 1024.0, 1)

def build_embedded_game_view(page: ft.Page, on_exit):
    st = load_game_state()
    q_state = {"q": "", "p": 0}
    hud = ft.Text(size=12, weight=ft.FontWeight.BOLD, color="#00FF88")
    news = ft.Text(size=11, color="#00E5FF")
    slist = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, expand=True)

    def nw_calc():
        pm = {s["ticker"]: s["price"] for s in st["stocks"]}
        pv = sum(q * pm.get(t, 0.0) for t, q in st["portfolio"].items())
        return pv, st["cash"] + pv - st["debt"]

    def toast(m, col="#00FF88"):
        page.snack_bar = ft.SnackBar(ft.Text(m, color="black", weight=ft.FontWeight.BOLD), bgcolor=col)
        page.snack_bar.open = True
        page.update()

    def trade_dlg(s):
        qf = ft.TextField(label="Qty", value="1", keyboard_type=ft.KeyboardType.NUMBER, width=140)
        owned = st["portfolio"].get(s["ticker"], 0)
        def buy(e):
            q = int(qf.value or 0)
            if q <= 0 or q * s["price"] > st["cash"]: return toast("Low Cash!", "#FF3B30")
            st["cash"] = round(st["cash"] - q * s["price"], 2)
            st["portfolio"][s["ticker"]] = owned + q
            save_game_state(st); dlg.open = False; refresh(); toast(f"Bought {q} {s['ticker']}")
        def sell(e):
            q = int(qf.value or 0)
            if q <= 0 or q > owned: return toast("Not enough shares!", "#FF3B30")
            st["cash"] = round(st["cash"] + q * s["price"], 2)
            if owned - q == 0: del st["portfolio"][s["ticker"]]
            else: st["portfolio"][s["ticker"]] = owned - q
            save_game_state(st); dlg.open = False; refresh(); toast(f"Sold {q} {s['ticker']}")
        dlg = ft.AlertDialog(bgcolor="#11161D", title=ft.Text(f"{s['name']} ({s['ticker']})", color="#00FF88"),
            content=ft.Column([ft.Text(f"${s['price']:.2f} | {s['sector']} | Owned: {owned}"), qf], tight=True),
            actions=[ft.ElevatedButton("BUY", bgcolor="#00FF88", color="black", on_click=buy),
                     ft.ElevatedButton("SELL", bgcolor="#FF3B30", color="white", on_click=sell)])
        page.overlay.append(dlg); dlg.open = True; page.update()

    def skip(days):
        if not math_engine.can_time_skip(st): return toast("REGULATORY HALT: SEC Audit Lock Active.", "#FF3B30")
        _, prev_nw = nw_calc()
        st["headline"] = math_engine.advance_market(st["stocks"], days) or f"+{days}d"
        st["day"] += days
        _, nw = nw_calc()
        if st["debt"] > 0: math_engine.accrue_loan_interest(st, days, max(nw, 1000.0))
        math_engine.apply_skip_cooldown(st, days)
        case = math_engine.evaluate_court_trigger(st, (nw - prev_nw)/max(prev_nw, 1.0), days, max(nw, 1000.0))
        save_game_state(st); refresh()
        if case:
            def act(ch):
                r = math_engine.resolve_court_case(st, case, ch)
                save_game_state(st); cd.open = False; refresh(); toast(str(r), "#FFD60A")
            cd = ft.AlertDialog(bgcolor="#1F0D10", title=ft.Text("⚖️ SEC COURT SUMMONS", color="#FF3B30"),
                content=ft.Text(f"{case.get('charge')} | Disputed: ${case.get('disputed_amount',0):,.2f}"),
                actions=[ft.ElevatedButton("SETTLE", on_click=lambda e: act("settle")),
                         ft.ElevatedButton("FIGHT", bgcolor="#00FF88", color="black", on_click=lambda e: act("fight"))])
            page.overlay.append(cd); cd.open = True; page.update()

    def refresh():
        _, nw = nw_calc()
        hud.value = f"D{st['day']} | Cash:${st['cash']:,.0f} | NW:${nw:,.0f} | Debt:${st['debt']:,.0f}"
        news.value = st.get("headline", "")
        flt = [x for x in st["stocks"] if q_state["q"] in x["name"].lower() or q_state["q"] in x["ticker"].lower()]
        slist.controls = [
            ft.Container(bgcolor="#11161D", padding=8, border_radius=6, on_click=lambda e, x=s: trade_dlg(x),
                content=ft.Row([ft.Text(f"{s['name']} ({s['ticker']})", expand=True, size=13),
                                ft.Text(f"${s['price']:,.2f}", color="#00FF88", weight=ft.FontWeight.BOLD)]))
            for s in flt[q_state["p"]*12 : (q_state["p"]+1)*12]
        ]
        page.update()

    refresh()
    return ft.Column([
        ft.Container(bgcolor="#0D1117", padding=8, content=ft.Column([
            ft.Row([ft.Text("QDOT EXCHANGE", color="#00FF88", weight=ft.FontWeight.BOLD),
                    ft.ElevatedButton("HUB", height=28, on_click=lambda e: on_exit())], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            hud, news
        ])),
        ft.TextField(hint_text="Search company...", height=38, on_change=lambda e: (q_state.update({"q": e.control.value.lower(), "p": 0}), refresh())),
        slist,
        ft.Row([
            ft.ElevatedButton("◀", on_click=lambda e: (q_state.update({"p": max(0, q_state["p"]-1)}), refresh())),
            ft.ElevatedButton("+1D", on_click=lambda e: skip(1)),
            ft.ElevatedButton("+30D", on_click=lambda e: skip(30)),
            ft.ElevatedButton("+180D", on_click=lambda e: skip(180)),
            ft.ElevatedButton("▶", on_click=lambda e: (q_state.update({"p": min(9, q_state["p"]+1)}), refresh())),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
    ], expand=True)
