"""
QDot Game Bridge - native Flet viewport for QDotMarket.
QDot Games | Operator: LoyalWQ

Public contract for the launcher (main.py):
    build_game_view(page, on_exit=None) -> ft.Control      (never raises)

Crash-proofing rules baked in:
  * `rich` is NEVER required. If it is missing, a stub is placed in sys.modules
    BEFORE market_data.py is imported, so `import rich` inside it cannot crash.
  * Saves go to FLET_APP_STORAGE_DATA (or the temp dir), never into games/.
  * If market_data.py / math_engine.py fail or expose an unknown API, a built-in
    pure-Python market (116 parody companies) takes over automatically.
  * The whole view builder is wrapped in try/except and returns an error card
    instead of a blank grey screen.
"""
import importlib.util
import json
import math
import os
import random
import sys
import tempfile
import time
import traceback
import types
import zlib

import flet as ft

BRIDGE_VERSION = "1.2"
SAVE_NAME = "qdot_market_save.json"

# ----------------------------------------------------------------- palette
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


# ----------------------------------------------------------- flet helpers
def _ic(name):
    """Icon lookup that can never raise."""
    return getattr(ft.Icons, name, ft.Icons.CIRCLE)


def _a(color, opacity):
    try:
        return ft.Colors.with_opacity(opacity, color)
    except Exception:
        return color


def _pad(l=0, t=0, r=0, b=0):
    try:
        return ft.Padding(left=l, top=t, right=r, bottom=b)
    except Exception:
        return ft.padding.only(left=l, top=t, right=r, bottom=b)


def _border(color, width=1):
    try:
        return ft.Border.all(width, color)
    except Exception:
        return ft.border.all(width, color)


def _upd(ctrl):
    try:
        ctrl.update()
    except Exception:
        pass


def _text(value, size=13, color=TXT, bold=False, **kw):
    return ft.Text(
        str(value),
        size=size,
        color=color,
        weight=ft.FontWeight.BOLD if bold else ft.FontWeight.NORMAL,
        **kw,
    )


def _money(v):
    v = float(v)
    if abs(v) >= 1_000_000:
        return f"${v / 1_000_000:,.2f}M"
    return f"${v:,.2f}"


def _signed_money(v):
    return ("+" if v >= 0 else "-") + _money(abs(v))


def _button(label, icon=None, color=EM, on_click=None, expand=False, solid=True):
    items = []
    fg = BG if solid else color
    if icon:
        items.append(ft.Icon(_ic(icon), color=fg, size=16))
    items.append(_text(label, 12, fg, True))
    return ft.Container(
        content=ft.Row(items, alignment=ft.MainAxisAlignment.CENTER, spacing=6, tight=not expand),
        bgcolor=color if solid else _a(color, 0.10),
        border=None if solid else _border(_a(color, 0.5)),
        border_radius=12,
        padding=ft.Padding(left=14, top=11, right=14, bottom=11),
        on_click=on_click,
        ink=True,
        expand=expand,
    )


def _card(content, accent=None, padding=14):
    return ft.Container(
        content=content,
        bgcolor=CARD,
        border=_border(_a(accent, 0.45) if accent else LINE),
        border_radius=16,
        padding=padding,
    )


def _pill(change):
    col = EM if change >= 0 else RED
    return ft.Container(
        content=_text(f"{change:+.2f}%", 11, col, True),
        bgcolor=_a(col, 0.14),
        border_radius=10,
        padding=ft.Padding(left=8, top=3, right=8, bottom=3),
    )


# ------------------------------------------------------------ rich stub
class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return cls


class _Dummy(metaclass=_Meta):
    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return self

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self

    def __iter__(self):
        return iter(())

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __getitem__(self, i):
        return self

    def __str__(self):
        return ""

    def __len__(self):
        return 0


class _StubModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "print":
            return print
        return _Dummy


_RICH_NAMES = [
    "rich", "rich.console", "rich.table", "rich.panel", "rich.text", "rich.progress",
    "rich.box", "rich.align", "rich.live", "rich.prompt", "rich.theme", "rich.style",
    "rich.columns", "rich.layout", "rich.markup", "rich.rule", "rich.syntax",
    "rich.tree", "rich.padding", "rich.traceback", "rich.pretty", "rich.status",
    "rich.highlighter", "rich.spinner", "rich.markdown", "rich.color", "rich.emoji",
]


def _install_rich_stub():
    """Place a harmless stub for `rich` in sys.modules if the real one is absent."""
    try:
        import rich  # noqa: F401
        return False
    except Exception:
        pass
    for n in _RICH_NAMES:
        m = _StubModule(n)
        m.__path__ = []
        m.__file__ = "<qdot-rich-stub>"
        sys.modules[n] = m
    return True


# ------------------------------------------------------- fallback universe
_UNIVERSE = {
    "Tech": """PEAR|Pear Computers;GOGL|Googol Search;MCSF|Microsofa Systems;AMZE|Amazin' Logistics;
FACE|Faceplant Social;NTFL|Netflicks Streaming;TSLR|Tesler Motors;NVDI|Nvidious Graphics;
INTK|Intellect Silicon;ORAC|Oraclet Databases;ADOB|Adobo Creative;SLFC|Salesforcast Cloud;
UBRR|Ubar Rides;SNPP|Snapback Chat;TWTT|Twitchy Birds;SPTF|Spotifly Audio;ZOMM|Zoomer Video;
IBBM|Intergalactic Biz Machines;CYSK|Cisko Networks;PAYP|PayPalm Wallet""",
    "Pharma": """PFZL|Pfizzle Labs;MDRN|Modernish Therapeutics;JNJX|Johnson & Jonesy;MRKN|Merkin Pharma;
ABVE|AbbeyVie Biologics;LLYC|Eli Lolly & Co;BMYS|Bristol Mice Squibb;AZNC|AstraZenica;
GSKX|GlaxoSmiley;NOVT|Novartist AG;SNFI|Sanofried;GLDD|Gilded Sciences;AMGE|Amgenius;
BIOB|Biogenic Brain;RGNR|Regenerator Bio;VRTE|Vertigo Pharma;ILMU|Illuminate Genomics;
ZTSX|Zoetic Animal Health;CRVH|Curative Pharmacy;MDTR|Meditronic Devices""",
    "Energy": """XOMX|Exxxon Mobile;CVXN|Chevronic;SHLL|Shellshock Oil;BPPL|Beep Petroleum;
COPX|Conocophilips;OXYG|Occidental Oxygen;SLBG|Schlumbergerish;HALB|Haliburden;
ENBR|Enbridged Pipelines;NEXE|NextEra Eraser Power;DUKP|Duke Nukem Power;SOUT|Southern Comfort Energy;
SUNR|Sunrun Faster Solar;FRSL|First Solarium;PLGG|Plugged-In Hydrogen;URNS|Uranium & Sons;
WNDY|Windy City Turbines;GEOT|Geothermal Gary;CLMD|Coal Miner's Daughter Corp""",
    "Finance": """JPMG|JPMorgan Chasing;BOFM|Bank of Amerikka;WFGO|Wells Fargone;GSAX|Goldman Sacked;
MSTN|Morgan Stanleyy;CTGP|Citigroupie;VISX|Visa-Versa;MSTC|Mastercardigan;AXPR|American Excess;
BLKR|BlackRocky;SCHB|Schwabbie Brokerage;BRKB|Berkshear Hathaway;PRGS|Progressively Insured;
ALLS|Allstate of Mind;MTLF|Metlifeless;PRUD|Prudential Prudence;CMEG|CME Gramps;
ICEX|Intercontinental Iced;TRVL|Travelers Reassurance""",
    "Retail": """WMTX|Wallmart;TGTT|Targit;CSTO|Costcoo Wholesale;HDPT|Home Depotty;LOWX|Lowe-ish Hardware;
NIKY|Nikey Sportswear;SBCK|Starbuckets Coffee;MCDN|McDonuts;CMGO|Chipotlet Grill;
DSNY|Disnay Parks;ADDS|Adidus;LLMN|Lululemonade;TJXX|TJ Maxxed;DLTR|Dollar Treeish;
KROG|Krogerz Grocers;WBAC|Walgreed Pharmacy;BBYX|Best Buyout;ETZY|Etsyhow Crafts;EBYY|eBuy Auctions""",
    "Crypto": """BTCX|Bitcorn;ETHX|Etherium Dreams;DOGX|Dogecoinage;SOLX|Solanaise;ADAX|Cardanado;
XRPX|Ripplet;BNBX|Binancier;LTCX|Litecoinish;AVXC|Avalanchain;DOTX|Polkadotty;LNKX|Chainlinked;
MATC|Polygonzo;SHBX|Shibaboom Inu;PPEX|Pepeless Frog;TONX|Toncoinhead;UNIX|Uniswapped;
CROX|Cronosaur;NERX|Nearish Protocol;FILX|Filecoinage""",
}

