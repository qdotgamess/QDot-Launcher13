import flet as ft

from qdot_launcher_app import QDotLauncherApp


async def main(page: ft.Page) -> None:
    app = QDotLauncherApp(page)
    await app.start()


if __name__ == "__main__":
    ft.run(main)