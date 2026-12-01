import math
import random
import time

CHARGES = ("Market Manipulation", "Insider Tipping", "Tax Evasion", "Predatory Shorting")


def portfolio_value(state, stocks):
    prices = {s["ticker"]: s["price"] for s in stocks}
    return sum(p["qty"] * prices[t] for t, p in state["portfolio"].items())


def net_worth(state, stocks):
    return state["cash"] + portfolio_value(state, stocks) - state["debt"]


def advance_market(stocks, days):
    dt = days / 365.0
    sqrt_dt = math.sqrt(dt)
    jump_prob = 1.0 - math.exp(-0.4 * dt)
    shock_sector, shock = None, 0.0
    if random.random() < min(0.45, 0.08 * math.sqrt(days)):
        shock_sector = random.choice(list({s["sector"] for s in stocks}))
        shock = random.gauss(0.0, 0.25)

    top, bottom = None, None
    top_pct, bottom_pct = -math.inf, math.inf
    for s in stocks:
        vol = s["volatility"]
        x = (s["drift"] - 0.5 * vol ** 2) * dt + vol * sqrt_dt * random.gauss(0.0, 1.0)
        if random.random() < jump_prob:
            x += random.gauss(0.0, 0.35)
        if s["sector"] == shock_sector:
            x += shock
        prev = s["price"]
        s["prev_price"] = prev
        s["price"] = max(1.0, round(prev * math.exp(x), 2))
        pct = s["price"] / prev - 1.0
        if pct > top_pct:
            top, top_pct = s, pct
        if pct < bottom_pct:
            bottom, bottom_pct = s, pct
    return f"Top Gainer: {top['ticker']} {top_pct:+.1%} | Top Loser: {bottom['ticker']} {bottom_pct:+.1%}"


def can_time_skip(state):
    return time.time() >= state.get("skip_unlock_ts", 0)


def apply_skip_cooldown(state, days):
    state["skip_unlock_ts"] = time.time() + (360.0 if days >= 90 else 180.0)


def get_dynamic_apr(debt, net_worth):
    return 0.10 + 0.38 * min(1.0, (debt / max(net_worth, 1.0)) / 3.0)


def take_loan(state, amount, net_worth):
    amount = min(amount, 3.0 * max(net_worth, 5000.0) - state["debt"])
    if amount <= 0:
        return 0.0
    state["cash"] += amount
    state["debt"] += amount
    return amount


def repay_loan(state, amount):
    paid = min(amount, state["debt"], state["cash"])
    if paid <= 0:
        return 0.0
    state["cash"] -= paid
    state["debt"] = 0.0 if state["debt"] - paid < 0.005 else state["debt"] - paid
    return paid


def _liquidate(state, stocks):
    debt = state["debt"]
    cash_seized = min(state["cash"], debt)
    state["cash"] -= cash_seized
    debt -= cash_seized
    shares, sold = 0, 0.0
    if debt > 0.005:
        prices = {s["ticker"]: s["price"] for s in stocks}
        book = state["portfolio"]
        for t in sorted(book, key=lambda k: book[k]["qty"] * prices[k], reverse=True):
            qty = min(book[t]["qty"], math.ceil(debt / prices[t]))
            proceeds = qty * prices[t]
            shares += qty
            sold += proceeds
            book[t]["qty"] -= qty
            if book[t]["qty"] == 0:
                del book[t]
            if proceeds >= debt - 1e-9:
                state["cash"] += max(0.0, proceeds - debt)
                debt = 0.0
                break
            debt -= proceeds
    state["debt"] = debt if debt > 0.005 else 0.0
    return f"MARGIN LIQUIDATION: seized ${cash_seized:,.2f} cash and {shares:,} shares (${sold:,.2f}) to cover debt."


def accrue_loan_interest(state, days, net_worth, stocks):
    debt = state["debt"]
    if debt <= 0:
        return ""
    apr = get_dynamic_apr(debt, net_worth)
    state["debt"] = debt * (1.0 + apr / 365.0) ** days
    if state["debt"] > 3.5 * (net_worth - (state["debt"] - debt)):
        return _liquidate(state, stocks)
    return ""


def evaluate_court_trigger(state, profit_pct, days, net_worth):
    prob = min(
        0.65,
        0.04
        + max(0.0, profit_pct) * 0.35
        + (state["debt"] / max(net_worth, 1.0)) * 0.12
        + (days / 180.0) * 0.10,
    )
    if random.random() >= prob:
        return None
    severity = random.uniform(1.0, 5.0)
    disputed = max(1500.0, net_worth * random.uniform(0.12, 0.45) * (severity / 3.0))
    return {
        "charge": random.choice(CHARGES),
        "severity": round(severity, 2),
        "disputed_amount": round(disputed, 2),
    }


def _charge(state, amount):
    paid = min(state["cash"], amount)
    state["cash"] -= paid
    state["debt"] += amount - paid


def resolve_court_case(state, case, choice):
    severity, disputed = case["severity"], case["disputed_amount"]
    if choice == "settle":
        amount = disputed * (0.15 + 0.05 * severity)
        _charge(state, amount)
        return "settled", amount
    win_prob = min(0.90, max(0.10, 0.45 + state["lawyer_tier"] * 0.10 - severity * 0.08 + random.gauss(0.0, 0.08)))
    if random.random() < win_prob:
        award = disputed * random.uniform(0.55, 1.45)
        state["cash"] += award
        return "won", award
    fine = disputed * random.uniform(1.10, 1.60)
    _charge(state, fine)
    return "lost", fine
