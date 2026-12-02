import os
import tempfile

# ==============================================================================
# FORCE LIVE RENDER CLOUD BACKEND BEFORE IMPORTING LAUNCHER (APK + WEB SAFE)
# ==============================================================================
os.environ.setdefault("QDOT_API_URL", "https://qdot-launcher13.onrender.com")

import flet as ft

from cinematic_intros import _apply_flet_compat_shield, play_game_intro, play_launcher_intro

try:
    from qdot_launcherapp import QDotLauncherApp
except ImportError:
    from qdotlauncherapp import QDotLauncherApp  # type: ignore[no-redef]

_apply_flet_compat_shield()


def _get_cache_dir() -> str:
    base = os.environ.get("FLET_APP_STORAGE_DATA") or tempfile.gettempdir()
    path = os.path.join(base, "qdot_cloud_cache")
    os.makedirs(path, exist_ok=True)
    return path


async def main(page: ft.Page) -> None:
    page.title = "QDot Launcher"
    page.bgcolor = "#06080C"
    page.padding = 0
    page.theme_mode = ft.ThemeMode.DARK

    app = QDotLauncherApp(page)
    _get_cache_dir()

    # Hook play_game_intro right before opening QDotMarketBridge
    orig_launch_game = app._launch_game

    def launch_with_intro(game: dict) -> None:
        status = (game.get("status") or "ACTIVE").upper()
        web_url = (game.get("web_url") or "").strip()
        gid = str(game.get("id", "")).lower()
        title = str(game.get("title", "QDotMarket"))

        if status == "ACTIVE" and not web_url and ("qdotmarket" in gid or "qdotmarket" in title.lower()):
            def open_bridge_after_intro() -> None:
                page.controls.clear()
                page.add(app.root_container)
                orig_launch_game(game)

            play_game_intro(page, title, open_bridge_after_intro)
        else:
            orig_launch_game(game)

    app._launch_game = launch_with_intro  # type: ignore[method-assign]

    def on_studio_intro_complete() -> None:
        page.controls.clear()
        page.add(app.root_container)
        page.run_task(app._fetch_remote_config)

        # Persistent local session auto-login so Android app switching never logs out
        cached_session = app.api.load_cache("last_session")
        if (
            isinstance(cached_session, dict)
            and cached_session.get("username")
            and cached_session.get("friend_id")
            and not cached_session.get("is_operator")
        ):
            app.session = cached_session
            app.current_tab = "hub"
            app._show_main_shell()
        else:
            app._show_auth_screen()

    play_launcher_intro(page, on_studio_intro_complete)


if __name__ == "__main__":
    ft.run(main)