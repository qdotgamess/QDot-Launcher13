"""
qdot_theme.py  -  QDot Launcher Console Design System
QDot Games  |  Quantum Console OS v4.2

Flet >= 0.80. No emojis: Material vector icons, geometric containers and
neon-bordered elevation cards only.

Only plain constructors (ft.Padding(...), ft.Border(...), ft.BorderRadius(...),
ft.Alignment(...)) are used, so the module is immune to the 0.80 helper
renames (ft.padding.* / ft.border.* / ft.alignment.*).
"""

import asyncio

import flet as ft

# --------------------------------------------------------------------------- #
#  COLOR TOKENS
# --------------------------------------------------------------------------- #
BG_VOID = "#06080C"
BG_SURFACE = "#0D1117"
BG_ELEVATED = "#141B24"
BG_RAISED = "#1A2330"

ACCENT_PRIMARY = "#00FF88"    # emerald
ACCENT_SECONDARY = "#00E5FF"  # cyan
DANGER = "#FF2A5F"            # crimson
WARNING = "#FFB800"

TEXT_PRIMARY = "#E6EDF3"
TEXT_MUTED = "#7D8590"
TEXT_DIM = "#4B5563"
BORDER_SUBTLE = "#1E2833"

BRAND = "QDOT GAMES"
OS_NAME = "QUANTUM CONSOLE OS v4.2"


# --------------------------------------------------------------------------- #
#  LOW-LEVEL HELPERS
# --------------------------------------------------------------------------- #
def alpha(color: str, opacity: float) -> str:
    """Return '#AARRGGBB' for a '#RRGGBB' color at the given opacity (0-1)."""
    h = color.lstrip("#")[-6:]
    a = int(max(0.0, min(1.0, opacity)) * 255)
    return f"#{a:02X}{h}"


def pad(left=0, top=0, right=0, bottom=0) -> ft.Padding:
    return ft.Padding(left=left, top=top, right=right, bottom=bottom)


def pad_all(v: float) -> ft.Padding:
    return ft.Padding(left=v, top=v, right=v, bottom=v)


def pad_sym(h: float = 0, v: float = 0) -> ft.Padding:
    return ft.Padding(left=h, top=v, right=h, bottom=v)


def border_all(width: float, color: str) -> ft.Border:
    s = ft.BorderSide(width, color)
    return ft.Border(top=s, right=s, bottom=s, left=s)


def radius(r: float) -> ft.BorderRadius:
    return ft.BorderRadius(r, r, r, r)


def radius_top(r: float) -> ft.BorderRadius:
    return ft.BorderRadius(r, r, 0, 0)


CENTER = ft.Alignment(0, 0)


def glow(color: str, strength: float = 0.35, blur: float = 18) -> list:
    return [
        ft.BoxShadow(
            spread_radius=0,
            blur_radius=blur,
            color=alpha(color, strength),
            offset=ft.Offset(0, 0),
        )
    ]


def txt(
    value,
    size: float = 13,
    color: str = TEXT_PRIMARY,
    weight=None,
    ls: float = None,
    expand: bool = False,
    align=None,
    no_wrap: bool = False,
) -> ft.Text:
    """Console typography. Wraps by default (names are never truncated)."""
    kw = dict(
        value=str(value),
        size=size,
        color=color,
        weight=weight or ft.FontWeight.W_400,
        expand=expand,
        no_wrap=no_wrap,
    )
    if ls:
        kw["style"] = ft.TextStyle(letter_spacing=ls)
    if align is not None:
        kw["text_align"] = align
    return ft.Text(**kw)


def label(value, color: str = TEXT_MUTED, size: float = 10) -> ft.Text:
    """Small uppercase telemetry caption."""
    return txt(str(value).upper(), size=size, color=color, weight=ft.FontWeight.W_600, ls=1.4)


def title(value, size: float = 20, color: str = TEXT_PRIMARY) -> ft.Text:
    return txt(value, size=size, color=color, weight=ft.FontWeight.W_800, ls=1.2)


# --------------------------------------------------------------------------- #
#  PAGE SETUP
# --------------------------------------------------------------------------- #
def apply_console_theme(page: ft.Page, window_title: str = "QDot Launcher") -> None:
    page.title = window_title
    page.bgcolor = BG_VOID
    page.padding = 0
    page.spacing = 0
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(color_scheme_seed=ACCENT_PRIMARY)
    page.dark_theme = ft.Theme(color_scheme_seed=ACCENT_PRIMARY)


# --------------------------------------------------------------------------- #
#  CORE COMPONENTS
# --------------------------------------------------------------------------- #
def cyber_card(
    content: ft.Control,
    border_color: str = ACCENT_PRIMARY,
    padding: float = 16,
    glow_on: bool = True,
    expand=False,
    width=None,
    on_click=None,
    radius_px: float = 14,
) -> ft.Container:
    """Elevated dark card with a subtle neon edge and soft outer glow."""
    return ft.Container(
        content=content,
        padding=pad_all(padding),
        border_radius=radius(radius_px),
        border=border_all(1, alpha(border_color, 0.45)),
        gradient=ft.LinearGradient(
            begin=ft.Alignment(-1, -1),
            end=ft.Alignment(1, 1),
            colors=[BG_ELEVATED, BG_SURFACE],
        ),
        shadow=glow(border_color, 0.22, 16) if glow_on else None,
        expand=expand,
        width=width,
        on_click=on_click,
        ink=on_click is not None,
        animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
    )


