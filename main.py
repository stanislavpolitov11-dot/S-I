import builtins
import threading
import queue
import re
import flet as ft
import engine  # Ваш полный файл игры

# Полные спрайты в рост (для верхнего баннера боя)
CHAR_SPRITES = {
    "Стасян": "stasyan.png",
    "Ромчег": "romcheg.png",
    "Шкипер": "shkiper.png",
    "Чокобой": "chokoboy.png",
    "Тимоха": "timoha.png",
    "Мерон": "meron.png",
}

# Портретные иконки голов (для кнопок выбора и карточек)
CHAR_ICONS = {
    "Стасян": "stasyan_icon.png",
    "Ромчег": "romcheg_icon.png",
    "Шкипер": "shkiper_icon.png",
    "Чокобой": "chokoboy_icon.png",
    "Тимоха": "timoha_icon.png",
    "Мерон": "meron_icon.png",
}

def main(page: ft.Page):
    page.title = "S&I Fight 2.3"
    page.theme_mode = "dark"
    page.padding = 12
    page.bgcolor = "#121418"

    input_queue = queue.Queue()

    # Виджеты отображения активного персонажа
    active_sprite = ft.Image(
        src="stasyan.png",
        width=130,
        height=130,
        fit="contain",
        visible=False,
    )
    active_icon = ft.Image(
        src="stasyan_icon.png",
        width=40,
        height=40,
        fit="contain",
        visible=False,
    )
    active_char_label = ft.Text(
        "",
        size=18,
        weight="bold",
        color="#4DD0E1",
    )
    hero_banner = ft.Container(
        content=ft.Row(
            [
                active_sprite,
                ft.Column(
                    [
                        ft.Row([active_icon, active_char_label], spacing=8),
                        ft.Text("Готов к бою", size=12, color="#BDBDBD"),
                    ],
                    alignment="center",
                ),
            ],
            alignment="center",
            spacing=15,
        ),
        bgcolor="#1E222B",
        border_radius=12,
        padding=8,
        visible=False,
    )

    log_view = ft.ListView(expand=True, spacing=4, auto_scroll=True)
    controls_area = ft.Column(spacing=8)

    def update_hero_banner(text: str):
        for char_name, sprite_file in CHAR_SPRITES.items():
            if char_name.lower() in text.lower():
                active_sprite.src = sprite_file
                active_sprite.visible = True
                active_icon.src = CHAR_ICONS.get(char_name, sprite_file)
                active_icon.visible = True
                active_char_label.value = char_name
                hero_banner.visible = True
                break

    def send_answer(val: str):
        if val.strip():
            log_view.controls.append(
                ft.Text(f"▶ {val}", size=14, color="#FFD54F", weight="bold")
            )
            update_hero_banner(val)
        controls_area.controls.clear()
        page.update()
        input_queue.put(val)

    def build_controls(prompt: str):
        controls_area.controls.clear()
        clean_prompt = (prompt or "").strip()
        if clean_prompt and clean_prompt != ">":
            controls_area.controls.append(
                ft.Text(clean_prompt, size=15, weight="bold", color="#4DD0E1")
            )

        bracket_opts = re.findall(r"\[([A-Za-zА-Яа-я0-9+\-]+)\]\s*([^\[\]\n]+)", clean_prompt)

        recent_lines = []
        for ctrl in log_view.controls[-15:]:
            if isinstance(ctrl, ft.Text) and ctrl.value:
                recent_lines.append(ctrl.value)
        recent_text = "\n".join(recent_lines)

        list_opts = re.findall(r"(?:^|\n)\s*([A-Za-zА-Яа-я0-9]{1,2})[\]\)\.\:\-]\s+([^\n]+)", recent_text)

        buttons = []
        seen_keys = set()

        for key, label in bracket_opts + list_opts:
            k = key.strip()
            lbl = label.strip()
            if k not in seen_keys and len(lbl) < 45:
                seen_keys.add(k)

                btn_content_items = []
                for char_name, icon_file in CHAR_ICONS.items():
                    if char_name.lower() in lbl.lower():
                        btn_content_items.append(
                            ft.Image(src=icon_file, width=28, height=28, fit="contain")
                        )
                        break

                btn_content_items.append(ft.Text(f"{k} — {lbl}", size=14))

                buttons.append(
                    ft.Button(
                        content=ft.Row(btn_content_items, spacing=6, tight=True),
                        on_click=lambda _, v=k, l=lbl: (update_hero_banner(l), send_answer(v)),
                        bgcolor="#242936",
                        color="#FFFFFF",
                    )
                )

        if buttons:
            rows = []
            for i in range(0, len(buttons), 2):
                rows.append(ft.Row(buttons[i:i+2], wrap=True, spacing=8))
            controls_area.controls.extend(rows)

        text_field = ft.TextField(
            hint_text="Введите ответ или нажмите ОК...",
            expand=True,
            height=45,
            on_submit=lambda e: send_answer(e.control.value or ""),
        )
        ok_btn = ft.Button(
            content=ft.Text("ОК / Далее"),
            height=45,
            bgcolor="#2E7D32",
            color="#FFFFFF",
            on_click=lambda _: send_answer(text_field.value or ""),
        )
        controls_area.controls.append(ft.Row([text_field, ok_btn], spacing=8))
        page.update()

    def mobile_print(*args, **kwargs):
        msg = " ".join(str(a) for a in args)
        if not msg.strip():
            return

        update_hero_banner(msg)

        color = "#FFFFFF"
        low = msg.lower()
        if "победа" in low or "награда" in low or ("+" in msg and "sip" in low):
            color = "#66BB6A"
        elif "урон" in low or "крит" in low or "погиб" in low or "поражение" in low:
            color = "#EF5350"
        elif "===" in msg or "---" in msg:
            color = "#64B5F6"

        log_view.controls.append(ft.Text(msg, size=14, color=color))
        if len(log_view.controls) > 120:
            del log_view.controls[:30]
        page.update()

    def mobile_input(prompt=""):
        if prompt and str(prompt).strip() != ">":
            mobile_print(prompt)
        build_controls(str(prompt))
        return input_queue.get()

    builtins.print = mobile_print
    builtins.input = mobile_input

    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=8,
                controls=[
                    ft.Container(
                        content=ft.Text("S&I FIGHT 2.3 — FULL EDITION", size=18, weight="bold", color="#FFC107"),
                        padding=4,
                    ),
                    hero_banner,
                    ft.Container(
                        content=log_view,
                        expand=True,
                        bgcolor="#1A1D24",
                        border_radius=10,
                        padding=10,
                    ),
                    ft.Container(
                        content=controls_area,
                        bgcolor="#161920",
                        border_radius=10,
                        padding=10,
                    ),
                ],
            ),
        )
    )
    page.update()

    def run_full_game():
        try:
            if hasattr(engine, "main"):
                engine.main()
            elif hasattr(engine, "game_loop"):
                engine.game_loop()
            else:
                mobile_print("Ошибка: не найдена стартовая функция main() в engine.py")
        except Exception as exc:
            mobile_print(f"Игровое событие завершено: {exc}")

    threading.Thread(target=run_full_game, daemon=True).start()

ft.run(main, assets_dir="assets")