_SECTOR_BASE = {  # (price_lo, price_hi, mu, sigma)
    "Tech": (40, 600, 0.12, 0.35),
    "Pharma": (30, 400, 0.08, 0.28),
    "Energy": (20, 200, 0.06, 0.30),
    "Finance": (30, 350, 0.07, 0.25),
    "Retail": (15, 300, 0.06, 0.22),
    "Crypto": (1, 900, 0.25, 0.85),
}

_PRICE_KEYS = ["price", "base_price", "start_price", "initial_price", "init_price", "last", "last_price", "current_price"]
_MU_KEYS = ["mu", "drift", "annual_drift"]
_SIG_KEYS = ["sigma", "volatility", "vol", "annual_vol"]
_NAME_KEYS = ["name", "company", "company_name", "full_name", "title"]
_TICK_KEYS = ["ticker", "symbol", "tick", "code", "id"]
_SECT_KEYS = ["sector", "industry", "category", "type"]


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _norm_sector(raw, ticker=""):
    s = str(raw or "").lower()
    table = (
        ("tech", "Tech"), ("software", "Tech"), ("semicon", "Tech"),
        ("pharma", "Pharma"), ("health", "Pharma"), ("bio", "Pharma"), ("med", "Pharma"),
        ("energy", "Energy"), ("oil", "Energy"), ("util", "Energy"), ("power", "Energy"),
        ("fin", "Finance"), ("bank", "Finance"), ("insur", "Finance"),
        ("retail", "Retail"), ("consumer", "Retail"), ("cons", "Retail"),
        ("crypto", "Crypto"), ("digital", "Crypto"), ("coin", "Crypto"),
    )
    for key, val in table:
        if key in s:
            return val
    secs = list(_SECTOR_BASE.keys())
    return secs[zlib.crc32(str(ticker).encode()) % len(secs)]


def _fallback_companies():
    out = []
    for sector, blob in _UNIVERSE.items():
        lo, hi, mu, sg = _SECTOR_BASE[sector]
        for chunk in blob.replace("\n", "").split(";"):
            chunk = chunk.strip()
            if "|" not in chunk:
                continue
            tick, name = chunk.split("|", 1)
            r = random.Random(zlib.crc32(tick.encode()))
            out.append({
                "ticker": tick,
                "name": name,
                "sector": sector,
                "price": round(lo + (hi - lo) * (r.random() ** 2), 2),
                "mu": round(mu + r.uniform(-0.05, 0.05), 4),
                "sigma": round(sg * r.uniform(0.8, 1.25), 4),
            })
    return out


# -------------------------------------------------------------- engine
def _g(e, keys):
    for k in keys:
        if isinstance(e, dict):
            if k in e and e[k] is not None:
                return e[k]
        else:
            v = getattr(e, k, None)
            if v is not None and not callable(v):
                return v
    return None


def _num(v, default):
    try:
        if isinstance(v, bool):
            return default
        f = float(v)
        if math.isfinite(f):
            return f
    except Exception:
        pass
    return default


def _norm_company(e, key=None):
    try:
        if isinstance(e, (list, tuple)):
            strings = [x for x in e if isinstance(x, str) and x.strip()]
            nums = [x for x in e if isinstance(x, (int, float)) and not isinstance(x, bool)]
            if key:
                tick = key
                name = strings[0] if strings else key
                sect = strings[1] if len(strings) > 1 else ""
            else:
                if len(strings) < 2:
                    return None
                tick, name = strings[0], strings[1]
                sect = strings[2] if len(strings) > 2 else ""
            price = nums[0] if len(nums) > 0 else None
            mu = nums[1] if len(nums) > 1 else None
            sg = nums[2] if len(nums) > 2 else None
        else:
            tick = _g(e, _TICK_KEYS) or key
            name = _g(e, _NAME_KEYS)
            if not name and not tick:
                return None
            if not name:
                name = tick
            if not tick:
                tick = "".join(ch for ch in str(name).upper() if ch.isalpha())[:4]
            sect = _g(e, _SECT_KEYS) or ""
            price, mu, sg = _g(e, _PRICE_KEYS), _g(e, _MU_KEYS), _g(e, _SIG_KEYS)
        tick, name = str(tick).strip(), str(name).strip()
        if not tick or not name:
            return None
        sector = _norm_sector(sect, tick)
        lo, hi, bmu, bsg = _SECTOR_BASE.get(sector, (20, 300, 0.07, 0.3))
        r = random.Random(zlib.crc32(tick.encode()))
        price = _num(price, 0.0)
        if price <= 0:
            price = round(lo + (hi - lo) * (r.random() ** 2), 2)
        return {
            "ticker": tick,
            "name": name,
            "sector": sector,
            "price": round(price, 2),
            "mu": _clamp(_num(mu, bmu), -1.0, 1.0),
            "sigma": _clamp(_num(sg, bsg), 0.02, 2.0),
        }
    except Exception:
        return None


def _parse_container(val):
    out, seen = [], set()
    if isinstance(val, dict):
        items = list(val.items())
    else:
        items = list(enumerate(val))
    for k, e in items:
        c = _norm_company(e, k if isinstance(val, dict) and isinstance(k, str) else None)
        if c and c["ticker"] not in seen:
            seen.add(c["ticker"])
            out.append(c)
    return out


