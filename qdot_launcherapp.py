import asyncio
import json
import os
import time
from typing import Any, Dict, List, Optional

import flet as ft
import httpx

from qdot_market_bridge import (
    BG_CARD,
    BG_ELEVATED,
    BG_OBSIDIAN,
    BG_SURFACE,
    BORDER_SUBTLE,
    NEON_AMBER,
    NEON_CYAN,
    NEON_EMERALD,
    NEON_ROSE,
    TEXT_MUTED,
    TEXT_PRIMARY,
    QDotMarketBridge,
    _apply_flet_compat_shield,
    _DummyPicker,
    get_storage_dir,
)

_apply_flet_compat_shield()

# ==============================================================================
# QDOT LAUNCHER v3.0 - AAA CONSOLE EDITION (FLET 1.1.4 MOBILE-FIRST)
# QDot Games | Internal Division: QDot Studuo | contact.qdotgames@gmail.com
# ==============================================================================

DEFAULT_QDOT_API_URL = os.environ.get("QDOT_API_URL", "http://127.0.0.1:10000")
LAUNCHER_VERSION = "3.0.0"


def resolve_api_url() -> str:
    explicit = os.environ.get("QDOT_API_URL", "").strip().rstrip("/")
    if explicit:
        return explicit if explicit.endswith("/api") else f"{explicit}/api"
    port = os.environ.get("PORT", "").strip()
    if port:
        return f"http://127.0.0.1:{port}/api"
    base = DEFAULT_QDOT_API_URL.strip().rstrip("/")
    return base if base.endswith("/api") else f"{base}/api"


DEFAULT_GAMES_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "QDotMarket",
        "title": "QDotMarket",
        "genre": "Quantitative Exchange Sim",
        "version": "v3.0",
        "status": "ACTIVE",
        "featured": True,
        "patch_notes": "Console-grade responsive terminal with cloud wallet sync.",
        "web_url": "",
    },
    {
        "id": "ShadowSyndicate",
        "title": "Shadow Syndicate",
        "genre": "Covert Tactical Operations",
        "version": "v1.0",
        "status": "LOCKED",
        "featured": True,
        "patch_notes": "Next-wave studio release queued for deployment.",
        "web_url": "",
    },
]