def icon_badge(icon, color: str = ACCENT_PRIMARY, size: float = 40) -> ft.Container:
    """Rounded square vector-icon badge."""
    return ft.Container(
        content=ft.Icon(icon, color=color, size=size * 0.52),
        width=size,
        height=size,
        alignment=CENTER,
        bgcolor=alpha(color, 0.12),
        border=border_all(1, alpha(color, 0.5)),
        border_radius=radius(size * 0.28),
        shadow=glow(color, 0.25, 10),
    )


def stat_tile(
    icon,
    label_text: str,
    value: str,
    accent_color: str = ACCENT_PRIMARY,
    width: float = None,
    expand: bool = False,
) -> ft.Container:
    """Console telemetry block: icon badge + caption + value."""
    return ft.Container(
        content=ft.Row(
            [
                icon_badge(icon, accent_color, 34),
                ft.Column(
                    [
                        label(label_text, size=9),
                        txt(value, size=15, color=TEXT_PRIMARY, weight=ft.FontWeight.W_800),
                    ],
                    spacing=1,
                    tight=True,
                    expand=True,
                ),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        width=width,
        expand=expand,
        padding=pad_sym(10, 8),
        bgcolor=BG_ELEVATED,
        border=border_all(1, alpha(accent_color, 0.35)),
        border_radius=radius(12),
    )


def badge(text: str, color: str = ACCENT_SECONDARY, icon=None, filled: bool = False) -> ft.Container:
    fg = BG_VOID if filled else color
    row = []
    if icon:
        row.append(ft.Icon(icon, color=fg, size=12))
    row.append(txt(text.upper(), size=10, color=fg, weight=ft.FontWeight.W_700, ls=1))
    return ft.Container(
        content=ft.Row(row, spacing=4, tight=True),
        padding=pad_sym(8, 3),
        bgcolor=color if filled else alpha(color, 0.12),
        border=border_all(1, alpha(color, 0.55)),
        border_radius=radius(20),
    )


def delta_pill(pct: float) -> ft.Container:
    """Price % change pill (emerald up / crimson down)."""
    up = pct >= 0
    color = ACCENT_PRIMARY if up else DANGER
    icon = ft.Icons.ARROW_DROP_UP if up else ft.Icons.ARROW_DROP_DOWN
    return ft.Container(
        content=ft.Row(
            [ft.Icon(icon, color=color, size=18), txt(f"{abs(pct):.2f}%", 12, color, ft.FontWeight.W_700)],
            spacing=0,
            tight=True,
        ),
        padding=pad(2, 1, 8, 1),
        bgcolor=alpha(color, 0.12),
        border=border_all(1, alpha(color, 0.5)),
        border_radius=radius(20),
    )


def neon_button(
    text: str,
    icon=None,
    color: str = ACCENT_PRIMARY,
    on_click=None,
    filled: bool = False,
    expand: bool = False,
    width: float = None,
    height: float = 44,
    disabled: bool = False,
) -> ft.Container:
    fg = BG_VOID if filled else color
    items = []
    if icon:
        items.append(ft.Icon(icon, color=fg, size=18))
    items.append(txt(text, size=13, color=fg, weight=ft.FontWeight.W_700, ls=1))
    return ft.Container(
        content=ft.Row(items, alignment=ft.MainAxisAlignment.CENTER, spacing=8, tight=True),
        height=height,
        width=width,
        expand=expand,
        alignment=CENTER,
        padding=pad_sym(14, 0),
        bgcolor=color if filled else alpha(color, 0.10),
        border=border_all(1, alpha(color, 0.8)),
        border_radius=radius(10),
        shadow=None if disabled else glow(color, 0.35 if filled else 0.18, 14),
        opacity=0.4 if disabled else 1.0,
        on_click=None if disabled else on_click,
        ink=not disabled,
    )


def section_header(text: str, icon=None, color: str = ACCENT_SECONDARY, trailing: ft.Control = None) -> ft.Row:
    left = []
    if icon:
        left.append(ft.Icon(icon, color=color, size=18))
    left.append(txt(text.upper(), size=12, color=color, weight=ft.FontWeight.W_800, ls=1.6))
    row = [
        ft.Row(left, spacing=8, tight=True),
        ft.Container(height=1, bgcolor=alpha(color, 0.25), expand=True, margin=pad_sym(10, 0)),
    ]
    if trailing is not None:
        row.append(trailing)
    return ft.Row(row, vertical_alignment=ft.CrossAxisAlignment.CENTER)


def alert_banner(message: str, color: str = DANGER, icon=ft.Icons.LOCK) -> ft.Container:
    """Full-width status banner (red = locked / error, cyan = info, etc.)."""
    return ft.Container(
        content=ft.Row(
            [
                ft.Icon(icon, color=color, size=20),
                txt(message, size=12, color=TEXT_PRIMARY, weight=ft.FontWeight.W_600, expand=True),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=pad_sym(12, 10),
        bgcolor=alpha(color, 0.12),
        border=border_all(1, alpha(color, 0.7)),
        border_radius=radius(10),
        shadow=glow(color, 0.25, 12),
    )


# --------------------------------------------------------------------------- #
#  GAUGES
# --------------------------------------------------------------------------- #
def stat_gauge(
    label_text: str,
    fraction: float,
    color: str = ACCENT_PRIMARY,
    readout: str = "",
    caption: str = "",
    height: float = 8,
) -> ft.Column:
    """Labelled telemetry meter built on ft.ProgressBar."""
    fraction = max(0.0, min(1.0, float(fraction)))
    head = ft.Row(
        [label(label_text, size=10), txt(readout, size=13, color=color, weight=ft.FontWeight.W_800)],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
    )
    controls = [
        head,
        ft.ProgressBar(value=fraction, color=color, bgcolor=alpha(color, 0.12), bar_height=height),
    ]
    if caption:
        controls.append(txt(caption, size=10, color=TEXT_MUTED))
    return ft.Column(controls, spacing=5)


def segmented_gauge(fraction: float, segments: int = 12, color: str = ACCENT_PRIMARY, height: float = 12) -> ft.Row:
    """Custom segmented bar. Segments past 60% shift amber, past 85% crimson."""
    fraction = max(0.0, min(1.0, float(fraction)))
    lit = int(round(fraction * segments))
    cells = []
    for i in range(segments):
        pos = (i + 1) / segments
        c = DANGER if pos > 0.85 else (WARNING if pos > 0.60 else color)
        on = i < lit
        cells.append(
            ft.Container(
                expand=True,
                height=height,
                bgcolor=c if on else alpha(c, 0.10),
                border_radius=radius(3),
                shadow=glow(c, 0.5, 6) if on else None,
            )
        )
    return ft.Row(cells, spacing=3)


# --------------------------------------------------------------------------- #
#  STUDIO BOOT SEQUENCE  (~2 seconds)
# --------------------------------------------------------------------------- #
async def play_studio_boot(page: ft.Page, duration: float = 2.0) -> None:
    """
    Animated boot splash. Await it from an async main():

        async def main(page):
            apply_console_theme(page)
            await play_studio_boot(page)
            ...
    Leaves the page empty when finished.
    """
    status_steps = [
        "INITIALIZING KERNEL",
        "MOUNTING GAME PACKAGES",
        "ENGINE HANDSHAKE",
        "CONSOLE READY",
    ]

    logo = ft.Container(
        content=ft.Icon(ft.Icons.HEXAGON_OUTLINED, color=ACCENT_PRIMARY, size=64),
        width=112,
        height=112,
        alignment=CENTER,
        border=border_all(1, alpha(ACCENT_PRIMARY, 0.6)),
        border_radius=radius(28),
        bgcolor=alpha(ACCENT_PRIMARY, 0.06),
        shadow=glow(ACCENT_PRIMARY, 0.45, 40),
        scale=0.7,
        opacity=0.0,
        animate_scale=ft.Animation(700, ft.AnimationCurve.EASE_OUT_BACK),
        animate_opacity=ft.Animation(600, ft.AnimationCurve.EASE_OUT),
    )
    brand = txt(BRAND, size=30, color=TEXT_PRIMARY, weight=ft.FontWeight.W_900, ls=8)
    os_line = txt(OS_NAME, size=11, color=ACCENT_SECONDARY, weight=ft.FontWeight.W_600, ls=3)
    bar = ft.ProgressBar(
        value=0.0, color=ACCENT_PRIMARY, bgcolor=alpha(ACCENT_PRIMARY, 0.12), bar_height=4, width=260
    )
    status = txt(status_steps[0], size=10, color=TEXT_MUTED, weight=ft.FontWeight.W_600, ls=2)

    screen = ft.Container(
        content=ft.Column(
            [
                logo,
                ft.Container(height=22),
                brand,
                os_line,
                ft.Container(height=34),
                bar,
                ft.Container(height=10),
                status,
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=4,
        ),
        expand=True,
        alignment=CENTER,
        bgcolor=BG_VOID,
        gradient=ft.RadialGradient(
            center=ft.Alignment(0, -0.2),
            radius=0.9,
            colors=[alpha(ACCENT_PRIMARY, 0.07), BG_VOID],
        ),
    )

    page.controls.clear()
    page.add(screen)
    page.update()

    logo.scale = 1.0
    logo.opacity = 1.0
    page.update()

    steps = 20
    for i in range(1, steps + 1):
        bar.value = i / steps
        status.value = status_steps[min(len(status_steps) - 1, int((i - 1) / steps * len(status_steps)))]
        page.update()
        await asyncio.sleep(duration / steps)

    page.controls.clear()
    page.update()
