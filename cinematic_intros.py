import asyncio
import inspect
import math
from typing import Any, Callable

import flet as ft


# ==============================================================================
# FLET >= 0.80.0 / 1.1.4+ COMPATIBILITY SHIELD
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

BG_OBSIDIAN = "#06080C"
BG_SURFACE = "#0D1117"
NEON_EMERALD = "#00FF88"
NEON_CYAN = "#00E5FF"
NEON_AMBER = "#FFB020"
NEON_CRIMSON = "#FF2A5F"
TEXT_PRIMARY = "#F0F4F8"
TEXT_MUTED = "#8B98A9"


async def _invoke_callback(on_complete: Callable[[], Any]) -> None:
    try:
        if inspect.iscoroutinefunction(on_complete):
            await on_complete()
        else:
            res = on_complete()
            if inspect.isawaitable(res):
                await res
    except Exception:
        pass


async def _cancellable_sleep(seconds: float, state: dict) -> bool:
    steps = max(1, int(seconds / 0.05))
    for _ in range(steps):
        if state.get("skipped"):
            return False
        await asyncio.sleep(0.05)
    return not state.get("skipped")


# ==============================================================================
# 1. STUDIO BOOT SEQUENCE (~4.2s)
# ==============================================================================
def play_launcher_intro(page: ft.Page, on_complete: Callable[[], Any]) -> None:
    state = {"skipped": False, "done": False}

    async def finish() -> None:
        if state["done"]:
            return
        state["done"] = True
        await _invoke_callback(on_complete)

    def on_skip(e: Any) -> None:
        state["skipped"] = True
        page.run_task(finish)

    # Stage 1: Quantum Core & 3 Concentric Radar Rings
    core_dot = ft.Container(
        width=18,
        height=18,
        border_radius=9,
        bgcolor=NEON_EMERALD,
        scale=0.1,
        opacity=0.0,
        animate_scale=450,
        animate_opacity=350,
    )
    ring_1 = ft.Container(
        width=72,
        height=72,
        border_radius=36,
        border=ft.Border.all(2, NEON_EMERALD),
        scale=0.2,
        opacity=0.0,
        animate_scale=600,
        animate_opacity=450,
    )
    ring_2 = ft.Container(
        width=136,
        height=136,
        border_radius=68,
        border=ft.Border.all(1.5, NEON_CYAN),
        scale=0.2,
        opacity=0.0,
        animate_scale=750,
        animate_opacity=550,
    )
    ring_3 = ft.Container(
        width=210,
        height=210,
        border_radius=105,
        border=ft.Border.all(1, NEON_EMERALD),
        scale=0.2,
        opacity=0.0,
        animate_scale=900,
        animate_opacity=650,
    )

    # Stage 2: 4-Way Laser Convergence & Diamond Q Emblem
    laser_top = ft.Container(
        width=3,
        height=90,
        bgcolor=NEON_CYAN,
        opacity=0.0,
        top=10,
        left=0,
        right=0,
        alignment=ft.Alignment(0, 0),
        animate_position=450,
        animate_opacity=300,
    )
    laser_bottom = ft.Container(
        width=3,
        height=90,
        bgcolor=NEON_CYAN,
        opacity=0.0,
        bottom=10,
        left=0,
        right=0,
        alignment=ft.Alignment(0, 0),
        animate_position=450,
        animate_opacity=300,
    )
    laser_left = ft.Container(
        width=110,
        height=3,
        bgcolor=NEON_EMERALD,
        opacity=0.0,
        left=10,
        top=0,
        bottom=0,
        alignment=ft.Alignment(0, 0),
        animate_position=450,
        animate_opacity=300,
    )
    laser_right = ft.Container(
        width=110,
        height=3,
        bgcolor=NEON_EMERALD,
        opacity=0.0,
        right=10,
        top=0,
        bottom=0,
        alignment=ft.Alignment(0, 0),
        animate_position=450,
        animate_opacity=300,
    )

    q_emblem = ft.Container(
        width=84,
        height=84,
        border_radius=18,
        rotate=math.pi / 4,
        bgcolor=BG_SURFACE,
        border=ft.Border.all(2.5, NEON_EMERALD),
        scale=0.3,
        opacity=0.0,
        animate_scale=420,
        animate_opacity=350,
        alignment=ft.Alignment(0, 0),
        content=ft.Container(
            rotate=-math.pi / 4,
            width=48,
            height=48,
            border_radius=24,
            bgcolor=BG_OBSIDIAN,
            border=ft.Border.all(2, NEON_CYAN),
            alignment=ft.Alignment(0, 0),
            content=ft.Text("Q", size=28, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
        ),
    )

    flash_lock = ft.Container(
        expand=True,
        bgcolor=NEON_EMERALD,
        opacity=0.0,
        animate_opacity=220,
    )

    # Stage 3: Studio Typography & Progress
    title_block = ft.Column(
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=6,
        opacity=0.0,
        animate_opacity=450,
        controls=[
            ft.Text(
                "Q D O T   G A M E S",
                size=26,
                weight=ft.FontWeight.BOLD,
                color=TEXT_PRIMARY,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                "QUANTUM INTERACTIVE ENTERTAINMENT",
                size=11,
                weight=ft.FontWeight.W_600,
                color=NEON_CYAN,
                text_align=ft.TextAlign.CENTER,
            ),
        ],
    )

    progress_bar = ft.ProgressBar(
        width=240,
        value=0.0,
        color=NEON_EMERALD,
        bgcolor=BG_SURFACE,
    )
    status_lbl = ft.Text(
        "CALIBRATING CLOUD CORE...",
        size=10,
        weight=ft.FontWeight.W_600,
        color=TEXT_MUTED,
    )
    progress_wrap = ft.Column(
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=6,
        opacity=0.0,
        animate_opacity=350,
        controls=[progress_bar, status_lbl],
    )

    skip_btn = ft.Container(
        top=16,
        right=16,
        content=ft.ElevatedButton(
            "SKIP",
            icon=ft.Icons.FAST_FORWARD,
            bgcolor=BG_SURFACE,
            color=NEON_CYAN,
            style=ft.ButtonStyle(
                padding=ft.Padding(12, 6, 12, 6),
                side=ft.BorderSide(1, NEON_CYAN),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=on_skip,
        ),
    )

    scene = ft.Stack(
        expand=True,
        controls=[
            ft.Container(expand=True, bgcolor=BG_OBSIDIAN),
            ft.Container(
                expand=True,
                alignment=ft.Alignment(0, -0.1),
                content=ft.Stack(
                    width=260,
                    height=260,
                    controls=[
                        ft.Container(expand=True, alignment=ft.Alignment(0, 0), content=ring_3),
                        ft.Container(expand=True, alignment=ft.Alignment(0, 0), content=ring_2),
                        ft.Container(expand=True, alignment=ft.Alignment(0, 0), content=ring_1),
                        ft.Container(expand=True, alignment=ft.Alignment(0, 0), content=core_dot),
                        laser_top,
                        laser_bottom,
                        laser_left,
                        laser_right,
                        ft.Container(expand=True, alignment=ft.Alignment(0, 0), content=q_emblem),
                    ],
                ),
            ),
            ft.Container(
                expand=True,
                alignment=ft.Alignment(0, 0.42),
                padding=ft.Padding(16, 0, 16, 0),
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=18,
                    controls=[title_block, progress_wrap],
                ),
            ),
            flash_lock,
            skip_btn,
        ],
    )

    async def run_sequence() -> None:
        try:
            page.controls.clear()
            page.add(scene)
            page.update()

            # Stage 1: Quantum Core Pulse (0.0s -> 1.2s)
            await asyncio.sleep(0.08)
            core_dot.opacity = 1.0
            core_dot.scale = 1.2
            page.update()
            if not await _cancellable_sleep(0.28, state):
                return

            ring_1.opacity = 0.9
            ring_1.scale = 1.0
            page.update()
            if not await _cancellable_sleep(0.28, state):
                return

            ring_2.opacity = 0.75
            ring_2.scale = 1.0
            page.update()
            if not await _cancellable_sleep(0.28, state):
                return

            ring_3.opacity = 0.45
            ring_3.scale = 1.0
            page.update()
            if not await _cancellable_sleep(0.30, state):
                return

            # Stage 2: 4-Way Laser Convergence & Emblem Lock (1.2s -> 2.6s)
            laser_top.opacity = 1.0
            laser_bottom.opacity = 1.0
            laser_left.opacity = 1.0
            laser_right.opacity = 1.0
            page.update()
            if not await _cancellable_sleep(0.25, state):
                return

            laser_top.top = 95
            laser_bottom.bottom = 95
            laser_left.left = 80
            laser_right.right = 80
            page.update()
            if not await _cancellable_sleep(0.55, state):
                return

            laser_top.opacity = 0.0
            laser_bottom.opacity = 0.0
            laser_left.opacity = 0.0
            laser_right.opacity = 0.0
            core_dot.opacity = 0.0
            q_emblem.opacity = 1.0
            q_emblem.scale = 1.0
            page.update()
            if not await _cancellable_sleep(0.60, state):
                return

            # Stage 3: Bright Flash Lock & Studio Typography (2.6s -> 4.2s)
            flash_lock.opacity = 0.28
            page.update()
            if not await _cancellable_sleep(0.18, state):
                return

            flash_lock.opacity = 0.0
            title_block.opacity = 1.0
            progress_wrap.opacity = 1.0
            page.update()

            for step in range(1, 11):
                if state["skipped"]:
                    return
                progress_bar.value = step / 10.0
                if step == 7:
                    status_lbl.value = "SYNCHRONIZING STUDIO SHELL..."
                page.update()
                if not await _cancellable_sleep(0.13, state):
                    return

            await finish()
        except Exception:
            await finish()

    page.run_task(run_sequence)


# ==============================================================================
# 2. GAME LAUNCH BOOT SEQUENCE (~3.8s)
# ==============================================================================
def play_game_intro(page: ft.Page, game_title: str, on_complete: Callable[[], Any]) -> None:
    state = {"skipped": False, "done": False}

    async def finish() -> None:
        if state["done"]:
            return
        state["done"] = True
        await _invoke_callback(on_complete)

    def on_skip(e: Any) -> None:
        state["skipped"] = True
        page.run_task(finish)

    # Stage 1: Exchange Matrix Grid + Candlestick/Volume Bars
    bar_specs = [
        (36, NEON_EMERALD),
        (68, NEON_CRIMSON),
        (96, NEON_EMERALD),
        (54, NEON_EMERALD),
        (114, NEON_CRIMSON),
        (88, NEON_EMERALD),
        (128, NEON_EMERALD),
        (72, NEON_CRIMSON),
        (104, NEON_EMERALD),
    ]
    bars = [
        ft.Container(
            width=14,
            height=4,
            bgcolor=col,
            border_radius=3,
            animate_size=450,
            opacity=0.85,
        )
        for _, col in bar_specs
    ]

    grid_box = ft.Container(
        width=280,
        height=150,
        bgcolor=BG_SURFACE,
        border=ft.Border.all(1, "#1E293B"),
        border_radius=12,
        padding=14,
        opacity=0.0,
        animate_opacity=350,
        alignment=ft.Alignment(0, 1),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.END,
            controls=bars,
        ),
    )

    # Stage 2: High-Speed Ticker Sweep
    ticker_label = ft.Text(
        "SYS // INIT",
        size=13,
        weight=ft.FontWeight.BOLD,
        color=NEON_CYAN,
    )
    ticker_hud = ft.Container(
        width=280,
        bgcolor=BG_OBSIDIAN,
        border=ft.Border.all(1, NEON_CYAN),
        border_radius=8,
        padding=ft.Padding(12, 8, 12, 8),
        opacity=0.0,
        animate_opacity=250,
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Icon(ft.Icons.SHOW_CHART, color=NEON_EMERALD, size=18),
                ticker_label,
                ft.Icon(ft.Icons.BOLT, color=NEON_AMBER, size=16),
            ],
        ),
    )

    # Stage 3: Title Shockwave Stamp
    shockwave_ring = ft.Container(
        width=260,
        height=110,
        border_radius=16,
        border=ft.Border.all(2.5, NEON_AMBER),
        bgcolor=BG_SURFACE,
        scale=1.35,
        opacity=0.0,
        animate_scale=400,
        animate_opacity=350,
        alignment=ft.Alignment(0, 0),
        padding=14,
        content=ft.Column(
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=6,
            controls=[
                ft.Text(
                    game_title.upper(),
                    size=22,
                    weight=ft.FontWeight.BOLD,
                    color=NEON_EMERALD,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    "STOCHASTIC EXCHANGE ENGINE ONLINE",
                    size=10,
                    weight=ft.FontWeight.W_600,
                    color=NEON_AMBER,
                    text_align=ft.TextAlign.CENTER,
                ),
            ],
        ),
    )

    skip_btn = ft.Container(
        top=16,
        right=16,
        content=ft.ElevatedButton(
            "SKIP",
            icon=ft.Icons.FAST_FORWARD,
            bgcolor=BG_SURFACE,
            color=NEON_AMBER,
            style=ft.ButtonStyle(
                padding=ft.Padding(12, 6, 12, 6),
                side=ft.BorderSide(1, NEON_AMBER),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=on_skip,
        ),
    )

    scene = ft.Stack(
        expand=True,
        controls=[
            ft.Container(expand=True, bgcolor=BG_OBSIDIAN),
            ft.Container(
                expand=True,
                alignment=ft.Alignment(0, 0),
                padding=16,
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14,
                    controls=[
                        grid_box,
                        ticker_hud,
                        shockwave_ring,
                    ],
                ),
            ),
            skip_btn,
        ],
    )

    async def run_sequence() -> None:
        try:
            page.controls.clear()
            page.add(scene)
            page.update()

            # Stage 1: Exchange Matrix Grid (0.0s -> 1.1s)
            await asyncio.sleep(0.08)
            grid_box.opacity = 1.0
            page.update()
            if not await _cancellable_sleep(0.25, state):
                return

            for bar, (target_h, _) in zip(bars, bar_specs):
                bar.height = target_h
            page.update()
            if not await _cancellable_sleep(0.80, state):
                return

            # Stage 2: High-Speed Ticker Sweep (1.1s -> 2.5s)
            ticker_hud.opacity = 1.0
            telemetry = [
                "SYS // QDOT // +4.82%",
                "OBSD // NEON // +1.94%",
                "CYBR // VOLATILITY LOCK",
                "SEC-NET // TELEMETRY OK",
            ]
            for msg in telemetry:
                if state["skipped"]:
                    return
                ticker_label.value = msg
                page.update()
                if not await _cancellable_sleep(0.34, state):
                    return

            # Stage 3: Title Shockwave Stamp (2.5s -> 3.8s)
            shockwave_ring.opacity = 1.0
            shockwave_ring.scale = 1.0
            page.update()
            if not await _cancellable_sleep(1.25, state):
                return

            await finish()
        except Exception:
            await finish()

    page.run_task(run_sequence)