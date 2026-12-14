import flet as ft
import engine  # Подключаем ваш готовый файл!

def main(page: ft.Page):
    page.title = "S&I Fight 2.3 Mobile"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 15
    page.scroll = ft.ScrollMode.AUTO

    manager = engine.AccountManager()
    state = {
        "account_name": "Безликий аккаунт",
        "account": manager.guest()[1],
        "player": None,
        "enemy": None,
        "match": None,
    }

    log_box = ft.Column(spacing=4)

    def add_log(text: str):
        log_box.controls.append(ft.Text(text, size=14))
        if len(log_box.controls) > 12:
            log_box.controls.pop(0)

    # Перехватываем стандартный print из вашего engine.py, чтобы он выводился на экран телефона
    import builtins
    original_print = builtins.print
    def mobile_print(*args, **kwargs):
        msg = " ".join(str(a) for a in args)
        original_print(*args, **kwargs)
        if msg.strip():
            add_log(msg)
    builtins.print = mobile_print

    def show_login():
        page.clean()
        login_input = ft.TextField(label="Логин (или пусто для Гостя)")
        pass_input = ft.TextField(label="Пароль", password=True)

        def on_login(e):
            name = login_input.value.strip()
            if not name:
                state["account_name"], state["account"] = manager.guest()
                show_menu()
                return
            acc = manager.authenticate(name, pass_input.value)
            if acc:
                state["account_name"], state["account"] = name, acc
                show_menu()
            else:
                page.snack_bar = ft.SnackBar(ft.Text("Неверный логин или пароль"))
                page.snack_bar.open = True
                page.update()

        page.add(
            ft.Text("S&I Fight 2.3 Mobile", size=28, weight=ft.FontWeight.BOLD),
            login_input,
            pass_input,
            ft.ElevatedButton("Войти / Играть гостем", on_click=on_login, width=300, height=50),
        )

    def show_menu():
        page.clean()
        acc = state["account"]
        chars = acc.get("characters", ["Чокобой"])
        char_dropdown = ft.Dropdown(
            label="Выберите бойца",
            value=chars[0],
            options=[ft.dropdown.Option(c) for c in chars],
        )

        def start_quick_battle(e):
            c_name = char_dropdown.value
            meta = engine.CHARACTER_DATA.get(c_name, {"max_hp": 100, "injured_max": 4})
            state["player"] = engine.Player(
                state["account_name"], acc, c_name, armor=1,
                max_hp=meta["max_hp"], hp=meta["max_hp"], injured_max=meta["injured_max"]
            )
            state["enemy"] = engine.create_enemy("Ракетчик")
            state["match"] = engine.MatchState("Город", "Малый", 350, 7, 4, 4)
            state["match"].shared_mana = 30
            state["match"].current_enemies = [state["enemy"]]
            log_box.controls.clear()
            add_log(f"Бой начался! Противник: {state['enemy'].name}")
            show_battle()

        page.add(
            ft.Text(f"Привет, {state['account_name']}!", size=22, weight=ft.FontWeight.BOLD),
            ft.Text(f"Баланс: {acc.get('sip', 0)} SIP", size=18, color=ft.Colors.AMBER),
            char_dropdown,
            ft.ElevatedButton("В бой (Быстрая схватка)", on_click=start_quick_battle, width=300, height=55),
            ft.OutlinedButton("Выйти из аккаунта", on_click=lambda _: show_login(), width=300),
        )

    def show_battle():
        page.clean()
        p = state["player"]
        en = state["enemy"]
        m = state["match"]

        def use_skill(skill_code: str):
            if p.dead or not en.alive:
                return
            # Используем ваши точные формулы урона из engine.py
            if skill_code == "A":
                engine.damage_enemy(en, engine._generic_damage_bonus(p, 17), p, m)
            elif skill_code == "B" and engine.spend_mana(m, 10):
                engine.damage_enemy(en, engine._generic_damage_bonus(p, 25), p, m)
            elif skill_code == "C" and engine.spend_mana(m, 20):
                engine.damage_enemy(en, engine._generic_damage_bonus(p, 30), p, m)
            else:
                page.update()
                return

            # Ответный ход врага
            if en.alive:
                m.shared_mana += 10
                engine.enemy_attack(en, [p], m, 1)
            else:
                add_log("ПОБЕДА! Враг повержен.")

            show_battle()

        abilities = engine.ability_cost_and_help(p)
        skill_buttons = [
            ft.ElevatedButton(
                text=f"{code}: {desc}",
                on_click=lambda _, c=code: use_skill(c),
                width=350,
            )
            for code, desc in abilities[:4]
        ]

        page.add(
            ft.Container(
                content=ft.Column([
                    ft.Text(f"ВРАГ: {en.name}", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_400),
                    ft.ProgressBar(value=max(0, en.hp) / en.max_hp, color=ft.Colors.RED),
                    ft.Text(f"HP: {max(0, en.hp)} / {en.max_hp}"),
                ]),
                padding=10, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST, border_radius=10
            ),
            ft.Container(
                content=ft.Column([
                    ft.Text(f"БОЕЦ: {p.character} (Армор {p.armor})", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_400),
                    ft.ProgressBar(value=max(0, p.hp) / p.max_hp, color=ft.Colors.GREEN),
                    ft.Text(f"HP: {p.hp} / {p.max_hp}  |  Мана команды: {m.shared_mana}"),
                ]),
                padding=10, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST, border_radius=10
            ),
            ft.Column(skill_buttons, spacing=8),
            ft.Container(content=log_box, padding=10, bgcolor=ft.Colors.BLACK45, border_radius=8),
            ft.OutlinedButton("В главное меню", on_click=lambda _: show_menu()),
        )

    show_login()

ft.app(target=main)
