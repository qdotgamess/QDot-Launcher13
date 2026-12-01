import json
import math
import os
import random

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from engine.core import market_data
from engine.math import math_engine as eng

SAVE = "saves/qdot_market_save.json"
PAGE, HIST = 15, 24
SPARK = "▁▂▃▄▅▆▇█"
SECTOR_STYLE = {
    "Tech": "cyan",
    "Pharma": "plum1",
    "Energy": "gold1",
    "Finance": "dodger_blue1",
    "Retail": "orange3",
    "Crypto": "bright_magenta",
}
TABS = (("1", "Market"), ("2", "Inspect/Trade"), ("3", "Portfolio"), ("4", "Bank/Legal"), ("T", "Time-Skip"), ("Q", "Quit"))
ACTIVE_TAB = {"market": "1", "detail": "2", "portfolio": "3", "bank": "4"}
SCREEN_KEYS = {"1": "market", "3": "portfolio", "4": "bank"}

console = Console()
S = {}
view = {"screen": "market", "page": 0, "query": "", "ticker": None}


def save():
    tmp = SAVE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(S, f)
    os.replace(tmp, SAVE)


def load():
    try:
        with open(SAVE) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    need = {"cash", "debt", "day", "lawyer_tier", "portfolio", "stocks", "history", "headline"}
    return data if isinstance(data, dict) and data.keys() >= need else None


def new_game():
    stocks = market_data.generate_market()
    dt = 7 / 365.0
    root = math.sqrt(dt)
    history = {}
    for s in stocks:
        vol, x, path = s["volatility"], 0.0, [s["price"]]
        for _ in range(HIST - 1):
            x += (s["drift"] - 0.5 * vol ** 2) * dt + vol * root * random.gauss(0.0, 1.0)
            path.append(max(1.0, round(s["price"] * math.exp(-x), 2)))
        history[s["ticker"]] = path[::-1]
    return {"cash": 10000.0, "debt": 0.0, "day": 1, "lawyer_tier": 1, "portfolio": {},
            "skip_unlock_ts": 0, "stocks": stocks, "history": history, "headline": ""}


def find(ticker):
    return next((s for s in S["stocks"] if s["ticker"] == ticker), None)


def to_int(x):
    return int(x) if x.isascii() and x.isdigit() else None


def to_money(x):
    try:
        v = float(x)
    except ValueError:
        return None
    return v if math.isfinite(v) and v > 0 else None


def ask(prompt, given=None):
    return given if given is not None else console.input(prompt).strip()


def win_rate(tier, severity):
    return min(0.90, max(0.10, 0.45 + tier * 0.10 - severity * 0.08))


def lawyer_cost(tier):
    return 5000.0 * 3 ** (tier - 1)


def heat(frac):
    return "bright_green" if frac < 0.4 else "yellow" if frac < 0.75 else "bright_red"


def gauge(frac, width, color):
    n = round(max(0.0, min(1.0, frac)) * width)
    return Text.assemble("[", ("█" * n, color), ("░" * (width - n), "grey37"), "]")


def pnl(x):
    return Text(f"{'+' if x >= 0 else '-'}${abs(x):,.2f}", style="bright_green" if x >= 0 else "bright_red")


def big_chart(vals, h, w):
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    eighths = [round((v - lo) / span * (h * 8 - 1)) + 1 for v in vals]
    rows = []
    for r in range(h - 1, -1, -1):
        row = ""
        for e in eighths:
            x = e - r * 8
            row += " " * w if x <= 0 else "█" * w if x >= 8 else SPARK[x - 1] * w
        rows.append(row)
    return rows


def visible():
    rows, q = S["stocks"], view["query"]
    if q:
        rows = [s for s in rows if q in s["ticker"] or q in s["sector"].upper() or q in s["name"].upper()]
    return rows


