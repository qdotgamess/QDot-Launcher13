import math
import os
import random
import time

from rich.align import Align
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
VOWELS = "AEIOU"
PRICE_LO, PRICE_HI = math.log(15.0), math.log(4500.0)

SECTORS = {
    "Tech": (
        "MacroHard GoggleX InfoSus TomatoZ FaceBookie Nvidiuh Orakle Samsong Netflicks Snapchump "
        "Spotifry Adobee Zoomer Ciscoh Dellusion Lenovoid Intool Twitchy Redditto Tiktuck Linkdout Whatsapped",
        "Systems Labs Corp Soft Net Cloud AI",
        20,
    ),
    "Pharma": (
        "Pfaiser Modernah Johnsun Merkk Abbvee Bayerr Novartus Gileadly Amgone Regenerox Pilluxe "
        "Cureva Placebix Vaxxify Medicore Biogenie Zantaq Lillyput Roshe Sanofee GlaxoSmiley Tylenowl",
        "Pharma Biotech Labs Therapeutics Health Genomics",
        19,
    ),
    "Energy": (
        "Defiance Pestla Exxoff Chevrone Shelly BeePee Totalyte Gazprompt Aramcoal AdaniX NTPCee "
        "Vestasty Sunrunner Enphasis Dukeburn Voltaire Wattson Torquey Petrolas Lukoilish Fusiona Ohmega",
        "Energy Power Oil Grid Fuel Ind Renewables",
        19,
    ),
    "Finance": (
        "TataBye PayTMe HDFCry JPMorgone Goldmann Citibonk WellsFargone Visaa Mastercarp Paypall Blackrocky "
        "Vanguardian Fidelitty Schwabble Berkshyre Robinhoodie Stripey Squarish Klarnia Barclaze Swissy Ubsee",
        "Bank Capital Financial Holdings Trust Payments",
        19,
    ),
    "Retail": (
        "AmazeOff Zomatoes Walmartyr Targit Costcoo HomeDepo Nikee Adidoss Starbuxx McDonuts Swiggly "
        "Flipkarted Ikeya Zarra Shopifry Etsyy Alibabble Cocacolla Pepsy Nestlay Lululemmon Chipotlee",
        "Stores Mart Brands Foods Outlet Group",
        19,
    ),
    "Crypto": (
        "Bitcoyn Etherwhat Dogecoyne Solanaa Ripplex Cardanope Polkadotty ShibaInuu Litecoyn Chainlinkd "
        "Avalaunch Tetherd Binancy Coinbaze Krakkin Moonshot Hodlr RugPull Pumpkoin Degenz Lambosoon Fomoo",
        "Coin Labs Chain Protocol DAO Mining Exchange",
        19,
    ),
}


def play_intro():
    os.system("cls" if os.name == "nt" else "clear")
    console = Console()
    title = Text(justify="center")
    title.append("QDot Games ", style="bold bright_green")
    title.append("Presents", style="bold cyan")
    bar = Text("━" * 28, style="bright_green", justify="center")
    body = Text("\n").join([bar, title, bar])
    panel = Panel(body, border_style="cyan", padding=(1, 8), expand=False)
    console.print(Align.center(panel, vertical="middle", height=max(console.height - 1, 9)))
    time.sleep(2)


def _ticker(root, taken):
    letters = [c for c in root.upper() if c.isalpha()]
    rest = letters[1:]
    pool = [letters[0]] + [c for c in rest if c not in VOWELS] + [c for c in rest if c in VOWELS]
    for n in (4, 3, 5):
        t = "".join(pool[:n])
        if t not in taken:
            return t
    while True:
        t = letters[0] + "".join(random.choices(ALPHA, k=random.randint(2, 4)))
        if t not in taken:
            return t


def generate_market():
    stocks, taken = [], set()
    for sector, (roots, suffixes, count) in SECTORS.items():
        suffixes = suffixes.split()
        for root in random.sample(roots.split(), count):
            ticker = _ticker(root, taken)
            taken.add(ticker)
            price = round(math.exp(random.uniform(PRICE_LO, PRICE_HI)), 2)
            if sector == "Crypto":
                vol = random.uniform(0.80, 1.35)
            else:
                vol = random.uniform(0.18, 0.75)
                if price < 40.0:
                    vol += random.uniform(0.20, 0.45)
            stocks.append({
                "ticker": ticker,
                "name": f"{root} {random.choice(suffixes)}",
                "sector": sector,
                "price": price,
                "prev_price": price,
                "drift": round(random.uniform(-0.18, 0.42), 4),
                "volatility": round(min(vol, 1.35), 4),
            })
    stocks.sort(key=lambda s: s["ticker"])
    return stocks