class _Engine:
    def __init__(self):
        self.root = None
        self.market_mod = None
        self.math_mod = None
        self.notes = []
        self.companies = []
        self.source = "built-in"
        self.rich_stubbed = False
        self._step_fn = None
        self._probed = False
        try:
            self._boot()
        except Exception as ex:  # absolute last line of defence
            self.notes.append(f"boot failed: {ex}")
        if len(self.companies) < 20:
            self.companies = _fallback_companies()
            self.source = "built-in"

    # --- locating files
    def _find_root(self):
        here = os.path.dirname(os.path.abspath(__file__))
        cands = [
            os.path.join(here, "games", "QDotMarket"),
            os.path.join(os.getcwd(), "games", "QDotMarket"),
            os.path.join(os.path.dirname(here), "games", "QDotMarket"),
        ]
        for c in cands:
            if os.path.isdir(c):
                return c
        return None

    @staticmethod
    def _load(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    def _boot(self):
        self.rich_stubbed = _install_rich_stub()
        self.root = self._find_root()
        if not self.root:
            self.notes.append("games/QDotMarket not found")
            return
        for sub in ("", "engine", os.path.join("engine", "core"), os.path.join("engine", "math")):
            p = os.path.join(self.root, sub)
            if os.path.isdir(p) and p not in sys.path:
                sys.path.append(p)
        mpath = os.path.join(self.root, "engine", "core", "market_data.py")
        epath = os.path.join(self.root, "engine", "math", "math_engine.py")
        if os.path.isfile(mpath):
            try:
                self.market_mod = self._load("qdot_market_data", mpath)
            except Exception as ex:
                self.notes.append(f"market_data: {type(ex).__name__}: {ex}")
        if os.path.isfile(epath):
            try:
                self.math_mod = self._load("qdot_math_engine", epath)
            except Exception as ex:
                self.notes.append(f"math_engine: {type(ex).__name__}: {ex}")
        if self.market_mod is not None:
            self._extract(self.market_mod)

    def _extract(self, mod):
        best = []
        for fn in ("get_companies", "load_companies", "build_companies", "get_all_companies",
                   "generate_companies", "get_stocks", "get_market"):
            f = getattr(mod, fn, None)
            if callable(f):
                try:
                    res = f()
                    if isinstance(res, (list, tuple, dict)) and len(res) >= 20:
                        got = _parse_container(res)
                        if len(got) > len(best):
                            best = got
                except Exception:
                    pass
        for attr in dir(mod):
            if attr.startswith("__"):
                continue
            try:
                val = getattr(mod, attr)
            except Exception:
                continue
            if isinstance(val, (list, tuple, dict)) and len(val) >= 20:
                got = _parse_container(val)
                if len(got) > len(best):
                    best = got
        if len(best) >= 20:
            self.companies = best
            self.source = "market_data.py"
        else:
            self.notes.append("market_data.py loaded but no company table recognised")

    # --- price stepping (math_engine when it fits, otherwise built-in GBM)
    def _probe(self):
        self._probed = True
        self._step_fn = None
        if self.math_mod is None:
            return
        for name in ("gbm_step", "next_price", "simulate_price", "step_price", "price_step"):
            fn = getattr(self.math_mod, name, None)
            if not callable(fn):
                continue
            try:
                res = fn(100.0, 0.08, 0.25, 1.0 / 252.0)
                if isinstance(res, (list, tuple)):
                    res = res[0]
                res = float(res)
                if 50.0 <= res <= 200.0:
                    self._step_fn = fn
                    return
            except Exception:
                continue

    def step_price(self, price, mu, sigma):
        if not self._probed:
            self._probe()
        if self._step_fn is not None:
            try:
                res = self._step_fn(price, mu, sigma, 1.0 / 252.0)
                if isinstance(res, (list, tuple)):
                    res = res[0]
                res = float(res)
                if price * 0.5 <= res <= price * 2.0:
                    return max(0.01, res)
            except Exception:
                self._step_fn = None
        dm = mu / 252.0
        ds = sigma / math.sqrt(252.0)
        ret = (dm - 0.5 * ds * ds) + ds * random.gauss(0.0, 1.0)
        return max(0.01, price * math.exp(_clamp(ret, -0.5, 0.5)))


_ENGINE = None


def get_engine():
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = _Engine()
    return _ENGINE


# ---------------------------------------------------------- save location
def save_path():
    base = os.environ.get("FLET_APP_STORAGE_DATA") or tempfile.gettempdir()
    try:
        os.makedirs(base, exist_ok=True)
    except Exception:
        base = tempfile.gettempdir()
    return os.path.join(base, SAVE_NAME)


# ------------------------------------------------------------- game view
class QDotMarketView:
    SKIPS = [1, 7, 30, 90, 180]
    SECTORS = ["ALL", "Tech", "Pharma", "Energy", "Finance", "Retail", "Crypto"]
    QTYS = [1, 5, 10, 25, 100, "MAX"]
    PER_PAGE = 12
    START_CASH = 10000.0
    SKIP_LOCK_SECONDS = 1.5

    def __init__(self, page, on_exit=None):
        self.page = page
        self.on_exit = on_exit
        self.eng = get_engine()
        self.by_t = {c["ticker"]: c for c in self.eng.companies}
        self.state = self._load()
        self.tab = 0
        self.sector = "ALL"
        self.query = ""
        self.pg = 0
        self.sel = None
        self.qty = 1
        self.last_skip = 0.0
        self._build()
        if self.state.get("court"):
            self._show_court("pending")

    # ---------------------------------------------------------- state
    def _fresh(self):
        st = {"day": 1, "cash": self.START_CASH, "debt": 0.0, "holdings": {},
              "prices": {}, "ref": {}, "hist": {}, "court": None}
        for t, c in self.by_t.items():
            self._seed_ticker(st, t, c)
        return st

    def _seed_ticker(self, st, t, c):
        p = c["price"]
        ds = c["sigma"] / math.sqrt(252.0)
        arr = [p]
        for _ in range(29):
            p = max(0.01, p / math.exp(_clamp(random.gauss(0, ds), -0.3, 0.3)))
            arr.insert(0, round(p, 4))
        st["prices"][t] = c["price"]
        st["ref"][t] = arr[-2]
        st["hist"][t] = arr

    def _load(self):
        st = self._fresh()
        try:
            with open(save_path(), "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                return st
            st["day"] = int(raw.get("day", 1))
            st["cash"] = float(raw.get("cash", self.START_CASH))
            st["debt"] = max(0.0, float(raw.get("debt", 0.0)))
            for t, h in (raw.get("holdings") or {}).items():
                if t in self.by_t and int(h.get("shares", 0)) > 0:
                    st["holdings"][t] = {"shares": int(h["shares"]), "avg": float(h.get("avg", 0.0))}
            for t in self.by_t:
                p = (raw.get("prices") or {}).get(t)
                if isinstance(p, (int, float)) and p > 0:
                    st["prices"][t] = float(p)
                    r = (raw.get("ref") or {}).get(t)
                    st["ref"][t] = float(r) if isinstance(r, (int, float)) and r > 0 else float(p)
                hh = (raw.get("hist") or {}).get(t)
                if isinstance(hh, list) and len(hh) >= 2:
                    st["hist"][t] = [float(x) for x in hh if isinstance(x, (int, float))][-60:]
            court = raw.get("court")
            if isinstance(court, dict) and "fine" in court:
                st["court"] = {"fine": float(court["fine"])}
        except Exception:
            pass
        return st

    def _save(self):
        try:
            path = save_path()
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.state, f)
            os.replace(tmp, path)
        except Exception:
            pass

    # ---------------------------------------------------------- maths
    def price(self, t):
        return self.state["prices"].get(t, self.by_t[t]["price"])

    def change(self, t):
        ref = self.state["ref"].get(t) or self.price(t)
        return (self.price(t) - ref) / ref * 100.0 if ref else 0.0

    def holdings_value(self):
        return sum(h["shares"] * self.price(t) for t, h in self.state["holdings"].items())

    def net_worth(self):
        return self.state["cash"] + self.holdings_value() - self.state["debt"]

    def unrealized(self):
        return sum(h["shares"] * (self.price(t) - h["avg"]) for t, h in self.state["holdings"].items())

    def ltv(self):
        assets = self.state["cash"] + self.holdings_value()
        return self.state["debt"] / assets if assets > 0 else (1.0 if self.state["debt"] > 0 else 0.0)

    def can_time_skip(self):
        """Silent lock: no timer is ever shown, taps are simply ignored."""
        if self.state.get("court"):
            return False
        return (time.time() - self.last_skip) >= self.SKIP_LOCK_SECONDS

    # ---------------------------------------------------------- shell
    def _build(self):
        self.h_day = _text("", 12, CY, True)
        self.h_net = _text("", 13, EM, True)
        self.h_cash = _text("", 11, DIM)
        self.status = _text("", 12, DIM)

        back = []
        if callable(self.on_exit):
            back.append(ft.Container(
                content=ft.Icon(_ic("ARROW_BACK_IOS_NEW"), color=TXT, size=18),
                padding=8, border_radius=12, bgcolor=CARD2, ink=True,
                on_click=lambda e: self._exit()))
        header = ft.Row(
            controls=back + [
                ft.Column([_text("QDotMarket", 18, TXT, True), _text("Quant Equity & Litigation Sim", 10, DIM)],
                          spacing=0, expand=True),
                ft.Column([self.h_day, self.h_net, self.h_cash], spacing=0,
                          horizontal_alignment=ft.CrossAxisAlignment.END),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        self.tabbar = ft.Row(spacing=6)
        self.body = ft.Container(expand=True)

        self.search = ft.TextField(
            hint_text="Search company or ticker", prefix_icon=_ic("SEARCH"),
            border_color=LINE, focused_border_color=EM, color=TXT, bgcolor=CARD,
            border_radius=12, text_size=14, on_change=self._on_search)
        self.chips = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8)
        self.list_col = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, expand=True)
        self.pager = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.market_tab = ft.Column([self.search, self.chips, self.list_col, self.pager],
                                    spacing=8, expand=True)

        self.court_layer = ft.Container(
            visible=False, left=0, top=0, right=0, bottom=0,
            bgcolor=_a("#000000", 0.80), alignment=ft.Alignment(0, 0), padding=16)

        main_col = ft.Column(
            [header, self.tabbar, self.body, self.status],
            spacing=10, left=0, top=0, right=0, bottom=0)
        stack = ft.Stack([main_col, self.court_layer], expand=True)
        inner = ft.Container(content=stack, bgcolor=BG, padding=12, expand=True)
        try:
            self.root = ft.SafeArea(content=inner, expand=True)
        except Exception:
            self.root = inner

        self._refresh_header()
        self._refresh_market()
        self._show_tab(0, first=True)

    def _exit(self):
        try:
            self._save()
            if callable(self.on_exit):
                self.on_exit()
        except Exception:
            pass

    def _refresh_header(self):
        st = self.state
        self.h_day.value = f"DAY {st['day']}"
        self.h_net.value = f"NET {_money(self.net_worth())}"
        self.h_cash.value = f"Cash {_money(st['cash'])}"
        for c in (self.h_day, self.h_net, self.h_cash):
            _upd(c)

    def _say(self, msg, color=DIM):
        self.status.value = msg
        self.status.color = color
        _upd(self.status)

    def _tab_controls(self):
        defs = [("Market", "SHOW_CHART"), ("Trade", "CANDLESTICK_CHART"),
                ("Portfolio", "ACCOUNT_BALANCE_WALLET"), ("Time", "GAVEL")]
        out = []
        for i, (label, icon) in enumerate(defs):
            on = i == self.tab
            col = EM if on else DIM
            out.append(ft.Container(
                content=ft.Column([ft.Icon(_ic(icon), color=col, size=20), _text(label, 10, col, on)],
                                  spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                expand=True, padding=ft.Padding(left=4, top=8, right=4, bottom=8),
                bgcolor=_a(EM, 0.10) if on else CARD, border_radius=12,
                border=_border(_a(EM, 0.5) if on else LINE), ink=True,
                on_click=lambda e, idx=i: self._show_tab(idx)))
        return out

    def _show_tab(self, idx, first=False):
        self.tab = idx
        self.tabbar.controls = self._tab_controls()
        try:
            if idx == 0:
                self.body.content = self.market_tab
            elif idx == 1:
                self.body.content = self._inspect_view()
            elif idx == 2:
                self.body.content = self._portfolio_view()
            else:
                self.body.content = self._time_view()
        except Exception as ex:
            self.body.content = self._err_card("Tab failed to render", ex)
        if not first:
            _upd(self.tabbar)
            _upd(self.body)

    def _refresh_all(self):
        self._refresh_header()
        self._refresh_market(update=True)
        if self.tab != 0:
            self._show_tab(self.tab)

    def _err_card(self, title, ex):
        return _card(ft.Column([
            ft.Row([ft.Icon(_ic("WARNING_AMBER"), color=AMB), _text(title, 14, AMB, True)]),
            _text(f"{type(ex).__name__}: {ex}", 11, DIM, selectable=True),
        ], spacing=6), accent=AMB)

    # ----------------------------------------------------- market tab
    def _on_search(self, e):
        self.query = (self.search.value or "").strip().lower()
        self.pg = 0
        self._refresh_market(update=True)

    def _filtered(self):
        q = self.query
        res = []
        for t, c in self.by_t.items():
            if self.sector != "ALL" and c["sector"] != self.sector:
                continue
            if q and q not in t.lower() and q not in c["name"].lower():
                continue
            res.append(t)
        return res

    def _set_sector(self, s):
        self.sector = s
        self.pg = 0
        self._refresh_market(update=True)

    def _page_step(self, d):
        self.pg += d
        self._refresh_market(update=True)

    def _refresh_market(self, update=False):
        chips = []
        for s in self.SECTORS:
            on = s == self.sector
            chips.append(ft.Container(
                content=_text(s, 11, BG if on else CY, True),
                bgcolor=CY if on else _a(CY, 0.10), border_radius=14,
                padding=ft.Padding(left=12, top=6, right=12, bottom=6), ink=True,
                on_click=lambda e, v=s: self._set_sector(v)))
        self.chips.controls = chips

        tick = self._filtered()
        pages = max(1, math.ceil(len(tick) / self.PER_PAGE))
        self.pg = max(0, min(self.pg, pages - 1))
        chunk = tick[self.pg * self.PER_PAGE:(self.pg + 1) * self.PER_PAGE]
        rows = []
        for t in chunk:
            c = self.by_t[t]
            rows.append(ft.Container(
                content=ft.Row([
                    ft.Column([
                        _text(c["name"], 13, TXT, True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        _text(f"{t}  |  {c['sector']}", 10, DIM)], spacing=1, expand=True),
                    ft.Column([_text(_money(self.price(t)), 13, TXT, True), _pill(self.change(t))],
                              spacing=3, horizontal_alignment=ft.CrossAxisAlignment.END),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                bgcolor=CARD, border=_border(LINE), border_radius=14,
                padding=ft.Padding(left=12, top=9, right=12, bottom=9), ink=True,
                on_click=lambda e, v=t: self._inspect(v)))
        if not rows:
            rows.append(_card(_text("No companies match your filter.", 12, DIM)))
        self.list_col.controls = rows

        def arrow(icon, d, enabled):
            col = CY if enabled else LINE
            return ft.Container(
                content=ft.Icon(_ic(icon), color=col, size=20), padding=8, border_radius=12,
                bgcolor=CARD2, ink=enabled,
                on_click=(lambda e: self._page_step(d)) if enabled else None)

        self.pager.controls = [
            arrow("CHEVRON_LEFT", -1, self.pg > 0),
            _text(f"Page {self.pg + 1}/{pages}  |  {len(tick)} listed", 11, DIM),
            arrow("CHEVRON_RIGHT", 1, self.pg < pages - 1),
        ]
        if update:
            for c in (self.chips, self.list_col, self.pager):
                _upd(c)

    def _inspect(self, t):
        self.sel = t
        self.qty = 1
        self._show_tab(1)

    # ------------------------------------------------ inspect & trade
    def _inspect_view(self):
        t = self.sel
        if not t or t not in self.by_t:
            return _card(ft.Column([
                ft.Icon(_ic("TOUCH_APP"), color=CY, size=30),
                _text("Pick a company in Market to inspect and trade.", 13, TXT, True),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8))
        c = self.by_t[t]
        p = self.price(t)
        hist = self.state["hist"].get(t, [p])[-30:]
        lo, hi = min(hist), max(hist)
        span = (hi - lo) or 1.0
        bars = []
        for i, v in enumerate(hist):
            prev = hist[i - 1] if i else v
            bars.append(ft.Container(
                expand=True, height=12 + 108 * (v - lo) / span,
                bgcolor=EM if v >= prev else RED, border_radius=2))
        chart = ft.Row(bars, spacing=2, height=124, vertical_alignment=ft.CrossAxisAlignment.END)

        own = self.state["holdings"].get(t)
        shares = own["shares"] if own else 0
        stats = ft.Row([
            self._stat("Drift (mu)", f"{c['mu'] * 100:+.1f}%", CY),
            self._stat("Volatility (sigma)", f"{c['sigma'] * 100:.1f}%", AMB),
            self._stat("Owned", f"{shares}", EM),
        ], spacing=8)

        qty_chips = []
        for q in self.QTYS:
            on = q == self.qty
            qty_chips.append(ft.Container(
                content=_text(str(q), 11, BG if on else EM, True),
                bgcolor=EM if on else _a(EM, 0.10), border_radius=12,
                padding=ft.Padding(left=11, top=7, right=11, bottom=7), ink=True,
                on_click=lambda e, v=q: self._set_qty(v)))

        return ft.Column([
            _card(ft.Column([
                ft.Row([ft.Column([_text(c["name"], 16, TXT, True), _text(f"{t}  |  {c['sector']}", 11, DIM)],
                                  spacing=1, expand=True),
                        ft.Column([_text(_money(p), 18, TXT, True), _pill(self.change(t))], spacing=3,
                                  horizontal_alignment=ft.CrossAxisAlignment.END)]),
                chart,
                _text("Last 30 trading days", 10, DIM),
            ], spacing=10), accent=EM),
            stats,
            _card(ft.Column([
                _text("Quantity", 11, DIM, True),
                ft.Row(qty_chips, wrap=True, spacing=8, run_spacing=8),
                ft.Row([_button("BUY", "ADD", EM, lambda e: self._trade(True), expand=True),
                        _button("SELL", "REMOVE", RED, lambda e: self._trade(False), expand=True)], spacing=10),
            ], spacing=10)),
        ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)

    def _stat(self, label, value, color):
        return ft.Container(
            content=ft.Column([_text(label, 10, DIM), _text(value, 15, color, True)], spacing=2),
            bgcolor=CARD, border=_border(LINE), border_radius=14, padding=12, expand=True)

    def _set_qty(self, q):
        self.qty = q
        self._show_tab(1)

    def _trade(self, buy):
        t = self.sel
        if not t:
            return
        st = self.state
        p = self.price(t)
        own = st["holdings"].get(t)
        owned = own["shares"] if own else 0
        if self.qty == "MAX":
            n = int(st["cash"] // p) if buy else owned
        else:
            n = int(self.qty)
        if n <= 0:
            self._say("Nothing to trade at that size.", AMB)
            return
        if buy:
            cost = n * p
            if cost > st["cash"] + 1e-9:
                self._say("Not enough cash. Borrow from the Margin Bank or lower the quantity.", RED)
                return
            st["cash"] -= cost
            if own:
                tot = own["shares"] + n
                own["avg"] = (own["avg"] * own["shares"] + cost) / tot
                own["shares"] = tot
            else:
                st["holdings"][t] = {"shares": n, "avg": p}
            self._say(f"Bought {n} {t} @ {_money(p)}", EM)
        else:
            if n > owned:
                self._say(f"You only own {owned} {t}.", RED)
                return
            st["cash"] += n * p
            pl = n * (p - own["avg"])
            own["shares"] -= n
            if own["shares"] <= 0:
                del st["holdings"][t]
            self._say(f"Sold {n} {t} @ {_money(p)}  ({_signed_money(pl)} realized)", EM if pl >= 0 else RED)
        self._save()
        self._refresh_header()
        self._show_tab(1)

    # -------------------------------------------------------- portfolio
    def _portfolio_view(self):
        st = self.state
        hv = self.holdings_value()
        up = self.unrealized()
        ltv = self.ltv()
        if ltv < 0.20:
            lab, col = "LOW", EM
        elif ltv < 0.45:
            lab, col = "MODERATE", CY
        elif ltv < 0.70:
            lab, col = "HIGH", AMB
        else:
            lab, col = "CRITICAL", RED
        try:
            bar = ft.ProgressBar(value=min(1.0, ltv / 0.9), color=col, bgcolor=CARD2, height=10, border_radius=5)
        except Exception:
            bar = ft.ProgressBar(value=min(1.0, ltv / 0.9), color=col, bgcolor=CARD2)

        summary = _card(ft.Column([
            self._kv("Cash", _money(st["cash"])),
            self._kv("Holdings value", _money(hv)),
            self._kv("Margin debt", _money(st["debt"]), RED if st["debt"] > 0 else TXT),
            self._kv("Unrealized P/L", _signed_money(up), EM if up >= 0 else RED),
            self._kv("Net worth", _money(self.net_worth()), EM, True),
        ], spacing=6), accent=EM)

        risk = _card(ft.Column([
            ft.Row([_text("Margin Risk", 12, DIM, True), _text(lab, 12, col, True)],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            bar,
            _text(f"Debt is {ltv * 100:.1f}% of your assets. Above 90% triggers a forced margin call.", 10, DIM),
        ], spacing=8), accent=col)

        rows = []
        for t, h in sorted(st["holdings"].items(), key=lambda kv: -kv[1]["shares"] * self.price(kv[0])):
            c = self.by_t.get(t)
            if not c:
                continue
            pl = h["shares"] * (self.price(t) - h["avg"])
            plp = (self.price(t) / h["avg"] - 1) * 100 if h["avg"] else 0.0
            rows.append(ft.Container(
                content=ft.Row([
                    ft.Column([_text(c["name"], 13, TXT, True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                               _text(f"{h['shares']} sh  |  avg {_money(h['avg'])}", 10, DIM)],
                              spacing=1, expand=True),
                    ft.Column([_text(_money(h["shares"] * self.price(t)), 13, TXT, True),
                               _text(f"{_signed_money(pl)} ({plp:+.1f}%)", 10, EM if pl >= 0 else RED, True)],
                              spacing=2, horizontal_alignment=ft.CrossAxisAlignment.END),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                bgcolor=CARD, border=_border(LINE), border_radius=14, padding=12, ink=True,
                on_click=lambda e, v=t: self._inspect(v)))
        if not rows:
            rows.append(_card(_text("No open positions yet. Buy something in Trade.", 12, DIM)))
        return ft.Column([summary, risk, _text("Positions", 12, DIM, True)] + rows,
                         spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)

    def _kv(self, k, v, color=TXT, big=False):
        return ft.Row([_text(k, 12, DIM), _text(v, 15 if big else 13, color, True)],
                      alignment=ft.MainAxisAlignment.SPACE_BETWEEN)

    # ------------------------------------------------------ time & court
    def _time_view(self):
        st = self.state
        skips = ft.Row(
            [_button(f"+{n}D", None, CY, lambda e, d=n: self._skip(d), solid=False) for n in self.SKIPS],
            wrap=True, spacing=8, run_spacing=8)
        avail = max(0.0, 2.0 * max(0.0, self.net_worth()) - st["debt"])

        bank = _card(ft.Column([
            ft.Row([ft.Icon(_ic("ACCOUNT_BALANCE"), color=AMB, size=20), _text("Margin Bank", 14, TXT, True)],
                   spacing=8),
            self._kv("Outstanding debt", _money(st["debt"]), RED if st["debt"] > 0 else TXT),
            self._kv("Credit available", _money(avail), AMB),
            _text("Borrow", 11, DIM, True),
            ft.Row([_button("$1K", None, AMB, lambda e: self._borrow(1000), True, False),
                    _button("$5K", None, AMB, lambda e: self._borrow(5000), True, False),
                    _button("MAX", None, AMB, lambda e: self._borrow("MAX"), True, False)], spacing=8),
            _text("Repay", 11, DIM, True),
            ft.Row([_button("$1K", None, EM, lambda e: self._repay(1000), True, False),
                    _button("$5K", None, EM, lambda e: self._repay(5000), True, False),
                    _button("ALL", None, EM, lambda e: self._repay("ALL"), True, False)], spacing=8),
            _text("Debt accrues 0.03% interest per day.", 10, DIM),
        ], spacing=8), accent=AMB)

        pending = bool(st.get("court"))
        court = _card(ft.Column([
            ft.Row([ft.Icon(_ic("GAVEL"), color=RED if pending else CY, size=20),
                    _text("SEC Courtroom", 14, TXT, True)], spacing=8),
            _text("A subpoena is waiting for your response." if pending
                  else "No active case. Large positions can attract SEC attention.",
                  12, RED if pending else DIM),
            _button("OPEN CASE", "GAVEL", RED, lambda e: self._show_court("pending")) if pending else ft.Container(),
        ], spacing=8), accent=RED if pending else None)

        return ft.Column([
            _card(ft.Column([ft.Row([ft.Icon(_ic("SCHEDULE"), color=CY, size=20),
                                     _text("Skip Time", 14, TXT, True)], spacing=8), skips], spacing=10), accent=CY),
            bank, court,
        ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)

    def _skip(self, days):
        if self.state.get("court"):
            self._say("Resolve the SEC case before moving time forward.", AMB)
            return
        if not self.can_time_skip():
            return  # silent lock, no countdown
        self.last_skip = time.time()
        try:
            self._advance(days)
        except Exception as ex:
            self._say(f"Time skip failed safely: {ex}", RED)
            return
        self._save()
        self._refresh_all()
        if self.state.get("court"):
            self._show_court("pending")

    def _advance(self, days):
        st = self.state
        for t, c in self.by_t.items():
            p = st["prices"].get(t, c["price"])
            st["ref"][t] = p
            h = st["hist"].setdefault(t, [p])
            for _ in range(days):
                p = self.eng.step_price(p, c["mu"], c["sigma"])
                h.append(round(p, 4))
            st["prices"][t] = round(p, 4)
            st["hist"][t] = h[-60:]
        st["day"] += days
        st["debt"] = round(st["debt"] * (1.0003 ** days), 2)

        msgs = [f"Advanced {days} day{'s' if days != 1 else ''}."]
        if st["debt"] > 0 and self.ltv() >= 0.90:
            msgs.append(self._margin_call())
        hv = self.holdings_value()
        if hv > 2000 and not st.get("court"):
            chance = 1 - (1 - 0.004) ** days
            if random.random() < chance:
                fine = max(250.0, round(0.06 * max(self.net_worth(), 0.0), 2))
                st["court"] = {"fine": fine}
                msgs.append("The SEC has opened a case against you.")
        self._say(" ".join(msgs), CY)

    def _margin_call(self):
        st = self.state
        need = st["debt"]
        raised = 0.0
        for t in list(st["holdings"].keys()):
            if st["cash"] >= need:
                break
            h = st["holdings"].pop(t)
            proceeds = h["shares"] * self.price(t)
            st["cash"] += proceeds
            raised += proceeds
        pay = min(st["cash"], st["debt"])
        st["cash"] -= pay
        st["debt"] -= pay
        return f"MARGIN CALL: positions liquidated ({_money(raised)}) to cover debt."

    def _borrow(self, amt):
        st = self.state
        avail = max(0.0, 2.0 * max(0.0, self.net_worth()) - st["debt"])
        amt = avail if amt == "MAX" else float(amt)
        if amt <= 0 or amt > avail + 1e-9:
            self._say("Credit limit reached.", RED)
            return
        st["cash"] += amt
        st["debt"] += amt
        self._say(f"Borrowed {_money(amt)}.", AMB)
        self._save()
        self._refresh_header()
        self._show_tab(3)

    def _repay(self, amt):
        st = self.state
        cap = min(st["cash"], st["debt"])
        amt = cap if amt == "ALL" else min(float(amt), cap)
        if amt <= 0:
            self._say("Nothing to repay.", AMB)
            return
        st["cash"] -= amt
        st["debt"] -= amt
        self._say(f"Repaid {_money(amt)}.", EM)
        self._save()
        self._refresh_header()
        self._show_tab(3)

    # ------------------------------------------------------ SEC modal
    def _show_court(self, stage, verdict=None, color=TXT):
        st = self.state
        court = st.get("court")
        if stage == "pending" and court:
            fine = court["fine"]
            content = ft.Column([
                ft.Row([ft.Icon(_ic("GAVEL"), color=RED, size=26), _text("SEC Enforcement Notice", 16, TXT, True)],
                       spacing=10),
                _text("The SEC alleges irregular trading activity on your account. "
                      "Choose how to respond.", 12, DIM),
                self._kv("Settlement fine", _money(fine), AMB, True),
                _text("Settle: pay the fine now and close the case.\n"
                      "Fight in Court: about 45% chance of dismissal, "
                      "otherwise the penalty is 2.5x the fine.", 11, DIM),
                ft.Row([_button("Settle", "HANDSHAKE", AMB, lambda e: self._court_settle(), True),
                        _button("Fight in Court", "BALANCE", RED, lambda e: self._court_fight(), True)],
                       spacing=10),
            ], spacing=12, tight=True)
        elif stage == "verdict":
            content = ft.Column([
                ft.Row([ft.Icon(_ic("GAVEL"), color=color, size=26), _text("Verdict", 16, TXT, True)], spacing=10),
                _text(verdict or "", 13, color, True),
                _button("CONTINUE", "CHECK", EM, lambda e: self._hide_court(), True),
            ], spacing=12, tight=True)
        else:
            self._hide_court()
            return
        self.court_layer.content = _card(content, accent=RED, padding=18)
        self.court_layer.visible = True
        _upd(self.court_layer)

    def _hide_court(self):
        self.court_layer.visible = False
        self.court_layer.content = None
        _upd(self.court_layer)
        self._refresh_all()

    def _pay(self, amount):
        st = self.state
        if st["cash"] >= amount:
            st["cash"] -= amount
        else:
            st["debt"] += amount - st["cash"]
            st["cash"] = 0.0

    def _court_settle(self):
        court = self.state.get("court")
        if not court:
            return
        self._pay(court["fine"])
        self.state["court"] = None
        self._save()
        self._refresh_header()
        self._show_court("verdict", f"Settled. You paid {_money(court['fine'])}.", AMB)

    def _court_fight(self):
        court = self.state.get("court")
        if not court:
            return
        self.state["court"] = None
        if random.random() < 0.45:
            msg, col = "Case dismissed. You owe nothing.", EM
        else:
            pen = court["fine"] * 2.5
            self._pay(pen)
            msg, col = f"Guilty. Penalty of {_money(pen)} applied.", RED
        self._save()
        self._refresh_header()
        self._show_court("verdict", msg, col)


# ------------------------------------------------------------ public API
def _error_view(ex):
    tb = traceback.format_exc()
    return ft.Container(
        expand=True, bgcolor=BG, padding=16,
        content=ft.Column([
            ft.Row([ft.Icon(_ic("WARNING_AMBER"), color=AMB, size=28),
                    _text("QDotMarket hit a problem", 16, AMB, True)], spacing=10),
            _text("The launcher is fine. This game view failed to start safely.", 12, DIM),
            _text(f"{type(ex).__name__}: {ex}", 12, TXT, selectable=True),
            _text(tb[-900:], 9, DIM, selectable=True),
        ], spacing=10, scroll=ft.ScrollMode.AUTO))


def build_game_view(page, on_exit=None):
    """Return the QDotMarket control. Guaranteed not to raise."""
    try:
        return QDotMarketView(page, on_exit=on_exit).root
    except Exception as ex:
        return _error_view(ex)


def get_engine_report():
    """Small diagnostics dict the launcher can surface in Verify Game Files."""
    try:
        e = get_engine()
        return {"source": e.source, "companies": len(e.companies), "rich_stubbed": e.rich_stubbed,
                "notes": list(e.notes), "save_path": save_path()}
    except Exception as ex:
        return {"source": "error", "notes": [str(ex)]}


if __name__ == "__main__":
    def _main(page: ft.Page):
        page.title = "QDotMarket"
        page.bgcolor = BG
        page.padding = 0
        page.add(build_game_view(page))

    ft.run(_main)


# --- QDOT_MARKET_CINEMATIC_V2 ---
import asyncio as _qdot_mkt_asyncio
import inspect as _qdot_mkt_inspect
import flet as _qdot_mkt_ft


def _qdot_mkt_make_candle(body_h: int, wick_h: int, color: str):
    wick = _qdot_mkt_ft.Container(
        width=2,
        height=wick_h,
        bgcolor=color,
        border_radius=_qdot_mkt_ft.BorderRadius.all(1),
        animate=_qdot_mkt_ft.Animation(140, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
    )
    body = _qdot_mkt_ft.Container(
        width=12,
        height=body_h,
        bgcolor=color,
        border_radius=_qdot_mkt_ft.BorderRadius.all(2),
        shadow=_qdot_mkt_ft.BoxShadow(
            spread_radius=0,
            blur_radius=12,
            color=color,
        ),
        animate=_qdot_mkt_ft.Animation(140, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
    )
    col = _qdot_mkt_ft.Container(
        width=16,
        height=88,
        alignment=_qdot_mkt_ft.Alignment(0, 1),
        content=_qdot_mkt_ft.Stack(
            width=16,
            height=88,
            controls=[
                _qdot_mkt_ft.Container(width=16, height=88, alignment=_qdot_mkt_ft.Alignment(0, 0), content=wick),
                _qdot_mkt_ft.Container(width=16, height=88, alignment=_qdot_mkt_ft.Alignment(0, 0), content=body),
            ],
        ),
    )
    return col, body, wick


def _qdot_build_market_cinematic_overlay(on_skip):
    init_specs = [
        (20, 34, "#FF2A5F"),
        (30, 44, "#00FF88"),
        (18, 30, "#FF2A5F"),
        (36, 52, "#00FF88"),
        (24, 38, "#FF2A5F"),
        (40, 56, "#00FF88"),
        (28, 42, "#00FF88"),
    ]
    candles = [_qdot_mkt_make_candle(bh, wh, c) for bh, wh, c in init_specs]

    chart_icon = _qdot_mkt_ft.Icon(
        _qdot_mkt_ft.Icons.CANDLESTICK_CHART,
        size=48,
        color="#00FF88",
        opacity=0.0,
        scale=0.5,
        animate_opacity=_qdot_mkt_ft.Animation(260, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
        animate_scale=_qdot_mkt_ft.Animation(320, _qdot_mkt_ft.AnimationCurve.EASE_OUT_BACK),
    )

    candles_row = _qdot_mkt_ft.Row(
        alignment=_qdot_mkt_ft.MainAxisAlignment.CENTER,
        vertical_alignment=_qdot_mkt_ft.CrossAxisAlignment.END,
        spacing=8,
        controls=[c[0] for c in candles] + [chart_icon],
    )

    market_title = _qdot_mkt_ft.Text(
        "QDOT MARKET",
        size=30,
        weight=_qdot_mkt_ft.FontWeight.BOLD,
        color="#00FF88",
        style=_qdot_mkt_ft.TextStyle(letter_spacing=8),
        opacity=0.0,
        scale=0.92,
        animate_opacity=_qdot_mkt_ft.Animation(340, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
        animate_scale=_qdot_mkt_ft.Animation(340, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
    )

    market_sub = _qdot_mkt_ft.Text(
        "QUANTITATIVE EXCHANGE & LITIGATION SIMULATOR",
        size=11,
        weight=_qdot_mkt_ft.FontWeight.W_600,
        color="#7C8B9E",
        style=_qdot_mkt_ft.TextStyle(letter_spacing=3),
        text_align=_qdot_mkt_ft.TextAlign.CENTER,
        opacity=0.0,
        animate_opacity=_qdot_mkt_ft.Animation(340, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
    )

    telemetry_text = _qdot_mkt_ft.Text(
        "MOUNTING 115+ EQUITIES...",
        size=11,
        weight=_qdot_mkt_ft.FontWeight.W_600,
        color="#00FF88",
        style=_qdot_mkt_ft.TextStyle(letter_spacing=2),
        opacity=0.0,
        animate_opacity=_qdot_mkt_ft.Animation(200, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
    )

    bar_fill = _qdot_mkt_ft.Container(
        width=0,
        height=4,
        bgcolor="#00FF88",
        border_radius=_qdot_mkt_ft.BorderRadius.all(2),
        shadow=_qdot_mkt_ft.BoxShadow(
            spread_radius=0,
            blur_radius=12,
            color="#00FF88",
        ),
        animate=_qdot_mkt_ft.Animation(360, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
    )

    bar_track = _qdot_mkt_ft.Container(
        expand=True,
        height=4,
        bgcolor="#111827",
        border_radius=_qdot_mkt_ft.BorderRadius.all(2),
        alignment=_qdot_mkt_ft.Alignment(-1, 0),
        opacity=0.0,
        animate_opacity=_qdot_mkt_ft.Animation(200, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
        content=bar_fill,
    )

    skip_hint = _qdot_mkt_ft.Text(
        "TAP TO SKIP",
        size=10,
        color="#475569",
        style=_qdot_mkt_ft.TextStyle(letter_spacing=2),
    )

    overlay = _qdot_mkt_ft.Container(
        expand=True,
        left=0,
        top=0,
        right=0,
        bottom=0,
        bgcolor="#04060A",
        padding=_qdot_mkt_ft.Padding.symmetric(horizontal=28, vertical=28),
        opacity=1.0,
        animate_opacity=_qdot_mkt_ft.Animation(240, _qdot_mkt_ft.AnimationCurve.EASE_OUT),
        on_click=on_skip,
        content=_qdot_mkt_ft.Column(
            expand=True,
            alignment=_qdot_mkt_ft.MainAxisAlignment.SPACE_BETWEEN,
            horizontal_alignment=_qdot_mkt_ft.CrossAxisAlignment.CENTER,
            controls=[
                _qdot_mkt_ft.Container(height=16),
                _qdot_mkt_ft.Column(
                    alignment=_qdot_mkt_ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=_qdot_mkt_ft.CrossAxisAlignment.CENTER,
                    spacing=20,
                    controls=[
                        candles_row,
                        _qdot_mkt_ft.Column(
                            horizontal_alignment=_qdot_mkt_ft.CrossAxisAlignment.CENTER,
                            spacing=8,
                            controls=[market_title, market_sub],
                        ),
                    ],
                ),
                _qdot_mkt_ft.Column(
                    horizontal_alignment=_qdot_mkt_ft.CrossAxisAlignment.CENTER,
                    spacing=10,
                    controls=[
                        telemetry_text,
                        _qdot_mkt_ft.Row(controls=[bar_track]),
                        skip_hint,
                    ],
                ),
            ],
        ),
    )

    return {
        "overlay": overlay,
        "candles": candles,
        "chart_icon": chart_icon,
        "market_title": market_title,
        "market_sub": market_sub,
        "telemetry_text": telemetry_text,
        "bar_track": bar_track,
        "bar_fill": bar_fill,
    }


def _qdot_is_market_launch(args, kwargs, fn_name: str) -> bool:
    if "market" in fn_name.lower():
        return True
    for a in args:
        s = str(a).lower()
        if "qdotmarket" in s or "qdot_market" in s or "market" in s:
            return True
    for v in kwargs.values():
        s = str(v).lower()
        if "qdotmarket" in s or "qdot_market" in s or "market" in s:
            return True
    return False


def _qdot_extract_page(args, kwargs):
    if "page" in kwargs and kwargs["page"] is not None:
        return kwargs["page"]
    for a in args:
        if hasattr(a, "run_task") and hasattr(a, "update"):
            return a
        if hasattr(a, "page") and hasattr(a.page, "run_task"):
            return a.page
    return None


def _qdot_mkt_mount_controls(page: _qdot_mkt_ft.Page, target_container: _qdot_mkt_ft.Container, stack: _qdot_mkt_ft.Stack):
    captured = [c for c in list(page.controls) if c is not stack]
    if captured:
        if len(captured) == 1:
            target_container.content = captured[0]
        else:
            target_container.content = _qdot_mkt_ft.Column(expand=True, controls=captured)
        page.controls.clear()
        page.controls.append(stack)


def _qdot_wrap_market_launcher(orig_fn):
    def _wrapped_market_launcher(*args, **kwargs):
        if not _qdot_is_market_launch(args, kwargs, getattr(orig_fn, "__name__", "")):
            return orig_fn(*args, **kwargs)

        page = _qdot_extract_page(args, kwargs)
        if page is None:
            return orig_fn(*args, **kwargs)

        state = {"skipped": False}
        main_content_container = _qdot_mkt_ft.Container(expand=True)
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

        ui.update(_qdot_build_market_cinematic_overlay(_on_skip))
        fullscreen_intro_overlay = ui["overlay"]
        stack = _qdot_mkt_ft.Stack(
            expand=True,
            controls=[main_content_container, fullscreen_intro_overlay],
        )
        stack_ref["stack"] = stack

        page.bgcolor = "#04060A"
        page.controls.clear()
        page.controls.append(stack)
        page.update()

        async def _run_market_intro():
            try:
                res = orig_fn(*args, **kwargs)
                if _qdot_mkt_inspect.isawaitable(res):
                    await res
                _qdot_mkt_mount_controls(page, main_content_container, stack)
                page.update()

                if state["skipped"]:
                    return

                # Stage 1 (0.0s - 1.1s): 7 candlestick bars surge & pulse dynamically
                frames = [
                    [(28, 42, "#00FF88"), (18, 30, "#FF2A5F"), (34, 50, "#00FF88"), (22, 36, "#FF2A5F"), (42, 58, "#00FF88"), (26, 40, "#FF2A5F"), (46, 62, "#00FF88")],
                    [(16, 28, "#FF2A5F"), (36, 52, "#00FF88"), (24, 38, "#FF2A5F"), (44, 60, "#00FF88"), (30, 46, "#FF2A5F"), (50, 66, "#00FF88"), (34, 48, "#FF2A5F")],
                    [(32, 46, "#00FF88"), (24, 38, "#FF2A5F"), (40, 56, "#00FF88"), (34, 48, "#00FF88"), (48, 64, "#00FF88"), (38, 52, "#FF2A5F"), (54, 70, "#00FF88")],
                    [(22, 34, "#FF2A5F"), (34, 48, "#00FF88"), (30, 44, "#00FF88"), (42, 58, "#00FF88"), (52, 68, "#00FF88"), (46, 62, "#00FF88"), (60, 76, "#00FF88")],
                    [(26, 40, "#00FF88"), (38, 52, "#00FF88"), (34, 48, "#00FF88"), (46, 60, "#00FF88"), (56, 72, "#00FF88"), (52, 68, "#00FF88"), (64, 80, "#00FF88")],
                ]
                for frame in frames:
                    for (_, body, wick), (bh, wh, color) in zip(ui["candles"], frame):
                        body.height = bh
                        body.bgcolor = color
                        body.shadow.color = color
                        wick.height = wh
                        wick.bgcolor = color
                    page.update()
                    await _qdot_mkt_asyncio.sleep(0.22)
                    if state["skipped"]:
                        return

                # Stage 2 (1.1s - 2.3s): Ascending emerald bull-run + icon + QDOT MARKET reveal
                bull_run = [
                    (18, 28, "#00FF88"),
                    (26, 38, "#00FF88"),
                    (34, 48, "#00FF88"),
                    (42, 56, "#00FF88"),
                    (52, 68, "#00FF88"),
                    (62, 78, "#00FF88"),
                    (72, 86, "#00FF88"),
                ]
                for (_, body, wick), (bh, wh, color) in zip(ui["candles"], bull_run):
                    body.height = bh
                    body.bgcolor = color
                    body.shadow.color = color
                    wick.height = wh
                    wick.bgcolor = color
                ui["chart_icon"].opacity = 1.0
                ui["chart_icon"].scale = 1.0
                page.update()
                await _qdot_mkt_asyncio.sleep(0.40)
                if state["skipped"]:
                    return

                ui["market_title"].opacity = 1.0
                ui["market_title"].scale = 1.0
                ui["market_sub"].opacity = 1.0
                page.update()
                await _qdot_mkt_asyncio.sleep(0.80)
                if state["skipped"]:
                    return

                # Stage 3 (2.3s - 3.5s): Rapid-fire boot telemetry bar
                bar_w = max(260, int((getattr(page, "width", None) or 360) - 56))
                ui["telemetry_text"].opacity = 1.0
                ui["bar_track"].opacity = 1.0
                ui["bar_fill"].width = int(bar_w * 0.35)
                page.update()
                await _qdot_mkt_asyncio.sleep(0.38)
                if state["skipped"]:
                    return

                ui["telemetry_text"].value = "SYNCING STOCHASTIC ENGINE..."
                ui["bar_fill"].width = int(bar_w * 0.72)
                page.update()
                await _qdot_mkt_asyncio.sleep(0.38)
                if state["skipped"]:
                    return

                ui["telemetry_text"].value = "OPENING ORDER BOOKS..."
                ui["bar_fill"].width = bar_w
                page.update()
                await _qdot_mkt_asyncio.sleep(0.24)
                if state["skipped"]:
                    return

                fullscreen_intro_overlay.opacity = 0.0
                page.update()
                await _qdot_mkt_asyncio.sleep(0.20)
            except Exception:
                pass
            finally:
                _finish_overlay()

        page.run_task(_run_market_intro)

    return _wrapped_market_launcher

QDotMarketView._refresh_market = _qdot_wrap_market_launcher(QDotMarketView._refresh_market)