def header():
    nw = eng.net_worth(S, S["stocks"])
    debt = S["debt"]
    console.print(Text.assemble(
        (" ◆ QDOT EXCHANGE ", "bold black on bright_green"),
        ("  DAY ", "dim"), (f"{S['day']:,}", "bold white"),
        ("  CASH ", "dim"), (f"${S['cash']:,.2f}", "bold bright_green"),
    ))
    console.print(Text.assemble(
        ("NET WORTH ", "dim"), (f"${nw:,.2f}", "bold bright_yellow" if nw >= 0 else "bold bright_red"),
        ("  DEBT ", "dim"), (f"${debt:,.2f}", "bold bright_red" if debt > 0 else "bold white"),
        ("  LAWYER ", "dim"), (f"T{S['lawyer_tier']}", "bold magenta"),
    ))


def action_bar():
    t = Text()
    for key, label in TABS:
        t.append(f"[{key}]{label}", "bold black on bright_cyan" if key == ACTIVE_TAB[view["screen"]] else "bold bright_cyan")
        t.append(" ")
    console.rule(style="grey37")
    console.print(t)


def screen_market():
    rows = visible()
    pages = max(1, -(-len(rows) // PAGE))
    view["page"] = max(0, min(view["page"], pages - 1))
    page = view["page"]
    t = Table(box=box.SIMPLE_HEAD, header_style="bold bright_cyan", pad_edge=False, padding=(0, 1))
    t.add_column("TICKER", style="bold bright_cyan", no_wrap=True)
    t.add_column("COMPANY", min_width=18, overflow="fold")
    t.add_column("SECTOR", no_wrap=True)
    t.add_column("PRICE", justify="right", no_wrap=True)
    t.add_column("CHG%", justify="right", no_wrap=True)
    for s in rows[page * PAGE:(page + 1) * PAGE]:
        chg = s["price"] / s["prev_price"] - 1.0
        t.add_row(
            s["ticker"],
            Text(s["name"], style="bold white" if s["ticker"] in S["portfolio"] else "white"),
            Text(s["sector"], style=SECTOR_STYLE[s["sector"]]),
            f"${s['price']:,.2f}",
            Text(f"{chg:+.2%}", style="bright_green" if chg > 0 else "bright_red" if chg < 0 else "grey62"),
        )
    console.print(Text.assemble(
        ("▌MARKET BROWSER", "bold bright_green"),
        (f"  page {page + 1}/{pages} · {len(rows)} listed", "grey70"),
        (f" · '{view['query']}'" if view["query"] else "", "yellow"),
    ))
    console.print(t if rows else Text("No matches. Use / with a blank search to clear the filter.", style="grey62"))
    console.print(Text("[N]ext [P]rev [/]Search · type a ticker to open its page", style="grey62"))


def screen_detail():
    s = find(view["ticker"])
    t, price = s["ticker"], s["price"]
    chg = price / s["prev_price"] - 1.0
    hist = S["history"][t]
    mu, sg = s["drift"], s["volatility"]
    lo, hi = min(hist), max(hist)
    color = "bright_green" if hist[-1] >= hist[0] else "bright_red"
    console.print(Text.assemble((f"▌{t}  ", "bold bright_cyan"), (s["name"], "bold white")))
    console.print(Text.assemble(
        (f"${price:,.2f}", "bold white"),
        ("  ", ""), (f"{chg:+.2%}", "bright_green" if chg > 0 else "bright_red" if chg < 0 else "grey62"),
        ("  ", ""), (s["sector"], SECTOR_STYLE[s["sector"]]),
    ))
    chart = Text()
    rows = big_chart(hist, 10, 2 if console.width >= 80 else 1)
    for i, row in enumerate(rows):
        chart.append(f"${hi:>8,.2f} " if i == 0 else f"${lo:>8,.2f} " if i == len(rows) - 1 else " " * 10, "grey62")
        chart.append(row + "\n", color)
    chart.rstrip()
    console.print(Panel(chart, title=f"[bold]PRICE HISTORY · {len(hist)} TICKS[/]", border_style=color))

    loss = 0.5 * (1.0 + math.erf(-(mu - 0.5 * sg ** 2) / (sg * math.sqrt(2.0))))
    rating, rcolor = (("LOW", "bright_green") if sg < 0.30 else ("MODERATE", "yellow") if sg < 0.55
                      else ("HIGH", "dark_orange") if sg < 0.85 else ("EXTREME", "bright_red"))
    band = (price * math.exp(mu - 0.5 * sg ** 2 - sg), price * math.exp(mu - 0.5 * sg ** 2 + sg))
    g = Table.grid(padding=(0, 2))
    g.add_column(style="bold grey70", no_wrap=True)
    g.add_column()
    g.add_row("DRIFT (μ)", Text(f"{mu:+.2%} / yr", style="bright_green" if mu >= 0 else "bright_red"))
    g.add_row("VOLATILITY (σ)", Text.assemble(f"{sg:.2%} ", gauge(sg / 1.35, 10, rcolor)))
    g.add_row("RISK RATING", Text(rating, style=f"bold {rcolor}"))
    g.add_row("1Y LOSS PROB", Text(f"{loss:.1%}", style="bright_red" if loss > 0.5 else "bright_yellow"))
    g.add_row("1Y EXPECTED", Text(f"${price * math.exp(mu):,.2f}", style="cyan"))
    g.add_row("1Y ±1σ RANGE", Text(f"${band[0]:,.2f} – ${band[1]:,.2f}", style="cyan"))
    console.print(Panel(g, title="[bold]MODEL[/]", border_style="bright_cyan"))

    pos = S["portfolio"].get(t)
    if pos:
        p = Table.grid(padding=(0, 2))
        p.add_column(style="bold grey70", no_wrap=True)
        p.add_column()
        p.add_row("SHARES", Text(f"{pos['qty']:,}", style="bold white"))
        p.add_row("AVG COST", Text(f"${pos['avg_cost']:,.2f}", style="white"))
        p.add_row("VALUE", Text(f"${pos['qty'] * price:,.2f}", style="bold white"))
        p.add_row("UNREALIZED P/L", pnl(pos["qty"] * (price - pos["avg_cost"])))
        console.print(Panel(p, title="[bold]YOUR POSITION[/]", border_style="bright_green"))
    else:
        console.print(Text("You own no shares of this stock.", style="grey62"))
    console.print(Text.assemble(
        (" [B] BUY ", "bold black on bright_green"), ("  ", ""),
        (" [S] SELL ", "bold black on bright_red"),
        (f"   max buy {int(S['cash'] // price):,} sh", "grey70"),
    ))
    console.print(Text("B or B <qty|MAX> · S or S <qty|ALL> · type another ticker to switch", style="grey62"))


def screen_portfolio():
    prices = {s["ticker"]: s["price"] for s in S["stocks"]}
    book = S["portfolio"]
    console.print(Text("▌MY PORTFOLIO", style="bold bright_green"))
    if not book:
        console.print(Text("No positions yet. Press 1 to browse the market.", style="grey62"))
        return
    pv = sum(p["qty"] * prices[k] for k, p in book.items())
    cost = sum(p["qty"] * p["avg_cost"] for p in book.values())
    t = Table(box=box.SIMPLE_HEAD, header_style="bold bright_cyan", pad_edge=False, padding=(0, 1))
    t.add_column("TICKER", style="bold bright_cyan", no_wrap=True)
    t.add_column("QTY", justify="right", no_wrap=True)
    t.add_column("AVG COST", justify="right", no_wrap=True)
    t.add_column("VALUE", justify="right", no_wrap=True)
    t.add_column("UNREAL P/L", justify="right", no_wrap=True)
    order = sorted(book, key=lambda k: book[k]["qty"] * prices[k], reverse=True)
    for k in order:
        p = book[k]
        t.add_row(k, f"{p['qty']:,}", f"${p['avg_cost']:,.2f}", f"${p['qty'] * prices[k]:,.2f}",
                  pnl(p["qty"] * (prices[k] - p["avg_cost"])))
    console.print(t)
    console.print(Text.assemble(("TOTAL ", "bold"), f"${pv:,.2f}  ", pnl(pv - cost),
                                (f"  ({(pv - cost) / cost:+.1%})" if cost else "", "grey70")))
    base = pv + S["cash"]
    alloc = Text()
    for k in order:
        frac = book[k]["qty"] * prices[k] / base
        alloc.append(f"{k:<6}")
        alloc.append_text(gauge(frac, 14, "cyan"))
        alloc.append(f" {frac:.0%}\n")
    frac = S["cash"] / base
    alloc.append(f"{'CASH':<6}")
    alloc.append_text(gauge(frac, 14, "bright_green"))
    alloc.append(f" {frac:.0%}")
    console.print(Panel(alloc, title="[bold]ALLOCATION[/]", border_style="cyan"))
    console.print(Text("Type a ticker to open its page", style="grey62"))


def screen_bank():
    nw = eng.net_worth(S, S["stocks"])
    limit = 3.0 * max(nw, 5000.0)
    debt, tier = S["debt"], S["lawyer_tier"]
    apr = eng.get_dynamic_apr(debt, nw)
    used = min(1.0, debt / limit)
    ratio = debt / max(nw, 1.0)
    win = win_rate(tier, 3.0)
    console.print(Text("▌BANK & LEGAL DESK", style="bold bright_yellow"))
    loan = Table.grid(padding=(0, 2))
    loan.add_column(style="bold grey70", no_wrap=True)
    loan.add_column()
    loan.add_row("CREDIT LIMIT", Text(f"${limit:,.2f}", style="bold white"))
    loan.add_row("CREDIT USED", Text.assemble(gauge(used, 14, heat(used)), f" {used:.0%}"))
    loan.add_row("DEBT", Text(f"${debt:,.2f}", style="bold bright_red" if debt > 0 else "bold white"))
    loan.add_row("APR", Text.assemble(gauge((apr - 0.10) / 0.38, 14, heat((apr - 0.10) / 0.38)), f" {apr:.1%}"))
    loan.add_row("INTEREST / DAY", Text(f"${debt * apr / 365.0:,.2f}", style="bright_red"))
    loan.add_row("AVAILABLE", Text(f"${max(0.0, limit - debt):,.2f}", style="bright_green"))
    loan.add_row("MARGIN RISK", Text.assemble(gauge(ratio / 3.5, 14, heat(ratio / 3.5)), f" {ratio:.2f}x / 3.50x"))
    console.print(Panel(loan, title="[bold bright_yellow]COMPOUND LOANS[/]", border_style="bright_yellow"))
    legal = Table.grid(padding=(0, 2))
    legal.add_column(style="bold grey70", no_wrap=True)
    legal.add_column()
    legal.add_row("COUNSEL", Text.assemble(gauge(tier / 5, 14, "magenta"), f" TIER {tier}/5"))
    legal.add_row("COURT WIN EST", Text.assemble(gauge(win, 14, "bright_magenta"), f" {win:.0%}"))
    legal.add_row("NEXT TIER", Text(
        f"${lawyer_cost(tier):,.2f} → {win_rate(tier + 1, 3.0):.0%} win" if tier < 5 else "MAX TIER", style="gold1"))
    console.print(Panel(legal, title="[bold magenta]LEGAL DESK[/]", subtitle="win est. at severity 3.0", border_style="magenta"))
    console.print(Text("[B]orrow [R]epay [U]pgrade counsel", style="grey62"))


def open_detail(arg):
    t = ask("Ticker (Enter = pick from list) ▸ ", arg).upper()
    s = find(t)
    if not t:
        chunk = visible()[view["page"] * PAGE:(view["page"] + 1) * PAGE]
        if not chunk:
            return "[red]No stocks to pick from[/]"
        console.print(Text("  ".join(f"{i}:{c['ticker']}" for i, c in enumerate(chunk, 1)), style="cyan"))
        n = to_int(ask("List # ▸ "))
        s = chunk[n - 1] if n and n <= len(chunk) else None
    if not s:
        return f"[red]Unknown ticker {escape(t)}[/]" if t else "[red]Invalid list number[/]"
    view["ticker"], view["screen"] = s["ticker"], "detail"
    return ""


def search(args):
    q = ask("Search name / sector / ticker (blank clears) ▸ ", " ".join(args) if args else None)
    view["query"], view["page"], view["screen"] = q.upper(), 0, "market"
    return f"[cyan]Filter: {escape(view['query'])}[/]" if view["query"] else "[cyan]Filter cleared[/]"


def next_page(args):
    view["page"] += 1
    return ""


def prev_page(args):
    view["page"] = max(0, view["page"] - 1)
    return ""


def buy(args):
    s = find(view["ticker"])
    cash, price = S["cash"], s["price"]
    cap = int(cash // price)
    q = ask(f"Qty (max {cap:,} or MAX) ▸ ", args[0] if args else None).upper()
    qty = cap if q == "MAX" else to_int(q)
    if qty is None or qty < 1 or qty > cap:
        return "[red]Invalid quantity or insufficient cash[/]"
    cost = qty * price
    pos = S["portfolio"].setdefault(s["ticker"], {"qty": 0, "avg_cost": 0.0})
    pos["avg_cost"] = (pos["qty"] * pos["avg_cost"] + cost) / (pos["qty"] + qty)
    pos["qty"] += qty
    S["cash"] = max(0.0, cash - cost)
    save()
    return f"[bright_green]BOUGHT {qty:,} {s['ticker']} @ ${price:,.2f} = ${cost:,.2f}[/]"


def sell(args):
    s = find(view["ticker"])
    pos = S["portfolio"].get(s["ticker"])
    if not pos:
        return f"[red]You own no shares of {s['ticker']}[/]"
    q = ask(f"Qty (1-{pos['qty']:,} or ALL) ▸ ", args[0] if args else None).upper()
    qty = pos["qty"] if q == "ALL" else to_int(q)
    if qty is None or not 1 <= qty <= pos["qty"]:
        return "[red]Invalid quantity[/]"
    price = s["price"]
    realized = qty * (price - pos["avg_cost"])
    S["cash"] += qty * price
    pos["qty"] -= qty
    if not pos["qty"]:
        del S["portfolio"][s["ticker"]]
    save()
    col = "bright_green" if realized >= 0 else "bright_red"
    return (f"[bright_green]SOLD {qty:,} {s['ticker']} @ ${price:,.2f}[/] · realized "
            f"[{col}]{'+' if realized >= 0 else '-'}${abs(realized):,.2f}[/]")


def borrow(args):
    nw = eng.net_worth(S, S["stocks"])
    debt = S["debt"]
    room = 3.0 * max(nw, 5000.0) - debt
    if room <= 0:
        return "[red]No credit available[/]"
    raw = ask(f"Borrow (max ${room:,.2f} or MAX) ▸ ", args[0] if args else None).upper()
    amt = room if raw == "MAX" else to_money(raw)
    if amt is None:
        return "[red]Invalid amount[/]"
    amt = min(amt, room)
    apr, new_debt = eng.get_dynamic_apr(debt, nw), debt + amt
    new_apr = eng.get_dynamic_apr(new_debt, nw)
    console.print(f"APR {apr:.2%} → [bold]{new_apr:.2%}[/] · interest/day ${new_debt * new_apr / 365.0:,.2f}"
                  f" · 180-day cost ${new_debt * ((1.0 + new_apr / 365.0) ** 180 - 1.0):,.2f}")
    if console.input("Confirm Y/n ▸ ").strip().upper() not in ("", "Y"):
        return "[grey62]Cancelled[/]"
    got = eng.take_loan(S, amt, nw)
    save()
    return f"[bright_green]Borrowed ${got:,.2f}[/]"


def repay(args):
    debt = S["debt"]
    if debt <= 0:
        return "[grey62]No debt to repay[/]"
    raw = ask(f"Repay (debt ${debt:,.2f} or ALL) ▸ ", args[0] if args else None).upper()
    amt = debt if raw == "ALL" else to_money(raw)
    if amt is None:
        return "[red]Invalid amount[/]"
    paid = eng.repay_loan(S, amt)
    save()
    return f"[bright_green]Repaid ${paid:,.2f}[/]" if paid > 0 else "[red]Not enough cash to repay[/]"


def upgrade(args):
    tier = S["lawyer_tier"]
    if tier >= 5:
        return "[bold gold1]Legal counsel is already Tier 5 — the best money can buy.[/]"
    cost = lawyer_cost(tier)
    now, nxt = win_rate(tier, 3.0), win_rate(tier + 1, 3.0)
    g = Table.grid(padding=(0, 2))
    g.add_column(style="bold grey70", no_wrap=True)
    g.add_column()
    g.add_row(f"TIER {tier} (NOW)", Text.assemble(gauge(now, 14, "bright_magenta"), f" {now:.0%}"))
    g.add_row(f"TIER {tier + 1} (NEXT)", Text.assemble(gauge(nxt, 14, "bright_green"), f" {nxt:.0%} (+{(nxt - now) * 100:.0f} pts)"))
    g.add_row("COST", Text(f"${cost:,.2f}", style="bold bright_yellow"))
    console.print(Panel(g, title="[bold magenta]UPGRADE COUNSEL[/]", subtitle="win est. at severity 3.0", border_style="magenta"))
    if S["cash"] < cost:
        return f"[red]Need ${cost:,.2f} cash to retain Tier {tier + 1} counsel[/]"
    if console.input(f"Retain Tier {tier + 1} counsel? Y/n ▸ ").strip().upper() not in ("", "Y"):
        return "[grey62]Cancelled[/]"
    S["cash"] -= cost
    S["lawyer_tier"] += 1
    save()
    return f"[bold magenta]Retained Tier {tier + 1} counsel for ${cost:,.2f}[/]"


def courtroom(case):
    sev, disp = case["severity"], case["disputed_amount"]
    tier = S["lawyer_tier"]
    p = win_rate(tier, sev)
    g = Table.grid(padding=(0, 2))
    g.add_column(style="bold grey70", no_wrap=True)
    g.add_column()
    g.add_row("CHARGE", Text(case["charge"].upper(), style="bold bright_red"))
    g.add_row("SEVERITY", Text.assemble(gauge(sev / 5, 14, heat(sev / 5)), f" {sev:.2f}/5"))
    g.add_row("DISPUTED", Text(f"${disp:,.2f}", style="bold bright_yellow"))
    g.add_row("WIN PROB", Text.assemble(gauge(p, 14, "bright_magenta"), f" {p:.0%} (T{tier})"))
    g.add_row("[1] SETTLE", Text(f"pay ${disp * (0.15 + 0.05 * sev):,.2f} — certain", style="yellow"))
    g.add_row("[2] FIGHT", Text(
        f"win +${disp * 0.55:,.0f}–${disp * 1.45:,.0f} | lose -${disp * 1.10:,.0f}–${disp * 1.60:,.0f}",
        style="bright_magenta"))
    console.clear()
    console.print(Panel(g, title="[bold bright_red]⚖  COURT SUMMONS  ⚖[/]", subtitle="[gold1]SUPERIOR TRADING TRIBUNAL[/]",
                        border_style="gold1", box=box.DOUBLE, padding=(1, 2)))
    choice = ""
    while choice not in ("1", "2"):
        choice = console.input("[bold gold1]1 = Settle · 2 = Fight in Court ▸ [/]").strip()
    outcome, amt = eng.resolve_court_case(S, case, "settle" if choice == "1" else "fight")
    label, color = {
        "settled": (f"SETTLED OUT OF COURT  -${amt:,.2f}", "yellow"),
        "won": (f"VICTORY — COUNTER-SUIT AWARDED  +${amt:,.2f}", "bright_green"),
        "lost": (f"GUILTY — FINES & COURT FEES  -${amt:,.2f}", "bright_red"),
    }[outcome]
    console.print(Panel(Text(label, style=f"bold {color}", justify="center"), border_style=color, box=box.HEAVY))
    console.input("Press Enter to return to the exchange ▸ ")
    return f"[bold {color}]⚖ {label}[/]"


def skip(args):
    if not eng.can_time_skip(S):
        return Panel(Text("REGULATORY HALT: SEC Audit Lock Active. Time skip unavailable.",
                          style="bold white on red", justify="center"), border_style="bright_red", box=box.HEAVY)
    days = to_int(ask("Days to skip (1-180) ▸ ", args[0] if args else None))
    if days is None or not 1 <= days <= 180:
        return "[red]Enter a whole number from 1 to 180.[/]"
    stocks = S["stocks"]
    nw0 = eng.net_worth(S, stocks)
    S["headline"] = eng.advance_market(stocks, days)
    for s in stocks:
        h = S["history"][s["ticker"]]
        h.append(s["price"])
        del h[:-HIST]
    S["day"] += days
    liq = eng.accrue_loan_interest(S, days, eng.net_worth(S, stocks), stocks)
    nw2 = eng.net_worth(S, stocks)
    eng.apply_skip_cooldown(S, days)
    col = "bright_green" if nw2 >= nw0 else "bright_red"
    parts = S["headline"].split(" | ")
    lines = [f"[bold cyan]+{days} days[/] → Day {S['day']:,} · net worth [{col}]{nw2 - nw0:+,.2f}[/]"]
    if len(parts) == 2:
        lines.append(f"[bold bright_green]▲ {parts[0]}[/]")
        lines.append(f"[bold bright_red]▼ {parts[1]}[/]")
    if liq:
        lines.append(f"[bold bright_red]{liq}[/]")
    case = eng.evaluate_court_trigger(S, (nw2 - nw0) / max(nw0, 1.0), days, nw2)
    if case:
        lines.append(courtroom(case))
    save()
    return "\n".join(lines)


SCREENS = {"market": screen_market, "detail": screen_detail, "portfolio": screen_portfolio, "bank": screen_bank}
LOCAL = {
    ("market", "N"): next_page, ("market", "P"): prev_page,
    ("detail", "B"): buy, ("detail", "S"): sell,
    ("bank", "B"): borrow, ("bank", "R"): repay, ("bank", "U"): upgrade,
}


def dispatch(cmd, args):
    if cmd in SCREEN_KEYS:
        view["screen"] = SCREEN_KEYS[cmd]
        return ""
    if cmd == "2":
        return open_detail(args[0] if args else None)
    if cmd == "T":
        return skip(args)
    if cmd == "/":
        return search(args)
    handler = LOCAL.get((view["screen"], cmd))
    if handler:
        return handler(args)
    if find(cmd):
        view["ticker"], view["screen"] = cmd, "detail"
        return ""
    return f"[red]Unknown command {escape(cmd)}[/]"


def main():
    market_data.play_intro()
    S.update(load() or new_game())
    msg = ""
    try:
        while True:
            console.clear()
            header()
            SCREENS[view["screen"]]()
            action_bar()
            if msg:
                console.print(msg)
                msg = ""
            raw = console.input("[bold bright_green]QDOT ▸[/] ").strip()
            if raw.startswith("/"):
                cmd, args = "/", [raw[1:].strip()] if raw[1:].strip() else []
            else:
                parts = raw.split()
                cmd, args = (parts[0].upper() if parts else ""), parts[1:]
            if cmd == "Q":
                break
            if cmd:
                msg = dispatch(cmd, args)
    except (EOFError, KeyboardInterrupt):
        pass
    save()
    console.print("[bold bright_cyan]Portfolio saved. Markets closed. ◆ QDot Games[/]")


if __name__ == "__main__":
    main()
