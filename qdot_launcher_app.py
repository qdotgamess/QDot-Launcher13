import asyncio
import hashlib
import json
import os
import tempfile
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import flet as ft
def _page_open(self, ctrl):
    try:
        if hasattr(self, "show_dialog"): self.show_dialog(ctrl)
        elif ctrl not in self.overlay: self.overlay.append(ctrl); ctrl.open = True; self.update()
    except Exception: pass
def _page_close(self, ctrl):
    try:
        if hasattr(self, "pop_dialog"): self.pop_dialog()
        else: ctrl.open = False; self.update()
    except Exception: pass
if not hasattr(ft.Page, "open"): ft.Page.open = _page_open
if not hasattr(ft.Page, "close"): ft.Page.close = _page_close

if not hasattr(ft, "ElevatedButton"): ft.ElevatedButton = getattr(ft, "Button", ft.Container)
if not hasattr(ft, "FilledButton"): ft.FilledButton = getattr(ft, "Button", ft.Container)
if not hasattr(ft, "OutlinedButton"): ft.OutlinedButton = getattr(ft, "Button", ft.Container)
if not hasattr(ft, "TextButton"): ft.TextButton = getattr(ft, "Button", ft.Container)
if not hasattr(ft, "border") and hasattr(ft, "Border"): ft.border = ft.Border
if not hasattr(ft, "alignment") and hasattr(ft, "Alignment"): ft.alignment = ft.Alignment
if not hasattr(ft, "padding") and hasattr(ft, "Padding"): ft.padding = ft.Padding
if not hasattr(ft, "margin") and hasattr(ft, "Margin"): ft.margin = ft.Margin


class _DummyPicker(ft.Container):
    def __init__(self, *a, **k): super().__init__(visible=False)
    def save_file(self, *a, **k): pass
    def pick_files(self, *a, **k): pass

import httpx

from qdot_game_bridge import (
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
    get_storage_dir,
)

# ==============================================================================
# QDOT LAUNCHER v2.0 - CLOUD FRONTEND (FLET >= 0.80.0)
# QDot Games | Internal Division: QDot Studio | contact.qdotgames@gmail.com
# ==============================================================================

DEFAULT_QDOT_API_URL = "http://127.0.0.1:10000"
LAUNCHER_VERSION = "2.0.0"


def resolve_api_url(page: Optional[ft.Page] = None) -> str:
    env_url = os.environ.get("QDOT_API_URL", "").strip().rstrip("/")
    if env_url:
        return env_url if env_url.endswith("/api") else f"{env_url}/api"

    # On Render unified hosting, Flet's Python runtime executes on the same server
    if os.environ.get("PORT") or (page is not None and getattr(page, "web", False)):
        if os.environ.get("PORT"):
            return "http://127.0.0.1:10000"
        if page is not None and getattr(page, "url", None):
            parsed = urlparse(page.url)
            if parsed.scheme and parsed.netloc:
                return f"{parsed.scheme}://{parsed.netloc}/api"
        return "http://127.0.0.1:10000"

    return DEFAULT_QDOT_API_URL


DEFAULT_GAMES_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "QDotMarket",
        "title": "QDot Market",
        "genre": "Quantitative Exchange Simulation",
        "status": "ACTIVE",
        "featured": True,
        "patch_notes": "Calibrated market ticks and cloud portfolio sync.",
        "entry": "bridge:QDotMarket",
    },
    {
        "id": "QDotProtocol",
        "title": "QDot Protocol",
        "genre": "Tactical Sector Operations",
        "status": "LOCKED",
        "featured": True,
        "patch_notes": "Scheduled for upcoming Studio Expansion.",
        "entry": "expansion",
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


def compute_sha256(payload: Dict[str, Any]) -> str:
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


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
            try:
                data = resp.json() if resp.content else {}
            except Exception:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:160]}")
            if resp.status_code >= 400:
                detail = data.get("detail", "Request failed.") if isinstance(data, dict) else "Request failed."
                raise RuntimeError(str(detail))
            return data if isinstance(data, dict) else {"data": data}


class QDotLauncherApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.api = QDotCloudClient(resolve_api_url(page))
        self.session: Optional[Dict[str, Any]] = None
        self.remote_config: Dict[str, Any] = self.api.load_cache(
            "remote_config",
            {
                "broadcast_active": False,
                "broadcast_message": "",
                "broadcast_level": "info",
                "min_launcher_version": LAUNCHER_VERSION,
                "games_override": {},
            },
        )
        self.games_catalog: List[Dict[str, Any]] = load_games_registry()
        self.current_tab = "hub"
        self.active_chat_channel = "global"
        self.active_chat_title = "Global Lounge"
        self.intro_skipped = False
        self.secret_revealed = False
        self.in_game = False

        self.export_picker = _DummyPicker()
        self.restore_picker = _DummyPicker()
        self.export_picker.on_result = self._handle_export_picker
        self.restore_picker.on_result = self._handle_restore_picker
        self.pending_snapshot_data: Optional[Dict[str, Any]] = None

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
            self.page.snack_bar = snack
            snack.open = True
            self.page.update()

    # --------------------------------------------------------------------------
    # BOOTSTRAP & CINEMATIC INTRO
    # --------------------------------------------------------------------------
    async def start(self) -> None:
        self.page.title = "QDot Launcher"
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
        logo_scale = ft.Container(
            opacity=0.0,
            animate_opacity=600,
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=12,
                controls=[
                    ft.Container(
                        width=88,
                        height=88,
                        border_radius=22,
                        bgcolor=BG_CARD,
                        border=ft.Border.all(2, NEON_EMERALD),
                        alignment=ft.Alignment(0, 0),
                        content=ft.Icon(ft.Icons.BOLT, color=NEON_EMERALD, size=44),
                    ),
                    ft.Text("QDOT GAMES", size=30, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text("QDOT STUDIO", size=13, weight=ft.FontWeight.W_600, color=NEON_CYAN),
                ],
            ),
        )

        skip_hint = ft.Container(
            alignment=ft.Alignment(0, 0.85),
            content=ft.Text("TAP ANYWHERE TO CONTINUE", size=11, color=TEXT_MUTED),
        )

        intro_stack = ft.GestureDetector(
            on_tap=lambda e: self._skip_intro(),
            content=ft.Stack(
                expand=True,
                controls=[
                    ft.Container(expand=True, bgcolor=BG_OBSIDIAN),
                    ft.Container(expand=True, alignment=ft.Alignment(0, 0), content=logo_scale),
                    skip_hint,
                ],
            ),
        )

        self.root_container.content = intro_stack
        self.page.update()

        await asyncio.sleep(0.15)
        if not self.intro_skipped:
            logo_scale.opacity = 1.0
            self.page.update()

        for _ in range(18):
            if self.intro_skipped:
                break
            await asyncio.sleep(0.1)

        self._show_auth_screen()

    def _skip_intro(self) -> None:
        self.intro_skipped = True
        self._show_auth_screen()

    # --------------------------------------------------------------------------
    # AUTHENTICATION & 3-TIER RECOVERY SCREENS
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
                self._show_post_signup_credentials_modal(res)
            except Exception as ex:
                status_msg.value = str(ex)
                self.page.update()

        card = ft.Container(
            width=420,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=16,
            padding=28,
            content=ft.Column(
                spacing=16,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        spacing=10,
                        controls=[
                            ft.Icon(ft.Icons.SHIELD, color=NEON_EMERALD, size=26),
                            ft.Column(
                                spacing=1,
                                controls=[
                                    ft.Text("QDOT LAUNCHER", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text("Player Access Portal", size=12, color=NEON_CYAN),
                                ],
                            ),
                        ],
                    ),
                    username_tf,
                    password_tf,
                    status_msg,
                    ft.Row(
                        spacing=10,
                        controls=[
                            ft.ElevatedButton(
                                "SIGN IN",
                                expand=True,
                                bgcolor=NEON_EMERALD,
                                color=BG_OBSIDIAN,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                                on_click=lambda e: self.page.run_task(do_login, e),
                            ),
                            ft.OutlinedButton(
                                "CREATE ACCOUNT",
                                expand=True,
                                style=ft.ButtonStyle(
                                    color=NEON_CYAN,
                                    side=ft.BorderSide(1, NEON_CYAN),
                                    shape=ft.RoundedRectangleBorder(radius=10),
                                ),
                                on_click=lambda e: self.page.run_task(do_signup, e),
                            ),
                        ],
                    ),
                    ft.TextButton(
                        "Forgot Password / Account Recovery",
                        icon=ft.Icons.HELP_OUTLINE,
                        style=ft.ButtonStyle(color=TEXT_MUTED),
                        on_click=lambda e: self._open_recovery_modal(),
                    ),
                ],
            ),
        )

        self.root_container.content = ft.Container(
            expand=True,
            alignment=ft.Alignment(0, 0),
            padding=16,
            content=card,
        )
        self.page.update()

    def _show_post_signup_credentials_modal(self, account: Dict[str, Any]) -> None:
        friend_id = account.get("friend_id", "")
        secret_code = account.get("secret_code", "")

        def copy_code(e: Any) -> None:
            try:
                self.page.set_clipboard(secret_code)
            except Exception:
                pass
            self.notify("16-character Secret Code copied.", NEON_EMERALD)

        def proceed_to_email(e: Any) -> None:
            self.page.close(dlg)
            self._show_recovery_email_screen()

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_CARD,
            title=ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.VERIFIED_USER, color=NEON_EMERALD),
                    ft.Text("Account Identity Issued", color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD),
                ],
            ),
            content=ft.Column(
                tight=True,
                spacing=12,
                controls=[
                    ft.Text(
                        "Save your Public Friend ID and Secret Recovery Code. Your Secret Code is required for instant password resets.",
                        size=12,
                        color=TEXT_MUTED,
                    ),
                    ft.Container(
                        bgcolor=BG_SURFACE,
                        border=ft.Border.all(1, NEON_CYAN),
                        border_radius=10,
                        padding=12,
                        content=ft.Column(
                            spacing=4,
                            controls=[
                                ft.Text("PUBLIC FRIEND ID", size=10, color=NEON_CYAN),
                                ft.Text(friend_id, size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ],
                        ),
                    ),
                    ft.Container(
                        bgcolor=BG_SURFACE,
                        border=ft.Border.all(1, NEON_EMERALD),
                        border_radius=10,
                        padding=12,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Column(
                                    spacing=4,
                                    controls=[
                                        ft.Text("16-CHAR SECRET RECOVERY CODE", size=10, color=NEON_EMERALD),
                                        ft.Text(secret_code, size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.COPY,
                                    icon_color=NEON_EMERALD,
                                    on_click=copy_code,
                                ),
                            ],
                        ),
                    ),
                ],
            ),
            actions=[
                ft.ElevatedButton(
                    "CONTINUE",
                    bgcolor=NEON_EMERALD,
                    color=BG_OBSIDIAN,
                    on_click=proceed_to_email,
                )
            ],
        )
        self.page.open(dlg)

    def _show_recovery_email_screen(self) -> None:
        email_tf = ft.TextField(
            label="Recovery Email (Optional)",
            bgcolor=BG_SURFACE,
            border_color=BORDER_SUBTLE,
            focused_border_color=NEON_CYAN,
            color=TEXT_PRIMARY,
            prefix_icon=ft.Icons.EMAIL_OUTLINED,
        )
        msg_txt = ft.Text("", size=12, color=NEON_ROSE)

        async def save_email(e: Any) -> None:
            email = (email_tf.value or "").strip()
            if not email:
                msg_txt.value = "Enter an email address or tap Skip."
                self.page.update()
                return
            try:
                await self.api.request(
                    "POST",
                    "/auth/set-recovery-email",
                    {"username": self.session["username"], "recovery_email": email},
                )
                self.session["recovery_email"] = email
                self.notify("Recovery email saved privately.", NEON_EMERALD)
                self._show_main_shell()
            except Exception as ex:
                msg_txt.value = str(ex)
                self.page.update()

        card = ft.Container(
            width=420,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=16,
            padding=28,
            content=ft.Column(
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Icon(ft.Icons.MARK_EMAIL_READ, color=NEON_CYAN, size=36),
                    ft.Text("Optional Recovery Email", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text(
                        "Add a recovery email for human-verified account support if you ever lose your Secret Code.",
                        size=12,
                        color=TEXT_MUTED,
                    ),
                    email_tf,
                    msg_txt,
                    ft.Row(
                        spacing=10,
                        controls=[
                            ft.ElevatedButton(
                                "SAVE",
                                expand=True,
                                bgcolor=NEON_EMERALD,
                                color=BG_OBSIDIAN,
                                on_click=lambda e: self.page.run_task(save_email, e),
                            ),
                            ft.OutlinedButton(
                                "SKIP",
                                expand=True,
                                style=ft.ButtonStyle(color=TEXT_MUTED, side=ft.BorderSide(1, BORDER_SUBTLE)),
                                on_click=lambda e: self._show_main_shell(),
                            ),
                        ],
                    ),
                ],
            ),
        )
        self.root_container.content = ft.Container(
            expand=True, alignment=ft.Alignment(0, 0), padding=16, content=card
        )
        self.page.update()

    def _open_recovery_modal(self) -> None:
        uname_tf = ft.TextField(label="Username", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        code_tf = ft.TextField(label="16-Char Secret Code (XXXX-XXXX-XXXX-XXXX)", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        email_tf = ft.TextField(label="Recovery Email", bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        new_pwd_tf = ft.TextField(label="New Password (6+ chars)", password=True, bgcolor=BG_SURFACE, color=TEXT_PRIMARY)
        feedback = ft.Text("", size=12, color=NEON_CYAN)

        async def tier1_reset(e: Any) -> None:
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

        async def tier2_ticket(e: Any) -> None:
            try:
                res = await self.api.request(
                    "POST",
                    "/auth/create-ticket",
                    {
                        "username": (uname_tf.value or "").strip(),
                        "recovery_email": (email_tf.value or "").strip(),
                    },
                )
                feedback.value = res.get("message", "Ticket created.")
                feedback.color = NEON_CYAN
            except Exception as ex:
                feedback.value = str(ex)
                feedback.color = NEON_ROSE
            self.page.update()

        async def tier3_check_and_reset(e: Any) -> None:
            uname = (uname_tf.value or "").strip()
            if not uname:
                feedback.value = "Enter your username first."
                feedback.color = NEON_ROSE
                self.page.update()
                return
            try:
                status_res = await self.api.request("GET", "/auth/ticket-status", params={"username": uname})
                st = status_res.get("status", "none")
                if st == "approved":
                    if len(new_pwd_tf.value or "") < 6:
                        feedback.value = "Ticket APPROVED! Enter your new password (6+ chars) and tap Check Approval & Reset again."
                        feedback.color = NEON_EMERALD
                    else:
                        await self.api.request(
                            "POST",
                            "/auth/reset-by-approval",
                            {"username": uname, "new_password": new_pwd_tf.value},
                        )
                        feedback.value = "Password reset complete! You may close this dialog and sign in."
                        feedback.color = NEON_EMERALD
                elif st == "pending":
                    feedback.value = "Ticket status: PENDING Operator review."
                    feedback.color = NEON_AMBER
                else:
                    feedback.value = "No active recovery ticket found."
                    feedback.color = TEXT_MUTED
            except Exception as ex:
                feedback.value = str(ex)
                feedback.color = NEON_ROSE
            self.page.update()

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_CARD,
            title=ft.Text("Account Recovery", color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD),
            content=ft.Container(
                width=420,
                content=ft.Column(
                    tight=True,
                    spacing=10,
                    scroll=ft.ScrollMode.AUTO,
                    controls=[
                        uname_tf,
                        ft.Text("Tier 1: Instant Reset via Secret Code", size=12, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                        code_tf,
                        new_pwd_tf,
                        ft.ElevatedButton(
                            "RESET WITH SECRET CODE",
                            bgcolor=NEON_EMERALD,
                            color=BG_OBSIDIAN,
                            on_click=lambda e: self.page.run_task(tier1_reset, e),
                        ),
                        ft.Divider(color=BORDER_SUBTLE),
                        ft.Text("Tier 2 & 3: Operator Email Verification", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                        email_tf,
                        ft.Row(
                            spacing=8,
                            controls=[
                                ft.OutlinedButton(
                                    "SUBMIT TICKET",
                                    expand=True,
                                    on_click=lambda e: self.page.run_task(tier2_ticket, e),
                                ),
                                ft.OutlinedButton(
                                    "CHECK APPROVAL & RESET",
                                    expand=True,
                                    on_click=lambda e: self.page.run_task(tier3_check_and_reset, e),
                                ),
                            ],
                        ),
                        feedback,
                    ],
                ),
            ),
            actions=[
                ft.TextButton("CLOSE", on_click=lambda e: self.page.close(dlg)),
            ],
        )
        self.page.open(dlg)

    # --------------------------------------------------------------------------
    # MAIN APPLICATION SHELL
    # --------------------------------------------------------------------------
    def _merged_games(self) -> List[Dict[str, Any]]:
        overrides = self.remote_config.get("games_override") or {}
        merged: List[Dict[str, Any]] = []
        for g in self.games_catalog:
            gid = g["id"]
            item = dict(g)
            if gid in overrides and isinstance(overrides[gid], dict):
                item.update(overrides[gid])
            merged.append(item)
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

        if "qdotmarket" in (game.get("id", "") + game.get("title", "")).lower():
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
            self.notify("This experience is queued for an upcoming release.", NEON_CYAN)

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
            checksum = compute_sha256(save_data)
            await self.api.request(
                "POST",
                "/saves/upload",
                {
                    "friend_id": self.session["friend_id"],
                    "game_id": game_id,
                    "save_data": save_data,
                    "client_checksum": checksum,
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
            if res.get("found") and res.get("verified", True):
                return res.get("save_data")
        except Exception:
            pass
        return None

    def _show_main_shell(self) -> None:
        is_op = bool(self.session and self.session.get("is_operator"))

        nav_items = [
            ("hub", "Hub", ft.Icons.HOME),
            ("library", "Library", ft.Icons.APPS),
            ("social", "Social", ft.Icons.GROUPS),
            ("comms", "Comms", ft.Icons.CHAT_BUBBLE_OUTLINE),
            ("profile", "Profile", ft.Icons.PERSON),
        ]
        if is_op:
            nav_items.append(("operator", "Op", ft.Icons.ADMIN_PANEL_SETTINGS))

        bottom_items: List[ft.Control] = []
        for key, label, icon in nav_items:
            selected = self.current_tab == key
            bottom_items.append(
                ft.Container(
                    expand=True,
                    padding=ft.Padding.symmetric(vertical=8, horizontal=2),
                    bgcolor=BG_ELEVATED if selected else "transparent",
                    border_radius=10,
                    on_click=lambda e, k=key: self._switch_tab(k),
                    content=ft.Column(
                        spacing=3,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(icon, size=20, color=NEON_EMERALD if selected else TEXT_MUTED),
                            ft.Text(
                                label,
                                size=10,
                                weight=ft.FontWeight.BOLD if selected else ft.FontWeight.W_500,
                                color=NEON_EMERALD if selected else TEXT_MUTED,
                            ),
                        ],
                    ),
                )
            )

        top_bar = ft.Container(
            bgcolor=BG_SURFACE,
            border=ft.Border.only(bottom=ft.BorderSide(1, BORDER_SUBTLE)),
            padding=ft.Padding.symmetric(horizontal=14, vertical=8),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Icon(ft.Icons.BOLT, color=NEON_EMERALD, size=22),
                            ft.Text("QDOT", size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Container(
                                bgcolor=BG_CARD,
                                border=ft.Border.all(1, BORDER_SUBTLE),
                                border_radius=8,
                                padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                                content=ft.Text(
                                    self.session.get("friend_id", "QD-0000"),
                                    size=12,
                                    weight=ft.FontWeight.BOLD,
                                    color=NEON_CYAN,
                                ),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.LOGOUT,
                                icon_color=TEXT_MUTED,
                                tooltip="Sign Out",
                                on_click=lambda e: self._logout(),
                            ),
                        ],
                    ),
                ],
            ),
        )

        bottom_bar = ft.Container(
            bgcolor=BG_SURFACE,
            border=ft.Border.only(top=ft.BorderSide(1, BORDER_SUBTLE)),
            padding=ft.Padding.only(left=6, right=6, top=6, bottom=28),
            content=ft.Row(spacing=2, controls=bottom_items),
        )

        body = self._build_tab_content()

        self.root_container.content = ft.Column(
            expand=True,
            spacing=0,
            controls=[
                top_bar,
                ft.Container(expand=True, padding=12, content=body),
                bottom_bar,
            ],
        )
        self.page.update()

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
    # TAB 1: HUB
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
                    padding=14,
                    content=ft.Row(
                        spacing=10,
                        controls=[
                            ft.Icon(ft.Icons.CAMPAIGN, color=b_color, size=22),
                            ft.Text(
                                self.remote_config["broadcast_message"],
                                size=13,
                                weight=ft.FontWeight.W_600,
                                color=TEXT_PRIMARY,
                                expand=True,
                            ),
                        ],
                    ),
                )
            )

        controls.append(
            ft.Text("FEATURED EXPERIENCES", size=14, weight=ft.FontWeight.BOLD, color=NEON_CYAN)
        )

        featured_cards: List[ft.Control] = []
        for g in self._merged_games():
            if not g.get("featured", True):
                continue
            st = (g.get("status") or "ACTIVE").upper()
            st_col = self._status_color(st)
            featured_cards.append(
                ft.Container(
                    width=340,
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=14,
                    padding=18,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(g["title"], size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Container(
                                        bgcolor=BG_ELEVATED,
                                        border=ft.Border.all(1, st_col),
                                        border_radius=6,
                                        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                        content=ft.Text(st, size=10, weight=ft.FontWeight.BOLD, color=st_col),
                                    ),
                                ],
                            ),
                            ft.Text(g.get("genre", "Studio Title"), size=12, color=TEXT_MUTED),
                            ft.Text(g.get("patch_notes", ""), size=12, color=TEXT_PRIMARY),
                            ft.ElevatedButton(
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

        controls.append(ft.Row(wrap=True, spacing=14, run_spacing=14, controls=featured_cards))

        controls.append(
            ft.Container(
                bgcolor=BG_SURFACE,
                border=ft.Border.all(1, BORDER_SUBTLE),
                border_radius=14,
                padding=18,
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Column(
                            spacing=4,
                            controls=[
                                ft.Text("QDOT EXPANSION DECK", size=15, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                                ft.Text(
                                    "Upcoming modules from QDot Studio will appear here automatically.",
                                    size=12,
                                    color=TEXT_MUTED,
                                ),
                            ],
                        ),
                        ft.Icon(ft.Icons.ROCKET_LAUNCH, color=NEON_EMERALD, size=28),
                    ],
                ),
            )
        )

        return ft.Column(scroll=ft.ScrollMode.AUTO, spacing=16, controls=controls)

    # --------------------------------------------------------------------------
    # TAB 2: LIBRARY
    # --------------------------------------------------------------------------
    def _build_library_tab(self) -> ft.Control:
        cards: List[ft.Control] = []
        for g in self._merged_games():
            st = (g.get("status") or "ACTIVE").upper()
            st_col = self._status_color(st)
            cards.append(
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=16,
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                spacing=12,
                                controls=[
                                    ft.Icon(ft.Icons.SPORTS_ESPORTS, color=st_col, size=28),
                                    ft.Column(
                                        spacing=3,
                                        controls=[
                                            ft.Text(g["title"], size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                            ft.Text(g.get("genre", ""), size=12, color=TEXT_MUTED),
                                            ft.Text("Integrity Verified", size=11, color=NEON_CYAN),
                                        ],
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=10,
                                controls=[
                                    ft.Text(st, size=12, weight=ft.FontWeight.BOLD, color=st_col),
                                    ft.ElevatedButton(
                                        "PLAY" if st == "ACTIVE" else "UNAVAILABLE",
                                        bgcolor=NEON_EMERALD if st == "ACTIVE" else BG_ELEVATED,
                                        color=BG_OBSIDIAN if st == "ACTIVE" else TEXT_MUTED,
                                        on_click=lambda e, game=g: self._launch_game(game),
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=14,
            controls=[
                ft.Text("STUDIO LIBRARY", size=15, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                *cards,
            ],
        )

    # --------------------------------------------------------------------------
    # TAB 3: SOCIAL & LEADERBOARD
    # --------------------------------------------------------------------------
    def _build_social_tab(self) -> ft.Control:
        add_tf = ft.TextField(
            label="Add Friend by ID (QD-XXXX)",
            width=260,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )
        friends_col = ft.Column(spacing=8)
        requests_col = ft.Column(spacing=8)
        leaderboard_col = ft.Column(spacing=8)
        lb_scope = {"value": "global"}

        async def load_social() -> None:
            if not self.session:
                return
            fid = self.session["friend_id"]
            try:
                f_res = await self.api.request("GET", "/friends/list", params={"friend_id": fid})
                friends_col.controls = [
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=10,
                        padding=12,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    controls=[
                                        ft.Text(f"{fr['username']} ({fr['friend_id']})", weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                        ft.Text(f"{fr['rank']} | {fr['xp']} XP", size=12, color=TEXT_MUTED),
                                    ],
                                ),
                                ft.Row(
                                    spacing=8,
                                    controls=[
                                        ft.Text(fr.get("status", "Offline"), size=12, color=NEON_EMERALD),
                                        ft.IconButton(
                                            icon=ft.Icons.CHAT,
                                            icon_color=NEON_CYAN,
                                            tooltip="Direct Message",
                                            on_click=lambda e, target=fr: self._open_dm_with(target),
                                        ),
                                    ],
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
                            controls=[
                                ft.Text(f"{req['username']} ({req['friend_id']})", color=TEXT_PRIMARY),
                                ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.ElevatedButton(
                                            "ACCEPT",
                                            bgcolor=NEON_EMERALD,
                                            color=BG_OBSIDIAN,
                                            on_click=lambda e, rid=req["friendship_id"]: self.page.run_task(
                                                respond_req, rid, "accept"
                                            ),
                                        ),
                                        ft.OutlinedButton(
                                            "DECLINE",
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
            except Exception:
                pass

            try:
                lb_res = await self.api.request(
                    "GET",
                    "/leaderboard",
                    params={"scope": lb_scope["value"], "friend_id": fid},
                )
                leaderboard_col.controls = [
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=10,
                        padding=10,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(
                                    f"#{idx + 1}  {entry['username']} ({entry['friend_id']})",
                                    weight=ft.FontWeight.BOLD,
                                    color=NEON_EMERALD if idx == 0 else TEXT_PRIMARY,
                                ),
                                ft.Text(
                                    f"{entry.get('xp', 0)} XP | ${float(entry.get('net_worth', 0)):,.0f}",
                                    size=12,
                                    color=NEON_CYAN,
                                ),
                            ],
                        ),
                    )
                    for idx, entry in enumerate(lb_res.get("entries", []))
                ]
            except Exception:
                pass
            self.page.update()

        async def send_req(e: Any) -> None:
            tgt = (add_tf.value or "").strip().upper()
            if not tgt:
                return
            try:
                await self.api.request(
                    "POST",
                    "/friends/request",
                    {"requester_friend_id": self.session["friend_id"], "target_friend_id": tgt},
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
                    {
                        "friendship_id": friendship_id,
                        "friend_id": self.session["friend_id"],
                        "action": action,
                    },
                )
                await load_social()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        def set_scope(sc: str) -> None:
            lb_scope["value"] = sc
            self.page.run_task(load_social)

        self.page.run_task(load_social)

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=14,
            controls=[
                ft.Row(
                    spacing=10,
                    controls=[
                        add_tf,
                        ft.ElevatedButton(
                            "ADD FRIEND",
                            icon=ft.Icons.PERSON_ADD,
                            bgcolor=NEON_EMERALD,
                            color=BG_OBSIDIAN,
                            on_click=lambda e: self.page.run_task(send_req, e),
                        ),
                    ],
                ),
                ft.Text("INCOMING REQUESTS", size=13, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                requests_col,
                ft.Text("FRIENDS ROSTER", size=13, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                friends_col,
                ft.Divider(color=BORDER_SUBTLE),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("LEADERBOARD", size=14, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                        ft.Row(
                            spacing=8,
                            controls=[
                                ft.OutlinedButton("GLOBAL", on_click=lambda e: set_scope("global")),
                                ft.OutlinedButton("FRIENDS", on_click=lambda e: set_scope("friends")),
                            ],
                        ),
                    ],
                ),
                leaderboard_col,
            ],
        )

    def _open_dm_with(self, friend: Dict[str, Any]) -> None:
        pair = sorted([self.session["friend_id"], friend["friend_id"]])
        self.active_chat_channel = f"dm_{pair[0]}_{pair[1]}"
        self.active_chat_title = f"DM: {friend['username']} ({friend['friend_id']})"
        self.current_tab = "comms"
        self._show_main_shell()

    # --------------------------------------------------------------------------
    # TAB 4: COMMS (PURE TEXT ONLY)
    # --------------------------------------------------------------------------
    def _build_comms_tab(self) -> ft.Control:
        channel_title = ft.Text(self.active_chat_title, size=15, weight=ft.FontWeight.BOLD, color=NEON_CYAN)
        messages_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
        dm_buttons_col = ft.Row(spacing=8, scroll=ft.ScrollMode.AUTO)
        msg_input = ft.TextField(
            hint_text="Type a text message...",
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
                btns: List[ft.Control] = [
                    ft.ElevatedButton(
                        "Global Lounge",
                        icon=ft.Icons.PUBLIC,
                        bgcolor=BG_ELEVATED,
                        color=NEON_EMERALD if self.active_chat_channel == "global" else TEXT_PRIMARY,
                        on_click=lambda e: switch_channel("global", "Global Lounge"),
                    )
                ]
                for fr in f_res.get("friends", []):
                    pair = sorted([self.session["friend_id"], fr["friend_id"]])
                    ch = f"dm_{pair[0]}_{pair[1]}"
                    btns.append(
                        ft.OutlinedButton(
                            f"{fr['username']} ({fr['friend_id']})",
                            on_click=lambda e, c=ch, t=f"DM: {fr['username']}": switch_channel(c, t),
                        )
                    )
                dm_buttons_col.controls = btns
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
                ]
            except Exception:
                pass
            self.page.update()

        def switch_channel(ch: str, title: str) -> None:
            self.active_chat_channel = ch
            self.active_chat_title = title
            channel_title.value = title
            self.page.run_task(load_comms)

        async def send_chat(e: Any) -> None:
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
                msg_input.value = ""
                await load_comms()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        self.page.run_task(load_comms)

        return ft.Column(
            expand=True,
            spacing=10,
            controls=[
                ft.Container(
                    bgcolor=BG_SURFACE,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=10,
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text("CHANNELS", size=11, weight=ft.FontWeight.BOLD, color=TEXT_MUTED),
                            dm_buttons_col,
                        ],
                    ),
                ),
                ft.Container(
                    expand=True,
                    bgcolor=BG_SURFACE,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        expand=True,
                        spacing=10,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    channel_title,
                                    ft.IconButton(
                                        icon=ft.Icons.REFRESH,
                                        icon_color=NEON_CYAN,
                                        on_click=lambda e: self.page.run_task(load_comms),
                                    ),
                                ],
                            ),
                            ft.Divider(color=BORDER_SUBTLE),
                            messages_col,
                            ft.Row(
                                spacing=8,
                                controls=[
                                    msg_input,
                                    ft.ElevatedButton(
                                        "SEND",
                                        icon=ft.Icons.SEND,
                                        bgcolor=NEON_EMERALD,
                                        color=BG_OBSIDIAN,
                                        on_click=lambda e: self.page.run_task(send_chat, e),
                                    ),
                                ],
                            ),
                        ],
                    ),
                ),
            ],
        )

    # --------------------------------------------------------------------------
    # TAB 5: PROFILE & STUDIO UPDATES
    # --------------------------------------------------------------------------
    def _build_profile_tab(self) -> ft.Control:
        secret = self.session.get("secret_code", "XXXX-XXXX-XXXX-XXXX")
        masked = "****-****-****-" + secret[-4:] if len(secret) >= 4 else "****"
        secret_text = ft.Text(
            secret if self.secret_revealed else masked,
            size=16,
            weight=ft.FontWeight.BOLD,
            color=NEON_EMERALD,
        )

        def toggle_secret(e: Any) -> None:
            self.secret_revealed = not self.secret_revealed
            secret_text.value = secret if self.secret_revealed else masked
            self.page.update()

        patch_items: List[ft.Control] = []
        for g in self._merged_games():
            if g.get("patch_notes"):
                patch_items.append(
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=10,
                        padding=12,
                        content=ft.Column(
                            spacing=4,
                            controls=[
                                ft.Text(g["title"], weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                                ft.Text(g["patch_notes"], size=12, color=TEXT_PRIMARY),
                            ],
                        ),
                    )
                )

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=14,
            controls=[
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=14,
                    padding=18,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text(self.session.get("username", ""), size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Text(f"Public Friend ID: {self.session.get('friend_id', '')}", color=NEON_CYAN),
                            ft.Text(
                                f"Studio Rank: {self.session.get('rank', 'Initiate')} | {self.session.get('xp', 0)} XP",
                                color=TEXT_MUTED,
                            ),
                            ft.Divider(color=BORDER_SUBTLE),
                            ft.Text("PRIVATE 16-CHAR SECRET RECOVERY CODE", size=11, color=TEXT_MUTED),
                            ft.Row(
                                spacing=10,
                                controls=[
                                    secret_text,
                                    ft.OutlinedButton(
                                        "REVEAL / HIDE",
                                        icon=ft.Icons.VISIBILITY,
                                        on_click=toggle_secret,
                                    ),
                                ],
                            ),
                        ],
                    ),
                ),
                ft.Text("STUDIO UPDATES", size=14, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                *patch_items,
            ],
        )

    # --------------------------------------------------------------------------
    # TAB 6: STEALTH OPERATOR CONTROL DECK (HIDDEN UNLESS is_operator == True)
    # --------------------------------------------------------------------------
    def _build_operator_tab(self) -> ft.Control:
        b_active = ft.Switch(
            label="Broadcast Active",
            value=bool(self.remote_config.get("broadcast_active", False)),
        )
        b_msg = ft.TextField(
            label="Broadcast Banner Message",
            value=self.remote_config.get("broadcast_message", ""),
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )
        min_ver_tf = ft.TextField(
            label="Min Launcher Version",
            value=self.remote_config.get("min_launcher_version", LAUNCHER_VERSION),
            width=180,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )
        market_status_dd = ft.Dropdown(
            label="QDotMarket Status",
            width=200,
            value=(
                (self.remote_config.get("games_override") or {})
                .get("QDotMarket", {})
                .get("status", "ACTIVE")
            ),
            options=[
                ft.dropdown.Option("ACTIVE"),
                ft.dropdown.Option("MAINTENANCE"),
                ft.dropdown.Option("LOCKED"),
            ],
        )
        market_notes_tf = ft.TextField(
            label="QDotMarket Patch Notes",
            value=(
                (self.remote_config.get("games_override") or {})
                .get("QDotMarket", {})
                .get("patch_notes", "")
            ),
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )

        tickets_col = ft.Column(spacing=8)
        players_col = ft.Column(spacing=8)

        async def load_operator_data() -> None:
            try:
                t_res = await self.api.request("GET", "/operator/tickets", operator=True)
                tickets_col.controls = [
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
                                        ft.Text(
                                            f"{t['username']} ({t['friend_id']}) - {t['status'].upper()}",
                                            weight=ft.FontWeight.BOLD,
                                            color=NEON_AMBER if t["status"] == "pending" else NEON_EMERALD,
                                        ),
                                        ft.Text(f"Email: {t['recovery_email']}", size=12, color=TEXT_MUTED),
                                    ],
                                ),
                                ft.ElevatedButton(
                                    "APPROVE RESET",
                                    bgcolor=NEON_EMERALD,
                                    color=BG_OBSIDIAN,
                                    disabled=(t["status"] != "pending"),
                                    on_click=lambda e, tid=t["id"]: self.page.run_task(approve_ticket, tid),
                                ),
                            ],
                        ),
                    )
                    for t in t_res.get("tickets", [])
                ] or [ft.Text("No recovery tickets.", size=12, color=TEXT_MUTED)]
            except Exception:
                pass

            try:
                p_res = await self.api.request("GET", "/operator/players", operator=True)
                players_col.controls = [
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=10,
                        padding=10,
                        content=ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text(
                                    f"{p['username']} | {p['friend_id']} | XP: {p.get('xp', 0)}",
                                    weight=ft.FontWeight.BOLD,
                                    color=TEXT_PRIMARY,
                                ),
                                ft.Text(
                                    f"Code: {p.get('secret_code', '')} | Email: {p.get('recovery_email') or 'None'}",
                                    size=12,
                                    color=NEON_CYAN,
                                ),
                            ],
                        ),
                    )
                    for p in p_res.get("players", [])
                ]
            except Exception:
                pass
            self.page.update()

        async def save_broadcast(e: Any) -> None:
            try:
                res = await self.api.request(
                    "POST",
                    "/operator/broadcast",
                    {"active": bool(b_active.value), "message": b_msg.value or "", "level": "info"},
                    operator=True,
                )
                self.remote_config.update(res)
                self.notify("Broadcast updated.", NEON_EMERALD)
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def save_ota(e: Any) -> None:
            try:
                overrides = dict(self.remote_config.get("games_override") or {})
                overrides["QDotMarket"] = {
                    "status": market_status_dd.value or "ACTIVE",
                    "patch_notes": market_notes_tf.value or "",
                }
                res = await self.api.request(
                    "POST",
                    "/operator/ota-config",
                    {
                        "min_launcher_version": min_ver_tf.value or LAUNCHER_VERSION,
                        "games_override": overrides,
                    },
                    operator=True,
                )
                self.remote_config.update(res)
                self.notify("OTA configuration pushed.", NEON_EMERALD)
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def approve_ticket(ticket_id: Any) -> None:
            try:
                await self.api.request(
                    "POST", "/operator/approve-reset", {"ticket_id": ticket_id}, operator=True
                )
                self.notify("Recovery ticket approved.", NEON_EMERALD)
                await load_operator_data()
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        async def download_snapshot(e: Any) -> None:
            try:
                snap = await self.api.request("GET", "/operator/snapshot/export", operator=True)
                self.pending_snapshot_data = snap
                self.export_picker.save_file(file_name="qdot_cloud_snapshot.json")
            except Exception as ex:
                self.notify(str(ex), NEON_ROSE)

        def trigger_restore(e: Any) -> None:
            self.restore_picker.pick_files(allow_multiple=False, allowed_extensions=["json"])

        self.page.run_task(load_operator_data)

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=14,
            controls=[
                ft.Text("OPERATOR CONTROL DECK", size=16, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text("LIVE BROADCAST BANNER", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                            b_active,
                            b_msg,
                            ft.ElevatedButton(
                                "PUSH BROADCAST",
                                bgcolor=NEON_CYAN,
                                color=BG_OBSIDIAN,
                                on_click=lambda e: self.page.run_task(save_broadcast, e),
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
                        spacing=10,
                        controls=[
                            ft.Text("OTA GAME & VERSION CONTROL", size=12, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                            ft.Row(spacing=10, wrap=True, controls=[min_ver_tf, market_status_dd]),
                            market_notes_tf,
                            ft.ElevatedButton(
                                "APPLY OTA CONFIG",
                                bgcolor=NEON_EMERALD,
                                color=BG_OBSIDIAN,
                                on_click=lambda e: self.page.run_task(save_ota, e),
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
                        spacing=10,
                        controls=[
                            ft.Text("CLOUD SNAPSHOT EXPORT & RESTORE", size=12, weight=ft.FontWeight.BOLD, color=NEON_AMBER),
                            ft.Row(
                                spacing=10,
                                controls=[
                                    ft.ElevatedButton(
                                        "DOWNLOAD SNAPSHOT (.JSON)",
                                        icon=ft.Icons.DOWNLOAD,
                                        bgcolor=BG_ELEVATED,
                                        color=NEON_CYAN,
                                        on_click=lambda e: self.page.run_task(download_snapshot, e),
                                    ),
                                    ft.ElevatedButton(
                                        "UPLOAD & RESTORE SNAPSHOT",
                                        icon=ft.Icons.UPLOAD_FILE,
                                        bgcolor=BG_ELEVATED,
                                        color=NEON_AMBER,
                                        on_click=trigger_restore,
                                    ),
                                ],
                            ),
                        ],
                    ),
                ),
                ft.Text("RECOVERY TICKETS", size=13, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                tickets_col,
                ft.Text("REGISTERED PLAYERS", size=13, weight=ft.FontWeight.BOLD, color=NEON_CYAN),
                players_col,
            ],
        )

    def _handle_export_picker(self, e: _DummyPickerResultEvent) -> None:
        if e.path and self.pending_snapshot_data is not None:
            try:
                with open(e.path, "w", encoding="utf-8") as f:
                    json.dump(self.pending_snapshot_data, f, indent=2)
                self.notify("Snapshot exported successfully.", NEON_EMERALD)
            except Exception as ex:
                self.notify(f"Export failed: {ex}", NEON_ROSE)
        self.pending_snapshot_data = None

    def _handle_restore_picker(self, e: _DummyPickerResultEvent) -> None:
        if not e.files:
            return
        file_path = e.files[0].path
        if not file_path:
            return
        self.page.run_task(self._restore_snapshot_from_file, file_path)

    async def _restore_snapshot_from_file(self, file_path: str) -> None:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                snap = json.load(f)
            res = await self.api.request("POST", "/operator/snapshot/restore", snap, operator=True)
            self.notify(f"Snapshot restored: {res.get('counts', {})}", NEON_EMERALD)
        except Exception as ex:
            self.notify(f"Restore failed: {ex}", NEON_ROSE)


async def main(page: ft.Page) -> None:
    app = QDotLauncherApp(page)
    await app.start()