def load_games_registry() -> List[Dict[str, Any]]:
    registry_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "games_registry.json")
    if os.path.exists(registry_path):
        try:
            with open(registry_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                return data
            if isinstance(data, dict) and isinstance(data.get("games"), list):
                return data["games"]
        except Exception:
            pass
    return list(DEFAULT_GAMES_CATALOG)


def rank_progress(xp: int) -> tuple[str, float, str]:
    if xp >= 5000:
        return "Legend", 1.0, "MAX RANK"
    if xp >= 2000:
        return "Syndicate", min(1.0, (xp - 2000) / 3000), f"{xp}/5000 XP to Legend"
    if xp >= 500:
        return "Agent", min(1.0, (xp - 500) / 1500), f"{xp}/2000 XP to Syndicate"
    return "Rookie", min(1.0, xp / 500), f"{xp}/500 XP to Agent"


class QDotCloudClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.operator_key: Optional[str] = None
        self.cache_dir = get_storage_dir()

    def _cache_path(self, name: str) -> str:
        return os.path.join(self.cache_dir, f"{name}.json")

    def save_cache(self, name: str, data: Any) -> None:
        try:
            with open(self._cache_path(name), "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass

    def load_cache(self, name: str, default: Any = None) -> Any:
        try:
            p = self._cache_path(name)
            if os.path.exists(p):
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return default

    async def request(
        self,
        method: str,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        operator: bool = False,
    ) -> Dict[str, Any]:
        headers: Dict[str, str] = {"Content-Type": "application/json"}
        if operator and self.operator_key:
            headers["X-Operator-Key"] = self.operator_key

        url = f"{self.base_url}{path}"
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.request(
                method=method,
                url=url,
                json=json_body,
                params=params,
                headers=headers,
            )
            data = resp.json() if resp.content else {}
            if resp.status_code >= 400:
                detail = data.get("detail", "Request failed.") if isinstance(data, dict) else "Request failed."
                raise RuntimeError(str(detail))
            return data if isinstance(data, dict) else {"data": data}


class QDotLauncherApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.api = QDotCloudClient(resolve_api_url())
        self.session: Optional[Dict[str, Any]] = None
        self.remote_config: Dict[str, Any] = self.api.load_cache(
            "remote_config",
            {
                "broadcast_active": False,
                "broadcast_message": "",
                "broadcast_level": "info",
                "maintenance_active": False,
                "maintenance_message": "",
                "min_launcher_version": LAUNCHER_VERSION,
                "games_override": {},
            },
        )
        self.games_catalog: List[Dict[str, Any]] = load_games_registry()
        self.current_tab = "hub"
        self.active_chat_channel = "global"
        self.active_chat_title = "Global Lounge"
        self.last_chat_sent_ts = 0.0
        self.intro_skipped = False
        self.secret_revealed = False
        self.in_game = False

        # Safe dummy picker (never appended to page.overlay)
        self.dummy_picker = _DummyPicker()

        self.root_container = ft.Container(expand=True, bgcolor=BG_OBSIDIAN)

    def notify(self, message: str, color: str = NEON_EMERALD) -> None:
        snack = ft.SnackBar(
            content=ft.Text(message, color=TEXT_PRIMARY, weight=ft.FontWeight.W_500),
            bgcolor=BG_ELEVATED,
            duration=3000,
        )
        try:
            self.page.open(snack)
        except Exception:
            pass

    def _copy_text(self, value: str, label: str = "Copied") -> None:
        try:
            self.page.set_clipboard(value)
        except Exception:
            pass
        self.notify(f"{label} copied to clipboard.", NEON_EMERALD)

    # --------------------------------------------------------------------------
    # BOOTSTRAP & CINEMATIC INTRO
    # --------------------------------------------------------------------------
    async def start(self) -> None:
        self.page.title = "QDot Launcher v3.0"
        self.page.bgcolor = BG_OBSIDIAN
        self.page.padding = 0
        self.page.theme_mode = ft.ThemeMode.DARK

        self.page.add(self.root_container)
        self.page.run_task(self._fetch_remote_config)
        await self._play_boot_intro()

    async def _fetch_remote_config(self) -> None:
        try:
            cfg = await self.api.request("GET", "/config/remote")
            self.remote_config = cfg
            self.api.save_cache("remote_config", cfg)
        except Exception:
            pass

    async def _play_boot_intro(self) -> None:
        logo_card = ft.Container(
            opacity=0.0,
            animate_opacity=500,
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=10,
                controls=[
                    ft.Container(
                        width=82,
                        height=82,
                        border_radius=20,
                        bgcolor=BG_CARD,
                        border=ft.Border.all(2, NEON_EMERALD),
                        alignment=ft.Alignment(0, 0),
                        content=ft.Icon(ft.Icons.BOLT, color=NEON_EMERALD, size=42),
                    ),
                    ft.Text("QDOT GAMES", size=28, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text("CONSOLE EDITION v3.0", size=12, weight=ft.FontWeight.W_600, color=NEON_CYAN),
                ],
            ),
        )

        intro_stack = ft.GestureDetector(
            on_tap=lambda e: self._skip_intro(),
            content=ft.Stack(
                expand=True,
                controls=[
                    ft.Container(expand=True, bgcolor=BG_OBSIDIAN),
                    ft.Container(expand=True, alignment=ft.Alignment(0, 0), content=logo_card),
                    ft.Container(
                        alignment=ft.Alignment(0, 0.85),
                        content=ft.Text("TAP ANYWHERE TO CONTINUE", size=11, color=TEXT_MUTED),
                    ),
                ],
            ),
        )

        self.root_container.content = intro_stack
        self.page.update()

        await asyncio.sleep(0.15)
        if not self.intro_skipped:
            logo_card.opacity = 1.0
            self.page.update()

        for _ in range(15):
            if self.intro_skipped:
                break
            await asyncio.sleep(0.1)

        self._show_auth_screen()

    def _skip_intro(self) -> None:
        self.intro_skipped = True
        self._show_auth_screen()

    # --------------------------------------------------------------------------
    # AUTHENTICATION & SECRET CODE RECOVERY
    # --------------------------------------------------------------------------
    def _show_auth_screen(self) -> None:
        username_tf = ft.TextField(
            label="Username",
            bgcolor=BG_SURFACE,
            border_color=BORDER_SUBTLE,
            focused_border_color=NEON_EMERALD,
            color=TEXT_PRIMARY,
            prefix_icon=ft.Icons.PERSON_OUTLINE,
        )
        password_tf = ft.TextField(
            label="Password",
            password=True,
            can_reveal_password=True,
            bgcolor=BG_SURFACE,
            border_color=BORDER_SUBTLE,
            focused_border_color=NEON_EMERALD,
            color=TEXT_PRIMARY,
            prefix_icon=ft.Icons.LOCK_OUTLINE,
        )
        status_msg = ft.Text("", size=12, color=NEON_ROSE)

        async def do_login(e: Any) -> None:
            uname = (username_tf.value or "").strip()
            pwd = password_tf.value or ""
            if not uname or not pwd:
                status_msg.value = "Enter both username and password."
                self.page.update()
                return
            try:
                await self._fetch_remote_config()
                res = await self.api.request(
                    "POST", "/auth/login", {"username": uname, "password": pwd}
                )
                self.session = res
                if res.get("is_operator"):
                    self.api.operator_key = pwd
                self.api.save_cache("last_session", res)
                self.current_tab = "hub"
                self._show_main_shell()
            except Exception as ex:
                cached = self.api.load_cache("last_session")
                if cached and cached.get("username") == uname.lower() and uname.lower() != "loyalwq":
                    self.session = cached
                    self.notify("Connected in Offline Mode.", NEON_AMBER)
                    self._show_main_shell()
                    return
                status_msg.value = str(ex)
                self.page.update()

        async def do_signup(e: Any) -> None:
            uname = (username_tf.value or "").strip()
            pwd = password_tf.value or ""
            if len(uname) < 3 or len(pwd) < 6:
                status_msg.value = "Username (3+ chars) and password (6+ chars) required."
                self.page.update()
                return
            try:
                res = await self.api.request(
                    "POST", "/auth/signup", {"username": uname, "password": pwd}
                )
                self.session = res
                self.api.save_cache("last_session", res)
                self._show_post_signup_modal(res)
            except Exception as ex:
                status_msg.value = str(ex)
                self.page.update()

        card = ft.Container(
            width=400,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=16,
            padding=24,
            content=ft.Column(
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        spacing=10,
                        controls=[
                            ft.Icon(ft.Icons.BOLT, color=NEON_EMERALD, size=28),
                            ft.Column(
                                spacing=1,
                                controls=[
                                    ft.Text("QDOT LAUNCHER", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text("Console Access Portal", size=12, color=NEON_CYAN),
                                ],
                            ),
                        ],
                    ),
                    username_tf,
                    password_tf,
                    status_msg,
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Button(
                                "SIGN IN",
                                expand=True,
                                bgcolor=NEON_EMERALD,
                                color=BG_OBSIDIAN,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                                on_click=lambda e: self.page.run_task(do_login, e),
                            ),
                            ft.Button(
                                "SIGN UP",
                                expand=True,
                                bgcolor=BG_ELEVATED,
                                color=NEON_CYAN,
                                style=ft.ButtonStyle(
                                    side=ft.BorderSide(1, NEON_CYAN),
                                    shape=ft.RoundedRectangleBorder(radius=10),
                                ),
                                on_click=lambda e: self.page.run_task(do_signup, e),
                            ),
                        ],
                    ),
                    ft.Button(
                        "Recover Password via Secret Code",
                        icon=ft.Icons.LOCK_RESET,
                        bgcolor=BG_SURFACE,
                        color=TEXT_MUTED,
                        on_click=lambda e: self._open_recovery_modal(),
                    ),
                ],
            ),
        )

        self.root_container.content = ft.Container(
            expand=True,
            alignment=ft.Alignment(0, 0),
            padding=16,
            content=ft.Column(
                scroll=ft.ScrollMode.AUTO,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[card],
            ),
        )
        self.page.update()

    def _show_post_signup_modal(self, account: Dict[str, Any]) -> None:
        friend_id = account.get("friend_id", "")
        secret_code = account.get("secret_code", "")

        def proceed(e: Any) -> None:
            self.page.close(dlg)
            self._show_main_shell()

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_CARD,
            title=ft.Text("Console Identity Issued", color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    ft.Text("Save your Public Friend ID and 16-character Secret Recovery Code.", size=12, color=TEXT_MUTED),
                    ft.Container(
                        bgcolor=BG_SURFACE,
                        border=ft.Border.all(1, NEON_CYAN),
                        border_radius=10,
                        padding=10,
                        content=ft.Text(f"FRIEND ID: {friend_id}", size=16, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                    ),
                    ft.Container(
                        bgcolor=BG_SURFACE,
                        border=ft.Border.all(1, NEON_EMERALD),
                        border_radius=10,
                        padding=10,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(secret_code, size=14, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                                ft.IconButton(
                                    icon=ft.Icons.COPY,
                                    icon_color=NEON_EMERALD,
                                    on_click=lambda e: self._copy_text(secret_code, "Secret Code"),
                                ),
                            ],
                        ),
                    ),
                ],
            ),
            actions=[
                ft.Button(
                    "ENTER HUB",
                    bgcolor=NEON_EMERALD,
                    color=BG_OBSIDIAN,
                    on_click=proceed,
                )
            ],
        )
        self.page.open(dlg)

    def _open_recovery_modal(self) -> None:
        uname_tf = ft.TextField(label="Username", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        code_tf = ft.TextField(label="16-Char Secret Code", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        new_pwd_tf = ft.TextField(label="New Password (6+ chars)", password=True, bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        feedback = ft.Text("", size=12, color=NEON_CYAN)

        async def reset_pwd(e: Any) -> None:
            try:
                res = await self.api.request(
                    "POST",
                    "/auth/recover-code",
                    {
                        "username": (uname_tf.value or "").strip(),
                        "secret_code": (code_tf.value or "").strip(),
                        "new_password": new_pwd_tf.value or "",
                    },
                )
                feedback.value = res.get("message", "Password reset complete.")
                feedback.color = NEON_EMERALD
            except Exception as ex:
                feedback.value = str(ex)
                feedback.color = NEON_ROSE
            self.page.update()

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_CARD,
            title=ft.Text("Account Recovery", color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[uname_tf, code_tf, new_pwd_tf, feedback],
            ),
            actions=[
                ft.Button(
                    "RESET PASSWORD",
                    bgcolor=NEON_EMERALD,
                    color=BG_OBSIDIAN,
                    on_click=lambda e: self.page.run_task(reset_pwd, e),
                ),
                ft.Button("CLOSE", bgcolor=BG_ELEVATED, color=TEXT_MUTED, on_click=lambda e: self.page.close(dlg)),
            ],
        )
        self.page.open(dlg)

    # --------------------------------------------------------------------------
    # GAME MERGING & LAUNCHING
    # --------------------------------------------------------------------------
    def _merged_games(self) -> List[Dict[str, Any]]:
        overrides = self.remote_config.get("games_override") or {}
        seen_ids = set()
        merged: List[Dict[str, Any]] = []

        for g in self.games_catalog:
            gid = g["id"]
            seen_ids.add(gid)
            item = dict(g)
            if gid in overrides and isinstance(overrides[gid], dict):
                item.update(overrides[gid])
            merged.append(item)

        # Include any newly added OTA games not in local games_registry.json
        for gid, ota_item in overrides.items():
            if gid not in seen_ids and isinstance(ota_item, dict):
                merged.append(
                    {
                        "id": gid,
                        "title": ota_item.get("title", gid),
                        "genre": ota_item.get("genre", "OTA Studio Title"),
                        "version": ota_item.get("version", "v1.0"),
                        "status": ota_item.get("status", "ACTIVE"),
                        "featured": ota_item.get("featured", True),
                        "patch_notes": ota_item.get("patch_notes", ""),
                        "web_url": ota_item.get("web_url", ""),
                    }
                )
        return merged

    def _status_color(self, status: str) -> str:
        st = (status or "ACTIVE").upper()
        if st == "ACTIVE":
            return NEON_EMERALD
        if st == "MAINTENANCE":
            return NEON_AMBER
        return NEON_ROSE

    def _launch_game(self, game: Dict[str, Any]) -> None:
        st = (game.get("status") or "ACTIVE").upper()
        if st != "ACTIVE":
            self.notify(f"{game['title']} is currently {st}.", NEON_AMBER)
            return

        web_url = (game.get("web_url") or "").strip()
        if web_url:
            self.page.run_task(self._update_presence, f"Playing {game['title']}")
            try:
                self.page.launch_url(web_url)
            except Exception as ex:
                self.notify(f"Unable to open game URL: {ex}", NEON_ROSE)
            return

        if "qdotmarket" in game.get("id", "").lower() or "qdotmarket" in game.get("title", "").lower():
            self.in_game = True
            self.page.run_task(self._update_presence, f"Playing {game['title']}")
            bridge = QDotMarketBridge(
                page=self.page,
                friend_id=self.session["friend_id"],
                on_exit=self._exit_game,
                on_cloud_save=self._cloud_save_callback,
                on_cloud_load=self._cloud_load_callback,
            )
            self.root_container.content = bridge.build()
            self.page.update()
        else:
            self.notify(f"{game['title']} will be available soon.", NEON_CYAN)

    def _exit_game(self) -> None:
        self.in_game = False
        self.page.run_task(self._update_presence, "In Hub")
        self._show_main_shell()

    async def _update_presence(self, status_text: str) -> None:
        if not self.session:
            return
        try:
            await self.api.request(
                "POST",
                "/presence/update",
                {"friend_id": self.session["friend_id"], "status": status_text},
            )
        except Exception:
            pass

    async def _cloud_save_callback(
        self, game_id: str, save_data: Dict[str, Any], net_worth: float, xp_delta: int
    ) -> bool:
        if not self.session:
            return False
        try:
            await self.api.request(
                "POST",
                "/saves/upload",
                {
                    "friend_id": self.session["friend_id"],
                    "game_id": game_id,
                    "save_data": save_data,
                    "net_worth": net_worth,
                    "xp_delta": xp_delta,
                },
            )
            self.session["xp"] = int(self.session.get("xp", 0)) + xp_delta
            self.session["net_worth"] = net_worth
            return True
        except Exception:
            return False

    async def _cloud_load_callback(self, game_id: str) -> Optional[Dict[str, Any]]:
        if not self.session:
            return None
        try:
            res = await self.api.request(
                "GET",
                "/saves/download",
                params={"friend_id": self.session["friend_id"], "game_id": game_id},
            )
            if res.get("found"):
                return res.get("save_data")
        except Exception:
            pass
        return None

    # --------------------------------------------------------------------------
    # MAIN CONSOLE SHELL (COMPACT TOP BAR + MOBILE-SAFE BOTTOM NAV)
    # --------------------------------------------------------------------------
    def _show_main_shell(self) -> None:
        is_op = bool(self.session and self.session.get("is_operator"))

        # Maintenance gate for non-operators
        if self.remote_config.get("maintenance_active") and not is_op:
            self.root_container.content = ft.Container(
                expand=True,
                alignment=ft.Alignment(0, 0),
                padding=24,
                content=ft.Container(
                    width=380,
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, NEON_AMBER),
                    border_radius=16,
                    padding=24,
                    content=ft.Column(
                        tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=12,
                        controls=[
                            ft.Icon(ft.Icons.CONSTRUCTION, color=NEON_AMBER, size=44),
                            ft.Text("MAINTENANCE MODE", size=18, weight=ft.FontWeight.BOLD, color=NEON_AMBER),
                            ft.Text(
                                self.remote_config.get("maintenance_message")
                                or "QDot Cloud Services are undergoing maintenance.",
                                size=13,
                                color=TEXT_PRIMARY,
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Button(
                                "REFRESH",
                                bgcolor=BG_ELEVATED,
                                color=NEON_CYAN,
                                on_click=lambda e: self.page.run_task(self._refresh_and_reload),
                            ),
                        ],
                    ),
                ),
            )
            self.page.update()
            return

        top_bar = ft.Container(
            bgcolor=BG_SURFACE,
            border=ft.Border.only(bottom=ft.BorderSide(1, BORDER_SUBTLE)),
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=6,
                        controls=[
                            ft.Icon(ft.Icons.BOLT, color=NEON_EMERALD, size=20),
                            ft.Text("QDOT", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ],
                    ),
                    ft.Row(
                        spacing=6,
                        controls=[
                            ft.Container(
                                bgcolor=BG_CARD,
                                border=ft.Border.all(1, BORDER_SUBTLE),
                                border_radius=8,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                content=ft.Text(
                                    self.session.get("friend_id", "QD-0000"),
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color=NEON_CYAN,
                                ),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.LOGOUT,
                                icon_color=TEXT_MUTED,
                                icon_size=18,
                                tooltip="Sign Out",
                                on_click=lambda e: self._logout(),
                            ),
                        ],
                    ),
                ],
            ),
        )

        nav_items = [
            ("hub", "Hub", ft.Icons.HOME),
            ("library", "Library", ft.Icons.APPS),
            ("social", "Social", ft.Icons.GROUPS),
            ("comms", "Comms", ft.Icons.CHAT_BUBBLE_OUTLINE),
            ("profile", "Profile", ft.Icons.PERSON),
        ]
        if is_op:
            nav_items.append(("operator", "Op", ft.Icons.ADMIN_PANEL_SETTINGS))

        nav_controls: List[ft.Control] = []
        for key, label, icon in nav_items:
            selected = self.current_tab == key
            col = NEON_EMERALD if selected else TEXT_MUTED
            nav_controls.append(
                ft.GestureDetector(
                    on_tap=lambda e, k=key: self._switch_tab(k),
                    content=ft.Container(
                        expand=True,
                        padding=ft.Padding.symmetric(vertical=6, horizontal=4),
                        border_radius=8,
                        bgcolor=BG_ELEVATED if selected else "transparent",
                        content=ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=2,
                            controls=[
                                ft.Icon(icon, size=18, color=col),
                                ft.Text(label, size=10, weight=ft.FontWeight.BOLD if selected else ft.FontWeight.W_500, color=col),
                            ],
                        ),
                    ),
                )
            )

        bottom_nav = ft.Container(
            bgcolor=BG_SURFACE,
            border=ft.Border.only(top=ft.BorderSide(1, BORDER_SUBTLE)),
            padding=ft.Padding.only(left=6, right=6, top=6, bottom=28),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_AROUND,
                controls=nav_controls,
            ),
        )

        body = self._build_tab_content()

        self.root_container.content = ft.Column(
            expand=True,
            spacing=0,
            controls=[
                top_bar,
                ft.Container(expand=True, padding=12, content=body),
                bottom_nav,
            ],
        )
        self.page.update()

    async def _refresh_and_reload(self) -> None:
        await self._fetch_remote_config()
        self._show_main_shell()

    def _switch_tab(self, tab_key: str) -> None:
        self.current_tab = tab_key
        self._show_main_shell()

    def _logout(self) -> None:
        self.session = None
        self.api.operator_key = None
        self._show_auth_screen()

    def _build_tab_content(self) -> ft.Control:
        if self.current_tab == "hub":
            return self._build_hub_tab()
        if self.current_tab == "library":
            return self._build_library_tab()
        if self.current_tab == "social":
            return self._build_social_tab()
        if self.current_tab == "comms":
            return self._build_comms_tab()
        if self.current_tab == "profile":
            return self._build_profile_tab()
        if self.current_tab == "operator" and self.session and self.session.get("is_operator"):
            return self._build_operator_tab()
        return self._build_hub_tab()

    # --------------------------------------------------------------------------
    # TAB 1: CONSOLE HUB
    # --------------------------------------------------------------------------
    def _build_hub_tab(self) -> ft.Control:
        controls: List[ft.Control] = []

        if self.remote_config.get("broadcast_active") and self.remote_config.get("broadcast_message"):
            lvl = (self.remote_config.get("broadcast_level") or "info").lower()
            b_color = NEON_AMBER if lvl == "warn" else (NEON_ROSE if lvl == "alert" else NEON_CYAN)
            controls.append(
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, b_color),
                    border_radius=12,
                    padding=12,
                    content=ft.Row(
                        spacing=10,
                        controls=[
                            ft.Icon(ft.Icons.CAMPAIGN, color=b_color, size=20),
                            ft.Text(
                                self.remote_config["broadcast_message"],
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=TEXT_PRIMARY,
                                expand=True,
                            ),
                        ],
                    ),
                )
            )

        # Console Hero Game Carousel
        controls.append(ft.Text("FEATURED GAMES", size=13, weight=ft.FontWeight.BOLD, color=NEON_CYAN))
        game_cards: List[ft.Control] = []
        for g in self._merged_games():
            st = (g.get("status") or "ACTIVE").upper()
            st_col = self._status_color(st)
            game_cards.append(
                ft.Container(
                    width=290,
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=14,
                    padding=14,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(g["title"], size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Container(
                                        bgcolor=BG_ELEVATED,
                                        border=ft.Border.all(1, st_col),
                                        border_radius=6,
                                        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                        content=ft.Text(st, size=9, weight=ft.FontWeight.BOLD, color=st_col),
                                    ),
                                ],
                            ),
                            ft.Text(g.get("genre", "Studio Title"), size=11, color=TEXT_MUTED),
                            ft.Text(g.get("patch_notes", ""), size=11, color=TEXT_PRIMARY, max_lines=2),
                            ft.Button(
                                "LAUNCH" if st == "ACTIVE" else st,
                                icon=ft.Icons.PLAY_ARROW if st == "ACTIVE" else ft.Icons.LOCK_OUTLINE,
                                bgcolor=NEON_EMERALD if st == "ACTIVE" else BG_ELEVATED,
                                color=BG_OBSIDIAN if st == "ACTIVE" else TEXT_MUTED,
                                on_click=lambda e, game=g: self._launch_game(game),
                            ),
                        ],
                    ),
                )
            )
        controls.append(ft.Row(scroll=ft.ScrollMode.AUTO, spacing=10, controls=game_cards))

        # Daily Check-In Streak Card
        streak_val = int(self.session.get("daily_streak", 0))
        daily_status = ft.Text(f"Current Streak: {streak_val} days", size=12, color=NEON_CYAN)

        async def claim_daily(e: Any) -> None:
            try:
                res = await self.api.request(
                    "POST", "/daily/claim", {"friend_id": self.session["friend_id"]}
                )
                self.session["xp"] = res["xp"]
                self.session["net_worth"] = res["net_worth"]
                self.session["rank"] = res["rank"]
                self.session["daily_streak"] = res["streak"]
                daily_status.value = f"Claimed! Streak: {res['streak']} days (+{res['xp_awarded']} XP, +${res['cash_awarded']:,.0f})"
                self.notify("Daily Check-In claimed!", NEON_EMERALD)
                self.page.update()
            except Exception as ex:
                self.notify(str(ex), NEON_AMBER)

        controls.append(
            ft.Container(
                bgcolor=BG_CARD,
                border=ft.Border.all(1, NEON_EMERALD),
                border_radius=12,
                padding=14,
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
                                ft.Text("DAILY CHECK-IN", size=13, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                                daily_status,
                            ],
                        ),
                        ft.Button(
                            "CLAIM REWARD",
                            icon=ft.Icons.CARD_GIFTCARD,
                            bgcolor=NEON_EMERALD,
                            color=BG_OBSIDIAN,
                            on_click=lambda e: self.page.run_task(claim_daily, e),
                        ),
                    ],
                ),
            )
        )

        # Promo Code Redeemer
        promo_tf = ft.TextField(
            hint_text="Enter Promo Code",
            expand=True,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )

        async def redeem_promo(e: Any) -> None:
            code = (promo_tf.value or "").strip()
            if not code:
                return
            try:
                res = await self.api.request(
                    "POST",
                    "/promo/redeem",
                    {"friend_id": self.session["friend_id"], "code": code},
                )
                self.session["xp"] = res["xp"]
                self.session["net_worth"] = res["net_worth"]
                self.session["rank"] = res["rank"]
                promo_tf.value = ""
                self.notify(
                    f"Redeemed {res['code']}: +{res['reward_xp']} XP & +${res['reward_cash']:,.0f}",
                    NEON_EMERALD,
                )
                self.page.update()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        controls.append(
            ft.Container(
                bgcolor=BG_CARD,
                border=ft.Border.all(1, BORDER_SUBTLE),
                border_radius=12,
                padding=12,
                content=ft.Row(
                    spacing=8,
                    controls=[
                        promo_tf,
                        ft.Button(
                            "REDEEM",
                            bgcolor=BG_ELEVATED,
                            color=NEON_CYAN,
                            style=ft.ButtonStyle(side=ft.BorderSide(1, NEON_CYAN)),
                            on_click=lambda e: self.page.run_task(redeem_promo, e),
                        ),
                    ],
                ),
            )
        )

        # Global Top 10 Leaderboard
        lb_col = ft.Column(spacing=6)

        async def load_top10() -> None:
            try:
                res = await self.api.request("GET", "/leaderboard", params={"scope": "global"})
                items: List[ft.Control] = []
                for idx, entry in enumerate(res.get("entries", [])):
                    is_op_row = bool(entry.get("is_operator"))
                    items.append(
                        ft.Container(
                            bgcolor=BG_CARD,
                            border=ft.Border.all(1, NEON_AMBER if is_op_row else BORDER_SUBTLE),
                            border_radius=10,
                            padding=10,
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Row(
                                        spacing=6,
                                        controls=[
                                            ft.Icon(
                                                ft.Icons.WORKSPACE_PREMIUM,
                                                color=NEON_AMBER if is_op_row else NEON_CYAN,
                                                size=16,
                                            )
                                            if (is_op_row or idx == 0)
                                            else ft.Text(f"#{idx + 1}", size=12, color=TEXT_MUTED),
                                            ft.Text(
                                                f"{entry['username']} ({entry['friend_id']})",
                                                size=12,
                                                weight=ft.FontWeight.BOLD,
                                                color=TEXT_PRIMARY,
                                            ),
                                        ],
                                    ),
                                    ft.Text(
                                        f"{entry.get('xp', 0)} XP",
                                        size=12,
                                        weight=ft.FontWeight.BOLD,
                                        color=NEON_EMERALD,
                                    ),
                                ],
                            ),
                        )
                    )
                lb_col.controls = items or [ft.Text("No rankings yet.", size=12, color=TEXT_MUTED)]
                self.page.update()
            except Exception:
                pass

        self.page.run_task(load_top10)
        controls.append(ft.Text("GLOBAL TOP 10", size=13, weight=ft.FontWeight.BOLD, color=NEON_EMERALD))
        controls.append(lb_col)

        return ft.Column(scroll=ft.ScrollMode.AUTO, spacing=12, controls=controls)

    # --------------------------------------------------------------------------
    # TAB 2: CONSOLE LIBRARY
    # --------------------------------------------------------------------------
    def _build_library_tab(self) -> ft.Control:
        cards: List[ft.Control] = []
        for g in self._merged_games():
            st = (g.get("status") or "ACTIVE").upper()
            st_col = self._status_color(st)
            ver = g.get("version", "v1.0")
            cards.append(
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=14,
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                        spacing=10,
                        run_spacing=8,
                        controls=[
                            ft.Row(
                                spacing=10,
                                controls=[
                                    ft.Icon(ft.Icons.SPORTS_ESPORTS, color=st_col, size=26),
                                    ft.Column(
                                        spacing=2,
                                        controls=[
                                            ft.Text(f"{g['title']} ({ver})", size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                            ft.Text(g.get("genre", ""), size=11, color=TEXT_MUTED),
                                            ft.Row(
                                                spacing=4,
                                                controls=[
                                                    ft.Icon(ft.Icons.VERIFIED, color=NEON_CYAN, size=13),
                                                    ft.Text("Integrity Verified", size=11, color=NEON_CYAN),
                                                ],
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                            ft.Button(
                                "LAUNCH" if st == "ACTIVE" else st,
                                bgcolor=NEON_EMERALD if st == "ACTIVE" else BG_ELEVATED,
                                color=BG_OBSIDIAN if st == "ACTIVE" else TEXT_MUTED,
                                on_click=lambda e, game=g: self._launch_game(game),
                            ),
                        ],
                    ),
                )
            )

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Text("STUDIO LIBRARY", size=14, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                *cards,
            ],
        )

    # --------------------------------------------------------------------------
    # TAB 3: SOCIAL & LIVE PRESENCE
    # --------------------------------------------------------------------------
    def _build_social_tab(self) -> ft.Control:
        my_fid = self.session.get("friend_id", "QD-0000")
        add_tf = ft.TextField(
            hint_text="Enter Friend ID (QD-XXXX)",
            expand=True,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )
        friends_col = ft.Column(spacing=8)
        requests_col = ft.Column(spacing=8)

        async def load_social() -> None:
            try:
                f_res = await self.api.request("GET", "/friends/list", params={"friend_id": my_fid})
                friends_col.controls = [
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=10,
                        padding=10,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    controls=[
                                        ft.Text(f"{fr['username']} ({fr['friend_id']})", weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                        ft.Text(f"{fr.get('status', 'Offline')} | {fr['rank']}", size=11, color=NEON_EMERALD),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.CHAT,
                                    icon_color=NEON_CYAN,
                                    on_click=lambda e, target=fr: self._open_dm_with(target),
                                ),
                            ],
                        ),
                    )
                    for fr in f_res.get("friends", [])
                ] or [ft.Text("No friends added yet.", size=12, color=TEXT_MUTED)]

                requests_col.controls = [
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, NEON_CYAN),
                        border_radius=10,
                        padding=10,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            wrap=True,
                            controls=[
                                ft.Text(f"{req['username']} ({req['friend_id']})", color=TEXT_PRIMARY),
                                ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Button(
                                            "ACCEPT",
                                            bgcolor=NEON_EMERALD,
                                            color=BG_OBSIDIAN,
                                            on_click=lambda e, rid=req["friendship_id"]: self.page.run_task(
                                                respond_req, rid, "accept"
                                            ),
                                        ),
                                        ft.Button(
                                            "DECLINE",
                                            bgcolor=BG_ELEVATED,
                                            color=NEON_ROSE,
                                            on_click=lambda e, rid=req["friendship_id"]: self.page.run_task(
                                                respond_req, rid, "decline"
                                            ),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    )
                    for req in f_res.get("incoming", [])
                ]
                self.page.update()
            except Exception:
                pass

        async def send_req(e: Any) -> None:
            tgt = (add_tf.value or "").strip().upper()
            if not tgt:
                return
            try:
                await self.api.request(
                    "POST",
                    "/friends/request",
                    {"requester_friend_id": my_fid, "target_friend_id": tgt},
                )
                add_tf.value = ""
                self.notify(f"Friend request sent to {tgt}.", NEON_EMERALD)
                await load_social()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def respond_req(friendship_id: Any, action: str) -> None:
            try:
                await self.api.request(
                    "POST",
                    "/friends/respond",
                    {"friendship_id": friendship_id, "friend_id": my_fid, "action": action},
                )
                await load_social()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        self.page.run_task(load_social)

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, NEON_CYAN),
                    border_radius=12,
                    padding=12,
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                controls=[
                                    ft.Text("YOUR PLAYER ID", size=10, color=NEON_CYAN),
                                    ft.Text(my_fid, size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                ],
                            ),
                            ft.Button(
                                "COPY ID",
                                icon=ft.Icons.COPY,
                                bgcolor=BG_ELEVATED,
                                color=NEON_CYAN,
                                on_click=lambda e: self._copy_text(my_fid, "Friend ID"),
                            ),
                        ],
                    ),
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        add_tf,
                        ft.Button(
                            "ADD",
                            icon=ft.Icons.PERSON_ADD,
                            bgcolor=NEON_EMERALD,
                            color=BG_OBSIDIAN,
                            on_click=lambda e: self.page.run_task(send_req, e),
                        ),
                    ],
                ),
                ft.Text("PENDING REQUESTS", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                requests_col,
                ft.Text("FRIENDS ROSTER", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                friends_col,
            ],
        )

    def _open_dm_with(self, friend: Dict[str, Any]) -> None:
        pair = sorted([self.session["friend_id"], friend["friend_id"]])
        self.active_chat_channel = f"dm_{pair[0]}_{pair[1]}"
        self.active_chat_title = f"DM: {friend['username']}"
        self.current_tab = "comms"
        self._show_main_shell()

    # --------------------------------------------------------------------------
    # TAB 4: FULL-WIDTH CONSOLE COMMS (2-SEC ANTI-SPAM)
    # --------------------------------------------------------------------------
    def _build_comms_tab(self) -> ft.Control:
        channel_chips = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8)
        messages_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
        msg_input = ft.TextField(
            hint_text="Send text message...",
            expand=True,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
            on_submit=lambda e: self.page.run_task(send_chat, e),
        )

        async def load_comms() -> None:
            try:
                f_res = await self.api.request(
                    "GET", "/friends/list", params={"friend_id": self.session["friend_id"]}
                )
                chips: List[ft.Control] = [
                    ft.Button(
                        "Global Lounge",
                        bgcolor=NEON_EMERALD if self.active_chat_channel == "global" else BG_ELEVATED,
                        color=BG_OBSIDIAN if self.active_chat_channel == "global" else TEXT_PRIMARY,
                        on_click=lambda e: switch_channel("global", "Global Lounge"),
                    )
                ]
                for fr in f_res.get("friends", []):
                    pair = sorted([self.session["friend_id"], fr["friend_id"]])
                    ch = f"dm_{pair[0]}_{pair[1]}"
                    is_sel = self.active_chat_channel == ch
                    chips.append(
                        ft.Button(
                            fr["username"],
                            bgcolor=NEON_CYAN if is_sel else BG_ELEVATED,
                            color=BG_OBSIDIAN if is_sel else TEXT_PRIMARY,
                            on_click=lambda e, c=ch, t=f"DM: {fr['username']}": switch_channel(c, t),
                        )
                    )
                channel_chips.controls = chips
            except Exception:
                pass

            try:
                hist = await self.api.request(
                    "GET", "/chat/history", params={"channel": self.active_chat_channel, "limit": 50}
                )
                messages_col.controls = [
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=8,
                        padding=10,
                        content=ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text(
                                    f"{m['sender_username']} ({m['sender_friend_id']})",
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color=NEON_CYAN,
                                ),
                                ft.Text(m["message"], size=13, color=TEXT_PRIMARY),
                            ],
                        ),
                    )
                    for m in hist.get("messages", [])
                ] or [ft.Text("No messages in this channel yet.", size=12, color=TEXT_MUTED)]
            except Exception:
                pass
            self.page.update()

        def switch_channel(ch: str, title: str) -> None:
            self.active_chat_channel = ch
            self.active_chat_title = title
            self.page.run_task(load_comms)

        async def send_chat(e: Any) -> None:
            now = time.monotonic()
            if now - self.last_chat_sent_ts < 2.0:
                self.notify("Please wait 2 seconds between messages.", NEON_AMBER)
                return

            raw = (msg_input.value or "").strip()
            if not raw:
                return
            try:
                await self.api.request(
                    "POST",
                    "/chat/send",
                    {
                        "sender_friend_id": self.session["friend_id"],
                        "sender_username": self.session["username"],
                        "channel": self.active_chat_channel,
                        "message": raw,
                    },
                )
                self.last_chat_sent_ts = time.monotonic()
                msg_input.value = ""
                await load_comms()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        self.page.run_task(load_comms)

        return ft.Column(
            expand=True,
            spacing=10,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Container(expand=True, content=channel_chips),
                        ft.IconButton(
                            icon=ft.Icons.REFRESH,
                            icon_color=NEON_CYAN,
                            on_click=lambda e: self.page.run_task(load_comms),
                        ),
                    ],
                ),
                ft.Container(
                    expand=True,
                    bgcolor=BG_SURFACE,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=10,
                    content=messages_col,
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        msg_input,
                        ft.Button(
                            "SEND",
                            icon=ft.Icons.SEND,
                            bgcolor=NEON_EMERALD,
                            color=BG_OBSIDIAN,
                            on_click=lambda e: self.page.run_task(send_chat, e),
                        ),
                    ],
                ),
            ],
        )

    # --------------------------------------------------------------------------
    # TAB 5: PROFILE, RANK PROGRESSION & BUG REPORT
    # --------------------------------------------------------------------------
    def _build_profile_tab(self) -> ft.Control:
        xp = int(self.session.get("xp", 0))
        net_worth = float(self.session.get("net_worth", 10000.0))
        rank_name, progress_val, progress_lbl = rank_progress(xp)

        secret = self.session.get("secret_code", "XXXX-XXXX-XXXX-XXXX")
        masked = "****-****-****-" + secret[-4:] if len(secret) >= 4 else "****"
        secret_text = ft.Text(
            secret if self.secret_revealed else masked,
            size=15,
            weight=ft.FontWeight.BOLD,
            color=NEON_EMERALD,
        )

        def toggle_secret(e: Any) -> None:
            self.secret_revealed = not self.secret_revealed
            secret_text.value = secret if self.secret_revealed else masked
            self.page.update()

        email_tf = ft.TextField(
            label="Recovery Email",
            value=self.session.get("recovery_email") or "",
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )

        async def update_email(e: Any) -> None:
            val = (email_tf.value or "").strip()
            if not val:
                return
            try:
                await self.api.request(
                    "POST",
                    "/auth/set-recovery-email",
                    {"username": self.session["username"], "recovery_email": val},
                )
                self.session["recovery_email"] = val
                self.notify("Recovery email updated.", NEON_EMERALD)
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        bug_tf = ft.TextField(
            label="Report Bug / Send Feedback",
            multiline=True,
            min_lines=2,
            max_lines=4,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )

        async def submit_bug(e: Any) -> None:
            txt = (bug_tf.value or "").strip()
            if len(txt) < 3:
                return
            try:
                await self.api.request(
                    "POST",
                    "/feedback/submit",
                    {
                        "sender_friend_id": self.session["friend_id"],
                        "sender_username": self.session["username"],
                        "message": txt,
                    },
                )
                bug_tf.value = ""
                self.notify("Feedback submitted to QDot Studuo.", NEON_EMERALD)
                self.page.update()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=14,
                    padding=16,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(self.session.get("username", ""), size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Container(
                                        bgcolor=BG_ELEVATED,
                                        border=ft.Border.all(1, NEON_CYAN),
                                        border_radius=8,
                                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                        content=ft.Text(rank_name.upper(), size=11, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                                    ),
                                ],
                            ),
                            ft.Text(f"Player ID: {self.session.get('friend_id', '')}", color=NEON_CYAN, size=12),
                            ft.Text(f"Unified Studio Wallet: ${net_worth:,.2f}", color=NEON_EMERALD, size=14, weight=ft.FontWeight.BOLD),
                            ft.ProgressBar(value=progress_val, color=NEON_EMERALD, bgcolor=BG_SURFACE),
                            ft.Text(progress_lbl, size=11, color=TEXT_MUTED),
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("16-CHAR SECRET RECOVERY CODE", size=11, color=TEXT_MUTED),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    secret_text,
                                    ft.Button("REVEAL / HIDE", bgcolor=BG_ELEVATED, color=TEXT_PRIMARY, on_click=toggle_secret),
                                ],
                            ),
                            email_tf,
                            ft.Button(
                                "SAVE RECOVERY EMAIL",
                                bgcolor=BG_ELEVATED,
                                color=NEON_CYAN,
                                on_click=lambda e: self.page.run_task(update_email, e),
                            ),
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("REPORT BUG / FEEDBACK", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                            bug_tf,
                            ft.Button(
                                "SUBMIT FEEDBACK",
                                bgcolor=NEON_EMERALD,
                                color=BG_OBSIDIAN,
                                on_click=lambda e: self.page.run_task(submit_bug, e),
                            ),
                        ],
                    ),
                ),
            ],
        )

    # --------------------------------------------------------------------------
    # TAB 6: STEALTH OPERATOR GOD-MODE DECK
    # --------------------------------------------------------------------------
    def _build_operator_tab(self) -> ft.Control:
        maint_sw = ft.Switch(
            label="Maintenance Mode",
            value=bool(self.remote_config.get("maintenance_active", False)),
        )
        maint_msg = ft.TextField(
            label="Maintenance Message",
            value=self.remote_config.get("maintenance_message", ""),
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )
        b_sw = ft.Switch(
            label="Broadcast Active",
            value=bool(self.remote_config.get("broadcast_active", False)),
        )
        b_msg = ft.TextField(
            label="Broadcast Message",
            value=self.remote_config.get("broadcast_message", ""),
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )

        # Promo Generator
        p_code = ft.TextField(label="Promo Code", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        p_xp = ft.TextField(label="Reward XP", value="500", width=110, bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        p_cash = ft.TextField(label="Reward Cash", value="2500", width=110, bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        p_uses = ft.TextField(label="Max Uses", value="50", width=110, bgcolor=BG_SURFACE, color=TEXT_PRIMARY)

        # Moderation & Economy
        mod_fid = ft.TextField(label="Target Friend ID (QD-XXXX)", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        mod_xp = ft.TextField(label="Gift XP", value="500", width=120, bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        mod_cash = ft.TextField(label="Gift Cash", value="5000", width=120, bgcolor=BG_SURFACE, color=TEXT_PRIMARY)

        # OTA Game Publisher
        ota_id = ft.TextField(label="Game ID", value="QDotMarket", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        ota_title = ft.TextField(label="Title", value="QDotMarket", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        ota_status = ft.Dropdown(
            label="Status",
            value="ACTIVE",
            options=[
                ft.dropdown.Option("ACTIVE"),
                ft.dropdown.Option("MAINTENANCE"),
                ft.dropdown.Option("LOCKED"),
            ],
        )
        ota_url = ft.TextField(label="External Web URL (Optional)", value="", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        ota_notes = ft.TextField(label="Patch Notes", value="", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)

        # Mobile-friendly Snapshot Export / Restore
        snapshot_export_tf = ft.TextField(
            label="Snapshot JSON (Copyable)",
            multiline=True,
            min_lines=3,
            max_lines=6,
            bgcolor=BG_SURFACE,
            color=NEON_CYAN,
        )
        snapshot_restore_tf = ft.TextField(
            label="Paste Snapshot JSON to Restore",
            multiline=True,
            min_lines=3,
            max_lines=6,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )

        reports_col = ft.Column(spacing=6)
        players_col = ft.Column(spacing=6)

        async def load_op_lists() -> None:
            try:
                fb = await self.api.request("GET", "/operator/feedback", operator=True)
                reports_col.controls = [
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=8,
                        padding=8,
                        content=ft.Text(
                            f"[{r['sender_username']} | {r['sender_friend_id']}]: {r['message']}",
                            size=11,
                            color=TEXT_PRIMARY,
                        ),
                    )
                    for r in fb.get("reports", [])
                ] or [ft.Text("No bug reports.", size=11, color=TEXT_MUTED)]
            except Exception:
                pass

            try:
                pl = await self.api.request("GET", "/operator/players", operator=True)
                players_col.controls = [
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, NEON_ROSE if p.get("is_banned") else BORDER_SUBTLE),
                        border_radius=8,
                        padding=8,
                        content=ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text(
                                    f"{p['username']} | {p['friend_id']} | XP: {p.get('xp', 0)} | {'BANNED' if p.get('is_banned') else 'OK'}",
                                    size=12,
                                    weight=ft.FontWeight.BOLD,
                                    color=TEXT_PRIMARY,
                                ),
                                ft.Text(
                                    f"Code: {p.get('secret_code', '')} | Email: {p.get('recovery_email') or 'None'}",
                                    size=11,
                                    color=NEON_CYAN,
                                ),
                            ],
                        ),
                    )
                    for p in pl.get("players", [])
                ]
            except Exception:
                pass
            self.page.update()

        async def save_maint(e: Any) -> None:
            try:
                res = await self.api.request(
                    "POST",
                    "/operator/maintenance",
                    {"active": bool(maint_sw.value), "message": maint_msg.value or ""},
                    operator=True,
                )
                self.remote_config.update(res)
                self.notify("Maintenance setting updated.", NEON_EMERALD)
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def save_bcast(e: Any) -> None:
            try:
                res = await self.api.request(
                    "POST",
                    "/operator/broadcast",
                    {"active": bool(b_sw.value), "message": b_msg.value or "", "level": "info"},
                    operator=True,
                )
                self.remote_config.update(res)
                self.notify("Broadcast updated.", NEON_EMERALD)
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def create_promo(e: Any) -> None:
            try:
                await self.api.request(
                    "POST",
                    "/operator/promo/create",
                    {
                        "code": (p_code.value or "").strip(),
                        "reward_xp": int(p_xp.value or 0),
                        "reward_cash": float(p_cash.value or 0),
                        "max_uses": int(p_uses.value or 1),
                    },
                    operator=True,
                )
                self.notify("Promo code created.", NEON_EMERALD)
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def mod_action(act: str) -> None:
            try:
                await self.api.request(
                    "POST",
                    "/operator/player/action",
                    {
                        "friend_id": (mod_fid.value or "").strip(),
                        "action": act,
                        "xp_amount": int(mod_xp.value or 0),
                        "cash_amount": float(mod_cash.value or 0),
                    },
                    operator=True,
                )
                self.notify(f"Action '{act}' applied.", NEON_EMERALD)
                await load_op_lists()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def publish_ota(e: Any) -> None:
            try:
                gid = (ota_id.value or "").strip()
                if not gid:
                    return
                overrides = dict(self.remote_config.get("games_override") or {})
                overrides[gid] = {
                    "title": (ota_title.value or gid).strip(),
                    "status": ota_status.value or "ACTIVE",
                    "web_url": (ota_url.value or "").strip(),
                    "patch_notes": ota_notes.value or "",
                }
                res = await self.api.request(
                    "POST",
                    "/operator/ota-config",
                    {"min_launcher_version": LAUNCHER_VERSION, "games_override": overrides},
                    operator=True,
                )
                self.remote_config.update(res)
                self.notify(f"OTA published for {gid}.", NEON_EMERALD)
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def load_snapshot(e: Any) -> None:
            try:
                snap = await self.api.request("GET", "/operator/snapshot/export", operator=True)
                snapshot_export_tf.value = json.dumps(snap, indent=2)
                self.notify("Snapshot JSON loaded.", NEON_EMERALD)
                self.page.update()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def restore_snapshot(e: Any) -> None:
            try:
                snap = json.loads(snapshot_restore_tf.value or "{}")
                res = await self.api.request("POST", "/operator/snapshot/restore", snap, operator=True)
                self.notify(f"Snapshot restored: {res.get('counts', {})}", NEON_EMERALD)
                await load_op_lists()
            except Exception as ex:
                self.notify(f"Restore failed: {ex}", NEON_ROSE)

        self.page.run_task(load_op_lists)

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Text("OPERATOR GOD-MODE DECK", size=15, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=12,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("MAINTENANCE & BROADCAST", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                            maint_sw,
                            maint_msg,
                            ft.Button("SAVE MAINTENANCE", bgcolor=NEON_AMBER, color=BG_OBSIDIAN, on_click=lambda e: self.page.run_task(save_maint, e)),
                            ft.Divider(color=BORDER_SUBTLE),
                            b_sw,
                            b_msg,
                            ft.Button("PUSH BROADCAST", bgcolor=NEON_CYAN, color=BG_OBSIDIAN, on_click=lambda e: self.page.run_task(save_bcast, e)),
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=12,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("PROMO CODE GENERATOR", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                            p_code,
                            ft.Row(wrap=True, spacing=8, controls=[p_xp, p_cash, p_uses]),
                            ft.Button("CREATE PROMO CODE", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda e: self.page.run_task(create_promo, e)),
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=12,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("PLAYER MODERATION & ECONOMY", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                            mod_fid,
                            ft.Row(wrap=True, spacing=8, controls=[mod_xp, mod_cash]),
                            ft.Row(
                                wrap=True,
                                spacing=8,
                                controls=[
                                    ft.Button("GIFT XP/CASH", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda e: self.page.run_task(mod_action, "gift")),
                                    ft.Button("BAN", bgcolor=NEON_ROSE, color=TEXT_PRIMARY, on_click=lambda e: self.page.run_task(mod_action, "ban")),
                                    ft.Button("UNBAN", bgcolor=BG_ELEVATED, color=NEON_CYAN, on_click=lambda e: self.page.run_task(mod_action, "unban")),
                                ],
                            ),
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=12,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("OTA GAME & WEB-URL PUBLISHER", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                            ota_id,
                            ota_title,
                            ota_status,
                            ota_url,
                            ota_notes,
                            ft.Button("PUBLISH OTA GAME", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda e: self.page.run_task(publish_ota, e)),
                        ],
                    ),
                ),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, NEON_AMBER),
                    border_radius=12,
                    padding=12,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("MOBILE CLOUD SNAPSHOT EXPORT / RESTORE", size=12, weight=ft.FontWeight.BOLD, color=NEON_AMBER),
                            ft.Row(
                                wrap=True,
                                spacing=8,
                                controls=[
                                    ft.Button("LOAD SNAPSHOT JSON", bgcolor=BG_ELEVATED, color=NEON_CYAN, on_click=lambda e: self.page.run_task(load_snapshot, e)),
                                    ft.Button("COPY JSON", bgcolor=BG_ELEVATED, color=NEON_EMERALD, on_click=lambda e: self._copy_text(snapshot_export_tf.value or "", "Snapshot JSON")),
                                ],
                            ),
                            snapshot_export_tf,
                            snapshot_restore_tf,
                            ft.Button("PASTE & RESTORE SNAPSHOT JSON", bgcolor=NEON_AMBER, color=BG_OBSIDIAN, on_click=lambda e: self.page.run_task(restore_snapshot, e)),
                        ],
                    ),
                ),
                ft.Text("BUG REPORTS INBOX", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                reports_col,
                ft.Text("REGISTERED PLAYERS DIRECTORY", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                players_col,
            ],
        )


async def main(page: ft.Page) -> None:
    app = QDotLauncherApp(page)
    await app.start()