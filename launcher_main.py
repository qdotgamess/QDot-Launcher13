import time, flet as ft
import launcher_modules as lm

def main(page: ft.Page):
    page.title = "QDot Launcher"
    page.bgcolor = "#080B10"
    page.theme_mode = ft.ThemeMode.DARK

    page.add(ft.Container(expand=True, alignment=ft.Alignment.center,
        content=ft.Column([ft.Text("QDOT GAMES", size=32, weight=ft.FontWeight.BOLD, color="#00FF88"),
                           ft.Text("P R E S E N T S", color="#00E5FF")], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER)))
    page.update()
    time.sleep(1.2)

    body = ft.Container(expand=True, padding=10)

    def play(e=None):
        page.clean()
        page.add(lm.build_embedded_game_view(page, on_exit=hub))
        page.update()

    def tab_view(idx):
        fc, dc, kb = lm.scan_game_integrity()
        st = lm.load_game_state()
        if idx == 0:
            return ft.Column([
                ft.Container(bgcolor="#11161D", padding=14, border_radius=10, content=ft.Column([
                    ft.Text("QDotMarket: Quant Exchange", size=20, weight=ft.FontWeight.BOLD, color="#00FF88"),
                    ft.Text(f"Bundle: {fc} Files across {dc} Folders ({kb} KB)", size=12, color="#00E5FF"),
                    ft.ElevatedButton("▶ PLAY NOW", bgcolor="#00FF88", color="black", on_click=play)
                ])),
                ft.Text(f"Active Save: Day {st['day']} | Cash ${st['cash']:,.2f}", color="#8B949E")
            ])
        elif idx == 1:
            return ft.Column([
                ft.Text("STUDIO LIBRARY", size=16, weight=ft.FontWeight.BOLD),
                ft.Text(f"1. QDotMarket — Verified {fc} .pak/.qdat/.py files ({kb} KB)", color="#00FF88"),
                ft.Text("2. Shadow Syndicate — Module Slot Ready", color="#8B949E")
            ])
        return ft.Column([
            ft.Text("OPERATOR SAVE TELEMETRY", size=16, weight=ft.FontWeight.BOLD),
            ft.Text(f"Day: {st['day']} | Cash: ${st['cash']:,.2f} | Debt: ${st['debt']:,.2f} | Lawyer Tier: {st['lawyer_tier']}")
        ])

    def hub():
        page.clean()
        body.content = tab_view(0)
        nav = ft.NavigationBar(bgcolor="#0D1117", selected_index=0,
            on_change=lambda e: (setattr(body, "content", tab_view(e.control.selected_index)), page.update()),
            destinations=[ft.NavigationBarDestination(icon=ft.Icons.HOME, label="Hub"),
                          ft.NavigationBarDestination(icon=ft.Icons.GAMES, label="Library"),
                          ft.NavigationBarDestination(icon=ft.Icons.PERSON, label="Profile")])
        page.add(ft.Text("QDOT LAUNCHER v4.2", size=18, weight=ft.FontWeight.BOLD, color="#00FF88"), body, nav)
        page.update()

    hub()

if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8550)
