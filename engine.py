#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S&I Fight 2.3 Mobile version (python edition) — локальный текстовый прототип.

Запуск: python s_i_fight.py
Зависимости: только стандартная библиотека Python.

Аккаунты и постоянный прогресс хранятся в accounts.json рядом с программой.
Неизвестные/неполные правила отмечены в README.md и комментариями TODO.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import secrets
import select
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Any, Optional


BASE_DIR = Path(__file__).resolve().parent
ACCOUNTS_FILE = BASE_DIR / "accounts.json"
QUICK_LOGIN_FILE = BASE_DIR / "quick_login.json"  # Локально на этом устройстве; не часть аккаунта.
SHOP_STATE_FILE = BASE_DIR / "shop_state.json"
REPORTS_DIR = BASE_DIR / "reports"

# Supabase client configuration. The publishable key is intended for client apps;
# never put a service_role/secret key in this file.
SUPABASE_URL = "https://rhkzkjrsracufxhkepmf.supabase.co"
SUPABASE_PUBLISHABLE_KEY = "sb_publishable_QGf5fViNapamcyMw9zeV5w_8bL5nZMr"

# Награды за классический маршрут. 100 копесипов трактуются как награда
# за обнаруженную развилку; это последнее согласованное прочтение переписки.
COPESIPS_PER_FORK = 100
COPESIPS_PER_SMALL_ENEMY = 20
COPESIPS_PER_MEDIUM_ENEMY = 50
COPESIPS_PER_BOSS = 250
ARMOR_COSTS = {1: 150, 2: 300, 3: 500, 4: 800, 5: 1200, 6: 1500}
MISS_CHANCE = 0.05
CRITICAL_CHANCE = 0.15
CRITICAL_MULTIPLIER = 1.25
ARMOR_MAX_LEVELS = {"Ромчег": 6, "Стасян": 5, "Чокобой": 5, "Мерон": 6, "Шкипер": 5, "Тимоха": 5}
ROUTE_SIP_REWARDS = {"Малый": 3, "Средний": 5}
ROUTE_SPECIAL_REWARD = "особая награда прямиком от рефери"


def route_difficulty_key(difficulty: str) -> str:
    """Нормализует название маршрута для наград (с суффиксом или без)."""
    return difficulty.strip().removesuffix(" маршрут").strip().capitalize()


def route_sip_reward(difficulty: str) -> int:
    return ROUTE_SIP_REWARDS.get(route_difficulty_key(difficulty), 0)


def route_reward_text(difficulty: str) -> str:
    key = route_difficulty_key(difficulty)
    if key == "Большой":
        return ROUTE_SPECIAL_REWARD
    if key in ROUTE_SIP_REWARDS:
        return f"{ROUTE_SIP_REWARDS[key]} SIP"
    return "награда за маршрут"
HEALING_ITEMS = {
    "Блин": {"type": "hp", "amount": 20, "price": 2},
    "Пельмени": {"type": "hp", "amount": 35, "price": 4},
    "Малая аптечка": {"type": "hp", "amount": 50, "price": 6},
    "Большая аптечка": {"type": "hp", "amount": 80, "price": 9},
    "Клярка": {"type": "mana", "amount": 20, "price": 3},
    "Энергетик": {"type": "mana", "amount": 40, "price": 5},
    "Кристалл маны": {"type": "mana", "amount": 70, "price": 8},
    "Яйцо": {"type": "hp", "amount": 7, "price": 0},
}

# Равновероятный пул из восьми находок в Зомби-режиме (целые проценты).
ZOMBIE_LOOT_WEIGHTS = {
    "Блин": 13, "Пельмени": 12, "Малая аптечка": 13, "Большая аптечка": 12,
    "Клярка": 13, "Энергетик": 12, "Кристалл маны": 12, "МакГаффин": 13,
}

def choose_zombie_loot() -> str:
    return random.choices(list(ZOMBIE_LOOT_WEIGHTS), weights=list(ZOMBIE_LOOT_WEIGHTS.values()), k=1)[0]

CHARACTER_DATA: dict[str, dict[str, Any]] = {
    "Стасян": {"max_hp": 100, "injured_max": 4},
    "Шкипер": {"max_hp": 100, "injured_max": 4},
    "Чокобой": {"max_hp": 100, "injured_max": 4},
    "Ромчег": {"max_hp": 80, "injured_max": 3},
    "Тимоха": {"max_hp": 80, "injured_max": 3},
    "Мерон": {"max_hp": 100, "injured_max": 4},
}

CHARACTER_ALIASES = {
    "роман": "Ромчег",
    "ромчег": "Ромчег",
    "левас": "Чокобой",
    "чокобой": "Чокобой",
    "мирон": "Мерон",
    "мерон": "Мерон",
}

ALL_CHARACTERS = list(CHARACTER_DATA)

ROUTES: dict[str, dict[str, list[tuple[int, int]]]] = {
    "Город": {
        "Малый": [(350, 4), (400, 5), (450, 6)],
        "Средний": [(500, 7), (600, 9), (700, 10)],
        "Большой": [(1000, 12), (1350, 15), (1500, 20)],
    },
    "Поле": {
        "Малый": [(350, 4), (400, 5), (450, 6)],
        "Средний": [(500, 7), (600, 9), (700, 10)],
        "Большой": [(1000, 12), (1350, 15), (1500, 20)],
    },
    "Пустошь": {
        "Малый": [(350, 4), (400, 5), (450, 6)],
        "Средний": [(500, 7), (600, 9), (700, 10)],
        "Большой": [(1000, 12), (1350, 15), (1500, 20)],
    },
}

UNIQUE_ARTIFACTS = {
    "Город": "Красная гарнитура",
    "Поле": "Золотой слиток",
    "Пустошь": "Красная клетка",
}

# Для строк таблиц хранилища используется именно формулировка из ТЗ.
STORAGE_TABLE = [
    ("10 SIP", 5),
    ("5 SIP", 5),
    ("500 копесипов", 5),
    ("Ничего", 5),
    ("Реактор", 10),
    ("Золотой слиток", 5),
    ("Засада", 20),
    ("2 SIP", 15),
    ("МакГаффин", 10),
    ("Набор расходников", 15),
    ("Закрытие в сейфе", 5),
]

AMBUSH_PACKS = [
    ["Куб", "Куб", "Красный ассасин"],
    ["Супер Куб", "Зелёный ассасин"],
    ["Каменный Паладин", "ТНТино"],
    ["Каменный Паладин", "Блок"],
    ["Красный ассасин", "Зелёный ассасин"],
    ["Красный ассасин", "Куб"],
    ["Каменный голем", "Куб"],
    ["Куб", "Куб", "Супер Куб"],
    ["Каменный Паладин", "Каменный Паладин"],
    ["Супер Куб", "Супер Куб"],
]

ENEMY_DATA: dict[str, dict[str, Any]] = {
    "Блок": {"hp": 20, "kind": "small", "attack": 0, "boss": False},
    "Куб": {"hp": 20, "kind": "small", "attack": 0, "boss": False},  # характеристики атаки не переданы
    "Супер Куб": {"hp": 20, "kind": "small", "attack": 10, "boss": False},
    "Зелёный ассасин": {"hp": 25, "kind": "small", "attack": 10, "boss": False},
    "Красный ассасин": {"hp": 30, "kind": "small", "attack": 10, "boss": False},
    "Зелёный призрак": {"hp": 30, "kind": "small", "attack": 10, "boss": False},
    "ТНТино": {"hp": 30, "kind": "small", "attack": 15, "boss": False},
    "Каменный Паладин": {"hp": 50, "kind": "medium", "attack": 12, "boss": False},
    "Каменный голем": {"hp": 50, "kind": "medium", "attack": 20, "boss": False},
    "Ракетчик": {"hp": 100, "kind": "boss", "attack": 20, "boss": True},
    "Нуар": {"hp": 50, "kind": "boss", "attack": 0, "boss": True},
    "Теневой Страж": {"hp": 60, "kind": "medium", "attack": 20, "boss": False},
    "Теневой Ассасин": {"hp": 30, "kind": "small", "attack": 10, "boss": False},
    "Теневой Голем": {"hp": 150, "kind": "boss", "attack": 35, "boss": True},
    "Чёрный Пиксель": {"hp": 20, "kind": "small", "attack": 8, "boss": False},
    "Теневой Шнырь": {"hp": 25, "kind": "small", "attack": 10, "boss": False},
    "Меха-Уничтожитель": {"hp": 100, "kind": "boss", "attack": 20, "boss": True},
    "Страж хранилища": {"hp": 50, "kind": "medium", "attack": 15, "boss": False},
    "Снеговик": {"hp": 35, "kind": "small", "attack": 10, "boss": False},
    "Снежный Ассасин": {"hp": 25, "kind": "small", "attack": 15, "boss": False},
    "Снегассасин": {"hp": 30, "kind": "small", "attack": 15, "boss": False},
    "Новогодний ТНТино": {"hp": 35, "kind": "small", "attack": 12, "boss": False},
    "Обледеневший Злой Компьютер": {"hp": 45, "kind": "medium", "attack": 12, "boss": False},
    "Новогодний Нуар": {"hp": 55, "kind": "medium", "attack": 18, "boss": False},
    "Новогодний Каменный Паладин": {"hp": 55, "kind": "medium", "attack": 16, "boss": False},
    "Новогодний Каменный Гиг": {"hp": 55, "kind": "medium", "attack": 35, "boss": False},
    "Пьяный Санта-Роман": {"hp": 140, "kind": "boss", "attack": 18, "boss": True},
    "Элитный Красный Ассасин": {"hp": 40, "kind": "small", "attack": 17, "boss": False},
    "Элитный Каменный Паладин": {"hp": 80, "kind": "medium", "attack": 15, "boss": False},
    "Элитный Нуар": {"hp": 70, "kind": "medium", "attack": 16, "boss": False},
    "Элитный Злой Компьютер": {"hp": 40, "kind": "small", "attack": 0, "boss": False},
    "Элитный ТНТ-ино": {"hp": 50, "kind": "small", "attack": 25, "boss": False},
}


# Отдельные противники самостоятельного режима «Зомби».
ZOMBIE_ENEMIES = {
    "Зомби Красный Ассасин": (35, "small", 0),
    "Зомби Зелёный Ассасин": (30, "small", 0),
    "Зомби Мутант Зелёный Ассасин": (45, "small", 0),
    "Зомби Братья": (55, "small", 0),
    "Заражённые Братья": (55, "small", 0),
    "Зомби Злой Комп": (30, "small", 0),
    "Зомби ТНТино": (35, "medium", 0),
    "Мутант Зомби ТНТино": (55, "medium", 0),
    "Зомби Каменный Паладин": (60, "medium", 0),
    "Зомби Ракетчик": (110, "boss", 0),
    "Зомби Нуар": (120, "boss", 0),
}
for _zname, (_zhp, _zkind, _zattack) in ZOMBIE_ENEMIES.items():
    ENEMY_DATA[_zname] = {"hp": _zhp, "kind": "story", "attack": _zattack, "boss": _zkind == "boss"}

ZOMBIE_WAVES = [
    ["Зомби Зелёный Ассасин", "Зомби Зелёный Ассасин", "Зомби Красный Ассасин"],
    ["Зомби ТНТино", "Зомби ТНТино", "Зомби Зелёный Ассасин"],
    ["Зомби Каменный Паладин", "Зомби Злой Комп", "Зомби Красный Ассасин"],
    ["Зомби Мутант Зелёный Ассасин", "Зомби Братья"],
    ["Зомби Ракетчик", "Зомби ТНТино", "Зомби Злой Комп"],
    ["Зомби Каменный Паладин", "Зомби Каменный Паладин", "Мутант Зомби ТНТино"],
    ["Зомби Братья", "Зомби Мутант Зелёный Ассасин", "Зомби Красный Ассасин", "Зомби Красный Ассасин"],
    ["Зомби Нуар", "Зомби Злой Комп"],
    ["Мутант Зомби ТНТино", "Мутант Зомби ТНТино", "Зомби Братья", "Зомби Злой Комп"],
    ["Зомби Нуар", "Зомби Ракетчик", "Мутант Зомби ТНТино"],
]


class UserQuit(Exception):
    """Внутреннее штатное завершение текущего сценария."""


class ActionCancelled(Exception):
    """Игрок отменил выбор цели и хочет вернуться к выбору действия."""


def pause() -> None:
    try:
        input("\nНажмите Enter, чтобы продолжить...")
    except (EOFError, KeyboardInterrupt):
        raise UserQuit


def ask(prompt: str = "> ") -> str:
    while True:
        try:
            value = input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            raise UserQuit
        # В зомби-сюжетных актах аптечки доступны по Х/H из любого обычного ввода.
        if value.upper() in {"Х", "H"} and _ZSTORY_SESSION is not None:
            _zstory_open_medkit_menu()
            continue
        # В Акте 2 армор можно открыть из любой точки сюжета клавишей А.
        act2_session = globals().get("_ZSTORY_ACT2_SESSION")
        if value.upper() == "А" and act2_session is not None and not act2_session.get("in_armor_menu", False):
            act2_session["in_armor_menu"] = True
            try:
                _zstory_act2_armor_menu(act2_session["player"], act2_session["levas"], act2_session["state"])
            finally:
                act2_session["in_armor_menu"] = False
            continue
        return value


def ask_menu(prompt: str, valid: set[str]) -> str:
    # В Акте 2 напоминаем об арморе прямо в каждом обычном меню.
    # Если А уже является допустимым вариантом текущего меню, подсказку не дублируем.
    act2_session = globals().get("_ZSTORY_ACT2_SESSION")
    if act2_session is not None and "А" not in {item.upper() for item in valid}:
        prompt = prompt.rstrip() + " | А — прокачать армор: "
    while True:
        value = ask(prompt).upper()
        if value in valid:
            return value
        print("Не понял выбор. Введите один из указанных вариантов.")


def safe_int(value: str, low: int, high: int) -> Optional[int]:
    try:
        number = int(value)
    except ValueError:
        return None
    return number if low <= number <= high else None


def normalize_character(name: str) -> str:
    return CHARACTER_ALIASES.get(name.strip().casefold(), name.strip())


def default_accounts() -> dict[str, dict[str, Any]]:
    # Новые установки начинают с пустого списка аккаунтов.
    return {}


def _merge_account(existing: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    """Добавляет новые поля аккаунта, не меняя существующие сохранения."""
    merged = copy.deepcopy(existing)
    for key, value in defaults.items():
        if key not in merged:
            merged[key] = copy.deepcopy(value)
    old_characters = merged.get("characters", [])
    if isinstance(old_characters, dict):
        merged["characters"] = list(old_characters)
    elif not isinstance(old_characters, list):
        merged["characters"] = []
    merged.pop("копесипы", None)
    merged.setdefault("inventory", [])
    merged.setdefault("consumables", {})
    if not isinstance(merged.get("consumables"), dict):
        merged["consumables"] = {}
    merged.setdefault("skins", [])
    merged.setdefault("equipped_skins", {})
    merged.setdefault("titles", [])
    merged.setdefault("favorite_title", None)
    merged.setdefault("si_pass_paid", False)
    merged.setdefault("si_pass_progress", 0)
    merged.setdefault("si_pass_pending_bonus_sip", 0)
    merged.setdefault("si_pass_claimed", [])
    merged.setdefault("si_pass_paid_claimed", [])
    merged.setdefault("feduk_pass_owned", False)
    merged.setdefault("feduk_pass_progress", 0)
    merged.setdefault("feduk_pass_claimed", [])
    merged.setdefault("daily_reward_claimed", [])
    merged.setdefault("upgrade_fragments", 0)
    merged.setdefault("skipper_armor_unlocked", False)  # отдельный способ разблокировки Шкипера: награда 23-го дня
    merged.setdefault("armor_unlocked_characters", [])
    if not isinstance(merged.get("armor_unlocked_characters"), list):
        merged["armor_unlocked_characters"] = []
    # Preserve legitimate unlocks from earlier personal-quest completions.
    for _char in ALL_CHARACTERS:
        if f"personal:{_char}" in merged.get("armor_quests_claimed", []):
            if _char not in merged["armor_unlocked_characters"]:
                merged["armor_unlocked_characters"].append(_char)
    merged.setdefault("feduk_pass_auto_awarded", [])
    for list_key in ("titles", "si_pass_claimed", "si_pass_paid_claimed", "feduk_pass_claimed", "feduk_pass_auto_awarded", "daily_reward_claimed"):
        if not isinstance(merged.get(list_key), list):
            merged[list_key] = []
    if isinstance(merged["inventory"], list):
        merged["inventory"] = [
            item for item in merged["inventory"]
            if not (isinstance(item, str) and item.strip().casefold() in {"копесипы", "копесип", "copesips"})
            and not (isinstance(item, dict) and str(item.get("name", "")).strip().casefold() in {"копесипы", "копесип", "copesips"})
        ]
    merged.setdefault("progress", {"classic_acts": 0, "zombie_acts": 0})
    merged["progress"].setdefault("classic_acts", 0)
    merged["progress"].setdefault("zombie_acts", 0)
    merged.setdefault("classic_act_rewards", [])
    merged.setdefault("sip", 0)
    merged.setdefault("completions", {"classic": 0, "zombie": 0, "new_year": 0})
    for mode in ("classic", "zombie", "new_year", "armor"):
        merged["completions"].setdefault(mode, 0)
    return merged


def load_accounts(path: Path = ACCOUNTS_FILE) -> dict[str, dict[str, Any]]:
    if not path.exists():
        accounts: dict[str, dict[str, Any]] = {}
        save_accounts(accounts, path)
        return accounts
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("корневой элемент JSON должен быть объектом")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        backup = path.with_suffix(path.suffix + ".broken")
        try:
            path.replace(backup)
        except OSError:
            pass
        print(f"ВНИМАНИЕ: файл аккаунтов повреждён ({exc}). Создан новый файл.")
        accounts = {}
        save_accounts(accounts, path)
        return accounts

    template = {
        "password": None, "characters": [], "sip": 0, "inventory": [], "consumables": {}, "skins": [], "equipped_skins": {},
        "progress": {"classic_acts": 0, "zombie_acts": 0},
        "classic_act_rewards": [],
        "completions": {"classic": 0, "zombie": 0, "new_year": 0},
        "stats": {"endless_max_branches": 0},
        "titles": [], "favorite_title": None, "si_pass_paid": False,
        "si_pass_progress": 0, "si_pass_pending_bonus_sip": 0, "si_pass_claimed": [], "si_pass_paid_claimed": [],
        "feduk_pass_owned": False, "feduk_pass_progress": 0,
        "feduk_pass_claimed": [], "feduk_pass_auto_awarded": [], "daily_reward_claimed": [],
        "upgrade_fragments": 0, "skipper_armor_unlocked": False, "armor_unlocked_characters": [],
    }
    for account_name, account_data in list(raw.items()):
        if not isinstance(account_data, dict):
            del raw[account_name]
            continue
        raw[account_name] = _merge_account(account_data, template)
        if account_name.casefold() == "fedukanalniycherv":
            titles = raw[account_name].setdefault("titles", [])
            for title in ("Брат", "Брат брата", "Брат всех братьев"):
                if title not in titles:
                    titles.append(title)
        # Шкипер приобрёл этот скин до появления магазина; переносим покупку в новую коллекцию один раз.
        if account_name.casefold() == "шкипер":
            owned_skins = raw[account_name].setdefault("skins", [])
            if "Ebani Ромчег" not in owned_skins:
                owned_skins.append("Ebani Ромчег")
        # Сохраняем совместимость с прежней выдачей награды за Акт 1.
        if account_name in {"Шкипер", "FedukAnalniyCherv"}:
            account_progress = raw[account_name].setdefault("progress", {})
            if int(account_progress.get("classic_acts", 0)) >= 1:
                claimed = raw[account_name].setdefault("classic_act_rewards", [])
                if 1 not in claimed:
                    claimed.append(1)
    save_accounts(raw, path)
    return raw


def save_accounts(accounts: dict[str, dict[str, Any]], path: Path = ACCOUNTS_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(path)


def record_endless_max_branches(players: list["Player"], manager: "AccountManager", branches: int) -> None:
    """Сохраняет личный рекорд развилок Endless, а не число прохождений."""
    seen: set[int] = set()
    for player in players:
        account = player.account
        marker = id(account)
        if marker in seen:
            continue
        seen.add(marker)
        stats = account.setdefault("stats", {})
        stats["endless_max_branches"] = max(int(stats.get("endless_max_branches", 0)), int(branches))
    manager.save()


@dataclass
class Player:
    account_name: str
    account: dict[str, Any]
    character: str
    armor: int
    max_hp: int
    hp: int
    injured_max: int
    skin: Optional[str] = None
    mana_shield: int = 0
    intoxication: int = 0
    eggs: int = 0
    forum_gauge: int = 0
    next_attack_double: bool = False
    cap_used: bool = False
    levass_ultimate_used: bool = False
    roman_second_life_used: bool = False
    timoha_charge_ready: bool = False
    lagged: bool = False
    dead: bool = False
    bleed_next: int = 0
    burn_next: int = 0
    copesips: int = 0
    copesips_earned: int = 0
    copesips_spent: int = 0
    infection: int = 0

    @property
    def injured(self) -> int:
        lost = max(0, self.max_hp - self.hp)
        return min(self.injured_max, lost // 20)

    @property
    def last_injured(self) -> bool:
        return self.injured >= self.injured_max

    def display_name(self) -> str:
        base = self.skin or self.character
        title = self.account.get("favorite_title")
        if title and not getattr(self, "suppress_favorite_title", False):
            return f"{base} ({title})"
        return base

    def display_account_name(self) -> str:
        title = self.account.get("favorite_title")
        if title and not getattr(self, "suppress_favorite_title", False):
            return f"{self.account_name} ({title})"
        return self.account_name

    def heal(self, amount: int) -> int:
        if self.dead:
            return 0
        before = self.hp
        self.hp = min(self.max_hp, self.hp + max(0, amount))
        return self.hp - before


@dataclass
class Enemy:
    name: str
    hp: int
    max_hp: int
    kind: str
    attack: int
    boss: bool = False
    shield: int = 0
    frozen: int = 0
    stunned: int = 0
    marked: bool = False
    weakened: bool = False
    bleed_next: int = 0
    burn_next: int = 0
    turns_alive: int = 0
    alive: bool = True
    storage_guardian: bool = False
    cooling_charges: int = 0
    shadow_clone: bool = False
    shadow_real: bool = False
    summoned_round: Optional[int] = None


@dataclass
class Checkpoint:
    number: int
    distance: int
    trails: list[str]
    chosen: str
    events: dict[str, str] = field(default_factory=dict)
    event_names: dict[str, str] = field(default_factory=dict)


@dataclass
class MatchState:
    location: str
    difficulty: str
    route_length: int
    total_turns: int
    total_branches: int
    remaining_branches: int
    distance: int = 0
    turns_done: int = 0
    branch_count: int = 0
    checkpoints: list[Checkpoint] = field(default_factory=list)
    shared_mana: int = 0
    temp_inventory: list[dict[str, Any]] = field(default_factory=list)
    pending_sip: int = 0
    earned_items: list[str] = field(default_factory=list)
    failed: bool = False
    completed: bool = False
    route_reward_awarded: bool = False
    chase_seconds_left: int = 0
    locked_storage_found: bool = False
    key_in_stock_checked: bool = False
    key_in_stock: bool = False
    reactors_found: int = 0
    seen_events: dict[str, int] = field(default_factory=dict)


class AccountManager:
    def __init__(self, path: Path = ACCOUNTS_FILE):
        self.path = path
        self.accounts = load_accounts(path)
        self.guest_mode = False
        self.quick_login_path = QUICK_LOGIN_FILE
        self.cloud_client = None
        self.cloud_user_id: Optional[str] = None
        self.cloud_email: Optional[str] = None
        self.cloud_username: Optional[str] = None
        self._init_cloud()

    def _init_cloud(self) -> None:
        """Подключает Supabase; локальный режим остаётся доступен при отсутствии пакета/сети."""
        try:
            from supabase import create_client
            self.cloud_client = create_client(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY)
        except Exception as exc:
            self.cloud_client = None
            print(f"Облачное хранилище недоступно: {exc}")

    def _cloud_ready(self) -> bool:
        if self.cloud_client is None:
            print("Supabase не подключён. Проверьте пакет supabase и интернет-соединение.")
            return False
        return True

    @staticmethod
    def _cloud_safe_data(account: dict[str, Any]) -> dict[str, Any]:
        data = copy.deepcopy(account)
        # Пароль игры и служебные поля устройства никогда не отправляются в game_data.
        for key in ("password", "_cloud_email", "_guest"):
            data.pop(key, None)
        return data

    def _cloud_save(self, account_name: str, account: dict[str, Any]) -> bool:
        if not self.cloud_client or not self.cloud_user_id or self.guest_mode:
            return True
        try:
            payload = {
                "id": self.cloud_user_id,
                "username": account_name,
                "game_data": self._cloud_safe_data(account),
            }
            self.cloud_client.table("game_profiles").upsert(payload).execute()
            return True
        except Exception as exc:
            print(f"ВНИМАНИЕ: локальное сохранение выполнено, но синхронизация с облаком не удалась: {exc}")
            return False

    def _restore_cloud_session(self, account_name: str, account: dict[str, Any], password: str) -> None:
        email = account.get("_cloud_email")
        if not email or not self.cloud_client:
            return
        try:
            auth = self.cloud_client.auth.sign_in_with_password({"email": email, "password": password})
            self.cloud_user_id = auth.user.id
            self.cloud_email = email
            self.cloud_username = account_name
            if account.get("_cloud_pending_cloud"):
                if self._cloud_save(account_name, account):
                    account.pop("_cloud_pending_cloud", None)
                    save_accounts(self.accounts, self.path)
                    print("Ожидавший профиль успешно перенесён в облако.")
            else:
                print("Облачная синхронизация подключена.")
        except Exception as exc:
            print(f"Локальный вход выполнен, но облачная синхронизация не подключилась: {exc}")

    def _cloud_login(self, email: str, password: str) -> Optional[tuple[str, dict[str, Any]]]:
        if not self._cloud_ready():
            return None
        try:
            auth = self.cloud_client.auth.sign_in_with_password({"email": email, "password": password})
            user_id = auth.user.id
            result = (self.cloud_client.table("game_profiles").select("*").eq("id", user_id).execute())
            if not result.data:
                # Если подтверждение email было включено при привязке, локальные
                # данные остаются на устройстве до первого подтверждённого входа.
                pending_name = next((n for n, a in self.accounts.items() if a.get("_cloud_email", "").casefold() == email.casefold()), None)
                if pending_name is None:
                    print("Для этого облачного аккаунта ещё нет игрового профиля. Сначала привяжите локальный аккаунт.")
                    return None
                name = pending_name
                account = self.accounts[name]
                self.cloud_user_id = user_id
                self.cloud_email = email
                self.cloud_username = name
                account.pop("_cloud_pending_cloud", None)
                self._cloud_save(name, account)
                save_accounts(self.accounts, self.path)
                print(f"Локальный прогресс «{name}» перенесён в облако после подтверждения email.")
                return name, account
            row = result.data[0]
            name = row.get("username") or email.split("@", 1)[0]
            account = _merge_account(row.get("game_data") or {}, {"password": None, "characters": ["Чокобой"], "sip": 0, "inventory": [], "consumables": {}, "skins": [], "equipped_skins": {}, "progress": {"classic_acts": 0, "zombie_acts": 0}, "classic_act_rewards": [], "completions": {"classic": 0, "zombie": 0, "new_year": 0}, "stats": {"endless_max_branches": 0}})
            account["_cloud_email"] = email
            account["password"] = password  # только локальный кэш; _cloud_safe_data исключает это поле
            self.accounts[name] = account
            self.cloud_user_id = user_id
            self.cloud_email = email
            self.cloud_username = name
            self.guest_mode = False
            save_accounts(self.accounts, self.path)
            print(f"Облачный вход выполнен. Профиль «{name}» загружен.")
            return name, account
        except Exception as exc:
            print(f"Не удалось войти в облачный аккаунт: {exc}")
            return None

    def link_cloud_account(self, account_name: str, account: dict[str, Any]) -> bool:
        """Привязывает существующее локальное сохранение к новому Supabase Auth аккаунту."""
        if account.get("_guest"):
            print("Гостевой профиль нельзя привязать к облаку.")
            return False
        if not self._cloud_ready():
            return False
        email = ask("Email для облачного аккаунта: ").strip()
        # Используем уже проверенный пароль локального аккаунта: так после
        # перезапуска можно восстановить Supabase-сессию без хранения второго пароля.
        password = account.get("password") or ""
        if len(password) < 6:
            print("Пароль локального аккаунта короче 6 символов. Сначала смените его (Supabase требует минимум 6).")
            return False
        try:
            auth = self.cloud_client.auth.sign_up({"email": email, "password": password, "options": {"data": {"username": account_name}}})
            if not auth.user or not auth.session:
                account["_cloud_email"] = email
                account["_cloud_pending_cloud"] = True
                self.save()
                print("Регистрация принята, но Supabase ждёт подтверждения email. Подтвердите адрес, затем выйдите и войдите по email и этому же паролю — локальный прогресс перенесётся автоматически.")
                return False
            self.cloud_user_id = auth.user.id
            self.cloud_email = email
            self.cloud_username = account_name
            account["_cloud_email"] = email
            ok = self._cloud_save(account_name, account)
            if ok:
                self.save()
                print(f"Локальный прогресс «{account_name}» привязан к облаку.")
                return True
            return False
        except Exception as exc:
            print(f"Не удалось привязать облачный аккаунт: {exc}")
            return False

    def _load_quick_login(self) -> Optional[dict[str, str]]:
        try:
            data = json.loads(self.quick_login_path.read_text(encoding="utf-8"))
            if all(isinstance(data.get(key), str) for key in ("account_name", "salt", "code_hash")):
                return data
        except (OSError, json.JSONDecodeError, AttributeError):
            pass
        return None

    @staticmethod
    def _quick_code_hash(code: str, salt_hex: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), bytes.fromhex(salt_hex), 150_000).hex()

    def quick_login_enabled(self) -> bool:
        return self._load_quick_login() is not None

    def configure_quick_login(self, account_name: str, account: dict[str, Any]) -> None:
        if account.get("_guest") or not account.get("password"):
            print("Для гостевого аккаунта быстрый вход недоступен.")
            return
        existing = self._load_quick_login()
        if existing is not None:
            confirm = ask_menu("Быстрый вход уже настроен. Отключить его?\n1. Да\n2. Нет\n> ", {"1", "2"})
            if confirm == "1":
                try:
                    self.quick_login_path.unlink(missing_ok=True)
                except OSError as exc:
                    print(f"Не удалось отключить быстрый вход: {exc}")
                    return
                print("Быстрый вход отключён на этом устройстве.")
            return

        print("\n========== НАСТРОЙКА БЫСТРОГО ВХОДА ==========")
        print("Повторно введите логин и пароль. На проверку отводится менее 30 секунд.")
        started = time.monotonic()
        entered_name = ask("Логин: ").strip()
        entered_password = ask("Пароль: ")
        repeated_password = ask("Повторите пароль: ")
        elapsed = time.monotonic() - started
        if elapsed >= 30:
            print("Время вышло. Настройка быстрого входа отменена.")
            return
        if entered_name != account_name or entered_password != account.get("password") or repeated_password != account.get("password"):
            print("Проверка не пройдена. Быстрый вход не настроен.")
            return

        print("Проверка пройдена. Придумайте код быстрого входа (любая непустая комбинация символов).")
        while True:
            code = ask("Новый код: ")
            if not code:
                print("Код не может быть пустым.")
                continue
            repeated_code = ask("Повторите код: ")
            if code != repeated_code:
                print("Коды не совпадают. Попробуйте ещё раз.")
                continue
            break
        salt = secrets.token_hex(16)
        payload = {
            "account_name": account_name,
            "salt": salt,
            "code_hash": self._quick_code_hash(code, salt),
        }
        try:
            self.quick_login_path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self.quick_login_path.with_suffix(self.quick_login_path.suffix + ".tmp")
            temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                temp_path.chmod(0o600)
            except OSError:
                pass
            temp_path.replace(self.quick_login_path)
            try:
                self.quick_login_path.chmod(0o600)
            except OSError:
                pass
        except OSError as exc:
            print(f"Не удалось сохранить быстрый вход на устройстве: {exc}")
            return
        print("Быстрый вход настроен! Код хранится локально на этом устройстве в виде хеша.")

    def _try_quick_login(self) -> Optional[tuple[str, dict[str, Any]]]:
        config = self._load_quick_login()
        if config is None:
            return None
        account_name = config["account_name"]
        account = self.accounts.get(account_name)
        if account is None:
            print("Аккаунт быстрого входа не найден. Используйте обычный вход.")
            return None
        code = ask("Код быстрого входа (Enter — обычный вход): ")
        if not code:
            return None
        try:
            actual = self._quick_code_hash(code, config["salt"])
        except (ValueError, TypeError):
            actual = ""
        if secrets.compare_digest(actual, config["code_hash"]):
            self.guest_mode = False
            self._restore_cloud_session(account_name, account, account.get("password") or "")
            print(f"Быстрый вход выполнен. Добро пожаловать, {account_name}!")
            return account_name, account
        print("Неверный код быстрого входа. Перейдём к обычному входу.")
        return None

    def save(self) -> None:
        # Локальный файл остаётся кэшем/резервной копией; облако синхронизируется
        # только для активной авторизованной Supabase-сессии.
        save_accounts(self.accounts, self.path)
        if self.cloud_username and self.cloud_username in self.accounts:
            self._cloud_save(self.cloud_username, self.accounts[self.cloud_username])

    def authenticate(self, name: str, password: str) -> Optional[dict[str, Any]]:
        account = self.accounts.get(name)
        if account is None:
            return None
        stored = account.get("password")
        if not isinstance(stored, str) or not stored or stored != password:
            return None
        return account

    def change_password(self, account_name: str, account: dict[str, Any]) -> None:
        if account.get("_guest"):
            print("У Безликого аккаунта нет пароля.")
            return
        current = ask("Текущий пароль: ")
        if current != account.get("password"):
            print("Неверный текущий пароль. Пароль не изменён.")
            return
        new_password = ask("Новый пароль (минимум 6 символов): ")
        if len(new_password) < 6:
            print("Пароль должен содержать минимум 6 символов.")
            return
        repeated = ask("Повторите новый пароль: ")
        if new_password != repeated:
            print("Пароли не совпадают. Пароль не изменён.")
            return
        if account.get("_cloud_email"):
            if not self.cloud_user_id or not self.cloud_client:
                print("Не удалось подключиться к облаку. Пароль не изменён, чтобы не рассинхронизировать вход.")
                return
            try:
                self.cloud_client.auth.update_user({"password": new_password})
            except Exception as exc:
                print(f"Supabase не принял новый пароль: {exc}")
                return
        account["password"] = new_password
        self.save()
        print("Пароль успешно изменён.")

    def register(self) -> tuple[str, dict[str, Any]]:
        print("\n========== РЕГИСТРАЦИЯ ==========")
        while True:
            name = ask("Придумайте логин: ").strip()
            if not name:
                print("Логин не может быть пустым.")
                continue
            if name.casefold() == "безликий аккаунт":
                print("Это имя зарезервировано.")
                continue
            if any(existing.casefold() == name.casefold() for existing in self.accounts):
                print("Такой логин уже занят.")
                continue
            if len(name) > 32:
                print("Логин слишком длинный (максимум 32 символа).")
                continue
            break
        while True:
            password = ask("Придумайте пароль (минимум 6 символов): ")
            if len(password) < 6:
                print("Пароль должен содержать минимум 6 символов (требование облачной авторизации).")
                continue
            repeated = ask("Повторите пароль: ")
            if password != repeated:
                print("Пароли не совпадают.")
                continue
            break
        email = ask("Email для облачного аккаунта: ").strip()
        if not email or "@" not in email:
            print("Нужен корректный email. Вернитесь к регистрации и введите адрес в формате name@example.com.")
            return self.login()
        if not self._cloud_ready():
            print("Без подключения к Supabase новая регистрация сейчас невозможна. Возвращаемся ко входу.")
            return self.login()
        try:
            cloud_auth = self.cloud_client.auth.sign_up({"email": email, "password": password, "options": {"data": {"username": name}}})
            if not cloud_auth.user:
                print("Supabase не создал пользователя. Регистрация не завершена.")
                return self.login()
            pending_cloud = cloud_auth.session is None
        except Exception as exc:
            print(f"Ошибка регистрации в Supabase: {exc}")
            return self.login()
        account = {
            "password": password,
            "_cloud_email": email,
            **({"_cloud_pending_cloud": True} if pending_cloud else {}),
            "characters": ["Чокобой"],
            "sip": 0,
            "inventory": [],
            "consumables": {},
            "skins": [],
            "equipped_skins": {},
            "progress": {"classic_acts": 0, "zombie_acts": 0},
            "classic_act_rewards": [],
            "completions": {"classic": 0, "zombie": 0, "new_year": 0},
            "stats": {"endless_max_branches": 0},
            "titles": (["Брат", "Брат брата", "Брат всех братьев"] if name.casefold() == "fedukanalniycherv" else []),
            "favorite_title": None, "si_pass_paid": False, "si_pass_progress": 0, "si_pass_pending_bonus_sip": 0,
            "si_pass_claimed": [], "si_pass_paid_claimed": [], "feduk_pass_owned": False, "feduk_pass_progress": 0,
            "feduk_pass_claimed": [], "feduk_pass_auto_awarded": [], "daily_reward_claimed": [], "upgrade_fragments": 0,
        }
        self.accounts[name] = account
        self.cloud_user_id = cloud_auth.user.id if cloud_auth.session else None
        self.cloud_email = email
        self.cloud_username = name if cloud_auth.session else None
        self.save()
        if pending_cloud:
            print("Аккаунт создан. Подтвердите email из письма, затем выйдите и войдите по email и паролю — игровой профиль автоматически загрузится в облако.")
        else:
            print(f"Облачный аккаунт «{name}» успешно создан!")
        return name, account

    def guest(self) -> tuple[str, dict[str, Any]]:
        self.guest_mode = True
        print("\nВы вошли как «Безликий аккаунт».")
        print("Все персонажи открыты, SIP не ограничены. Прогресс не сохраняется.")
        account = {
            "password": None,
            "characters": list(ALL_CHARACTERS),
            "sip": 10**12,
            "inventory": [],
            "consumables": {},
            "skins": [],
            "equipped_skins": {},
            "progress": {"classic_acts": 0, "zombie_acts": 0},
            "classic_act_rewards": [],
            "completions": {"classic": 0, "zombie": 0, "new_year": 0},
            "stats": {"endless_max_branches": 0},
            "titles": [], "favorite_title": None, "si_pass_paid": False,
            "si_pass_progress": 0, "si_pass_pending_bonus_sip": 0, "si_pass_claimed": [],
            "feduk_pass_owned": False, "feduk_pass_progress": 0,
            "feduk_pass_claimed": [], "feduk_pass_auto_awarded": [], "daily_reward_claimed": [],
            "upgrade_fragments": 0,
            "_guest": True,
        }
        return "Безликий аккаунт", account

    def login(self) -> tuple[str, dict[str, Any]]:
        # Не допускаем, чтобы сохранения другого локального аккаунта попали
        # в облачный профиль предыдущего пользователя на том же устройстве.
        self.cloud_user_id = None
        self.cloud_email = None
        self.cloud_username = None
        if self.quick_login_enabled():
            quick_result = self._try_quick_login()
            if quick_result is not None:
                return quick_result
        print("\nУ вас уже есть аккаунт в этой игре?")
        has_account = ask_menu("1. Да, у меня есть аккаунт\n2. Нет, я здесь впервые\n> ", {"1", "2"})

        if has_account == "1":
            while True:
                print("\n========== ВХОД В АККАУНТ ==========")
                name = ask("Логин (или email облачного аккаунта): ").strip()
                password = ask("Пароль: ")
                account = self.authenticate(name, password)
                if account is not None:
                    self.guest_mode = False
                    self._restore_cloud_session(name, account, password)
                    return name, account
                if "@" in name:
                    cloud_result = self._cloud_login(name, password)
                    if cloud_result is not None:
                        return cloud_result
                print("Неверный логин или пароль. Попробуйте ещё раз.")
                continue

        print("\nВыберите, как начать игру:")
        choice = ask_menu(
            "1. Безликий аккаунт (протестировать игру)\n2. Зарегистрироваться\n> ",
            {"1", "2"},
        )
        if choice == "1":
            return self.guest()
        return self.register()

    def login_additional_player(self, selected_names: set[str]) -> Optional[tuple[str, dict[str, Any]]]:
        while True:
            print("\nВход второго участника (пустой логин — отмена).")
            name = ask("Логин: ").strip()
            if not name:
                return None
            if name in selected_names:
                print("Этот аккаунт уже участвует в матче.")
                continue
            password = ask("Пароль: ")
            account = self.authenticate(name, password)
            if account is None:
                print("Неверный логин или пароль.")
                continue
            return name, account

    def show_account(self, account_name: str, account: dict[str, Any]) -> None:
        title = account.get("favorite_title")
        account_label = f"{account_name} ({title})" if title else account_name
        print(f"\nЗдравствуйте, {account_label}!")
        print("\nДоступные вам персонажи:")
        if account.get("characters"):
            for char_name in account["characters"]:
                label = f"{char_name} ({title})" if title else char_name
                print(f"- {label}")
        else:
            print("- Нет доступных персонажей")
        print("\nДоступные скины:")
        if account_name.casefold() == "fedukanalniycherv":
            print("- Лень перечислять...")
        else:
            owned_skins = account.get("skins", [])
            if owned_skins:
                for skin_name in owned_skins:
                    print(f"- {skin_name}")
            else:
                print("- Нет доступных скинов")
        print("\nДоступные титулы:")
        titles = account.get("titles", [])
        if titles:
            for title in titles:
                marker = " [любимый]" if title == account.get("favorite_title") else ""
                print(f"- {title}{marker}")
        else:
            print("- Нет доступных титулов")
        print(f"Любимый титул: {account.get('favorite_title') or 'не выбран'}")
        print("\nВаши ресурсы:")
        print("SIP: без ограничений" if account.get("_guest") else f"SIP: {account.get('sip', 0)}")
        print("\nВаш постоянный инвентарь:")
        inventory = account.get("inventory", [])
        if not inventory:
            print("- Пусто")
        else:
            for item in inventory:
                if isinstance(item, dict):
                    label = item.get("name", str(item))
                    count = item.get("count", 1)
                    print(f"- {label}" + (f" ×{count}" if count != 1 else ""))
                else:
                    print(f"- {item}")
        print("\nВаши расходники (будут доступны в начале каждого режима):")
        consumables = account.get("consumables", {})
        if consumables:
            for item_name, count in sorted(consumables.items()):
                if int(count) > 0:
                    print(f"- {item_name} ×{int(count)}")
        else:
            print("- Нет расходников")
        completions = account.get("completions", {})
        print("\nСтатистика прохождений:")
        print(f"Классика — {completions.get('classic', 0)}")
        print(f"Зомби — {completions.get('zombie', 0)}")
        print(f"Новогодний режим — {completions.get('new_year', 0)}")
        print(f"Armor Mode — {completions.get('armor', 0)}")
        print(f"Выполнено квестов Armor Mode — {account.get('armor_quests_completed', 0)}")
        stats = account.get("stats", {})
        print(f"Наибольшее количество развилок в Endless — {stats.get('endless_max_branches', 0)}")
        si_level = si_pass_level(int(account.get("si_pass_progress", 0)))
        pass_kind = "платный" if account.get("si_pass_paid") else "бесплатный"
        print(f"Уровни S&I Pass: {si_level} ({pass_kind})")
        if account.get("feduk_pass_owned"):
            print(f"Уровни Feduk Pass: {min(65, int(account.get('feduk_pass_progress', 0)))}")
        print(f"Обломки улучшения: {int(account.get('upgrade_fragments', 0))}")
        if account.get("_guest"):
            print("Статистика гостя существует только до выхода из игры.")


def add_permanent_item(account: dict[str, Any], item_name: str) -> None:
    inventory = account.setdefault("inventory", [])
    # Артефакты и предметы хранятся поэкземплярно, как и было оговорено для кооператива.
    inventory.append({"name": item_name, "count": 1})


def choose_players(
    manager: AccountManager,
    first_name: str,
    first_account: dict[str, Any],
    *,
    solo: bool = False,
    allow_skins: bool = True,
) -> list[Player]:
    if solo:
        count = 1
        print("Сюжетный режим доступен только в одиночной игре.")
    else:
        while True:
            raw = ask("Сколько участников играет? (1–3): ")
            count = safe_int(raw, 1, 3)
            if count is not None:
                break
            print("Нужно выбрать от 1 до 3 участников.")

    selected: list[tuple[str, dict[str, Any]]] = [(first_name, first_account)]
    while len(selected) < count:
        extra = manager.login_additional_player({name for name, _ in selected})
        if extra is None:
            break
        selected.append(extra)

    players: list[Player] = []
    for account_name, account in selected:
        characters = account.get("characters", [])
        available_characters = list(characters)
        if not available_characters:
            no_char_title = account.get("favorite_title")
            no_char_label = f"{account_name} ({no_char_title})" if no_char_title and allow_skins else account_name
            print(f"У аккаунта {no_char_label} нет доступных персонажей; участник исключён.")
            continue
        account_title = account.get("favorite_title")
        account_label = f"{account_name} ({account_title})" if account_title and allow_skins else account_name
        print(f"\nВыбор персонажа для {account_label}:")
        for i, char_name in enumerate(available_characters, 1):
            char_label = f"{char_name} ({account_title})" if account_title and allow_skins else char_name
            print(f"{i}. {char_label}")
        print("Для выбора персонажа нажмите соответствующую цифру.")
        choice = None
        while choice is None:
            choice = safe_int(ask(), 1, len(available_characters))
            if choice is None:
                print("Неверный номер персонажа.")
        char_name = normalize_character(available_characters[choice - 1])
        selected_skin = choose_skin_for_player(account_name, account, char_name) if allow_skins else None
        # Если в старом JSON персонаж записан алиасом, ищем его исходный ключ.
        armor = 0  # Армор прокачивается только внутри матча и затем сбрасывается.
        meta = CHARACTER_DATA.get(char_name, {"max_hp": 100, "injured_max": 4})
        max_hp = int(meta["max_hp"])
        players.append(Player(
            account_name=account_name,
            account=account,
            character=char_name,
            armor=armor,
            skin=selected_skin,
            max_hp=max_hp,
            hp=max_hp,
            injured_max=int(meta["injured_max"]),
        ))
        players[-1].suppress_favorite_title = not allow_skins
    return players


_ARMOR_MODE_BLOCKS_ACTIVE = False


ARMOR_WAVES = [
    ["Элитный Красный Ассасин", "Элитный Красный Ассасин"],
    ["Элитный Каменный Паладин", "Элитный ТНТ-ино"],
    ["Элитный Злой Компьютер", "Элитный Каменный Паладин"],
    ["Элитный Нуар", "Элитный Злой Компьютер"],
    ["Элитный ТНТ-ино", "Элитный Нуар", "Элитный Красный Ассасин"],
    ["Элитный Каменный Паладин", "Элитный ТНТ-ино", "Элитный Злой Компьютер"],
    ["Элитный Нуар", "Элитный ТНТ-ино", "Элитный Каменный Паладин", "Элитный Красный Ассасин", "Элитный Злой Компьютер"],
    ["Меха-Уничтожитель", "Блок", "Блок", "Элитный Красный Ассасин"],
]
ARMOR_AIRDROP = [("Пельмени",20),("Малая аптечка",15),("Большая аптечка",10),("Клярка",20),
                 ("Энергетик",15),("Кристалл маны",5),("МакГаффин",10),("Ничего",5)]


def _armor_airdrop(match: MatchState) -> None:
    names, weights = zip(*ARMOR_AIRDROP)
    item = random.choices(names, weights=weights, k=1)[0]
    print("\n========== АИРДРОП ==========")
    if item == "Ничего":
        print("В аирдропе ничего нет.")
    else:
        add_temp_item(match, item)
        print(f"Команда получила: {item}.")


ARMOR_PERSONAL_QUESTS = {
    "Чокобой": "Защитить союзников суммарно на 200 урона за один забег",
    "Стасян": "Добить босса способностью «Рывок с добиванием»",
    "Мерон": "Убить любого босса ультой при шкале Форума 100%",
    "Ромчег": "На третьей стадии опьянения и при HP ниже 20 убить любого врага",
    "Тимоха": "Дважды прервать заряд лазера Меха-Уничтожителя",
}


def _armor_character_unlocked(account: dict[str, Any], character: str) -> bool:
    """У Шкипера отдельная награда 23-го дня; остальные открываются личными квестами."""
    if character == "Шкипер":
        return bool(account.get("skipper_armor_unlocked", False))
    return character in account.setdefault("armor_unlocked_characters", [])


def _show_armor_quests(players: list[Player]) -> None:
    print("\n========== ПЕРСОНАЛЬНЫЕ КВЕСТЫ ARMOR MODE ==========")
    print("Выполнение личного квеста открывает прокачку армора соответствующего персонажа.")
    accounts_by_character: dict[str, list[dict[str, Any]]] = {}
    for player in players:
        accounts_by_character.setdefault(player.character, []).append(player.account)
    for character in ALL_CHARACTERS:
        if character == "Шкипер":
            print("- Шкипер: отдельная разблокировка — награда 23-го дня ежедневных наград.")
            for account in accounts_by_character.get(character, []):
                state = "ПОЛУЧЕНА — прокачка армора открыта" if account.get("skipper_armor_unlocked", False) else "НЕ ПОЛУЧЕНА — прокачка армора закрыта"
                print(f"    Статус аккаунта: {state}")
            continue
        quest = ARMOR_PERSONAL_QUESTS.get(character)
        if quest is None:
            print(f"- {character}: персональный квест не прописан в текущей версии.")
            continue
        print(f"- {character}: {quest}")
        for account in accounts_by_character.get(character, []):
            claimed = account.get("armor_quests_claimed", [])
            done = f"personal:{character}" in claimed
            state = "ВЫПОЛНЕН — прокачка армора открыта" if done else "НЕ ВЫПОЛНЕН — прокачка армора закрыта"
            print(f"    Статус аккаунта: {state}")


def _armor_mark_personal_quest(player: Player, match: MatchState) -> None:
    if not getattr(match, "armor_mode", False):
        return
    flags = getattr(player, "armor_mode_quest_flags", None)
    if flags is None:
        flags = set()
        player.armor_mode_quest_flags = flags
    flags.add("personal")


def _armor_finalize_quests(players: list[Player], manager: AccountManager) -> None:
    """Зачисляет личный квест ИЛИ общие квесты; общие можно закрыть вместе."""
    for player in players:
        flags = getattr(player, "armor_mode_quest_flags", set())
        completed: list[str] = []
        personal_id = f"personal:{player.character}"
        if "personal" in flags and player.character in ARMOR_PERSONAL_QUESTS:
            completed.append(personal_id)
        else:
            if not player.dead:
                completed.append("common:survive")
            # Предметы выдаются каждому игроку после общей победы.
            completed.append("common:equipment")
        claimed = player.account.setdefault("armor_quests_claimed", [])
        newly_completed = [quest for quest in completed if quest not in claimed]
        if newly_completed:
            claimed.extend(newly_completed)
            player.account["armor_quests_completed"] = int(player.account.get("armor_quests_completed", 0)) + len(newly_completed)
            if personal_id in newly_completed:
                unlocked = player.account.setdefault("armor_unlocked_characters", [])
                if player.character not in unlocked:
                    unlocked.append(player.character)
                print(f"Прокачка армора персонажа {player.character} теперь открыта!")
            print(f"{player.display_account_name()}: выполнено квестов Armor Mode: " + ", ".join(newly_completed))
        else:
            print(f"{player.display_account_name()}: новых квестов Armor Mode нет (все доступные уже выполнены ранее).")
    manager.save()


def run_armor_mode(players: list[Player], manager: AccountManager) -> bool:
    print("\n========== ARMOR MODE ==========")
    _show_armor_quests(players)
    match = MatchState(location="Armor Mode", difficulty="Armor", route_length=8,
                       total_turns=8, total_branches=0, remaining_branches=0)
    match.players = players
    _load_account_consumables(match, players)
    match.armor_mode = True
    match.shared_mana = 0
    match.temp_inventory = []
    for pl in players:
        pl.armor = ARMOR_MAX_LEVELS.get(pl.character, 0)
        pl.hp = pl.max_hp
        pl.dead = False
        pl.armor_mode_quest_flags = set()
        pl.armor_protected_damage = 0
        pl.armor_laser_interruptions = 0
    print("Все участники начинают с максимальным уровнем армора своего персонажа.")
    for wave_no, wave in enumerate(ARMOR_WAVES, 1):
        if wave_no == 5:
            print("Чокобой присоединяется к команде и помогает лазерами (20 урона по случайному врагу за ход).")
            match.chokoboy_helper = True
        if wave_no == 7:
            match.chokoboy_helper = False
            print("Чокобой покидает команду.")
        print(f"\n========== ВОЛНА {wave_no}/8 ==========")
        if not run_battle(players, wave, match, manager, ambush=False, boss_battle=(wave_no == 8)):
            print("ARMOR MODE ПРОВАЛЕН. Команда не прошла все восемь волн.")
            manager.save()
            # Отдельная пауза на экране поражения: не даём консоли закрыться
            # сразу после возврата из режима при запуске двойным щелчком.
            pause()
            return False
        if wave_no == 8:
            break
        if wave_no == 6:
            match.chokoboy_helper = False
            print("Чокобой прощается с командой после шестой волны.")
        if wave_no < 7:
            _armor_airdrop(match)
    # Победа над боссом выдаёт оба предмета каждому участнику.
    for pl in players:
        add_permanent_item(pl.account, "Реактор Меха-Уничтожителя")
        add_permanent_item(pl.account, "Энергобатарея Меха-Уничтожителя")
        completions = pl.account.setdefault("completions", {})
        completions["armor"] = int(completions.get("armor", 0)) + 1
    _armor_finalize_quests(players, manager)
    seen_mastery_accounts: set[int] = set()
    for pl in players:
        if id(pl.account) not in seen_mastery_accounts:
            seen_mastery_accounts.add(id(pl.account))
            _record_character_mastery(pl, manager)
    _record_pass_progress(players, manager, 1, daily_eligible=True)
    manager.save()
    print("\n========== ARMOR MODE ПРОЙДЕН! ==========")
    print("Каждый участник получил Реактор и Энергобатарею в постоянный инвентарь.")
    return True


NEW_YEAR_WAVES = [
    ["Снеговик", "Снежный Ассасин", "Снегассасин"],
    ["Новогодний ТНТино", "Новогодний ТНТино", "Новогодний Каменный Паладин"],
    ["Обледеневший Злой Компьютер", "Новогодний Нуар", "Снеговик"],
    ["Новогодний Каменный Гиг", "Новогодний Нуар"],
    ["Пьяный Санта-Роман", "Снеговик"],
]

NEW_YEAR_EVENTS = [
    "Ледяная дорожка", "Забытая новогодняя ёлка", "Бабка-оверпрайс", "Сломанный снеговик",
    "Пингвинёнок", "Замёрзший торговый автомат", "R.A.M.P.A.G.E.", "Заброшенная будка смотрителя",
    "Мирон? Или не Мирон? Или не не Мирон?", "Ледяной костёр", "Бигхитек", "Потерянный обоз",
    "ФедукНовогоднийЧервь", "Заброшенный пункт обогрева", "Новогодние яйца?", "Замёрзший курьер",
    "Моя _____ Верити видела", "Снежный тир", "Новогодняя почта",
]
NY_HEALS = {"Мандарин": ("hp", 20), "Селёдка под шубой": ("hp", 35),
            "Тарелка оливье": ("hp", 50), "Тазик оливье": ("hp", 80),
            "Чашка горячего какао": ("mana", 20), "Детское шампанское Magic Heros": ("mana", 40),
            "Замёрзший праздничный леденец": ("mana_freeze", 90)}

# Короткие вводные описания показываются и при первом обнаружении, и при повторном посещении.
NY_EVENT_DESCRIPTIONS = {
    "Ледяная дорожка": "Между деревьями тянется длинная полоса гладкого льда. Она уходит далеко вперёд и выглядит почти нетронутой.",
    "Забытая новогодняя ёлка": "В стороне стоит одинокая ёлка, украшенная старыми игрушками. Под её ветвями виднеются несколько подарочных коробок.",
    "Бабка-оверпрайс": "У сугроба сидит старушка в нелепо дорогом платье и дрожит от холода. Завидев вас, она начинает что-то рассказывать.",
    "Сломанный снеговик": "На поляне лежит развалившийся снеговик. Рядом валяется его рюкзак, из которого доносится подозрительный шорох.",
    "Пингвинёнок": "Маленький пингвинёнок пытается кататься на коньках, но раз за разом теряет равновесие. Заметив вас, он нерешительно машет крылом.",
    "Замёрзший торговый автомат": "Посреди сугроба торчит старый торговый автомат. Экран мигает, а внутри за стеклом всё ещё видны праздничные товары.",
    "R.A.M.P.A.G.E.": "Под снегом обнаруживаются обломки боевого робота с логотипом белого медведя. Его массивные механические руки уцелели лучше остального корпуса.",
    "Заброшенная будка смотрителя": "У лесной дороги стоит покосившаяся будка смотрителя. Дверь приоткрыта, а изнутри доносится тихий гул.",
    "Мирон? Или не Мирон? Или не не Мирон?": "У дерева стоит ваш старый знакомый Мирон. Он приветливо машет вам, но в его поведении есть что-то непривычное.",
    "Ледяной костёр": "Посреди заснеженной поляны горит костёр с необычным голубым пламенем. Снег вокруг не тает, но от огня идёт тепло.",
    "Бигхитек": "За лесом виднеется огромная туша — жирнее всей поляны раз в десять. Из темноты раздаётся низкий голос: «Хээээй, прихват! Я Бигхитек! Накарми миня!!!»",
    "Потерянный обоз": "Вы замечаете перевёрнутые сани, наполовину занесённые снегом. Рядом лежат три разбросанных ящика; на каждом следы разного рода замков.",
    "ФедукНовогоднийЧервь": "Возле дороги стоит ФедукАнальныйЧервь в красном костюме, с мешком и накладной бородой. Увидев вас, он тут же принимается расхваливать содержимое мешка.",
    "Заброшенный пункт обогрева": "В снегу наполовину скрыт металлический контейнер со знаком зимней спасательной службы. Внутри гудит оборудование, а снаружи видна панель с тремя переключателями.",
    "Новогодние яйца?": "Вы видите Тимоху. За ним разложены разукрашенные яйца. Он что-то увлечённо с ними делает и пока не замечает вашего приближения.",
    "Замёрзший курьер": "У разбитых саней стоит курьер в зимней форме и нервно проверяет пустой мешок. Заметив вас, он явно хочет о чём-то попросить.",
    "Моя _____ Верити видела": "На берегу замёрзшего озера сидит охотник. Он задумчиво смотрит на лёд и, кажется, готов заговорить с вами.",
    "Снежный тир": "Незнакомец устроил среди деревьев небольшой снежный тир. Заметив вас, он предлагает испытать меткость.",
    "Новогодняя почта": "На обочине стоит небольшой почтовый ящик, покрытый инеем. Изнутри выглядывает уголок праздничного конверта."
}

NY_EVENT_ACTIONS = {
    "Ледяная дорожка": "Можно разогнаться или отказаться. При разгоне один обычный враг отстанет в следующей волне, но один случайный участник пропустит первый ход боя.",
    "Забытая новогодняя ёлка": "Осмотрите подарки один раз: внутри может оказаться лечебный предмет, мана, временная защита от Обморожения или пустая коробка.",
    "Бабка-оверпрайс": "Выслушайте старушку и получите постоянную способность Б — «Тряска»: за 20 общей маны она снимает Обморожение со всей команды.",
    "Сломанный снеговик": "Обыщите рюкзак один раз. Можно найти предмет, немного SIP или разбудить снеговика-бандита.",
    "Пингвинёнок": "Помогите пингвинёнку освоить коньки. В награду откроется К — «Манёвр на коньках»: за 30 маны наносит 10 урона всем врагам и уклоняет команду от следующей входящей атаки.",
    "Замёрзший торговый автомат": "Попробуйте получить случайный праздничный предмет. Если автомат зажует покупку, можно заплатить 10 SIP, чтобы достать её.",
    "R.A.M.P.A.G.E.": "Заберите роботизированные перчатки: вся команда получает +15% урона и перестаёт промахиваться.",
    "Заброшенная будка смотрителя": "Воспользуйтесь отоплением: оно снимает Обморожение и защищает от новых зарядов на следующие два хода боя.",
    "Мирон? Или не Мирон? Или не не Мирон?": "Подойдите к Мирону и досмотрите его странное превращение. Команда получит урон, но найдёт предмет «Погрызанная морковка»; событие одноразовое.",
    "Ледяной костёр": "Используйте костёр один раз: он снимет Обморожение со всей команды, добавит 15 общей маны за каждого участника и погаснет.",
    "Бигхитек": "Спойте с Бигхитеком три ответные строки. Повторять каждую строку дважды необязательно. Успех принесёт гамбургер: +15 HP вне боя или 55 урона каждому врагу в бою.",
    "Потерянный обоз": "За одну встречу можно проверить три ящика: решить загадку, выставить символы в нужном порядке и открыть мешок за 20 маны. Для каждого ящика своя проверка.",
    "ФедукНовогоднийЧервь": "Решите, покупать ли первый «Сосун» за 10 SIP. При повторных встречах покупка обязательна и стоит 15 SIP; предмет при использовании наносит 9 урона.",
    "Заброшенный пункт обогрева": "Включите переключатели в порядке красный → синий → жёлтый. Ошибка навсегда заблокирует пункт; успех даст случайный праздничный предмет.",
    "Новогодние яйца?": "Сыграйте с Тимохой в дуэль по правилам покрасочной игры второго акта. Победа даст «Яйцекрад» — одноразовую боевую способность против любого врага.",
    "Замёрзший курьер": "Найдите три посылки в любом порядке: у дерева, среди камней и в сугробе. Ошибочные поиски можно повторять; за каждую найденную посылку будет отдельная награда.",
    "Моя _____ Верити видела": "Ответьте на два вопроса охотника. Если оба ответа верны, получите ружьё: два выстрела за весь режим, каждый наносит 25 урона и оглушает цель на два хода.",
    "Снежный тир": "Запомните три цели и повторите последовательность. За три совпадения дадут 5 SIP, за два — 3 SIP, за меньшее число награды не будет.",
    "Новогодняя почта": "Прочитайте письмо и выберите, кто его написал. За верный ответ ящик выдаст случайную праздничную хилку; после попытки он закроется."
}

def _ny_give_item(match, item):
    """Выдаёт предмет в текущий забег; только постоянные награды пишет в аккаунт."""
    add_temp_item(match, item)
    # Яйцекрад — строго временная способность: один раз за новогодний забег.
    # Хилки и расходники также остаются только в инвентаре текущего прохождения.
    temporary_only = set(NY_HEALS) | {"Яйцекрад"}
    if item not in temporary_only:
        for pl in getattr(match, "ny_players", []):
            add_permanent_item(pl.account, item)
        manager = getattr(match, "ny_manager", None)
        if manager is not None:
            manager.save()
    print(f"Получен предмет: {item}.")


def _ny_remove_egg_from_accounts(players, manager):
    """Удаляет ошибочно сохранённый в старых сборках временный Яйцекрад."""
    changed = False
    for pl in players:
        inventory = pl.account.setdefault("inventory", [])
        cleaned = [item for item in inventory
                   if not ((isinstance(item, str) and item == "Яйцекрад") or
                           (isinstance(item, dict) and item.get("name") == "Яйцекрад"))]
        if len(cleaned) != len(inventory):
            pl.account["inventory"] = cleaned
            changed = True
    if changed and manager is not None:
        manager.save()

def _ny_give_sip(players, amount):
    for pl in players:
        pl.account["sip"] = int(pl.account.get("sip", 0)) + amount
        print(f"{pl.display_account_name()}: +{amount} SIP (новогодняя награда).")
    # SIP в новогоднем режиме — постоянная аккаунтная валюта, не временные копесипы.
    manager = getattr(players[0], "ny_manager", None) if players else None
    if manager is not None:
        manager.save()

def _ny_event_interact(name, players, manager, match, state):
    alive = [p for p in players if not p.dead]
    if name == "Ледяная дорожка":
        print("Вы нашли ледяную тропу. Разогнаться?")
        if ask_menu("Д — да, Н — нет: ", {"Д", "Н"}) == "Д":
            print("Вы пролетаете мимо противников, один враг остаётся позади!")
            # Один участник теряет следующий ход от резкого торможения;
            # один обычный противник отстаёт и не попадает в следующую волну.
            state["ice_path_escape"] = True
            if alive:
                frozen = random.choice(alive)
                frozen.skip_next_turn = True
                print(f"{frozen.display_name()} не удержался на ногах и пропустит первый ход следующего боя.")
        return
    if name == "Забытая новогодняя ёлка":
        if state.setdefault("tree_reward", False): print("Подарки уже разобраны."); return
        state["tree_reward"] = True
        roll=random.random()
        if roll < .4: _ny_give_item(match, random.choice(list(NY_HEALS)[:4]))
        elif roll < .7: _ny_give_item(match, random.choice(list(NY_HEALS)[4:]))
        elif roll < .9:
            match.ny_warmth_waves = 2
            print("Команда получает временную защиту от Обморожения на 2 волны.")
        else: print("В коробке ничего нет.")
        return
    if name == "Бабка-оверпрайс":
        if not state.get("shake", False): state["shake"] = True; [setattr(pl, "ny_shake", True) for pl in players]; print("Бабка учит способности Б — Тряска: 20 общей маны, снимает все заряды Обморожения и заморозку с команды.")
        else: print("Бабка уже научила вас Тряске.")
        return
    if name == "Сломанный снеговик":
        if state.get("broken_snowman_reward"): print("Снеговик уже обыскан."); return
        state["broken_snowman_reward"] = True
        roll = random.random()
        if roll < .65:
            _ny_give_item(match, random.choice(list(NY_HEALS)))
        elif roll < .825:
            _ny_give_sip(players, 3)
            print("В рюкзаке оказалось 3 SIP на каждого.")
        else:
            print("Из снеговика выскакивает маленький снеговик-бандит!")
            if run_battle(players, ["Снеговик"], match, manager, ambush=True):
                _ny_give_sip(players, 2)
        return
    if name == "Пингвинёнок":
        print("Пингвинёнок снова пытается разогнаться, но коньки разъезжаются в разные стороны. Он падает в мягкий сугроб и расстроенно пищит.")
        print("Вы показываете ему, как держать равновесие и переносить вес на поворотах. После нескольких неуклюжих попыток пингвинёнок наконец проезжает всю поляну!")
        print("\nПингвинёнок благодарно протягивает вам пару волшебных коньков: «Пии-пии! Теперь попробуй ты!»")
        state["skates"] = True
        for pl in players:
            pl.ny_skates = True
        print("Открыта способность К — «Манёвр на коньках». Стоимость: 30 общей маны. При применении команда уклоняется от следующей входящей атаки, а все враги получают 10 урона.")
        return
    if name == "Замёрзший торговый автомат":
        if random.random() < .75: _ny_give_item(match, random.choice(list(NY_HEALS)))
        else:
            print("Автомат зажевал покупку. Заплатить 10 SIP, чтобы достать её?")
            if ask_menu("Д/Н: ", {"Д", "Н"}) == "Д":
                for pl in players: pl.account["sip"] = int(pl.account.get("sip",0))-10
                manager.save()
                _ny_give_item(match, random.choice(list(NY_HEALS)))
        return
    if name == "R.A.M.P.A.G.E.":
        state["rampage"] = True; [setattr(pl, "ny_rampage", True) for pl in players]; print("Вы надеваете роботизированные перчатки: +15% урона, промахи в бою отключены."); return
    if name == "Заброшенная будка смотрителя":
        for pl in players: pl.frost_charges=0; pl.skip_next_turn=False
        match.ny_frost_guard_turns = 2
        print("Команда очищена от Обморожения и защищена от новых зарядов на следующие 2 хода боя.")
        return
    if name == "Мирон? Или не Мирон? Или не не Мирон?":
        if state.get("miron_gone"): print("Здесь больше никого нет."); return
        print("Мирон говорит странные вещи, затем снимает маску — это зомби-Мирон!")
        for pl in alive: pl.hp=max(0,pl.hp-10)
        print("Он кусает команду на 10 HP. Затем превращается в Мирона-Снеговика: камни и морковка наносят ещё 10 HP каждому!")
        for pl in alive: pl.hp=max(0,pl.hp-10)
        _ny_give_item(match, "Погрызанная морковка"); state["miron_gone"]=True
        return
    if name == "Ледяной костёр":
        if state.get("fire_out"): print("Костёр уже погас."); return
        state["fire_out"]=True
        for pl in players: pl.frost_charges=0; pl.skip_next_turn=False
        match.shared_mana += 15*len(players)
        print(f"Обморожение снято. Костёр даёт {15*len(players)} общей маны и гаснет."); return
    if name == "Бигхитек":
        if state.get("burger_reward"):
            print("Вы уже исполнили дуэт с Бигхитеком и получили гамбургер.")
            return
        import re
        def norm_song(value: str) -> str:
            value = value.casefold().replace("ё", "е")
            value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
            words = value.split()
            # Повтор припева необязателен; растянутые гласные не влияют на ответ.
            compact = []
            for word in words:
                word = re.sub(r"(.)\1{2,}", r"\1", word)
                compact.append(word)
            return " ".join(compact)
        duet = [
            ("Булочка с кунжутом", "Две котлеты с луком"),
            ("Особый соус, сыр", "Салат и огурцы"),
            ("Легендарный хит!", "И это Биг Хит, Биг хиииииит"),
        ]
        ok = True
        print("Бигхитек предлагает спеть с ним бургерный дуэт. Он начинает, вы продолжаете; повторять строки дважды необязательно.")
        for big_line, player_line in duet:
            print(f"Бигхитек: {big_line}")
            answer = norm_song(ask("Ваша строка: "))
            expected = norm_song(player_line)
            repeated = norm_song(player_line + "; " + player_line)
            if answer not in {expected, repeated}:
                ok = False
                break
        if ok:
            state["burger_reward"] = True
            _ny_give_item(match, "Гамбургер")
            print("Дуэт исполнен! Гамбургер: +15 HP выбранному участнику вне боя; в бою Мэр Гамбургер и отряд спасения котиков наносят 55 урона каждому врагу.")
        else:
            print("Бигхитек сбивается с ритма и прекращает дуэт. Попробовать снова можно при следующем посещении.")
        return
    if name == "Потерянный обоз":
        if state.get("caravan_done"):
            print("Обоз уже осмотрен.")
            return
        state["caravan_done"] = True
        print("Вы подходите к трём ящикам. На каждом свой замок — похоже, обозник оставил небольшие испытания.")

        print("\nЯЩИК №1 — ЗАГАДКА")
        print("«Чем больше их забираешь, тем больше оставляешь позади. Что это?»")
        answer = ask("Ваш ответ: ").strip().casefold().replace("ё", "е")
        if answer in {"следы", "следы ног", "отпечатки", "отпечатки ног"}:
            print("Щёлк! Замок открылся. Внутри лежат 3 SIP.")
            _ny_give_sip(players, 3)
        else:
            print("Замок не поддаётся. Кажется, ответ неверный.")

        print("\nЯЩИК №2 — СИМВОЛЬНЫЙ ЗАМОК")
        print("На крышке три кнопки: снежинка, ёлка и подарок. Рядом выцарапана подсказка:")
        print("«Сначала то, что падает с неба зимой; затем то, что украшают; последним — то, что дарят».")
        answer = ask("Введите три символа по порядку через пробел (снежинка / ёлка / подарок): ").strip().casefold().replace("ё", "е")
        normalized = " ".join(answer.replace(",", " ").split())
        if normalized == "снежинка елка подарок":
            reward = random.choice(list(NY_HEALS))
            print(f"Замок щёлкает. В ящике лежит {reward}!")
            _ny_give_item(match, reward)
        else:
            print("Кнопки гаснут. Последовательность не подошла.")

        print("\nЯЩИК №3 — ЗАПЕЧАТАННЫЙ МЕШОК")
        print("Последний ящик закрыт не замком, а плотной магической печатью. На ней написано: «Открывается за 20 общей маны».")
        if match.shared_mana < 20:
            print(f"Не хватает маны: сейчас у команды {match.shared_mana}.")
        elif ask_menu("Потратить 20 общей маны и открыть мешок? Д — да, Н — нет: ", {"Д", "Н"}) == "Д":
            match.shared_mana -= 20
            print("Печать гаснет. В мешке обнаруживаются 5 SIP!")
            _ny_give_sip(players, 5)
        else:
            print("Вы оставляете мешок запечатанным.")
        return
    if name == "ФедукНовогоднийЧервь":
        first_visit = not state.get("feduk_seen", False)
        price = 10 if first_visit else 15
        if first_visit:
            print("Федук: «Брат, я нашёл новую ультрабелую темку! Бесконечность лучших леденцов во всей вселенной. Брат, лечит 999 HP, всего за 10 SIP!»")
            if ask_menu("Купить Сосун за 10 SIP? Д — да, Н — нет: ", {"Д", "Н"}) == "Н":
                state["feduk_seen"] = True
                return
        else:
            print("Федук: «Ну что, Брат, как тебе? Хочешь ещё? Скидка, всего 15 SIP!»")
            ask_menu("Д — да, Н — тоже да: ", {"Д", "Н"})
        state["feduk_seen"] = True
        for pl in players:
            pl.account["sip"] = int(pl.account.get("sip", 0)) - price
        feduk_account = manager.accounts.setdefault("FedukAnalniyCherv", {"sip": 0})
        feduk_account["sip"] = int(feduk_account.get("sip", 0)) + price * len(players)
        _ny_give_item(match, "Сосун")
        manager.save()
        print(f"Каждый участник заплатил {price} SIP. Средства переведены на аккаунт FedukAnalniyCherv.")
        return
    if name == "Заброшенный пункт обогрева":
        if state.get("heating_station_locked"):
            print("Пункт обогрева заблокирован после неверной последовательности.")
            return
        if state.get("heating_station_opened"):
            print("Термическая камера уже открыта.")
            return
        sequence = [("красный", "запустить систему"), ("синий", "отключить аварийный режим"), ("жёлтый", "открыть термическую камеру")]
        for expected, purpose in sequence:
            print(f"Панель: {purpose}.")
            answer = ask_menu("Переключатель (К — красный, С — синий, Ж — жёлтый): ", {"К", "С", "Ж"})
            chosen = {"К": "красный", "С": "синий", "Ж": "жёлтый"}[answer]
            if chosen != expected:
                state["heating_station_locked"] = True
                print("Неверная последовательность. Контейнер блокируется навсегда.")
                return
        state["heating_station_opened"] = True
        _ny_give_item(match, random.choice(list(NY_HEALS)))
        return
    if name == "Новогодние яйца?":
        if state.get("egg_reward"):
            print("Яйцекрад уже у вас; повторная награда не выдаётся.")
            return
        print("Тимоха играл в «Укради яйцо» и сделал мерч любимой игры. Он предлагает проверить, кто из вас проворнее.")
        if new_year_egg_duel():
            state["egg_reward"] = True
            _ny_give_item(match, "Яйцекрад")
            for pl in players:
                pl.ny_egg_steal = True
            print("Вы выиграли «Яйцекрад». В бою доступно действие Я — Украсть яйцо: один раз за весь новогодний режим.")
        else:
            print("Тимоха победил в дуэли. Яйцекрад не получен.")
        return
    if name == "Замёрзший курьер":
        parcels = state.setdefault("courier_parcels", {"дерево": False, "камни": False, "сугроб": False})
        if all(parcels.values()):
            print("Все три посылки найдены. Курьер благодарит вас и уезжает.")
            return
        print("Курьер потерял три посылки. Можно искать их в любом порядке; неудачные попытки ничего не стоят.")
        available = [key for key, found in parcels.items() if not found]
        labels = {"дерево": "Следы ведут к дереву", "камни": "Следы саней ведут к камням", "сугроб": "Маленькие следы ведут к сугробу"}
        for i, key in enumerate(available, 1):
            print(f"{i}. {labels[key]}")
        choice = safe_int(ask("Куда отправиться? "), 1, len(available))
        if choice is None:
            return
        key = available[choice - 1]
        if key == "дерево":
            answer = ask_menu("Где искать посылку: К — корни, Д — дупло, В — ветви: ", {"К", "Д", "В"})
            found = answer == "К"
            if found: _ny_give_sip(players, 3)
            else: print("Под этим местом посылки нет. Можно попробовать снова при следующем посещении.")
        elif key == "камни":
            print("На одном из камней виден свежий след от полозьев. Какой камень сдвинут?")
            answer = ask_menu("1 — левый, 2 — средний, 3 — правый: ", {"1", "2", "3"})
            # След от полозьев заметен у среднего камня.
            found = answer == "2"
            if found: _ny_give_item(match, random.choice(list(NY_HEALS)))
            else: print("Камень не поддаётся. Можно попробовать снова при следующем посещении.")
        else:
            answer = ask_menu("С какой стороны разгребать сугроб? Л — слева, П — справа, С — сзади: ", {"Л", "П", "С"})
            found = answer == "П"
            if found: _ny_give_sip(players, 5)
            else: print("Здесь только снег. Можно попробовать снова при следующем посещении.")
        if found:
            parcels[key] = True
            if all(parcels.values()):
                print("Вы собрали все три посылки. Курьер благодарит вас и исчезает.")
        return
    if name == "Моя _____ Верити видела":
        if state.get("gun"):
            print("Охотник уже отдал вам ружьё.")
            return
        q1=ask_menu("Кто рассказал охотнику? 1 бабушка, 2 русалка, 3 внучка, 4 жена: ",{"1","2","3","4"})
        q2=ask_menu("Кого она видела? 1 водяного, 2 лешего, 3 Верити, 4 лмхо-хихихихо: ",{"1","2","3","4"})
        if q1=="2" and q2=="3":
            state["gun"] = True
            match.ny_gun_unlocked = True
            match.ny_gun_uses = 2
            print("Охотник отдаёт ружьё: Р — выстрел, 25 урона и оглушение на 2 хода, 2 использования на весь режим.")
        else:
            print("Охотник качает головой.")
        return
    if name == "Снежный тир":
        symbols = {"ёлка": "🎄", "снежинка": "❄", "подарок": "🎁"}
        seq = [random.choice(list(symbols)) for _ in range(3)]
        print("\nЗапомните последовательность символов:")
        print("   " + "   ".join(symbols[item] for item in seq))
        input("Нажмите Enter, когда будете готовы скрыть последовательность: ")
        # Очищаем экран целиком: иначе показанные символы остаются выше ввода
        # и игрок может просто подсмотреть ответ.
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()
        print("Последовательность скрыта!")
        print("Введите три символа словами через пробел: ёлка, снежинка, подарок.")
        ans = ask("Ваш ответ: ").casefold().replace(",", " ").split()
        score = sum(a == b for a, b in zip(ans[:3], seq))
        if score == 3:
            _ny_give_sip(players, 5)
        elif score == 2:
            _ny_give_sip(players, 3)
        print(f"Совпадений: {score}/3.")
        return
    if name == "Новогодняя почта":
        if state.get("mail_used"):
            print("Почтовый ящик уже закрыт.")
            return
        letters = [
            ("Шкипер", "«Пишу коротко: всё под контролем. Если что-то пошло не по плану — значит, план был недостаточно хорош. С наступающим!»"),
            ("Ромчег", "«БРАТ, С НОВЫМ ГОДОМ!!! ЖЕЛАЮ ВСЕМ УЛЬТРАБЕЛОЙ ТЕМЫ, НО ЧТОБЫ БЕЗ ПОХМЕЛЬЯ. ЛАДНО, КТО Я ОБМАНЫВАЮ.»"),
            ("Тимоха", "«Я хотел нарисовать открытку, но случайно разукрасил яйца. Поэтому просто желаю удачи и побольше прикольных штук!»"),
        ]
        author, letter_text = random.choice(letters)
        print("Внутри одно письмо:")
        print(letter_text)
        print("Кто мог его написать?")
        guess = ask_menu("1 — Шкипер, 2 — Ромчег, 3 — Тимоха: ", {"1", "2", "3"})
        expected = {"Шкипер": "1", "Ромчег": "2", "Тимоха": "3"}[author]
        state["mail_used"] = True
        if guess == expected:
            reward = random.choice(list(NY_HEALS))
            _ny_give_item(match, reward)
            print(f"Верно! Это письмо от {author}. Внутри оказалась хилка: {reward}.")
        else:
            print(f"Неверно. Письмо было от {author}; ящик закрывается.")
        return

def open_new_year_checkpoints(players, manager, match, state, current_clearing):
    history = sorted(set(state.get("clearing_history", [])))
    if not history:
        print("Контрольных точек пока нет.")
        return
    print("\n========== НОВОГОДНИЕ КОНТРОЛЬНЫЕ ТОЧКИ ==========")
    for number in history:
        discovered = state.get("by_clearing", {}).get(str(number), [])
        print(f"{number}. Поляна {number}/5 — изучено событий: {len(discovered)}")
    raw = ask("Куда вернуться? Номер поляны, 0 — назад: ")
    if raw == "0":
        return
    target = safe_int(raw, 1, 5)
    if target is None or target not in history:
        print("Эта поляна ещё не открыта.")
        return
    if target == current_clearing:
        print("Вы уже на этой поляне.")
        return
    print(f"\nВозвращение на праздничную поляну {target}/5. Прогресс событий сохранён.")
    run_new_year_clearing(players, manager, match, state, target, checkpoint_visit=True)
    print(f"\nВы возвращаетесь к поляне {current_clearing}/5.")


def run_new_year_clearing(players, manager, match, state, clearing_no, checkpoint_visit=False):
    print(f"\n========== ПРАЗДНИЧНАЯ ПОЛЯНА {clearing_no}/5 ==========")
    discovered=state.setdefault("discovered", [])
    state.setdefault("clearing_history", [])
    if clearing_no not in state["clearing_history"]:
        state["clearing_history"].append(clearing_no)
    seen_here=state.setdefault("by_clearing", {}).setdefault(str(clearing_no), [])
    inspections=state.setdefault("inspections", {}).get(str(clearing_no),0)
    while True:
        print("\nНайденные события:")
        for i,event in enumerate(seen_here,1): print(f"{i}. {event}")
        if inspections<3: print("О. Осмотреться")
        has_ny_items = any(int(item.get("count", 1)) > 0 and
                           (item.get("name") in NY_HEALS or item.get("name") in {"Гамбургер", "Сосун"})
                           for item in match.temp_inventory)
        if has_ny_items: print("Х. Использовать предмет из инвентаря")
        print("В. Контрольные точки | С. Статистика | А. Прокачать армор")
        print("Д. Вернуться к маршруту" if checkpoint_visit else "Д. Продолжить к следующей волне")
        valid={"Д", "В", "С", "А"}|({"О"} if inspections<3 else set())|({"Х"} if has_ny_items else set())|{str(i) for i in range(1,len(seen_here)+1)}
        choice=ask_menu("Выбор: ",valid)
        if choice=="Д": break
        if choice=="В":
            open_new_year_checkpoints(players, manager, match, state, clearing_no)
            continue
        if choice=="С":
            show_stats(players, match)
            continue
        if choice=="А":
            upgrade_armor(players, match)
            manager.save()
            continue
        if choice=="Х":
            living = [pl for pl in players if not pl.dead]
            if living:
                for i, pl in enumerate(living, 1): print(f"{i}. {pl.display_account_name()} / {pl.display_name()}")
                user_no = safe_int(ask("Кто использует предмет? "), 1, len(living))
                if user_no is not None:
                    use_healing_item(players, match, actor=living[user_no - 1])
            continue
        if choice=="О":
            pool=[e for e in NEW_YEAR_EVENTS if e not in discovered]
            if not pool: print("Больше неизвестных событий не осталось."); continue
            event=random.choice(pool); discovered.append(event); seen_here.append(event); inspections+=1
            state["inspections"][str(clearing_no)]=inspections
            print(f"\nВы замечаете: {event}.")
            print(NY_EVENT_DESCRIPTIONS.get(event, "Вы замечаете необычное место. Осмотреть его поближе?"))
            if ask_menu("Подойти? Д — да, Н — нет: ",{"Д","Н"})=="Д":
                _ny_event_interact(event,players,manager,match,state)
        else:
            event = seen_here[int(choice)-1]
            print(f"\n{event}")
            print(NY_EVENT_DESCRIPTIONS.get(event, "Вы снова осматриваете это место."))
            _ny_event_interact(event,players,manager,match,state)


def run_new_year_mode(players: list[Player], manager: AccountManager) -> None:
    # Миграция старых аккаунтов: Яйцекрад никогда не должен жить в постоянном инвентаре.
    _ny_remove_egg_from_accounts(players, manager)
    print("\n========== НОВОГОДНИЙ РЕЖИМ ==========")
    match=MatchState("Новогодние земли","Новогодний",5,5,0,0); match.new_year_mode=True; match.shared_mana=20
    match.ny_players = players
    _load_account_consumables(match, players)
    match.ny_manager = manager
    for pl in players:
        pl.ny_manager = manager
    match.distance = 0
    state={"discovered":[],"by_clearing":{},"inspections":{}}
    for wave_no,wave in enumerate(NEW_YEAR_WAVES,1):
        run_new_year_clearing(players,manager,match,state,wave_no)
        print(f"\n========== НОВОГОДНЯЯ ВОЛНА {wave_no}/5 ==========")
        wave_to_fight = list(wave)
        if state.pop("ice_path_escape", False):
            removable = [i for i, enemy_name in enumerate(wave_to_fight)
                         if not ENEMY_DATA.get(enemy_name, {}).get("boss", False)]
            if removable:
                removed_index = random.choice(removable)
                removed_name = wave_to_fight.pop(removed_index)
                print(f"Ледяная дорожка сработала: {removed_name} отстал и не участвует в этой волне.")
            else:
                print("Ледяная дорожка не может обойти босса.")
        if not run_battle(players,wave_to_fight,match,manager,ambush=False,boss_battle=(wave_no==5)):
            _ny_remove_egg_from_accounts(players, manager)
            print("Новогоднее путешествие окончено поражением."); return
        match.distance = wave_no
        if getattr(match, "ny_warmth_waves", 0) > 0:
            match.ny_warmth_waves -= 1
        if wave_no<5:
            for pl in players:
                if not pl.dead: pl.heal(15)
            match.shared_mana+=10; print("Команда отдыхает: +15 HP живым участникам и +10 общей маны.")
    print("\nПосле победы над Пьяным Сантой-Романом вы отрезвляете его и празднуете вместе.")
    print("В последней комнате стоит невероятно красивый светящийся снежный шар.")
    if ask_menu("Потрясти снежный шар? Д — да, Н — нет: ",{"Д","Н"})=="Д":
        for pl in players:
            inv=pl.account.setdefault("inventory",[])
            if "Снежный шар" not in inv: inv.append("Снежный шар")
            if "Армянский йоу" not in inv: inv.append("Армянский йоу")
            skins = pl.account.setdefault("skins", [])
            if "Ебнутый снеговик Стасян" not in skins:
                skins.append("Ебнутый снеговик Стасян")
            pl.account["sip"]=int(pl.account.get("sip",0))+5
        _ny_remove_egg_from_accounts(players, manager)
        record_mode_completion(players, manager, "new_year")
        manager.save(); print("НОВОГОДНИЙ РЕЖИМ ПРОЙДЕН! Артефакт «Армянский йоу», +5 SIP и скин «Ебнутый снеговик Стасян».")
    else:
        _ny_remove_egg_from_accounts(players, manager)
        print("Снежный шар оставлен нетронутым. Прохождение не засчитано.")


# -------------------- ВНУТРИИГРОВОЙ МАГАЗИН --------------------
SHOP_CHEAP_SKINS = [
    "Roman-Дилдобан", "Roman Homestyle", "OG Стасян", "Zombie Роман", "Chestiboy",
    "Мини-Роман", "Колобокман", "Зараженный форумом Мирон", "Мини-Стасян", "Мини-Мерон",
    "Old Роман", "Family Friandly Тимоха", "OG Чокобой", "Инвалидовас", "Ebani Ромчег",
]
SHOP_UNCOMMON_SKINS = ["Жирон", "Кудесник Стасян", "Стильный Ромчег"]
SHOP_FEDUK_LOTS = ["Прекрасный скин", "Изумительный скин", "Очаровательный скин", "Великолепный скин"]
SHOP_AD_LINE = "Брат, нажми МФ, чтоб перейти в магазин ФедукаАнальногоЧервя, Брат"

# Соответствие скинов персонажам. Ebani Ромчег также является старой покупкой Шкипера.
SKIN_CHARACTER_MAP = {
    "Roman-Дилдобан": "Ромчег", "Roman Homestyle": "Ромчег", "Zombie Роман": "Ромчег",
    "Мини-Роман": "Ромчег", "Колобокман": "Ромчег", "Old Роман": "Ромчег",
    "Ebani Ромчег": "Ромчег", "Стильный Ромчег": "Ромчег",
    "OG Стасян": "Стасян", "Мини-Стасян": "Стасян", "Кудесник Стасян": "Стасян",
    "Chestiboy": "Чокобой", "OG Чокобой": "Чокобой", "Инвалидовас": "Чокобой",
    "Зараженный форумом Мирон": "Мерон", "Мини-Мерон": "Мерон", "Жирон": "Мерон",
    "Family Friandly Тимоха": "Тимоха",
    "Федук Новогодняя Конфетка": "Чокобой",
    "Ледяной Роман": "Ромчег",
    "Замороженный Тимоха": "Тимоха",
    "Санта Телеведущий Стасян": "Стасян",
    "Ледяной Пингвин Шкипер": "Шкипер",
    "Новогодний Стасян": "Стасян",
    "Ебнутый снеговик Стасян": "Стасян",
    "Новогодний Чокобой": "Чокобой",
    "Санта Телеведущий cosplay на Шкипера": "Шкипер",
    "Снеговик Тимоха": "Тимоха",
    "Пьяный Санта Роман": "Ромчег",
    "Ухаревский шкипер": "Шкипер",
    "Стасян послушаев": "Стасян",
    "Сенькабой": "Чокобой",
    "Набокные Времена": "Стасян",
    "Фотосессия": "Стасян",
    "Фестиваль красной краски Холли": "Стасян",
    "Капоэйра тайм": "Стасян",
    "Prime Time": "Стасян",
    "Рваный стиль": "Ромчег",
    "Мама купила новую куртку": "Ромчег",
    "Первое прикосновение к монетке": "Ромчег",
    "Главный Боец S&I": "Ромчег",
    "Бог Матершины": "Ромчег",
}

MASTERY_SKINS: dict[str, dict[int, str]] = {
    "Стасян": {
        10: "Набокные Времена", 20: "Фотосессия",
        30: "Фестиваль красной краски Холли", 40: "Капоэйра тайм", 50: "Prime Time",
    },
    "Ромчег": {
        10: "Рваный стиль", 20: "Мама купила новую куртку",
        30: "Первое прикосновение к монетке", 40: "Главный Боец S&I", 50: "Бог Матершины",
    },
}


def _mastery_wins_needed(level: int) -> int:
    if level < 15:
        return 1
    if level < 40:
        return 2
    return 3


def _record_character_mastery(player: Player, manager: AccountManager) -> None:
    account = player.account
    if account.get('_guest'):
        return
    mastery_all = account.setdefault('character_mastery', {})
    state = mastery_all.setdefault(player.character, {'level': 0, 'wins': 0})
    level = max(0, min(50, int(state.get('level', 0))))
    wins = max(0, int(state.get('wins', 0))) + 1
    while level < 50 and wins >= _mastery_wins_needed(level):
        wins -= _mastery_wins_needed(level)
        level += 1
        skin = MASTERY_SKINS.get(player.character, {}).get(level)
        if skin:
            owned = account.setdefault('skins', [])
            if skin not in owned:
                owned.append(skin)
                print(f'{player.display_account_name()}: мастери {player.character} достигло {level}/50! Получен уникальный скин «{skin}».')
    state['level'] = level
    state['wins'] = wins if level < 50 else 0
    manager.save()


def run_mastery_page(account_name: str, account: dict[str, Any]) -> None:
    print('\n========== МАСТЕРИ ПЕРСОНАЖЕЙ ==========')
    mastery_all = account.setdefault('character_mastery', {})
    for character in ALL_CHARACTERS:
        state = mastery_all.get(character, {})
        level = max(0, min(50, int(state.get('level', 0))))
        wins = max(0, int(state.get('wins', 0)))
        if level >= 50:
            progress = 'МАКСИМУМ'
        else:
            need = _mastery_wins_needed(level)
            progress = f'{wins}/{need} побед до следующего уровня'
        print(f'- {character}: {level}/50 ({progress})')
        for milestone, skin in MASTERY_SKINS.get(character, {}).items():
            status = 'получен' if skin in account.get('skins', []) else 'ещё не получен'
            print(f'    {milestone} ур. — {skin}: {status}')
    pause()


def load_shop_state() -> dict[str, Any]:
    """Инициализирует дату запуска версии с магазином ровно один раз."""
    try:
        state = json.loads(SHOP_STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(state, dict) and state.get("first_launch_date"):
            date.fromisoformat(str(state["first_launch_date"]))
            return state
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        pass
    state = {"first_launch_date": date.today().isoformat()}
    temp = SHOP_STATE_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(SHOP_STATE_FILE)
    return state


def shop_cycle_day(today: date, first_launch_date: str) -> int:
    start = date.fromisoformat(first_launch_date)
    return ((today - start).days % 8) + 1


def _shop_cycle_seed(first_launch_date: str, cycle_number: int) -> int:
    return sum(ord(ch) for ch in first_launch_date) * 1009 + cycle_number * 7919


def get_daily_shop_stock(today: date, first_launch_date: str) -> tuple[int, list[tuple[str, int]]]:
    """Общий для всех аккаунтов ассортимент; редкие скины гарантируются на парный день."""
    day_number = shop_cycle_day(today, first_launch_date)
    days_since_start = (today - date.fromisoformat(first_launch_date)).days
    cycle_number = days_since_start // 8
    rng = random.Random(_shop_cycle_seed(first_launch_date, cycle_number))
    day1_rare = rng.random() < 0.5
    day3_rare = rng.random() < 0.5
    day5_rare = rng.random() < 0.5
    cheap_groups = {
        1: SHOP_CHEAP_SKINS[:6], 2: SHOP_CHEAP_SKINS[:6],
        3: SHOP_CHEAP_SKINS[6:9], 4: SHOP_CHEAP_SKINS[6:9],
        5: SHOP_CHEAP_SKINS[9:12], 6: SHOP_CHEAP_SKINS[9:12],
        7: SHOP_CHEAP_SKINS[12:15], 8: [],
    }
    stock = [(name, 10) for name in cheap_groups[day_number]]
    if day_number == 1 and day1_rare:
        stock.append(("Жирон", 17))
    elif day_number == 2 and not day1_rare:
        stock.append(("Жирон", 17))
    elif day_number == 3 and day3_rare:
        stock.append(("Кудесник Стасян", 17))
    elif day_number == 4 and not day3_rare:
        stock.append(("Кудесник Стасян", 17))
    elif day_number == 5 and day5_rare:
        stock.append(("Стильный Ромчег", 17))
    elif day_number == 6 and not day5_rare:
        stock.append(("Стильный Ромчег", 17))
    elif day_number == 7:
        pass
    elif day_number == 8:
        stock = [("Жирон", 17), ("Кудесник Стасян", 17), ("Стильный Ромчег", 17)]
    return day_number, stock


def _ensure_feduk_account(manager: "AccountManager") -> dict[str, Any]:
    name = "FedukAnalniyCherv"
    if name not in manager.accounts:
        manager.accounts[name] = {
            "password": None, "characters": [], "sip": 0, "inventory": [],
            "consumables": {},
            "skins": [], "equipped_skins": {}, "progress": {"classic_acts": 0, "zombie_acts": 0},
            "classic_act_rewards": [], "completions": {"classic": 0, "zombie": 0, "new_year": 0},
            "stats": {"endless_max_branches": 0},
            "titles": ["Брат", "Брат брата", "Брат всех братьев"],
            "favorite_title": None, "si_pass_paid": False, "si_pass_progress": 0, "si_pass_pending_bonus_sip": 0,
            "si_pass_claimed": [], "si_pass_paid_claimed": [], "feduk_pass_owned": False, "feduk_pass_progress": 0,
            "feduk_pass_claimed": [], "feduk_pass_auto_awarded": [], "daily_reward_claimed": [], "upgrade_fragments": 0,
        }
    return manager.accounts[name]


def _shop_add_ads() -> None:
    for _ in range(3):
        print(SHOP_AD_LINE)


def _purchase_skin(account: dict[str, Any], skin_name: str, price: int, manager: "AccountManager") -> bool:
    if account.get("_guest"):
        print("Гостевой аккаунт не сохраняет покупки.")
        return False
    if int(account.get("sip", 0)) < price:
        print("Недостаточно SIP.")
        return False
    account["sip"] = int(account.get("sip", 0)) - price
    account.setdefault("skins", []).append(skin_name)  # Дубликаты разрешены.
    manager.save()
    print(f"Покупка совершена: {skin_name}. Остаток: {account['sip']} SIP.")
    return True


def _purchase_sip(account: dict[str, Any], price: int, manager: AccountManager) -> bool:
    if account.get("_guest"):
        print("Гостевой аккаунт не сохраняет покупки.")
        return False
    if int(account.get("sip", 0)) < price:
        print("Недостаточно SIP.")
        return False
    account["sip"] = int(account.get("sip", 0)) - price
    manager.save()
    return True


def _owned_character_names(account: dict[str, Any]) -> set[str]:
    return {normalize_character(str(x)) for x in account.get("characters", [])}


def _unlock_random_character(account: dict[str, Any]) -> str | None:
    locked = [name for name in ALL_CHARACTERS if normalize_character(name) not in _owned_character_names(account)]
    if not locked:
        print("Все персонажи уже открыты.")
        return None
    character = random.choice(locked)
    account.setdefault("characters", []).append(character)
    print(f"Открыт персонаж: {character}!")
    return character


def _open_crate(account: dict[str, Any], rarity: str, *, ordinary_pool: bool = False) -> str:
    crate_label = f"{rarity}!" if str(rarity).casefold().startswith("ящик ") else f"{rarity} ящик!"
    print(f"\nВы получили {crate_label}")
    try:
        input("Enter чтобы открыть")
    except (EOFError, KeyboardInterrupt):
        raise UserQuit
    ordinary = ["1 SIP", "Ничего", "1 SIP", "Ничего", "2 SIP", "1 SIP", "Ничего", "Рандомный персонаж", "15 обломков улучшения"]
    # Пятый пункт редкого ящика вырезан; оставлены только десять действующих исходов.
    rare = ["2 SIP", "1 SIP", "3 SIP", "Ничего", "Ничего", "1 SIP", "Рандомный персонаж", "1 SIP", "Ничего", "30 обломков улучшения"]
    if rarity.casefold() in {"легендарный новогодний", "легендарный новогодний ящик"}:
        reward = random.choice(["Ухаревский шкипер", "Стасян послушаев", "Сенькабой"])
        account.setdefault("skins", []).append(reward)
        print(f"В ящике выпал скин: {reward}!")
        return reward
    reward = random.choice(ordinary if ordinary_pool or rarity == "Обычный" else rare)
    if reward.endswith("SIP"):
        amount = int(reward.split()[0])
        account["sip"] = int(account.get("sip", 0)) + amount
        print(f"В ящике: +{amount} SIP!")
    elif reward == "Рандомный персонаж":
        character = _unlock_random_character(account)
        if character is None:
            account["sip"] = int(account.get("sip", 0)) + 20
            print("Все персонажи уже открыты. Вместо персонажа вы получаете +20 SIP!")
    elif reward.endswith("обломков улучшения"):
        amount = int(reward.split()[0])
        account["upgrade_fragments"] = int(account.get("upgrade_fragments", 0)) + amount
        print(f"В ящике: +{amount} обломков улучшения!")
    else:
        print("В ящике ничего не оказалось.")
    return reward


def _purchase_crate(account: dict[str, Any], price: int, manager: AccountManager,
                    rarity: str, *, ordinary_pool: bool = False, feduk_payment: bool = False) -> bool:
    if not _purchase_sip(account, price, manager):
        return False
    if feduk_payment:
        feduk = _ensure_feduk_account(manager)
        feduk["sip"] = int(feduk.get("sip", 0)) + price
    _open_crate(account, rarity, ordinary_pool=ordinary_pool)
    manager.save()
    return True


def run_feduk_shop(manager: "AccountManager", account_name: str, account: dict[str, Any]) -> None:
    print("\n========== МАГАЗИН ФЕДУКААНАЛЬНОГОЧЕРВЯ ==========")
    feduk_account = _ensure_feduk_account(manager)
    lots = [
        ("Ультраредкий ящик", 10, "Ультраредкий"),
        ("Невероятно редкий ящик", 20, "Невероятно редкий"),
        ("Редчайший ящик", 30, "Редчайший"),
        ("Ящик богов", 40, "Ящик богов"),
        ("Лучший во вселенной ящик", 50, "Лучший во вселенной"),
        ("Feduk Pass", 65, "pass"),
    ]
    while True:
        print(f"Ваш баланс: {account.get('sip', 0)} SIP")
        for i, (name, price, _) in enumerate(lots, 1):
            suffix = " (уже куплен)" if name == "Feduk Pass" and account.get("feduk_pass_owned") else ""
            print(f"{i}. {name} — {price} SIP{suffix}")
        print("0. Назад")
        choice = ask_menu("Выберите лот: ", {"0", "1", "2", "3", "4", "5", "6"})
        if choice == "0":
            return
        name, price, rarity = lots[int(choice) - 1]
        if rarity == "pass":
            if account.get("feduk_pass_owned"):
                print("Feduk Pass уже приобретён.")
                continue
            if not _purchase_sip(account, price, manager):
                continue
            account["feduk_pass_owned"] = True
            account["feduk_pass_progress"] = 0
            feduk_account["sip"] = int(feduk_account.get("sip", 0)) + price
            manager.save()
            print("Feduk Pass открыт! Уровень 0/65.")
        else:
            _purchase_crate(account, price, manager, rarity, ordinary_pool=True, feduk_payment=True)
            print(f"{price} SIP перечислено на аккаунт FedukAnalniyCherv.")


def run_shop(manager: "AccountManager", account_name: str, account: dict[str, Any], shop_state: dict[str, Any]) -> None:
    _shop_add_ads()
    while True:
        day_number, stock = get_daily_shop_stock(date.today(), shop_state["first_launch_date"])
        print("\n========== ВНУТРИИГРОВОЙ МАГАЗИН ==========")
        print(f"День ротации: {day_number}/8 | Баланс: {account.get('sip', 0)} SIP")
        print("\nПостоянные товары:")
        print("П. Обычный ящик — 2 SIP")
        print("Р. Редкий ящик — 4 SIP")
        print("С. S&I Pass — 120 SIP" + (" (уже куплен)" if account.get("si_pass_paid") else ""))
        print("0. Назад")
        print("1. Случайный персонаж — 20 SIP")
        for i, (skin, price) in enumerate(stock, 2):
            print(f"{i}. {skin} — {price} SIP")
        print("МФ. Магазин ФедукаАнальногоЧервя")
        valid = {"0", "1", "П", "Р", "С", "МФ"} | {str(i) for i in range(2, len(stock) + 2)}
        choice = ask_menu("Выберите товар: ", valid)
        if choice == "0":
            break
        if choice == "МФ":
            run_feduk_shop(manager, account_name, account)
            continue
        if choice == "П":
            _purchase_crate(account, 2, manager, "Обычный")
            continue
        if choice == "Р":
            _purchase_crate(account, 4, manager, "Редкий")
            continue
        if choice == "С":
            if account.get("si_pass_paid"):
                print("Платный S&I Pass уже приобретён.")
            elif _purchase_sip(account, 120, manager):
                account["si_pass_paid"] = True
                manager.save()
                print("Платный S&I Pass приобретён! Теперь на каждом уровне доступны обе награды.")
            continue
        if choice == "1":
            if account.get("_guest"):
                print("Гостевой аккаунт не сохраняет покупки.")
                continue
            if int(account.get("sip", 0)) < 20:
                print("Недостаточно SIP.")
                continue
            locked = [name for name in ALL_CHARACTERS if normalize_character(name) not in _owned_character_names(account)]
            if not locked:
                print("У вас уже открыты все персонажи. SIP не списаны.")
                continue
            character = random.choice(locked)
            account["sip"] = int(account.get("sip", 0)) - 20
            account.setdefault("characters", []).append(character)
            manager.save()
            print(f"Вы открыли персонажа: {character}!")
            continue
        skin, price = stock[int(choice) - 2]
        _purchase_skin(account, skin, price, manager)
    _shop_add_ads()


# -------------------- S&I PASS / FEDUK PASS / DAILY REWARDS --------------------
SI_PASS_END = date(2026, 12, 31)
DAILY_REWARD_START = date(2026, 12, 7)

# На уровнях 1–10 требуется по одной победе, на уровнях 11–15 — по две.
def si_pass_level(progress: int) -> int:
    progress = max(0, int(progress))
    if progress < 10:
        return progress
    return min(15, 10 + (progress - 10) // 2)


SI_PASS_REWARDS: list[tuple[list[tuple[str, Any]], list[tuple[str, Any]]]] = [
    ([('sip', 3)], [('character_choice', None), ('krampus', 1)]),
    ([('crate', 'Обычный')], [('crate', 'Редкий')]),
    ([('sip', 2)], [('fragments', 40)]),
    ([('item', 'Мандарин')], [('item', 'Заветный Макгаффин')]),
    ([('sip', 5)], [('skin_choice', 10)]),
    ([], [('title', 'Merry Christmas')]),
    ([('sip', 3)], [('krampus', 2)]),
    ([('skin', 'Федук Новогодняя Конфетка')], [('sip', 15)]),
    ([('title', 'Девятый')], [('title', 'ыыыы оверпреси мокшоме')]),
    ([('random_character', None)], [('krampus', 3)]),
    ([('artifact', 'Елочная Игрушка')], []),
    ([], [('skin', 'Ледяной Роман')]),
    ([('title', 'Санта калус')], [('krampus', 4), ('fragments', 40)]),
    ([('skin', 'Замороженный Тимоха')], [('skin', 'Санта Телеведущий Стасян')]),
    ([('skin', 'Ледяной Пингвин Шкипер')], [('krampus', 'Финальный уровень')]),
]

DAILY_REWARDS: list[tuple[str, tuple[str, Any]]] = [
    ('Новогодний Стасян', ('skin', 'Новогодний Стасян')),
    ('+2 SIP', ('sip', 2)),
    ('Обычный ящик', ('crate', 'Обычный')),
    ('20 обломков улучшения', ('fragments', 20)),
    ('Расходник «Оливье»', ('item', 'Оливье')),
    ('+3 SIP', ('sip', 3)),
    ('Новогодний Чокобой', ('skin', 'Новогодний Чокобой')),
    ('Редкий ящик', ('crate', 'Редкий')),
    ('Артефакт «S&I Новый год 2026»', ('artifact', 'S&I Новый год 2026')),
    ('Титул «Новогодняя Легенда»', ('title', 'Новогодняя Легенда')),
    ('Случайный персонаж', ('random_character', None)),
    ('Санта Телеведущий cosplay на Шкипера', ('skin', 'Санта Телеведущий cosplay на Шкипера')),
    ('Заветный Макгаффин ×2', ('item_count', ('Заветный Макгаффин', 2))),
    ('30 обломков улучшения', ('fragments', 30)),
    ('Редкий ящик', ('crate', 'Редкий')),
    ('+4 SIP', ('sip', 4)),
    ('Снеговик Тимоха', ('skin', 'Снеговик Тимоха')),
    ('Титул «Новый год как в первый раз»', ('title', 'Новый год как в первый раз')),
    ('+5 SIP', ('sip', 5)),
    ('Пьяный Санта Роман', ('skin', 'Пьяный Санта Роман')),
    # Для этого ящика отдельная таблица выпадения пока не задана; временно используется пул редкого ящика.
    ('Легендарный Новогодний Ящик', ('crate', 'Легендарный Новогодний')),
    ('+25 SIP', ('sip', 25)),
    ('Доступ к прокачке армора Шкипера', ('unlock_skipper_armor', None)),
]


def _add_title(account: dict[str, Any], title: str) -> None:
    titles = account.setdefault('titles', [])
    if title not in titles:
        titles.append(title)
        print(f'Получен титул: {title}!')
    else:
        print(f'Титул «{title}» у вас уже есть.')


def _grant_reward(account: dict[str, Any], reward: tuple[str, Any], manager: AccountManager,
                  *, account_name: str = '') -> str:
    kind, value = reward
    if kind == 'sip':
        amount = int(value)
        account['sip'] = int(account.get('sip', 0)) + amount
        return f'+{amount} SIP'
    if kind == 'crate':
        rarity = str(value)
        _open_crate(account, rarity, ordinary_pool=False)
        return f'{rarity} ящик'
    if kind == 'fragments':
        account['upgrade_fragments'] = int(account.get('upgrade_fragments', 0)) + int(value)
        print(f'Получено {value} обломков улучшения. Всего: {account["upgrade_fragments"]}.')
        return f'{value} обломков улучшения'
    if kind == 'item':
        item_name = str(value)
        stock = account.setdefault('consumables', {})
        # Название из награды пасса приводим к игровому имени предмета.
        if item_name.casefold() in {"заветный макгаффин", "макгаффин"}:
            item_name = "МакГаффин"
        stock[item_name] = int(stock.get(item_name, 0)) + 1
        print(f'В запас расходников добавлено: {item_name} ×1. Всего: {stock[item_name]}.')
        return item_name
    if kind == 'artifact':
        add_permanent_item(account, str(value))
        print(f'В постоянный инвентарь добавлен артефакт: {value}.')
        return str(value)
    if kind == 'item_count':
        item_name, count = value
        item_name = str(item_name)
        if item_name.casefold() in {"заветный макгаффин", "макгаффин"}:
            item_name = "МакГаффин"
        stock = account.setdefault('consumables', {})
        stock[item_name] = int(stock.get(item_name, 0)) + int(count)
        print(f'В запас расходников добавлено: {item_name} ×{count}.')
        return f'{item_name} ×{count}'
    if kind == 'skin':
        skin = str(value)
        account.setdefault('skins', []).append(skin)
        print(f'Получен скин: {skin}.')
        return skin
    if kind == 'skin_choice':
        choices = list(SHOP_CHEAP_SKINS)
        print('Выберите любой скин стоимостью не более 10 SIP:')
        for i, skin in enumerate(choices, 1):
            print(f'{i}. {skin}')
        n = safe_int(ask('Номер скина: '), 1, len(choices))
        while n is None:
            print('Неверный номер.')
            n = safe_int(ask('Номер скина: '), 1, len(choices))
        skin = choices[n - 1]
        account.setdefault('skins', []).append(skin)
        print(f'Получен скин: {skin}.')
        return skin
    if kind == 'title':
        _add_title(account, str(value))
        return f'титул «{value}»'
    if kind == 'random_character':
        character = _unlock_random_character(account)
        return f'персонаж {character}' if character else 'все персонажи уже открыты'
    if kind == 'character_choice':
        locked = [name for name in ALL_CHARACTERS if normalize_character(name) not in _owned_character_names(account)]
        if not locked:
            print('Все персонажи уже открыты; выбор персонажа пропущен.')
            return 'персонажи уже открыты'
        print('Выберите персонажа:')
        for i, name in enumerate(locked, 1):
            print(f'{i}. {name}')
        n = safe_int(ask('Номер персонажа: '), 1, len(locked))
        while n is None:
            print('Неверный номер.')
            n = safe_int(ask('Номер персонажа: '), 1, len(locked))
        character = locked[n - 1]
        account.setdefault('characters', []).append(character)
        print(f'Открыт персонаж: {character}!')
        return f'персонаж {character}'
    if kind == 'krampus':
        item = f'Крампус Мирон — {value}'
        add_permanent_item(account, item)
        print(f'Получено улучшение: {item}.')
        return item
    if kind == 'unlock_skipper_armor':
        account['skipper_armor_unlocked'] = True
        print('Открыта возможность прокачивать армор Шкипера!')
        return 'доступ к прокачке армора Шкипера'
    if kind == 'unlock_character':
        character = str(value)
        if normalize_character(character) not in _owned_character_names(account):
            account.setdefault('characters', []).append(character)
            print(f'Персонаж {character} открыт! Теперь его можно выбирать и прокачивать ему армор.')
        else:
            print(f'Персонаж {character} уже открыт.')
        return f'персонаж {character}'
    return 'нет награды'


def _daily_day(today: date) -> int:
    return (today - DAILY_REWARD_START).days + 1


def _try_daily_reward(account: dict[str, Any], account_name: str, manager: AccountManager) -> bool:
    today = date.today()
    day_no = _daily_day(today)
    if not (1 <= day_no <= len(DAILY_REWARDS)):
        return False
    today_key = today.isoformat()
    claimed = account.setdefault('daily_reward_claimed', [])
    if today_key in claimed:
        return False
    description, reward = DAILY_REWARDS[day_no - 1]
    print('\nПоздравляем! Вы совершили свою первую победу за сегодня.')
    _grant_reward(account, reward, manager, account_name=account_name)
    print(f'За это вы получаете: {description}!')
    claimed.append(today_key)
    manager.save()
    return True


def _record_pass_progress(players: list[Player], manager: AccountManager, points: int = 1,
                          *, daily_eligible: bool = True) -> None:
    seen: set[int] = set()
    for player in players:
        account = player.account
        if id(account) in seen or account.get('_guest'):
            continue
        seen.add(id(account))
        old_level = si_pass_level(int(account.get('si_pass_progress', 0)))
        earned_points = max(0, int(points))
        for _ in range(earned_points):
            current_level = si_pass_level(int(account.get('si_pass_progress', 0)))
            if current_level < 15:
                account['si_pass_progress'] = min(20, int(account.get('si_pass_progress', 0)) + 1)
            else:
                account['si_pass_pending_bonus_sip'] = int(account.get('si_pass_pending_bonus_sip', 0)) + 1
        new_level = si_pass_level(int(account.get('si_pass_progress', 0)))
        if new_level > old_level:
            print('Вы получили новый уровень S&I Pass! Перейдите во вкладку S&I Pass в главном меню, чтоб забрать награду.')
        elif earned_points and old_level >= 15:
            print('За победу после 15-го уровня S&I Pass начислен дополнительный +1 SIP. Заберите его во вкладке S&I Pass.')
        if account.get('feduk_pass_owned'):
            account['feduk_pass_progress'] = min(65, int(account.get('feduk_pass_progress', 0)) + earned_points)
            feduk_level = int(account['feduk_pass_progress'])
            if feduk_level >= 64 and 64 not in account.setdefault('feduk_pass_auto_awarded', []):
                account['sip'] = int(account.get('sip', 0)) + 1
                account['feduk_pass_auto_awarded'].append(64)
                print(f'{player.display_account_name()}: Feduk Pass, уровень 64 — +1 SIP!')
            if feduk_level >= 65 and 65 not in account.setdefault('feduk_pass_auto_awarded', []):
                _add_title(account, 'Брат')
                account['feduk_pass_auto_awarded'].append(65)
                print(f'{player.display_account_name()}: Feduk Pass, уровень 65 — титул «Брат»!')
        if daily_eligible:
            _try_daily_reward(account, player.display_account_name(), manager)
    manager.save()


def _award_endless_milestones(players: list[Player], manager: AccountManager, match: MatchState) -> None:
    awarded = getattr(match, '_pass_milestones_awarded', set())
    for threshold in (10, 20):
        if match.branch_count >= threshold and threshold not in awarded:
            awarded.add(threshold)
            _record_pass_progress(players, manager, 1, daily_eligible=(threshold == 10))
            if threshold == 10:
                print('Endless: засчитан прогресс пропусков и ежедневная награда за 10 развилок.')
            else:
                print('Endless: засчитан второй прогресс S&I Pass за 20 развилок.')
    match._pass_milestones_awarded = awarded


def record_mode_completion(players: list[Player], manager: AccountManager, mode: str) -> None:
    """Учитывает только фактически завершённый режим и сезонный прогресс."""
    seen: set[int] = set()
    unique_players: list[Player] = []
    for player in players:
        account = player.account
        marker = id(account)
        if marker in seen:
            continue
        seen.add(marker)
        unique_players.append(player)
        _record_character_mastery(player, manager)
        counters = account.setdefault('completions', {})
        counters[mode] = int(counters.get(mode, 0)) + 1
    if mode in {'classic', 'zombie', 'new_year', 'armor'}:
        _record_pass_progress(unique_players, manager, 1, daily_eligible=True)
    manager.save()


def choose_favorite_title(account: dict[str, Any], manager: AccountManager) -> None:
    titles = list(account.get('titles', []))
    if not titles:
        print('У вас пока нет титулов.')
        return
    print('\n========== ЛЮБИМЫЙ ТИТУЛ ==========')
    print('0. Не использовать титул')
    for i, title in enumerate(titles, 1):
        marker = ' [выбран]' if title == account.get('favorite_title') else ''
        print(f'{i}. {title}{marker}')
    n = safe_int(ask('Выберите титул: '), 0, len(titles))
    if n is None:
        print('Неверный номер; титул не изменён.')
        return
    account['favorite_title'] = titles[n - 1] if n else None
    manager.save()
    print(f'Любимый титул: {account.get("favorite_title") or "не выбран"}.')


def _pass_reward_text(rewards: list[tuple[str, Any]]) -> str:
    if not rewards:
        return '—'
    names = []
    for kind, value in rewards:
        if kind == 'sip': names.append(f'+{value} SIP')
        elif kind == 'crate': names.append(f'{value} ящик')
        elif kind == 'fragments': names.append(f'{value} обломков улучшения')
        elif kind == 'item': names.append(str(value))
        elif kind == 'artifact': names.append(f'Артефакт «{value}»')
        elif kind == 'skin': names.append(f'Скин «{value}»')
        elif kind == 'skin_choice': names.append('Любой скин до 10 SIP')
        elif kind == 'title': names.append(f'Титул «{value}»')
        elif kind == 'random_character': names.append('Случайный персонаж')
        elif kind == 'character_choice': names.append('Персонаж на выбор')
        elif kind == 'krampus': names.append(f'Крампус Мирон: {value}')
    return ' + '.join(names)


def run_feduk_pass_page(manager: AccountManager, account_name: str, account: dict[str, Any]) -> None:
    if not account.get('feduk_pass_owned'):
        print('ПОКА НЕ ДОСТУПНО, БРАТ, КУПИ ЗА 65 SIP, БРАТ И УЗНАЕШЬ. В МАГАЗЕ ВВЕДИ МФ, БРАТ!')
        if ask_menu('МФ — перейти в магазин Федука | 0 — назад: ', {'МФ', '0'}) == 'МФ':
            run_feduk_shop(manager, account_name, account)
        return
    level = min(65, int(account.get('feduk_pass_progress', 0)))
    claimed = set(account.get('feduk_pass_claimed', []))
    print(f'\n========== FEDUK PASS: {level}/65 ==========')
    for i in range(1, 66):
        reward = '+1 SIP' if i == 64 else ('Титул «Брат»' if i == 65 else '—')
        status = 'получено' if i in claimed or i in account.get('feduk_pass_auto_awarded', []) else ('доступно' if i <= level and i in {64, 65} else 'не получено')
        print(f'{i}. {reward} — {status}')
    n = safe_int(ask('Номер награды для получения (0 — назад): '), 0, 65)
    if n is None or n == 0:
        return
    if n > level:
        print('Этот уровень ещё не открыт.')
    elif n in {64, 65}:
        if n in claimed or n in account.get('feduk_pass_auto_awarded', []):
            print('Эта награда уже получена.')
        else:
            # Автовыдача на 64/65 уровне; этот блок оставлен для совместимости со старыми сохранениями.
            if n == 64:
                account['sip'] = int(account.get('sip', 0)) + 1
            else:
                _add_title(account, 'Брат')
            account.setdefault('feduk_pass_claimed', []).append(n)
            account.setdefault('feduk_pass_auto_awarded', []).append(n)
            manager.save()
    else:
        print('На этом уровне награды не предусмотрено.')


def _show_si_pass_track(manager: AccountManager, account_name: str, account: dict[str, Any], *, paid_track: bool) -> None:
    level = si_pass_level(int(account.get('si_pass_progress', 0)))
    claimed_key = 'si_pass_paid_claimed' if paid_track else 'si_pass_claimed'
    claimed = set(account.get(claimed_key, []))
    track_name = 'платная версия' if paid_track else 'бесплатная версия'
    print(f"\n========== S&I PASS ({track_name.upper()}) ==========")
    print(f'Уровень: {level}/15')
    for i, (free_reward, paid_reward) in enumerate(SI_PASS_REWARDS, 1):
        rewards = paid_reward if paid_track else free_reward
        if i in claimed:
            status = 'получено'
        elif i <= level and date.today() <= SI_PASS_END:
            status = 'ожидает получения'
        else:
            status = 'не открыто'
        print(f'{i}. {_pass_reward_text(rewards)} — {status}')
    if date.today() > SI_PASS_END:
        print('Срок S&I Pass закончился 31 декабря 2026 года. Неполученные награды сгорели.')
        return
    print('Чтобы забрать награды, нажмите Enter.')
    ask('')
    _claim_all_si_pass_rewards(manager, account_name, account, include_paid=bool(account.get('si_pass_paid')))


def _claim_all_si_pass_rewards(manager: AccountManager, account_name: str, account: dict[str, Any], *, include_paid: bool) -> None:
    level = si_pass_level(int(account.get('si_pass_progress', 0)))
    if date.today() > SI_PASS_END:
        print('Срок S&I Pass закончился 31 декабря 2026 года. Неполученные награды сгорели.')
        return
    free_claimed = set(account.get('si_pass_claimed', []))
    paid_claimed = set(account.get('si_pass_paid_claimed', []))
    pending_free = [n for n in range(1, level + 1) if n not in free_claimed]
    pending_paid = [n for n in range(1, level + 1) if include_paid and account.get('si_pass_paid') and n not in paid_claimed]
    bonus_sip = max(0, int(account.get('si_pass_pending_bonus_sip', 0)))
    if not pending_free and not pending_paid and bonus_sip <= 0:
        print('Нет доступных наград.')
        return
    for n in pending_free:
        print(f'Награда бесплатного уровня {n}:')
        for reward in SI_PASS_REWARDS[n - 1][0]:
            _grant_reward(account, reward, manager, account_name=account_name)
        account.setdefault('si_pass_claimed', []).append(n)
    for n in pending_paid:
        print(f'Награда платного уровня {n}:')
        for reward in SI_PASS_REWARDS[n - 1][1]:
            _grant_reward(account, reward, manager, account_name=account_name)
        account.setdefault('si_pass_paid_claimed', []).append(n)
    if bonus_sip:
        account['sip'] = int(account.get('sip', 0)) + bonus_sip
        account['si_pass_pending_bonus_sip'] = 0
        print(f'Получено бонусом за победы после 15-го уровня: +{bonus_sip} SIP.')
    manager.save()
    print('Все накопившиеся награды S&I Pass получены!')


def _show_daily_rewards_calendar(account: dict[str, Any]) -> None:
    """Показывает календарь ежедневных наград и их состояние для аккаунта."""
    today = date.today()
    claimed_dates = set(account.get('daily_reward_claimed', []))
    print('\n========== ЕЖЕДНЕВНЫЕ НАГРАДЫ ==========' )
    print('Дата       | Награда | Статус')
    for day_no, (description, _reward) in enumerate(DAILY_REWARDS):
        reward_date = DAILY_REWARD_START + timedelta(days=day_no)
        date_key = reward_date.isoformat()
        if date_key in claimed_dates:
            status = 'получено'
        elif reward_date < today:
            status = 'упущено'
        else:
            # Сегодняшняя награда ждёт первой победы; будущие ещё не наступили.
            status = 'ещё не вышло'
        print(f'{reward_date.strftime("%d.%m.%Y")} | {description} | {status}')


def run_daily_rewards_page(account: dict[str, Any]) -> None:
    _show_daily_rewards_calendar(account)
    today = date.today()
    day_no = _daily_day(today)
    claimed = set(account.get('daily_reward_claimed', []))
    if 1 <= day_no <= len(DAILY_REWARDS):
        today_key = today.isoformat()
        if today_key in claimed:
            print('\nСегодняшняя награда уже получена.')
        else:
            print('\nСегодняшняя награда будет автоматически выдана после первой победы за день.')
    else:
        print('\nСейчас ежедневная серия не активна.')
    pause()


def run_si_pass_page(manager: AccountManager, account_name: str, account: dict[str, Any]) -> None:
    while True:
        print('\n========== S&I PASS ==========' )
        level = si_pass_level(int(account.get('si_pass_progress', 0)))
        print(f'Общий уровень: {level}/15')
        print('1. S&I Pass (бесплатная версия)')
        valid = {'0', '1', '3'}
        if account.get('si_pass_paid'):
            print('2. S&I Pass (платная версия)')
            valid.add('2')
        print('3. Feduk Pass — 65 уровней')
        print('0. Назад')
        choice = ask_menu('Выберите пропуск: ', valid)
        if choice == '0':
            return
        if choice == '1':
            _show_si_pass_track(manager, account_name, account, paid_track=False)
        elif choice == '2' and account.get('si_pass_paid'):
            _show_si_pass_track(manager, account_name, account, paid_track=True)
        elif choice == '3':
            run_feduk_pass_page(manager, account_name, account)


def choose_skin_for_player(account_name: str, account: dict[str, Any], character: str) -> Optional[str]:
    if account_name.casefold() == "fedukanalniycherv":
        print("Федук: «пиши какой хочешь. 100% и такой найдется»")
        custom = ask("Название скина (пусто — обычный персонаж): ")
        return custom[:48] if custom else None
    owned = account.get("skins", [])
    # Для Шкипера исторически купленный Ebani Ромчег применяется к его персонажу.
    compatible = []
    for skin in owned:
        target = SKIN_CHARACTER_MAP.get(skin)
        if skin == "Ebani Ромчег" and account_name.casefold() == "шкипер":
            target = "Шкипер"
        if target == character:
            compatible.append(skin)
    print("Выберите скин:")
    print("0. Обычный персонаж")
    for i, skin in enumerate(compatible, 1):
        print(f"{i}. {skin}")
    choice = None
    while choice is None:
        choice = safe_int(ask(), 0, len(compatible))
        if choice is None:
            print("Неверный номер скина.")
    return compatible[choice - 1] if choice else None


def show_main_menu() -> str:
    print("\n========== ГЛАВНОЕ МЕНЮ ==========")
    print("1. Классика")
    print("2. Классика — Сюжет")
    print("3. Зомби")
    print("4. Зомби — Сюжет")
    print("5. Армор")
    print("6. Endless")
    print("7. Новогодний режим")
    print("8. Магазин")
    print("9. S&I Pass")
    print("10. Ежедневные награды")
    print("11. Мастери персонажей")
    print("Для выбора режима нажмите соответствующую цифру.")
    return ask_menu("> ", {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11"})


def choose_route(players: Optional[list[Player]] = None) -> tuple[str, str, int, int]:
    location = random.choices(["Город", "Поле", "Пустошь", "Тьма"], weights=[33, 33, 33, 1], k=1)[0]
    if location == "Тьма" and players and any(p.account.get("dark_route_completed", False) for p in players):
        print("Тьма уже пройдена одним из участников на его аккаунте. Выбирается другая локация.")
        location = random.choice(["Город", "Поле", "Пустошь"])
    print(f"\nВаша локация: {location}")
    if location == "Тьма":
        print("========== ВЫБОР МАРШРУТА ==========")
        for i in range(1, 11):
            print(f"{i}. Выход")
        print("Для выбора маршрута нажмите соответствующую цифру.")
        safe_int_loop = None
        while safe_int_loop is None:
            safe_int_loop = safe_int(ask(), 1, 10)
            if safe_int_loop is None:
                print("Введите число от 1 до 10.")
        length = random.choice([500, 600, 700])
        # В ТЗ не указано число развилок Тьмы; временно сопоставлено с
        # соответствующим по длине средним маршрутом (7/9/10).
        dark_branches = {500: 7, 600: 9, 700: 10}[length]
        return location, "Тёмный", length, dark_branches

    print("========== ВЫБОР МАРШРУТА ==========")
    print("1. Малый маршрут")
    print("2. Средний маршрут")
    print("3. Большой маршрут")
    print("Для выбора маршрута нажмите соответствующую цифру.")
    choice = ask_menu("> ", {"1", "2", "3", "4"})
    difficulty = {"1": "Малый", "2": "Средний", "3": "Большой"}[choice]
    length, branches = random.choice(ROUTES[location][difficulty])
    return location, difficulty, length, branches


def branch_probability(first_turn: bool, turns_remaining: int, branches_remaining: int) -> float:
    """Вероятность развилки; инвариант branches_remaining <= turns_remaining."""
    if branches_remaining <= 0:
        return 0.0
    if turns_remaining < branches_remaining:
        raise ValueError("Нарушен инвариант: развилок больше, чем оставшихся ходов")
    if first_turn:
        return 0.75
    if turns_remaining == branches_remaining:
        return 1.0
    if turns_remaining >= 1.3 * branches_remaining:
        return 0.30
    return 0.75


def endless_branch_probability(branches_passed: int) -> float:
    """В Endless стартовые 75%; каждые 10 пройденных развилок +1 п.п."""
    return min(1.0, (75 + max(0, branches_passed) // 10) / 100)


def endless_is_boss_branch(branch_number: int) -> bool:
    return branch_number > 0 and branch_number % 10 == 0


def grant_endless_path_heal(match: MatchState) -> Optional[str]:
    """После десяти пройденных развилок каждый участок без развилки даёт HP-хилку."""
    if match.branch_count < 10:
        return None
    item_name = random.choice(["Блин", "Пельмени", "Малая аптечка", "Большая аптечка"])
    add_temp_item(match, item_name)
    return item_name


def grant_endless_shadow_point(players: list[Player], manager: AccountManager) -> list[str]:
    """Выдаёт постоянный Шедоу-поинт участникам Endless-Тьмы, не дублируя его."""
    awarded: list[str] = []
    for player in players:
        already_has = any(
            (item.get("name") if isinstance(item, dict) else item) == "Шедоу-поинт"
            for item in player.account.get("inventory", [])
        )
        if not already_has:
            add_permanent_item(player.account, "Шедоу-поинт")
            awarded.append(player.account_name)
    if awarded:
        manager.save()
    return awarded


def choose_trail_count(*, final_fork: bool = False) -> list[str]:
    # Финальная развилка всегда состоит ровно из двух троп.
    if final_fork or random.random() < 0.5:
        return ["Лево", "Право"]
    return ["Лево", "Прямо", "Право"]


def weighted_choice(items: list[tuple[str, int]]) -> str:
    total = sum(weight for _, weight in items)
    pick = random.randint(1, total)
    cumulative = 0
    for label, weight in items:
        cumulative += weight
        if pick <= cumulative:
            return label
    return items[-1][0]


def choose_storageresult() -> str:
    return weighted_choice(STORAGE_TABLE)


def _item_count(match: MatchState, name: str) -> int:
    return sum(int(item.get("count", 1)) for item in match.temp_inventory if item.get("name") == name)


def add_temp_item(match: MatchState, name: str, count: int = 1, **extra: Any) -> None:
    for item in match.temp_inventory:
        if item.get("name") == name and all(item.get(k) == v for k, v in extra.items()):
            item["count"] = int(item.get("count", 1)) + count
            return
    match.temp_inventory.append({"name": name, "count": count, **extra})


def _load_account_consumables(match: MatchState, players: list[Player]) -> None:
    """Копирует запас расходников аккаунтов в игровой инвентарь этого забега.

    Остаток не списывается при старте: аккаунтный запас уменьшается только
    при фактическом использовании предмета.
    """
    if getattr(match, "_account_consumables_loaded", False):
        return
    match._account_consumables_loaded = True
    loaded = 0
    for player in players:
        stock = player.account.setdefault("consumables", {})
        if not isinstance(stock, dict):
            player.account["consumables"] = {}
            continue
        for item_name, raw_count in list(stock.items()):
            count = max(0, int(raw_count))
            if count:
                match.temp_inventory.append({
                    "name": str(item_name), "count": count,
                    "_account_stock": stock,
                    "_stock_item_name": str(item_name),
                })
                loaded += count
    if loaded:
        print(f"В игровой инвентарь перенесено расходников из аккаунтов: {loaded}.")


def consume_temp_item(match: MatchState, name: str) -> bool:
    for item in match.temp_inventory:
        if item.get("name") == name and int(item.get("count", 1)) > 0:
            item["count"] = int(item.get("count", 1)) - 1
            # Если предмет пришёл из аккаунтного запаса, списываем ровно
            # одну единицу и из него. Неиспользованные предметы остаются.
            stock = item.get("_account_stock")
            stock_name = item.get("_stock_item_name")
            if isinstance(stock, dict) and stock_name:
                remaining = max(0, int(stock.get(stock_name, 0)) - 1)
                if remaining:
                    stock[stock_name] = remaining
                else:
                    stock.pop(stock_name, None)
            if item["count"] <= 0:
                match.temp_inventory.remove(item)
            return True
    return False


def grant_group_resource(players: list[Player], key: str, amount: int, manager: AccountManager) -> None:
    for player in players:
        player.account[key] = int(player.account.get(key, 0)) + amount
    manager.save()


def grant_copesips(players: list[Player], amount: int) -> None:
    """Начисляет временные копесипы каждому участнику отдельно."""
    for player in players:
        player.copesips += amount
        player.copesips_earned += amount


def create_enemy(name: str) -> Enemy:
    data = ENEMY_DATA[name]
    enemy = Enemy(name=name, hp=int(data["hp"]), max_hp=int(data["hp"]), kind=str(data["kind"]),
                  attack=int(data["attack"]), boss=bool(data["boss"]))
    if name in {"Теневой Страж", "Теневой Голем"}:
        enemy.shadow_real = True
    if name == "Элитный Каменный Паладин":
        enemy.shield = 20
        enemy.elite_damage = 15
    if name == "Элитный Красный Ассасин":
        enemy.locked_target = None
    if name == "Элитный ТНТ-ино":
        enemy.jumps_left = 2
    return enemy


def update_player_death(player: Player) -> None:
    if player.hp > 0:
        player.dead = False
        return
    if player.character == "Ромчег" and player.armor >= 5 and player.intoxication >= 2 and not player.roman_second_life_used:
        player.roman_second_life_used = True
        player.hp = 40
        player.intoxication = 0
        player.dead = False
        active_match = getattr(player, "_active_match", None)
        if active_match is not None and getattr(active_match, "zombie_mode", False):
            _set_roman_intoxication(player, 0, active_match)
        print(f"{player.display_account_name()}: сработала Вторая жизнь Ромчега! Он возвращается с 40 HP.")
        return
    player.hp = 0
    player.dead = True
    print(f"{player.display_account_name()} ({player.display_name()}) выбыл из боя.")


def deal_damage_to_player(player: Player, amount: int, match: MatchState, team_guard: bool = False,
                           armor_piercing: bool = False) -> int:
    if player.dead or amount <= 0:
        return 0
    if getattr(player, "invulnerable_rounds", 0) > 0:
        print(f"{player.display_name()} неуязвим и не получает урон.")
        return 0
    if team_guard:
        print(f"Кепка Стасяна полностью блокирует атаку по {player.display_name()}!")
        return 0
    damage = amount
    if player.character == "Мерон" and getattr(player, "forum_damage_reduction", False):
        damage = int(round(damage * 0.70))
    if player.character == "Ромчег":
        drunk_bonus = {0: 0, 1: 3, 2: 6, 3: 20}.get(player.intoxication, 0)
        damage += drunk_bonus
        if player.intoxication >= 2 and random.random() < 0.15:
            print(f"{player.display_name()} пьяно уклоняется от атаки!")
            return 0
        if player.armor >= 6 and not armor_piercing:
            damage = max(0, int(round(damage * 0.90)))
    if player.character == "Мерон" and not armor_piercing:
        if player.forum_gauge >= 75 and player.armor >= 3:
            damage = int(round(damage * 0.80))
        elif player.forum_gauge >= 50 and player.armor >= 3:
            damage = int(round(damage * 0.85))
    if player.character == "Чокобой" and player.armor >= 2 and getattr(player, "taunt_active", False) and not armor_piercing:
        damage = max(0, damage - 3)
    if getattr(match, "armor_mode", False) and player.character == "Чокобой" and getattr(player, "taunt_active", False):
        # Считаем урон, принятый на себя при защите союзников, до поглощения манным щитом.
        player.armor_protected_damage = getattr(player, "armor_protected_damage", 0) + damage
        if player.armor_protected_damage >= 200:
            _armor_mark_personal_quest(player, match)
    absorbed = min(player.mana_shield, damage)
    player.mana_shield -= absorbed
    damage -= absorbed
    actual = min(player.hp, damage)
    player.hp -= actual
    update_player_death(player)
    return actual


def choose_target(players: list[Player], preferred: Optional[Player] = None) -> Optional[Player]:
    alive = [p for p in players if not p.dead]
    if not alive:
        return None
    if preferred is not None and not preferred.dead:
        return preferred
    # Ромчега в состоянии опьянения 2/3 враги выбирают чаще.
    weighted: list[Player] = []
    for player in alive:
        weight = 3 if player.character == "Ромчег" and player.intoxication >= 2 else 1
        weighted.extend([player] * weight)
    return random.choice(weighted)


def damage_enemy(enemy: Enemy, amount: int, attacker: Player, match: MatchState,
                 armor_piercing: bool = False, bypass_shield: bool = False,
                 shield_pierce_amount: int = 0, guaranteed_hit: bool = False,
                 damage_type: str = "normal") -> int:
    if not enemy.alive:
        return 0
    if enemy.name == "Нуар" and any(
        e.alive and e.name in {"Чёрный Пиксель", "Теневой Шнырь"}
        for e in getattr(match, "current_enemies", [])
    ):
        print("Нуар неуязвим, пока жив хотя бы один его приспешник!")
        return 0
    damage = max(0, int(amount))
    if getattr(match, "armor_mode", False):
        if enemy.name in {"Элитный Красный Ассасин", "Элитный Нуар"} and random.random() < 0.20:
            print(f"{enemy.name} уклоняется от атаки!")
            return 0
        if any(e.alive and e.name == "Элитный Злой Компьютер" for e in getattr(match, "current_enemies", [])):
            damage = int(round(damage * 0.80))
        if enemy.name == "Элитный Каменный Паладин" and enemy.shield <= 0 and damage_type != "normal":
            damage = int(round(damage * 1.20))
    if getattr(match, "new_year_mode", False) and getattr(attacker, "ny_rampage", False):
        damage = int(round(damage * 1.15))
        guaranteed_hit = True
    if getattr(match, "new_year_mode", False):
        damage = max(0, damage - getattr(attacker, "frost_damage_penalty", 0))
        attacker.frost_damage_penalty = 0
        if enemy.name == "Новогодний Каменный Паладин" and damage_type not in {"fire", "hammer"}:
            damage = max(0, damage - 5)
        if enemy.name == "Новогодний Нуар":
            if damage_type == "ice":
                damage = int(round(damage * 0.5))
            elif damage_type == "fire":
                damage += 5
    if enemy.name == "Зомби Каменный Паладин":
        damage = max(0, damage - 7)
    if enemy.name == "Зомби Нуар" and any(e.alive and e is not enemy for e in getattr(match, "current_enemies", [])):
        damage = int(round(damage * 0.75))
    roll = random.random()
    if not guaranteed_hit:
        evade_chance = 0.35 if enemy.name == "Теневой Ассасин" else MISS_CHANCE
        if roll < evade_chance:
            print(f"{enemy.name} уклоняется от атаки {attacker.display_name()}!" if enemy.name == "Теневой Ассасин" else f"{attacker.display_name()} промахивается по {enemy.name}!")
            return 0
    # Гарантированное попадание отменяет только промах, но не критический удар.
    attacker_crit_chance = CRITICAL_CHANCE
    if attacker.character == "Мерон":
        attacker_crit_chance = min(1.0, attacker_crit_chance + float(getattr(attacker, "forum_crit_bonus", 0.0)))
    if enemy.name != "Теневой Ассасин" and roll >= 1 - attacker_crit_chance:
        damage = int(damage * CRITICAL_MULTIPLIER)
        print(f"КРИТИЧЕСКИЙ УДАР! {attacker.display_name()}: {damage} урона до защиты цели (+25%).")
    if enemy.name == "Теневой Ассасин" and enemy.shadow_clone:
        # Попав по клону, игрок рассеивает его; настоящий ассасин остаётся скрытым.
        enemy.hp = 0
        enemy.alive = False
        print("Это оказался теневой клон! Он рассеивается.")
        return 0
    # Заморозка Шкипера подготавливает ровно один следующий успешный удар.
    # Промах не расходует бонус: эта точка находится после проверки попадания.
    pending_skipper_bonus = int(getattr(attacker, "skipper_next_hit_bonus", 0)) if attacker.character == "Шкипер" else 0
    if pending_skipper_bonus:
        damage += pending_skipper_bonus
        attacker.skipper_next_hit_bonus = 0
        print(f"Бонус Шкипера +{pending_skipper_bonus} к следующему удару!")
    if enemy.name == "Каменный Паладин" and not armor_piercing:
        damage = max(0, damage - 7)
    direct_pierce = 0
    if enemy.shield > 0 and shield_pierce_amount > 0:
        direct_pierce = min(damage, shield_pierce_amount, max(0, enemy.hp))
        enemy.hp -= direct_pierce
        damage -= direct_pierce
    if enemy.shield > 0 and not bypass_shield:
        absorbed = min(enemy.shield, damage)
        enemy.shield -= absorbed
        damage -= absorbed
    hp_damage = min(max(0, enemy.hp), damage)
    enemy.hp -= hp_damage
    actual = direct_pierce + hp_damage
    if getattr(match, "new_year_mode", False) and enemy.name == "Пьяный Санта-Роман" and actual > 0:
        total = getattr(enemy, "ny_damage_this_round", 0) + actual
        enemy.ny_damage_this_round = total
        if total >= 35 and not getattr(enemy, "ny_damage_stage_triggered", False):
            enemy.ny_drunk_stage = min(3, getattr(enemy, "ny_drunk_stage", 1) + 1)
            enemy.ny_damage_stage_triggered = True
            print("Опьянение Пьяного Санты-Романа повышается!")
    print(f"{attacker.display_name()} наносит {actual} урона: {enemy.name} ({max(0, enemy.hp)}/{enemy.max_hp} HP).")
    if enemy.name == "Теневой Голем" and enemy.hp <= 0:
        # Нельзя пропустить последнюю фазу: при достижении порога босс остаётся
        # на 19 HP и на следующем ходу обязательно выпускает Луч смерти.
        enemy.hp = 19
        print("Теневой Голем удерживается на 19 HP и готовит последнюю атаку!")
        return actual
    if enemy.hp <= 0:
        enemy.alive = False
        print(f"{enemy.name} повержен!")
        if getattr(match, "armor_mode", False):
            if attacker.character == "Ромчег" and attacker.intoxication >= 3 and attacker.hp < 20:
                _armor_mark_personal_quest(attacker, match)
            if getattr(match, "armor_stasyan_dash_active", False) and attacker.character == "Стасян" and enemy.boss:
                _armor_mark_personal_quest(attacker, match)
            if getattr(match, "armor_meron_ultimate_active", False) and attacker.character == "Мерон" and enemy.boss:
                _armor_mark_personal_quest(attacker, match)
        if enemy.name in {"Теневой Страж", "Теневой Голем", "Теневой Ассасин"} and enemy.shadow_real:
            for linked in getattr(match, "current_enemies", []):
                if linked is not enemy and linked.alive and linked.name == enemy.name and linked.shadow_clone:
                    linked.alive = False
                    linked.hp = 0
            if enemy.name == "Теневой Ассасин":
                for linked in getattr(match, "current_enemies", []):
                    if linked is not enemy and linked.alive and linked.name == "Теневой Ассасин" and linked.shadow_clone:
                        linked.alive = False
                        linked.hp = 0
        if enemy.name == "Красный ассасин":
            for linked in getattr(match, "current_enemies", []):
                if linked.name == "Зелёный призрак" and linked.alive:
                    linked.alive = False
                    linked.hp = 0
                    grant_copesips(getattr(match, "players", [attacker]), COPESIPS_PER_SMALL_ENEMY)
                    print("Вместе с Красным ассасином погибает Зелёный призрак; каждому участнику +20 копесипов.")
        if attacker.character == "Стасян" and attacker.armor >= 5:
            if getattr(match, "stasya_kills_this_round", 0) < 2:
                setattr(match, "stasya_kills_this_round", getattr(match, "stasya_kills_this_round", 0) + 1)
                match.shared_mana += 5
                attacker.next_attack_bonus = getattr(attacker, "next_attack_bonus", 0) + 5
                print("Армор Стасяна: +5 маны и +5 урона следующей атаке.")
        reward = {
            "small": COPESIPS_PER_SMALL_ENEMY,
            "medium": COPESIPS_PER_MEDIUM_ENEMY,
            "boss": COPESIPS_PER_BOSS,
        }.get(enemy.kind, 0)
        grant_copesips(getattr(match, "players", [attacker]), reward)
        if reward:
            print(f"Награда команде: каждому участнику +{reward} временных копесипов.")
    return actual


def ability_cost_and_help(player: Player) -> list[tuple[str, str]]:
    c = player.character
    if c == "Стасян":
        return [
            ("A", "Обычный удар — 17 урона (армор: 19/20)") ,
            ("B", "Рывок с добиванием — 20/25 урона, 10 маны"),
            ("C", "Взрывная волна — всем врагам 25/30 урона, 20/25 маны"),
            ("D", "Пробитие брони — 45/60 урона, 40 маны"),
            ("E", "На грани — 35 урона и лечение 15 HP, 30 маны"),
            ("F", "Кепка — блокирует весь урон по команде на один ход, раз за бой"),
        ]
    if c == "Ромчег":
        return [
            ("A", "Обычная атака — 12 урона, +1 опьянение"),
            ("B", "Отрезвление — минус одна стадия опьянения, бесплатно"),
            ("C", "Суперотрезвление — сброс опьянения, 20 маны"),
            ("D", "Водяра Молотова — 15/18 урона, опьянение врагам и себе, 10 маны"),
            ("E", "Да пох на всё — стадия 3 и щит 30 HP, раз за бой"),
            ("F", "Комик-гомик — оглушение на 2 хода, 10 HP, минус стадия, 30 маны; нужна стадия 3"),
        ]
    if c == "Шкипер":
        return [
            ("A", f"Снежок — гарантированное попадание, {14 if player.armor == 1 else 13 if player.armor >= 2 else 10} урона; первый снежок с армором 1+ оглушает на ход"),
            ("B", "Сосульки — 15 урона"),
            ("C", "Ледяной взрыв — 25 урона замороженной цели, 20 маны"),
            ("D", f"Ледяная Залупа — заморозка всех врагов, 45 маны{'; на 5 уровне 30 урона каждому' if player.armor >= 5 else ''}"),
        ]
    if c == "Чокобой":
        return [
            ("A", "Прикрытие — щит союзнику на 20/25 HP, 20 маны"),
            ("B", "Провокация — 10 урона всем врагам и провокация, 15/10 маны"),
            ("C", "Второе дыхание — лечение 30/35 HP, 40/35 маны"),
            ("D", "Ульта танка — неуязвимость на 2 хода, один раз за матч"),
            ("E", "Обычный удар — 15 урона"),
        ]
    if c == "Тимоха":
        return [
            ("A", f"Резиновый молот — {15 if player.armor >= 1 else 12} урона; при попадании крадёт яйцо, ослабляя врага на 10%"),
            ("B", f"Шапка-пропеллер — сдуть всех врагов; {20 if player.armor >= 2 else 25} маны{'; 8 урона сдутым врагам' if player.armor >= 2 else ''}"),
            ("C", "Заряженный удар — пропуск хода, затем 35 урона, 10 маны"),
            ("D", "Яичко — снять опьянение Ромчега, 15 маны и яйцо; без траты хода"),
            ("E", "Ограбление века — 35 урона всем, 50 маны и яйца"),
        ]
    if c == "Мерон":
        return [
            ("A", "Панч/пушка — 20 в соло или 16 в команде, 5 маны"),
            ("B", "Изменение Форума — случайный эффект, 30% шкалы"),
            ("C", "Оператор там вэхэ — 20 урона всем врагам и оглушение выбранного на ход, 20% шкалы"),
            ("D", "Гипноз — враг атакует другого врага на 50% урона, 20 маны и 50% шкалы"),
            ("E", "Ульта Форума — 80 урона соло / 60 в команде при 100% шкалы"),
            ("F", "Пожертвование Форуму — −40 HP Мерону, ×2 к следующей атаке и +70% шкалы Форума"),
        ]
    return []


def spend_mana(match: MatchState, cost: int) -> bool:
    effective_cost = cost
    if getattr(match, "new_year_mode", False) and any(
        enemy.alive and enemy.name == "Обледеневший Злой Компьютер"
        for enemy in getattr(match, "current_enemies", [])
    ):
        effective_cost += 5
        print("Пассивка «Зависшая система»: стоимость способности увеличена на 5 маны.")
    if match.shared_mana < effective_cost:
        print(f"Недостаточно маны: нужно {effective_cost}, сейчас {match.shared_mana}.")
        return False
    match.shared_mana -= effective_cost
    return True


def choose_enemy(enemies: list[Enemy], basic_attack: bool = False) -> Optional[Enemy]:
    alive = [enemy for enemy in enemies if enemy.alive]
    if not alive:
        return None
    if _ARMOR_MODE_BLOCKS_ACTIVE:
        blockers = [enemy for enemy in alive if enemy.name == "Блок"]
        if blockers:
            print("Пока жив хотя бы один Блок, другие противники недоступны для выбора цели.")
            alive = blockers
    if basic_attack:
        blockers = [enemy for enemy in alive if enemy.name == "Блок"]
        if blockers:
            print("Блок стоит в первом ряду: базовая атака может быть направлена только в него.")
            alive = [blockers[0]]
    for i, enemy in enumerate(alive, 1):
        print(f"{i}. {enemy.name} — {enemy.hp}/{enemy.max_hp} HP" + (" [БОСС]" if enemy.boss else ""))
    raw = ask("Выберите цель (0 — назад к выбору действия): ")
    if raw == "0":
        raise ActionCancelled
    number = safe_int(raw, 1, len(alive))
    if number is None:
        print("Неверная цель.")
        return None
    return alive[number - 1]


def all_enemies_dead(enemies: list[Enemy]) -> bool:
    return not any(enemy.alive for enemy in enemies)


def _add_forum_charge(player: Player) -> None:
    if player.character != "Мерон":
        return
    gain = 15 if player.armor >= 1 else 10
    player.forum_gauge = min(100, player.forum_gauge + gain)


def increase_roman_intoxication(player: Player, amount: int = 1) -> int:
    """Повышает опьянение Ромчега максимум до третьей стадии, не нанося ему урон."""
    player.intoxication = min(3, max(0, player.intoxication + amount))
    return player.intoxication


def _roman_damage(player: Player, base: int, increase: bool = True) -> int:
    damage = base
    if player.intoxication == 1:
        damage += 5
    elif player.intoxication == 2:
        damage += 8
    elif player.intoxication >= 3:
        damage = int(round(damage * 1.5))
    if player.armor >= 6:
        damage += 5
    if player.next_attack_double:
        damage *= 2
        player.next_attack_double = False
    return damage


def _generic_damage_bonus(player: Player, damage: int) -> int:
    result = damage
    if player.character == "Мерон" and getattr(player, "forum_damage_bonus", False):
        result = int(round(result * 1.50))
    if player.character == "Ромчег":
        result = _roman_damage(player, result)
    if player.armor >= 6 and player.character != "Ромчег":
        result += 5
    next_bonus = int(getattr(player, "next_attack_bonus", 0))
    if next_bonus:
        result += next_bonus
        player.next_attack_bonus = 0
    if player.next_attack_double:
        result *= 2
        player.next_attack_double = False
    return result


def use_healing_item(players: list[Player], match: MatchState, actor: Optional[Player] = None) -> bool:
    """Использует хилку или предмет из общего временного инвентаря."""
    usable = [item for item in match.temp_inventory
              if (item.get("name") in HEALING_ITEMS or item.get("name") in NY_HEALS or
                  (getattr(match, "new_year_mode", False) and item.get("name") in {"Гамбургер", "Сосун"}) or
                  item.get("name") == "МакГаффин")
              and int(item.get("count", 1)) > 0]
    infection_medkit = bool(getattr(match, "zombie_mode", False) and
                            getattr(match, "zombie_stock", {}).get("Аптечка", 0) > 0)
    if not usable and not infection_medkit:
        print("Временный инвентарь не содержит хилок или предметов маны.")
        return False
    print("Доступные предметы:")
    options = []
    for item in usable:
        name = item["name"]
        if name == "МакГаффин":
            effect = "полное восстановление / воскрешение союзника"
        elif name in NY_HEALS:
            meta = NY_HEALS[name]
            effect = f"+{meta[1]} HP" if meta[0] == "hp" else (f"+{meta[1]} общей маны; случайный участник пропускает ход" if meta[0] == "mana_freeze" else f"+{meta[1]} общей маны")
        elif name == "Гамбургер":
            effect = "55 урона всем врагам в бою / +15 HP вне боя"
        elif name == "Сосун":
            effect = "при использовании наносит 9 урона выбранному союзнику"
        else:
            meta = HEALING_ITEMS[name]
            effect = f"+{meta['amount']} HP" if meta["type"] == "hp" else f"+{meta['amount']} общей маны"
        options.append((name, f"{name} ×{item.get('count', 1)} ({effect})"))
    if infection_medkit:
        options.append(("Аптечка от заражения", f"Аптечка от заражения ×{match.zombie_stock['Аптечка']} (снижает заражение / возвращает обращённого)"))
    for i, (_, label) in enumerate(options, 1):
        print(f"{i}. {label}")
    n = safe_int(ask("Предмет: "), 1, len(options))
    if n is None:
        return False
    name = options[n - 1][0]
    if name == "Аптечка от заражения":
        return zombie_use_infection_item(players, match.zombie_stock, item="Аптечка", match=match)
    if name == "МакГаффин":
        targets = [p for p in players if not getattr(p, "turned_zombie", False)]
        if not targets:
            print("Нет союзника, которого можно восстановить МакГаффином.")
            return False
        print("Кого полностью восстановить?")
        for i, ally in enumerate(players, 1):
            state = "обращён в зомби" if getattr(ally, "turned_zombie", False) else ("выбыл" if ally.dead else f"{ally.hp}/{ally.max_hp} HP")
            print(f"{i}. {ally.display_account_name()} / {ally.display_name()} — {state}")
        target_no = safe_int(ask("Игрок: "), 1, len(players))
        if target_no is None or getattr(players[target_no - 1], "turned_zombie", False):
            print("Нельзя использовать МакГаффин на этой цели.")
            return False
        consume_temp_item(match, name)
        ally = players[target_no - 1]
        ally.dead = False
        ally.hp = ally.max_hp
        print(f"МакГаффин использован: {ally.display_name()} полностью восстановлен!")
        return True
    if getattr(match, "new_year_mode", False) and name == "Гамбургер":
        consume_temp_item(match, name)
        living_enemies = [enemy for enemy in getattr(match, "current_enemies", []) if enemy.alive]
        if living_enemies:
            attacker = actor or next((p for p in players if not p.dead), players[0])
            print("Появляется Мэр Гамбургер и отряд спасения котиков! Каждый противник получает 55 урона.")
            for enemy in list(living_enemies):
                damage_enemy(enemy, 55, attacker, match, guaranteed_hit=True)
        else:
            targets = [p for p in players if not p.dead]
            if not targets:
                print("Некого накормить гамбургером.")
                add_temp_item(match, name)
                return False
            print("Кого накормить гамбургером (+15 HP)?")
            for i, ally in enumerate(targets, 1): print(f"{i}. {ally.display_name()} — {ally.hp}/{ally.max_hp} HP")
            n = safe_int(ask("Игрок: "), 1, len(targets))
            if n is None:
                add_temp_item(match, name)
                return False
            healed = targets[n-1].heal(15)
            print(f"Восстановлено {healed} HP.")
        return True
    if getattr(match, "new_year_mode", False) and name == "Сосун":
        targets = [p for p in players if not p.dead]
        if not targets:
            return False
        print("Кому дать Сосун? (предупреждение: он наносит 9 урона)")
        for i, ally in enumerate(targets, 1): print(f"{i}. {ally.display_name()} — {ally.hp}/{ally.max_hp} HP")
        n = safe_int(ask("Игрок: "), 1, len(targets))
        if n is None: return False
        consume_temp_item(match, name)
        victim = targets[n-1]
        victim.hp = max(0, victim.hp - 9)
        update_player_death(victim)
        print(f"Сосун использован: {victim.display_name()} получает 9 урона.")
        return True
    if name in NY_HEALS:
        kind, amount = NY_HEALS[name]
        if kind in {"mana", "mana_freeze"}:
            consume_temp_item(match,name); match.shared_mana += amount
            if kind == "mana_freeze":
                targets = [pl for pl in players if not pl.dead]
                frozen_player = actor if actor is not None and not actor.dead else (targets[0] if targets else None)
                if frozen_player is not None:
                    frozen_player.skip_next_turn = True
                    print(f"{name}: +{amount} общей маны, случайный участник ({frozen_player.display_name()}) замерзает на один ход.")
                else:
                    print(f"{name}: +{amount} общей маны.")
            else: print(f"{name}: +{amount} общей маны.")
            return True
        print("Кого вылечить?")
        for i,ally in enumerate(players,1): print(f"{i}. {ally.display_name()} — {ally.hp}/{ally.max_hp} HP")
        n=safe_int(ask("Игрок: "),1,len(players))
        if n is None or players[n-1].dead: return False
        consume_temp_item(match,name); healed=players[n-1].heal(amount); print(f"{name}: восстановлено {healed} HP."); return True
    meta = HEALING_ITEMS[name]
    if meta["type"] == "mana":
        consume_temp_item(match, name)
        match.shared_mana += meta["amount"]
        print(f"{name} использован: команда получила {meta['amount']} маны.")
        return True

    print("Кого вылечить?")
    for i, ally in enumerate(players, 1):
        state = "выбыл" if ally.dead else f"{ally.hp}/{ally.max_hp} HP"
        print(f"{i}. {ally.display_account_name()} / {ally.display_name()} — {state}")
    target_no = safe_int(ask("Игрок: "), 1, len(players))
    if target_no is None or players[target_no - 1].dead:
        print("Нельзя использовать хилку на выбранной цели.")
        return False
    consume_temp_item(match, name)
    healed = players[target_no - 1].heal(meta["amount"])
    print(f"{name} использован: восстановлено {healed} HP.")
    return True


def player_action(player: Player, players: list[Player], enemies: list[Enemy], match: MatchState,
                  manager: AccountManager, round_number: int, is_solo: bool,
                  allow_escape: bool = False) -> bool:
    if player.dead:
        return True
    if player.character == "Тимоха" and player.timoha_charge_ready and getattr(player, "charge_wait_done", False):
        print("Заряженный удар готов!")
        target = choose_enemy(enemies)
        if target:
            damage_enemy(target, _generic_damage_bonus(player, 35), player, match)
        player.timoha_charge_ready = False
        setattr(player, "charge_wait_done", False)
        return True
    if player.lagged:
        print(f"{player.display_name()} пропускает ход из-за лага!")
        player.lagged = False
        return True
    if getattr(player, "ny_santa_intoxicated", False) and random.random() < 0.25:
        print(f"{player.display_name()} промахивается из-за новогоднего опьянения Санты!")
        return True

    print(f"\nХод игрока {player.display_account_name()} — {player.display_name()} ({player.hp}/{player.max_hp} HP).")
    meron = next((p for p in players if p.character == "Мерон" and not p.dead), None)
    if meron is not None:
        print(f"Шкала Форума Мерона: {meron.forum_gauge}%")
    print(f"Общая мана: {match.shared_mana}")
    ny_abilities = ability_cost_and_help(player)
    if getattr(player, "ny_shake", False): ny_abilities.append(("Б", "Тряска — снять Обморожение с команды, 20 маны"))
    if getattr(player, "ny_skates", False): ny_abilities.append(("К", "Манёвр на коньках — 10 урона всем врагам и гарантированное уклонение от следующей входящей атаки, 30 маны"))
    if getattr(match, "ny_gun_unlocked", False) and getattr(match, "ny_gun_uses", 0) > 0:
        ny_abilities.append(("Р", f"Ружьё — 25 урона и оглушение на 2 хода (осталось {match.ny_gun_uses} на команду)"))
    if getattr(player, "ny_egg_steal", False) and not getattr(match, "ny_egg_steal_used", False): ny_abilities.append(("Я", "Украсть яйцо — цель пропускает 3 хода, затем наносит на 25% меньше урона; один раз за режим"))
    for key, description in ny_abilities:
        print(f"{key}. {description}")
    print("М. Использовать МакГаффин (полное лечение / воскрешение союзника)")
    usable = [item for item in match.temp_inventory if (item.get("name") in HEALING_ITEMS or item.get("name") in NY_HEALS or
              (getattr(match, "new_year_mode", False) and item.get("name") in {"Гамбургер", "Сосун"}))
              and int(item.get("count", 1)) > 0]
    if usable:
        print("Х. Использовать хилку или предмет маны")
    if getattr(match, "zombie_mode", False):
        stock = getattr(match, "zombie_stock", {})
        if stock.get("Антидот", 0): print("А. Использовать антидот")
    print("G. Тактическое отступление" if getattr(match, "armor_mode", False) else "G. Сбежать (недоступно в засадах и против боссов)")
    available = {key for key, _ in ny_abilities} | {"G", "М"}
    if usable:
        available.add("Х")
    if getattr(match, "zombie_mode", False):
        stock = getattr(match, "zombie_stock", {})
        if stock.get("Антидот", 0): available.add("А")
    ability = ask_menu("Способность: ", available)

    # Для действий без выбора цели даём возможность передумать до траты маны/предмета.
    target_required = ability in {"Р", "Я"}
    target_required = target_required or (player.character == "Стасян" and ability in {"A", "B", "D", "E"})
    target_required = target_required or (player.character == "Ромчег" and ability in {"A", "D", "F"})
    target_required = target_required or (player.character == "Шкипер" and ability in {"A", "B", "C"})
    target_required = target_required or (player.character == "Чокобой" and ability in {"A", "E"})
    target_required = target_required or (player.character == "Тимоха" and (ability == "A" or (ability == "C" and player.timoha_charge_ready)))
    target_required = target_required or (player.character == "Мерон" and ability in {"A", "C", "D", "E"})
    target_required = target_required or (player.character == "Чокобой" and ability == "D" and player.armor >= 5)
    if not target_required and ability not in {"М", "Х"}:
        if ask("Вы уверены? Enter — дальше, 0 — назад: ") == "0":
            print("Действие отменено. Выберите другую способность.")
            return False

    if ability == "G":
        if getattr(match, "armor_mode", False):
            setattr(match, "armor_retreat_requested", True)
            print("Команда временно отступает. Противники не атакуют; доступно одно безопасное действие.")
            return True
        killed_zombie = any((not enemy.alive) and enemy.name.startswith("Зомби")
                            and getattr(enemy, "converted_player", None) is None for enemy in enemies)
        if allow_escape and killed_zombie and not any(enemy.boss for enemy in enemies):
            setattr(match, "escaped", True)
            print("Команда сбежала от волны. Она останется в городе и сможет встретиться снова.")
        elif not allow_escape or any(enemy.boss for enemy in enemies):
            print("Сбежать нельзя: бой начался из засады или идёт против босса.")
        else:
            print("Сначала нужно победить хотя бы одного зомби.")
        return True
    if ability == "Х":
        use_healing_item(players, match, actor=player)
        return True
    if ability == "А" and getattr(match, "zombie_mode", False):
        used = zombie_use_infection_item(players, match.zombie_stock, item="Антидот", match=match)
        if not used:
            # Запрещённая цель не расходует ход: тот же игрок выбирает действие повторно.
            return player_action(player, players, enemies, match, manager, round_number, is_solo, allow_escape)
        return True
    if ability == "М":
        if not consume_temp_item(match, "МакГаффин"):
            print("У команды нет МакГаффина.")
            return True
        targets = players
        for i, ally in enumerate(targets, 1):
            state = "выбыл" if ally.dead else f"{ally.hp}/{ally.max_hp} HP"
            print(f"{i}. {ally.display_account_name()} / {ally.display_name()} — {state}")
        n = safe_int(ask("Кого восстановить? "), 1, len(targets))
        if n is None:
            add_temp_item(match, "МакГаффин")
            print("Использование отменено, МакГаффин возвращён.")
            return True
        ally = targets[n - 1]
        if getattr(match, "zombie_mode", False) and getattr(ally, "turned_zombie", False):
            add_temp_item(match, "МакГаффин")
            print("МакГаффин не действует на обращённого союзника. Предмет возвращён.")
            return True
        ally.dead = False
        ally.hp = ally.max_hp
        print(f"{ally.display_name()} полностью восстановлен!")
        return True

    c = player.character
    target: Optional[Enemy] = None
    if ability == "Б" and getattr(player, "ny_shake", False):
        if spend_mana(match, 20):
            for ally in players: ally.frost_charges=0; ally.skip_next_turn=False; ally.frost_damage_penalty=0
            print("Тряска сняла все эффекты Обморожения с команды!")
        return True
    if ability == "К" and getattr(player, "ny_skates", False):
        if spend_mana(match, 30):
            # Уклонение привязано к следующей входящей атаке по команде,
            # а не к случайной цели: враги выбирают жертву случайно.
            match.ny_skates_dodge = True
            for foe in enemies:
                if foe.alive: damage_enemy(foe, 10, player, match)
            print("Манёвр на коньках! Вы наносите урон всем врагам и гарантированно уклоняетесь от следующей входящей атаки команды.")
        return True
    if ability == "Р" and getattr(match, "ny_gun_unlocked", False) and getattr(match, "ny_gun_uses", 0) > 0:
        target=choose_enemy(enemies)
        if target:
            damage_enemy(target,25,player,match)
            target.stunned=max(target.stunned,2)
            match.ny_gun_uses -= 1
            print(f"Зарядов ружья осталось: {match.ny_gun_uses}.")
        return True
    if ability == "Я" and getattr(player, "ny_egg_steal", False):
        if getattr(match, "ny_egg_steal_used", False):
            print("Яйцо уже украдено в этом новогоднем режиме.")
            return True
        target = choose_enemy(enemies)
        if target:
            match.ny_egg_steal_used = True
            target.ny_egg_suppression_turns = 3
            target.ny_egg_weakened = True
            print(f"Вы крадёте яйцо у {target.name}! Он пропускает следующие 3 хода, а затем все его атаки наносят на 25% меньше урона.")
        return True

    if c == "Стасян":
        if ability == "A":
            target = choose_enemy(enemies, basic_attack=True)
            if target:
                dmg = 19 if player.armor >= 2 else (20 if player.armor >= 1 and target.hp == target.max_hp else 17)
                damage_enemy(target, _generic_damage_bonus(player, dmg), player, match)
        elif ability == "B":
            target = choose_enemy(enemies)
            if target and spend_mana(match, 10):
                dmg = 25 if player.armor >= 2 else 20
                if getattr(match, "armor_mode", False):
                    match.armor_stasyan_dash_active = True
                damage_enemy(target, _generic_damage_bonus(player, dmg), player, match)
                if getattr(match, "armor_mode", False):
                    match.armor_stasyan_dash_active = False
                if not target.alive:
                    match.shared_mana += 10
                    print("Рывок с добиванием вернул 10 маны.")
                elif player.armor >= 2:
                    # На втором уровне возврат маны гарантирован.
                    match.shared_mana += 10
                    print("Армор Стасяна возвращает 10 маны за рывок.")
        elif ability == "C":
            cost = 25 if player.armor >= 4 else 20
            if spend_mana(match, cost):
                dmg = 30 if player.armor >= 4 else 25
                for enemy in list(enemies):
                    if enemy.alive:
                        damage_enemy(enemy, _generic_damage_bonus(player, dmg), player, match)
        elif ability == "D":
            target = choose_enemy(enemies)
            if target and spend_mana(match, 40):
                threshold = 0.60 if player.armor >= 3 else 0.50
                dmg = 60 if target.hp <= target.max_hp * threshold else 45
                damage_enemy(target, _generic_damage_bonus(player, dmg), player, match, armor_piercing=True)
        elif ability == "E":
            allowed = player.last_injured or (player.armor >= 4 and player.hp <= 35)
            if not allowed:
                print("«На грани» пока недоступна: требуется Last Injured или 35 HP при арморе 4+.")
            elif spend_mana(match, 30):
                target = choose_enemy(enemies)
                if target:
                    damage_enemy(target, _generic_damage_bonus(player, 35), player, match)
                    healed = player.heal(15)
                    print(f"Стасян восстановил {healed} HP.")
        elif ability == "F":
            if player.cap_used:
                print("Кепка уже использована в этом бою.")
            else:
                player.cap_used = True
                setattr(match, "team_guard_round", round_number)
                print("Кепка активирована: следующая фаза врагов не нанесёт команде урон.")

    elif c == "Ромчег":
        if ability == "A":
            target = choose_enemy(enemies, basic_attack=True)
            if target:
                increase = not any(p.character == "Мерон" and not p.dead for p in players)
                if increase and player.armor >= 2:
                    increase = ask_menu("Повышать опьянение? Д/Н: ", {"Д", "Н"}) == "Д"
                roman_base = 16 if player.armor >= 3 or any(p.character == "Мерон" and p.armor >= 4 and not p.dead for p in players) else 12
                damage_enemy(target, _generic_damage_bonus(player, roman_base), player, match)
                if increase:
                    increase_roman_intoxication(player)
                    print(f"Уровень опьянения Ромчега: {player.intoxication}/3.")
                elif any(p.character == "Мерон" and not p.dead for p in players):
                    print("Мерон не позволяет Ромчегу пьянеть.")
        elif ability == "B":
            _set_roman_intoxication(player, player.intoxication - 1, match)
            print(f"Опьянение снижено до {player.intoxication}/3.")
        elif ability == "C":
            if spend_mana(match, 20):
                _set_roman_intoxication(player, 0, match)
                if player.armor >= 3:
                    player.bleed_next = 0
                    player.burn_next = 0
                    player.lagged = False
                    print("Суперотрезвление сняло эффекты кровотечения, горения и лага.")
                print("Ромчег полностью протрезвел.")
        elif ability == "D":
            target = choose_enemy(enemies)
            if target and spend_mana(match, 10):
                dmg = 18 if player.armor >= 4 else 15
                damage_enemy(target, _generic_damage_bonus(player, dmg), player, match,
                             armor_piercing=player.armor >= 4, bypass_shield=player.armor >= 4,
                             damage_type="fire")
                if not any(p.character == "Мерон" and not p.dead for p in players):
                    increase_roman_intoxication(player)
                # Конкретная величина опьянения врагов не задана — состояние отмечается без числового дебаффа.
                setattr(target, "intoxicated", True)
        elif ability == "E":
            if any(p.character == "Мерон" and not p.dead for p in players):
                print("Мерон не позволяет Ромчегу пьянеть, поэтому способность недоступна.")
            elif not getattr(player, "roman_e_used", False):
                setattr(player, "roman_e_used", True)
                player.intoxication = 3
                player.mana_shield += 30
                print("Ромчег сразу перешёл в состояние БЕЛОЧКА и получил щит 30 HP.")
            else:
                print("Способность уже использована в этом бою.")
        elif ability == "F":
            if player.intoxication < 3:
                print("Нужна третья стадия опьянения.")
            elif match.shared_mana < 30:
                print(f"Недостаточно маны для «Комик-гомика»: нужно 30, есть {match.shared_mana}.")
            else:
                target = choose_enemy(enemies)
                if target and spend_mana(match, 30):
                    target.stunned = max(target.stunned, 2)
                    player.hp = max(1, player.hp - 10)
                    _set_roman_intoxication(player, player.intoxication - 1, match)
                    print(f"{target.name} оглушён на 2 хода. Потрачено 30 маны. Ромчег потерял 10 HP и одну стадию опьянения.")

    elif c == "Шкипер":
        if ability in {"A", "B", "C"}:
            target = choose_enemy(enemies)
        if ability == "A" and target:
            first_snowball = player.armor >= 1 and not getattr(match, "skipper_first_snowball_used", False)
            snowball_base = 13 if player.armor >= 2 else (14 if first_snowball else 10)
            dealt = damage_enemy(target, _generic_damage_bonus(player, snowball_base), player, match,
                                 guaranteed_hit=True, damage_type="ice")
            if first_snowball:
                match.skipper_first_snowball_used = True
                if dealt > 0:
                    target.stunned = max(target.stunned, 1)
                    print(f"Первый снежок Шкипера оглушает {target.name} на ход!")
            can_freeze = (not target.boss or player.armor >= 5) and (target.name != "Каменный Паладин" or player.armor >= 4)
            if dealt > 0 and can_freeze:
                target.frozen = max(target.frozen, 1)
                print(f"На {target.name} наложена первая стадия заморозки.")
        elif ability == "B" and target:
            damage_enemy(target, _generic_damage_bonus(player, 15), player, match, damage_type="ice")
        elif ability == "C" and target:
            if target.frozen > 0 and spend_mana(match, 20):
                target.frozen = 0
                damage_enemy(target, _generic_damage_bonus(player, 25), player, match, damage_type="ice")
            elif target.frozen <= 0:
                print("Цель не заморожена.")
        elif ability == "D":
            if spend_mana(match, 45):
                froze_any = False
                for enemy in enemies:
                    if not enemy.alive:
                        continue
                    # Ледяная Залупа гарантированно замораживает каждого живого
                    # противника, включая боссов и Каменного Паладина.
                    enemy.frozen = max(enemy.frozen, 2)
                    froze_any = True
                    if player.armor >= 5:
                        damage_enemy(enemy, _generic_damage_bonus(player, 30), player, match, damage_type="ice")
                if froze_any:
                    player.skipper_next_hit_bonus = 20
                    print("Заморозка подготовила Шкиперу +20 урона к следующему успешному удару.")
                print("Ледяная Залупа гарантированно замораживает всех живых врагов; на 5-м уровне наносит каждому 30 урона.")

    elif c == "Чокобой":
        if ability == "E":
            target = choose_enemy(enemies, basic_attack=True)
            if target:
                damage_enemy(target, _generic_damage_bonus(player, 15), player, match)
        elif ability == "A":
            living_allies = [p for p in players if not p.dead]
            for i, ally in enumerate(living_allies, 1):
                print(f"{i}. {ally.display_account_name()} — {ally.display_name()}")
            n = safe_int(ask("Кого прикрыть? "), 1, len(living_allies))
            if n is not None and spend_mana(match, 20):
                ally = living_allies[n - 1]
                ally.mana_shield += 25 if player.armor >= 1 else 20
                print(f"{ally.display_name()} получил щит.")
        elif ability == "B":
            cost = 10 if player.armor >= 3 else 15
            if spend_mana(match, cost):
                for enemy in enemies:
                    if enemy.alive:
                        damage_enemy(enemy, _generic_damage_bonus(player, 10), player, match)
                setattr(player, "taunt_active", True)
                setattr(match, "taunt_player", player)
                print("Враги вынуждены атаковать Леваса; во время провокации действует его резист.")
        elif ability == "C":
            cost = 35 if player.armor >= 4 else 40
            if spend_mana(match, cost):
                healed = player.heal(35 if player.last_injured else 30)
                print(f"Левас восстановил {healed} HP.")
        elif ability == "D":
            if player.armor < 1:
                print("Ульта танка ещё не открыта: требуется армор.")
            elif player.levass_ultimate_used:
                print("Ульта уже использована в этом матче.")
            else:
                player.levass_ultimate_used = True
                setattr(player, "invulnerable_rounds", 2)
                print("Левас стал неуязвим на две фазы врагов.")
                if player.armor >= 5:
                    reactor_choice = ask_menu("Реактор заряжен: У — 25 урона врагу, Щ — щит 25 HP союзнику: ", {"У", "Щ"})
                    if reactor_choice == "У":
                        target = choose_enemy(enemies)
                        if target:
                            damage_enemy(target, 25, player, match)
                    else:
                        allies = [p for p in players if not p.dead and p is not player]
                        if allies:
                            for i, ally in enumerate(allies, 1):
                                print(f"{i}. {ally.display_account_name()} / {ally.display_name()}")
                            pick = safe_int(ask("Кому дать щит? "), 1, len(allies))
                            if pick is not None:
                                allies[pick - 1].mana_shield += 25
                        else:
                            player.mana_shield += 25
                            print("Союзников нет — щит получает сам Левас.")

    elif c == "Тимоха":
        if ability == "A":
            target = choose_enemy(enemies, basic_attack=True)
            if target:
                hammer_base = 15 if player.armor >= 1 else 12
                hammer_damage = damage_enemy(target, _generic_damage_bonus(player, hammer_base), player, match, damage_type="hammer")
                if hammer_damage > 0 and target.name == "Меха-Уничтожитель" and player.armor >= 1:
                    target.laser_cancel_next = True
                    target.laser_cancel_by = player
                    print("Удар Тимохи сбивает следующий заряженный лазер Меха-Уничтожителя!")
                if hammer_damage > 0 and getattr(match, "new_year_mode", False) and target.name == "Новогодний Каменный Гиг" and getattr(target, "gig_charging", False):
                    target.gig_charging = False
                    print("Удар Тимохи сбивает заряд снежного кома!")
                if hammer_damage > 0 and target.name == "Каменный голем":
                    target.stunned = max(target.stunned, 1)
                    print("Заряд Каменного голема сбит.")
                # Пассивка Тимохи: каждый успешный обычный удар крадёт яйцо
                # и ослабляет именно атакованного противника на 10%.
                if hammer_damage > 0:
                    player.eggs += 1
                    # На 3-м уровне и выше кража у босса не ослабляет его параметры.
                    if not (target.boss and player.armor >= 3):
                        old_attack = _enemy_effective_attack(target)
                        target.timoha_egg_damage_multiplier = (
                            float(getattr(target, "timoha_egg_damage_multiplier", 1.0)) * 0.9
                        )
                        new_attack = _enemy_effective_attack(target)
                        print(f"Тимоха украл яйцо у {target.name}; его урон снижен: {old_attack} → {new_attack}.")
                    elif player.armor >= 3:
                        print("Тимоха крадёт заряженное яйцо у босса. Его характеристики не меняются.")
                    if player.armor >= 5 and _item_count(match, "Яйцо") < 5:
                        add_temp_item(match, "Яйцо", min(1, 5 - _item_count(match, "Яйцо")))
        elif ability == "B":
            cost = 20 if player.armor >= 2 else 25
            if spend_mana(match, cost):
                blown = [enemy for enemy in enemies if enemy.alive]
                for enemy in blown:
                    if enemy.name in {"Куб", "Супер Куб"}:
                        enemy.hp = 0
                        enemy.alive = False
                        print(f"{enemy.name} сдуло с поля боя — он не вернётся!")
                    else:
                        enemy.stunned = max(enemy.stunned, 1)
                        print(f"{enemy.name} снесло ветром: он пропустит ход, возвращаясь на позицию.")
                    if player.armor >= 2 and enemy.alive:
                        damage_enemy(enemy, 8, player, match)
                    player.eggs += 1
                    if player.armor >= 5 and _item_count(match, "Яйцо") < 5:
                        add_temp_item(match, "Яйцо", min(1, 5 - _item_count(match, "Яйцо")))
                print(f"Тимоха собрал яйца со всех врагов: теперь у него {player.eggs}.")
                player.free_action = True
        elif ability == "C":
            if not player.timoha_charge_ready:
                if spend_mana(match, 10):
                    player.timoha_charge_ready = True
                    setattr(player, "skip_next_turn", True)
                    print("Тимоха заряжает удар и пропустит следующий ход.")
            else:
                target = choose_enemy(enemies)
                if target:
                    damage_enemy(target, _generic_damage_bonus(player, 35), player, match)
                    player.timoha_charge_ready = False
        elif ability == "D":
            if player.armor >= 4:
                last_round = getattr(player, "last_egg_toss_round", -999)
                if player.eggs <= 0:
                    print("У Тимохи нет яиц.")
                elif round_number - last_round < 2:
                    print("Подкинуть яйцо можно только раз в два раунда.")
                else:
                    living = [ally for ally in players if not ally.dead]
                    for i, ally in enumerate(living, 1):
                        print(f"{i}. {ally.display_account_name()} / {ally.display_name()}: {ally.hp}/{ally.max_hp} HP")
                    pick = safe_int(ask("Кому подкинуть яйцо? "), 1, len(living))
                    if pick is not None:
                        ally = living[pick - 1]
                        player.eggs -= 1
                        healed = ally.heal(12)
                        player.last_egg_toss_round = round_number
                        print(f"{ally.display_name()} получил яйцо и восстановил {healed} HP.")
            else:
                roman = next((p for p in players if p.character == "Ромчег" and not p.dead), None)
                if roman and player.eggs > 0 and spend_mana(match, 15):
                    _set_roman_intoxication(roman, roman.intoxication - 1, match)
                    player.eggs -= 1
                    setattr(player, "free_action", True)
                    print("Тимоха снял одну стадию опьянения Ромчега без траты своего хода.")
                else:
                    print("Нужен Ромчег в команде и хотя бы одно яйцо.")
        elif ability == "E":
            if player.eggs <= 0:
                print("У Тимохи нет яиц для ульты.")
            elif spend_mana(match, 50):
                stolen_eggs = player.eggs
                player.eggs = 0
                targets = [enemy for enemy in enemies if enemy.alive]
                for enemy in targets:
                    enemy.eggs = getattr(enemy, "eggs", 0) + max(1, stolen_eggs // max(1, len(targets)))
                    damage_enemy(enemy, _generic_damage_bonus(player, 35), player, match)
                    if any(p.character == "Ромчег" for p in players):
                        setattr(enemy, "intoxicated", True)
                print("Ограбление века завершено: яйца возвращены врагам.")

    elif c == "Мерон":
        if ability == "A":
            target = choose_enemy(enemies, basic_attack=True)
            if target and spend_mana(match, 5):
                dealt = 0
                if player.armor >= 6:
                    dmg = random.randint(16, 35)
                    dealt = damage_enemy(target, _generic_damage_bonus(player, dmg), player, match)
                    if dealt > 0 and target.alive and random.random() < 0.20:
                        target.stunned = max(target.stunned, 1)
                        print(f"На {target.name} наложен лаг: он может пропустить следующий ход.")
                else:
                    dmg = 16 if len(players) > 1 else 20
                    dealt = damage_enemy(target, _generic_damage_bonus(player, dmg), player, match)
                if (len(players) == 1 or player.armor >= 1) and dealt > 0:
                    _add_forum_charge(player)

        elif ability == "B":
            if player.forum_gauge < 30:
                print(f"Для изменения Форума нужно 30% шкалы. Сейчас: {player.forum_gauge}%.")
            else:
                player.forum_gauge -= 30
                effect = random.randint(1, 12)
                if effect == 1:
                    healed = sum(p.heal(30) for p in players if not p.dead)
                    print(f"Форум исцеляет всю команду: суммарно восстановлено {healed} HP.")
                elif effect == 2:
                    healed = player.heal(40)
                    print(f"Форум исцеляет Мерона на {healed} HP.")
                elif effect == 3:
                    living_enemies = [e for e in enemies if e.alive]
                    if living_enemies:
                        target = random.choice(living_enemies)
                        target.hp = target.max_hp
                        print(f"Форум полностью исцеляет противника {target.name} ({target.hp}/{target.max_hp} HP).")
                    else:
                        print("Форуму некого исцелять.")
                elif effect == 4:
                    player.forum_crit_bonus = max(float(getattr(player, "forum_crit_bonus", 0.0)), 0.10)
                    print("Критический шанс Мерона увеличен на 10 процентных пунктов до конца боя.")
                elif effect == 5:
                    player.forum_damage_bonus = True
                    print("Урон Мерона увеличен на 50% до конца боя.")
                elif effect == 6:
                    player.forum_damage_reduction = True
                    print("Получаемый Мероном урон снижен на 30% до конца боя.")
                elif effect == 7:
                    for foe in [e for e in enemies if e.alive]:
                        damage_enemy(foe, _generic_damage_bonus(player, 50), player, match)
                    print("Форум наносит всем противникам по 50 урона.")
                elif effect == 8:
                    for ally in players:
                        if not ally.dead:
                            deal_damage_to_player(ally, 30, match)
                    print("Форум забирает у каждого участника команды по 30 HP.")
                elif effect == 9:
                    dealt = deal_damage_to_player(player, 50, match)
                    print(f"Форум забирает у Мерона 50 HP (фактически потеряно {dealt}).")
                elif effect == 10:
                    match.temp_inventory.append({"name": "МакГаффин", "count": 1})
                    print("Форум выдал МакГаффин!")
                elif effect == 11:
                    item_name = random.choice(list(HEALING_ITEMS))
                    match.temp_inventory.append({"name": item_name, "count": 1})
                    print(f"Форум выдал случайную хилку/предмет маны: {item_name}.")
                elif effect == 12:
                    meron_skins = [skin for skin, character in SKIN_CHARACTER_MAP.items()
                                   if character == "Мерон"]
                    owned_meron_skins = player.account.setdefault("skins", [])
                    unowned_meron_skins = [skin for skin in meron_skins if skin not in owned_meron_skins]
                    if unowned_meron_skins:
                        skin_reward = random.choice(unowned_meron_skins)
                        owned_meron_skins.append(skin_reward)
                        if manager is not None and not player.account.get("_guest"):
                            manager.save()
                        print(f"Форум выдал новый постоянный скин для Мерона: {skin_reward}!")
                    else:
                        print("У аккаунта уже открыты все доступные скины Мерона.")
                print(f"Изменение Форума потратило 30%. Остаток шкалы: {player.forum_gauge}%.")

        elif ability == "C":
            if player.forum_gauge < 20:
                print(f"Для способности нужно 20% шкалы Форума. Сейчас: {player.forum_gauge}%.")
            else:
                target = choose_enemy(enemies)
                if target:
                    player.forum_gauge -= 20
                    for foe in [e for e in enemies if e.alive]:
                        damage_enemy(foe, _generic_damage_bonus(player, 20), player, match)
                    if target.alive:
                        target.stunned = max(target.stunned, 1)
                        print(f"{target.name} оглушён на один ход.")
                    print(f"«Оператор там вэхэ»: всем врагам нанесено по 20 урона. Остаток шкалы: {player.forum_gauge}%.")

        elif ability == "D":
            target = choose_enemy(enemies)
            if target and target.boss:
                print("Гипноз не действует на боссов.")
            elif target:
                if not any(foe is not target and foe.alive for foe in enemies):
                    print("Для гипноза нужен хотя бы ещё один живой противник.")
                elif player.forum_gauge < 50:
                    print(f"Для гипноза нужно 50% шкалы Форума. Сейчас: {player.forum_gauge}%.")
                elif spend_mana(match, 20):
                    player.forum_gauge -= 50
                    setattr(target, "infected", True)
                    print(f"{target.name} загипнотизирован: в свой следующий ход атакует другого противника на 50% обычного урона.")
                    print(f"Остаток шкалы Форума: {player.forum_gauge}%.")

        elif ability == "E":
            required = player.forum_gauge >= 100
            if not required:
                print(f"Для ульты нужна шкала Форума 100%. Сейчас: {player.forum_gauge}%.")
            else:
                target = choose_enemy(enemies)
                if target:
                    damage = 80 if is_solo else 60
                    player.forum_gauge = 0
                    pending_double = player.next_attack_double
                    player.next_attack_double = False
                    if getattr(match, "armor_mode", False):
                        match.armor_meron_ultimate_active = True
                    damage_enemy(target, _generic_damage_bonus(player, damage), player, match)
                    if getattr(match, "armor_mode", False):
                        match.armor_meron_ultimate_active = False
                    player.next_attack_double = pending_double

        elif ability == "F":
            # Пожертвование сохраняет исходные последствия и дополнительно
            # заряжает шкалу Форума: потеря HP, удвоение следующей атаки, +70%.
            dealt = deal_damage_to_player(player, 40, match)
            player.next_attack_double = True
            before = player.forum_gauge
            player.forum_gauge = min(100, player.forum_gauge + 70)
            gained = player.forum_gauge - before
            print(f"Мерон жертвует Форуму: потеряно {dealt} HP, следующая атака будет вдвое сильнее.")
            print(f"Шкала Форума увеличена на {gained}% (теперь {player.forum_gauge}%).")

    # D Тимохи — действие без траты хода: после него можно сразу выбрать ещё одну способность.
    if getattr(player, "free_action", False):
        setattr(player, "free_action", False)
        return player_action(player, players, enemies, match, manager, round_number, is_solo, allow_escape)
    # Скорость убывания шкалы Форума не задана численно; поэтому прототип её не уменьшает.
    return True



def _enemy_effective_attack(enemy: Enemy) -> int:
    """Текущий урон врага с учётом накопленного ослабления от яиц Тимохи."""
    multiplier = float(getattr(enemy, "timoha_egg_damage_multiplier", 1.0))
    return max(0, int(round(enemy.attack * multiplier)))


def hit_player_from_enemy(enemy: Enemy, target: Player, amount: int, match: MatchState,
                          armor_piercing: bool = False) -> int:
    match.ny_last_attack_hit = False
    if getattr(match, "new_year_mode", False) and getattr(match, "ny_skates_dodge", False):
        match.ny_skates_dodge = False
        match.ny_last_attack_hit = False
        print(f"Манёвр на коньках срабатывает: {target.display_name()} уходит с траектории атаки!")
        return 0
    if getattr(match, "new_year_mode", False) and getattr(target, "dodge_next_attack", False):
        target.dodge_next_attack = False
        print(f"{target.display_name()} уклоняется от атаки!")
        return 0
    # Ослабление от яиц Тимохи применяется ко всем типам атак, включая
    # специальные атаки с фиксированным уроном (не только enemy.attack).
    egg_multiplier = float(getattr(enemy, "timoha_egg_damage_multiplier", 1.0))
    if egg_multiplier != 1.0:
        amount = max(0, int(round(amount * egg_multiplier)))
    # Первый заряд пассивки Шкипера ослабляет врага: -25% урона
    # и 20% общего шанса промаха для всех его атак.
    skipper_weakened = bool(getattr(enemy, "weakened", False))
    if skipper_weakened:
        amount = max(0, int(round(amount * 0.75)))
    # Теневой Страж и Теневой Голем обычно не промахиваются, но охлаждение
    # Шкипера накладывает на них обычный 20% шанс промаха.
    roll = random.random()
    miss_chance = 0.20 if skipper_weakened else (0.0 if enemy.name in {"Теневой Страж", "Теневой Голем"} else MISS_CHANCE)
    crit_chance = 0.20 if enemy.name in {"Теневой Страж", "Теневой Голем"} else CRITICAL_CHANCE
    if roll < miss_chance:
        print(f"{enemy.name} промахивается по {target.display_name()}!")
        return 0
    match.ny_last_attack_hit = True
    if roll >= 1 - crit_chance:
        amount = int(amount * CRITICAL_MULTIPLIER)
        print(f"КРИТИЧЕСКИЙ УДАР {enemy.name}! {amount} урона до защиты цели (+25%).")
    # Пока Нуар жив, вся вражеская команда получает +2 к каждому попаданию.
    if any(e.alive and e.name == "Нуар" for e in getattr(match, "current_enemies", [])):
        amount += 2
    before = target.hp + target.mana_shield
    dealt = deal_damage_to_player(target, amount, match, armor_piercing=armor_piercing)
    after = target.hp + target.mana_shield
    if target.character == "Шкипер" and after < before and random.random() < 0.15:
        enemy.cooling_charges += 1
        if enemy.cooling_charges == 1:
            enemy.weakened = True
            print(f"Пассивка Шкипера сработала (15%): {enemy.name} охлаждён — его урон снижен на 25%, шанс промаха повышен до 20%.")
        else:
            enemy.cooling_charges = 0
            enemy.stunned = max(enemy.stunned, 1)
            print(f"Пассивка Шкипера сработала (15%): {enemy.name} оглушён на один ход.")
    return dealt


def _new_year_hit(enemy: Enemy, player: Player, amount: int, match: MatchState, frost: int = 0,
                  armor_piercing: bool = False) -> None:
    if player.dead:
        return
    if enemy.name in {"Снежный Ассасин", "Снегассасин"} and any(
        other.alive and other is not enemy and other.name in {"Снежный Ассасин", "Снегассасин"}
        for other in getattr(match, "current_enemies", [])
    ):
        amount += 3
    if getattr(enemy, "ny_egg_weakened", False):
        amount = int(round(amount * 0.75))
    dealt = hit_player_from_enemy(enemy, player, amount, match, armor_piercing=armor_piercing)
    if frost and getattr(match, "ny_last_attack_hit", False) and player.character != "Шкипер":
        guard = getattr(match, "ny_frost_guard_active", False)
        warmth = getattr(match, "ny_warmth_waves", 0) > 0
        if guard:
            print("Защита будки смотрителя предотвращает Обморожение.")
        elif warmth:
            print("Праздничное тепло защищает команду от Обморожения.")
        elif random.random() < 0.20:
            player.frost_charges = getattr(player, "frost_charges", 0) + frost
            print(f"Ледяной эффект срабатывает! {player.display_name()} получает заряд Обморожения ({player.frost_charges}).")
        else:
            print("Ледяной эффект не сработал — Обморожения нет.")

def _new_year_boss_attack(enemy: Enemy, players: list[Player], match: MatchState) -> None:
    living = [p for p in players if not p.dead]
    if not living: return
    stage = 1 if enemy.hp > 70 else 2
    enemy.ny_drunk_stage = max(getattr(enemy, "ny_drunk_stage", 0), 1)
    if stage == 2:
        target = random.choice(living)
        print("Пьяный Санта-Роман швыряет бутылку шампанского сквозь броню!")
        original_shield = target.mana_shield
        effective_shield = original_shield // 2
        target.mana_shield = effective_shield
        _new_year_hit(enemy, target, 22, match, armor_piercing=True)
        attack_landed = getattr(match, "ny_last_attack_hit", False)
        # Половина щита игнорируется атакой, но не уничтожается; расходуется
        # только та половина, которая реально могла поглотить урон.
        shield_spent = effective_shield - target.mana_shield
        target.mana_shield = max(0, original_shield - shield_spent)
        if attack_landed:
            target.bleed_next += 4
        if enemy.turns_alive % 2 == 0:
            print("Ледяной Молотов взрывается в центре поля!")
            for pl in living:
                _new_year_hit(enemy, pl, 15, match)
            weakest = min(living, key=lambda x: x.hp)
            if weakest.character != "Шкипер" and random.random() < 0.20:
                weakest.skip_next_turn = True
                print(f"Ледяной Молотов замораживает {weakest.display_name()}!")
            else:
                print("В этот раз ледяной взрыв никого не заморозил.")
            for pl in living: pl.intoxication = min(3, pl.intoxication + 1)
        return
    gift_turn = enemy.turns_alive % 3 == 0
    toast_turn = enemy.turns_alive % 2 == 0
    if gift_turn:
        target = random.choice(living)
        print("Пьяный Санта-Роман достаёт из мешка сюрприз!")
        if random.random() < .5:
            for pl in living: _new_year_hit(enemy, pl, 15, match, frost=1)
        else:
            _new_year_hit(enemy, target, 25, match)
    if toast_turn:
        print("Санта-Роман делает новогодний тост, лечится на 10 HP и крепчает!")
        enemy.hp = min(enemy.max_hp, enemy.hp + 10)
        enemy.ny_drunk_stage = min(3, enemy.ny_drunk_stage + 1)
        enemy.attack += 4
    if not gift_turn and not toast_turn:
        target = random.choice(living)
        print("Санта-Роман бьёт тяжёлым мешком!")
        _new_year_hit(enemy, target, 18 + 4 * (enemy.ny_drunk_stage - 1), match, frost=1)

def _new_year_player_turn(player: Player) -> bool:
    charges = getattr(player, "frost_charges", 0)
    if charges >= 2:
        player.frost_charges = 0
        player.skip_next_turn = False
        player.frost_damage_penalty = 0
        print(f"{player.display_name()} замерзает и пропускает этот ход!")
        return True
    if charges == 1:
        player.frost_damage_penalty = 3
        player.frost_charges = 0
    else:
        player.frost_damage_penalty = 0
    if getattr(player, "skip_next_turn", False):
        player.skip_next_turn = False
        print(f"{player.display_name()} пропускает ход из-за заморозки!")
        return True
    return False

def enemy_attack(enemy: Enemy, players: list[Player], match: MatchState, round_number: int) -> None:
    if not enemy.alive:
        return
    if getattr(enemy, "summoned_round", None) == round_number:
        print(f"{enemy.name} появляется на поле боя и начнёт действовать со следующего раунда.")
        return
    enemy.turns_alive += 1
    feduk_active = getattr(match, "feduk_ally", False)
    feduk_expiry = getattr(match, "feduk_ally_until_branch", None)
    if feduk_expiry is not None:
        feduk_active = feduk_active and match.branch_count <= feduk_expiry
    if feduk_active:
        print(f"Федук принимает на себя атаку {enemy.name}. У него бесконечное HP.")
        return
    if enemy.stunned > 0:
        enemy.stunned -= 1
        print(f"{enemy.name} оглушён и пропускает ход.")
        return
    if enemy.frozen > 0:
        enemy.frozen -= 1
        print(f"{enemy.name} заморожен и пропускает ход.")
        return

    # Заражение Форумом перехватывает следующий ход врага: он атакует
    # другого живого противника обычным уроном, уменьшенным вдвое.
    # Проверка стоит до специальных атак, чтобы способность работала
    # и на противниках с уникальными сценариями поведения.
    if getattr(enemy, "infected", False):
        enemy_allies = [foe for foe in getattr(match, "current_enemies", [])
                        if foe is not enemy and foe.alive]
        if enemy_allies:
            enemy.infected = False
            victim = random.choice(enemy_allies)
            damage = math.ceil(_enemy_effective_attack(enemy) * 0.5)
            absorbed = min(max(0, victim.shield), damage)
            victim.shield -= absorbed
            hp_damage = min(max(0, victim.hp), damage - absorbed)
            victim.hp -= hp_damage
            print(f"{enemy.name} под гипнозом атакует своего союзника {victim.name}: "
                  f"{damage} урона (50% обычной атаки; щит поглотил {absorbed}).")
            if victim.hp <= 0:
                victim.hp = 0
                victim.alive = False
                print(f"{victim.name} повержен атакой союзника!")
            return

    converted_player = getattr(enemy, "converted_player", None)
    if converted_player is not None:
        targets = [p for p in players if not p.dead and p is not converted_player and not getattr(p, "turned_zombie", False)]
        if targets:
            victim = random.choice(targets)
            damage = math.ceil(5 * float(getattr(match, "zstory_damage_multiplier", 1.0)))
            print(f"Обращённый {converted_player.display_name()} атакует союзника на {damage} урона!")
            deal_damage_to_player(victim, damage, match)
        return
    if enemy.name in ZOMBIE_ENEMIES:
        _zombie_enemy_attack(enemy, players, match)
        return

    if getattr(match, "armor_mode", False) and enemy.name.startswith("Элитный "):
        living = [p for p in players if not p.dead]
        if not living:
            return
        if enemy.name == "Элитный Красный Ассасин":
            target = getattr(enemy, "locked_target", None)
            if target is None or target.dead:
                target = random.choice(living)
                enemy.locked_target = target
            print("Элитный Красный Ассасин применяет «Багровый клинок»!")
            dealt = hit_player_from_enemy(enemy, target, 17, match)
            if dealt > 0 and not target.dead and random.random() < 0.20:
                target.skip_next_turn = True
                print(f"Кровопотеря: {target.display_name()} пропустит следующий ход.")
            return
        if enemy.name == "Элитный Каменный Паладин":
            enemy.elite_damage = getattr(enemy, "elite_damage", 15)
            print(f"Элитный Каменный Паладин бьёт каменным копьём на {enemy.elite_damage} урона!")
            hit_player_from_enemy(enemy, random.choice(living), enemy.elite_damage, match)
            enemy.elite_damage += 2
            return
        if enemy.name == "Элитный Нуар":
            console_target = random.choice(living)
            print(f"Элитный Нуар атакует консолью: {console_target.display_name()} получает 16 урона.")
            hit_player_from_enemy(enemy, console_target, 16, match)
            enemy.control_charge = getattr(enemy, "control_charge", 0) + 1
            if enemy.control_charge >= 3:
                # Первая атака Нуара могла вывести из строя последнего игрока.
                # Не выбираем цель управления из пустого списка после этого.
                living_after_attack = [p for p in players if not p.dead]
                enemy.control_charge = 0
                if not living_after_attack:
                    return
                controlled = random.choice(living_after_attack)
                allies = [p for p in living_after_attack if p is not controlled]
                if allies:
                    victim = random.choice(allies)
                    print(f"Элитный Нуар захватывает {controlled.display_name()}: тот атакует союзника {victim.display_name()} обычной атакой!")
                    hit_player_from_enemy(enemy, victim, 17, match)
                else:
                    print("Нуар захватывает единственного бойца, но союзников для атаки нет.")
            else:
                print(f"Элитный Нуар заряжает управление ({enemy.control_charge}/2).")
            return
        if enemy.name == "Элитный Злой Компьютер":
            healed = 0
            for foe in getattr(match, "current_enemies", []):
                if foe.alive:
                    before = foe.hp
                    foe.hp = min(foe.max_hp, foe.hp + 10)
                    healed += foe.hp - before
            print(f"Элитный Злой Компьютер восстанавливает врагам до 10 HP (всего восстановлено {healed}).")
            return
        if enemy.name == "Элитный ТНТ-ино":
            jumps = getattr(enemy, "jumps_left", 2)
            if jumps > 0:
                target = random.choice(living)
                print(f"Элитный ТНТ-ино прыгает на {target.display_name()} и наносит 25 урона!")
                hit_player_from_enemy(enemy, target, 25, match)
                enemy.jumps_left = jumps - 1
                if enemy.jumps_left <= 0:
                    enemy.hp = 0; enemy.alive = False
                    print("Элитный ТНТ-ино взрывается и погибает. Его дух улетает в небеса!")
            return

    if enemy.name == "Нуар":
        if enemy.turns_alive % 2 == 0:
            print("Нуар выпускает волну тьмы: вся команда получает 30 урона!")
            for player in players:
                if not player.dead:
                    hit_player_from_enemy(enemy, player, 28, match)
        else:
            print("Нуар выжидает, пока его приспешники атакуют.")
        return

    # Специальные противники Новогоднего режима.
    if getattr(match, "new_year_mode", False):
        living = [p for p in players if not p.dead]
        if not living:
            return
        target = random.choice(living)
        name = enemy.name
        egg_turns = getattr(enemy, "ny_egg_suppression_turns", 0)
        if egg_turns > 0:
            enemy.ny_egg_suppression_turns = egg_turns - 1
            print(f"{name} бездействует из-за украденного яйца ({enemy.ny_egg_suppression_turns} хода подавления осталось).")
            return
        if name == "Снеговик":
            print("Снеговик швыряет снежок с камнем!")
            _new_year_hit(enemy, target, 10, match, frost=1)
            return
        if name == "Снежный Ассасин":
            dmg = 20 if getattr(target, "frost_charges", 0) else 15
            print("Снежный Ассасин использует «Ледяной выпад»!")
            _new_year_hit(enemy, target, dmg, match, frost=1)
            return
        if name == "Снегассасин":
            print("Снегассасин метает «Кровавую сосульку»!")
            dealt = _new_year_hit(enemy, target, 15, match)
            if getattr(match, "ny_last_attack_hit", False):
                target.bleed_next += 5
            return
        if name == "Новогодний ТНТино":
            if not getattr(enemy, "ny_finale", False) and (enemy.hp < 15 or enemy.turns_alive >= 2):
                enemy.ny_finale = True
            if getattr(enemy, "ny_finale", False):
                print("Новогодний ТНТино взрывается фейерверком!")
                for pl in living:
                    _new_year_hit(enemy, pl, 25, match, frost=1)
                enemy.hp = 0; enemy.alive = False
            else:
                print("Новогодний ТНТино бросает ледяную хлопушку!")
                _new_year_hit(enemy, target, 12, match, frost=1)
            return
        if name == "Обледеневший Злой Компьютер":
            print("Обледеневший Злой Компьютер вызывает «Синий экран»!")
            _new_year_hit(enemy, target, 12, match)
            match.shared_mana = max(0, match.shared_mana - 5)
            return
        if name == "Новогодний Нуар":
            print("Новогодний Нуар бьёт шипастой булавой!")
            _new_year_hit(enemy, target, 18, match, frost=1)
            if getattr(match, "ny_last_attack_hit", False):
                target.bleed_next += 4
            return
        if name == "Новогодний Каменный Паладин":
            print("Новогодний Каменный Паладин атакует ледорубом, пробивая половину щита!")
            original_shield = target.mana_shield
            effective_shield = original_shield // 2
            target.mana_shield = effective_shield
            _new_year_hit(enemy, target, 16, match)
            shield_spent = effective_shield - target.mana_shield
            target.mana_shield = max(0, original_shield - shield_spent)
            return
        if name == "Новогодний Каменный Гиг":
            if getattr(enemy, "gig_charging", False):
                print("Каменный Гиг бросает огромный снежный ком!")
                _new_year_hit(enemy, target, 35, match)
                enemy.gig_charging = False
            else:
                print("Каменный Гиг лепит огромный снежный ком...")
                enemy.gig_charging = True
            return
        if name == "Пьяный Санта-Роман":
            _new_year_boss_attack(enemy, players, match)
            return

    target = None
    taunt_target = getattr(match, "taunt_player", None)
    if taunt_target is not None and getattr(taunt_target, "taunt_active", False) and not taunt_target.dead:
        target = taunt_target
    else:
        target = choose_target(players)
    if target is None:
        return

    if enemy.name == "Блок" or enemy.name == "Куб":
        print(f"{enemy.name} не атакует.")
        return
    if enemy.name == "ТНТино":
        # После прыжка ТНТино взрывается и погибает независимо от попадания.
        if random.random() < 0.50:
            print("ТНТино прыгает на персонажа и взрывается!")
            hit_player_from_enemy(enemy, target, 25, match)
            enemy.hp = 0
            enemy.alive = False
            print("ТНТино уничтожен собственным взрывом!")
        else:
            print("ТНТино не атаковал в этот ход.")
        return
    if enemy.name == "Супер Куб":
        dealt = hit_player_from_enemy(enemy, target, 10, match)
        if dealt > 0:
            for other in players:
                if other is not target and not other.dead:
                    setattr(other, "marked", False)
            setattr(target, "marked", True)
            for other_enemy in []:
                pass
            for other_enemy in getattr(match, "current_enemies", []):
                if other_enemy.alive and other_enemy is not enemy:
                    other_enemy.attack += 5
                    setattr(other_enemy, "supercube_boosted", True)
            setattr(match, "supercube_bonus_active", True)
            print(f"{target.display_name()} помечен лучом; урон остальных врагов повышен на 5 в этом ходу.")
        return
    if enemy.name in {"Каменный голем", "Теневой Страж"}:
        if enemy.turns_alive % 2 == 0:
            hit_player_from_enemy(enemy, target, 20, match)
            print(f"{enemy.name} бросает камень!")
        else:
            print(f"{enemy.name} готовится к броску камня.")
        if enemy.name == "Теневой Страж" and not enemy.shadow_clone and enemy.turns_alive % 3 == 0:
            clone = create_enemy("Теневой Страж")
            clone.shadow_clone = True
            clone.shadow_real = False
            clone.summoned_round = round_number
            getattr(match, "current_enemies", []).append(clone)
            print("Теневой Страж создаёт своего теневого клона!")
        return
    if enemy.name == "Теневой Голем":
        if enemy.hp < 20:
            print("Теневой Голем выпускает ЛУЧ СМЕРТИ! Вся команда получает 50 урона!")
            for player in players:
                if not player.dead:
                    hit_player_from_enemy(enemy, player, 50, match)
            if any(not player.dead for player in players):
                enemy.alive = False
                enemy.hp = 0
                for summoned in getattr(match, "current_enemies", []):
                    if summoned is not enemy and summoned.name == "Теневой Ассасин":
                        summoned.alive = False
                        summoned.hp = 0
                setattr(match, "shadow_golem_transformed", True)
                print("Теневой Голем превращается в Шедоу-поинт!")
            return
        if enemy.turns_alive % 2 == 0:
            summoned_group = []
            for _ in range(2):
                real = create_enemy("Теневой Ассасин")
                real.shadow_real = True
                real.summoned_round = round_number
                summoned_group.append(real)
                for _clone in range(2):
                    clone = create_enemy("Теневой Ассасин")
                    clone.shadow_clone = True
                    clone.summoned_round = round_number
                    summoned_group.append(clone)
            getattr(match, "current_enemies", []).extend(summoned_group)
            print("Теневой Голем призывает двух Теневых Ассасинов: каждый появляется с двумя клонами!")
            if random.random() < 0.35:
                victim = random.choice([p for p in players if not p.dead])
                allies = [p for p in players if not p.dead and p is not victim]
                hypnotized_target = random.choice(allies) if allies else victim
                print(f"Теневой Голем гипнотизирует {victim.display_name()}: тот атакует союзника!")
                hit_player_from_enemy(enemy, hypnotized_target, 35, match)
            else:
                hit_player_from_enemy(enemy, target, 35, match)
                print("Теневой Голем наносит удар тёмной скалой.")
        else:
            print("Теневой Голем накапливает тёмную энергию.")
        return
    if enemy.name == "Ракетчик":
        if enemy.hp <= 50 and random.random() < 0.5:
            print("Ракетчик прыгает на команду!")
            for p in players:
                if not p.dead:
                    hit_player_from_enemy(enemy, p, 25, match)
        else:
            for _ in range(2):
                hit_player_from_enemy(enemy, target, 10, match)
        return
    if enemy.name == "Меха-Уничтожитель":
        if getattr(enemy, "laser_cancel_next", False):
            enemy.laser_cancel_next = False
            print("Заряженный лазер Меха-Уничтожителя сбит ударом Тимохи!")
            if getattr(match, "armor_mode", False):
                timoha = getattr(enemy, "laser_cancel_by", None)
                enemy.laser_cancel_by = None
                if timoha is not None and timoha.character == "Тимоха":
                    timoha.armor_laser_interruptions = getattr(timoha, "armor_laser_interruptions", 0) + 1
                    if timoha.armor_laser_interruptions >= 2:
                        _armor_mark_personal_quest(timoha, match)
            return
        if enemy.hp >= 51:
            if enemy.turns_alive % 2 == 0:
                hit_player_from_enemy(enemy, target, 45, match)
                print("Меха-Уничтожитель выпускает заряженный лазер!")
            else:
                hit_player_from_enemy(enemy, target, 20, match)
                print("Меха-Уничтожитель стреляет лазером.")
        elif enemy.hp >= 26:
            hit_player_from_enemy(enemy, target, 20, match)
            if not target.dead and not (target.character == "Чокобой" and target.armor >= 4):
                target.burn_next += 5
            hit_player_from_enemy(enemy, target, 20, match)
            if not target.dead and not (target.character == "Чокобой" and target.armor >= 4):
                target.burn_next += 5
            print("Меха-Уничтожитель атакует кулаками; каждое попадание накладывает горение 5 HP на следующий ход.")
        else:
            hit_player_from_enemy(enemy, target, 20, match)
            hit_player_from_enemy(enemy, target, 20, match)
            if random.random() < 0.25:
                print("Меха-Уничтожитель прыгает на команду и взрывается!")
                for p in players:
                    if not p.dead:
                        hit_player_from_enemy(enemy, p, 60, match)
        return

    if enemy.name == "Теневой Ассасин":
        hit_player_from_enemy(enemy, target, enemy.attack, match)
        print(f"Теневой Ассасин атакует {target.display_name()}.")
        return

    damage = enemy.attack
    if enemy.name == "Красный ассасин" and any(e.alive and e.name == "Зелёный призрак" for e in getattr(match, "current_enemies", [])):
        # Сам факт усиления задан, но размер усиления нет; пока выводится предупреждение.
        print("Красный ассасин усилен присутствием Зелёного призрака (число бонуса не задано).")
    if enemy.name == "Красный ассасин":
        dealt = hit_player_from_enemy(enemy, target, damage, match)
        if dealt > 0 and not target.dead and not (target.character == "Чокобой" and target.armor >= 4):
            target.bleed_next += 5
            print("Кровавый порез: дополнительно 5 HP в начале следующего хода (если цель не защищена от дебаффов).")
    elif enemy.name == "Каменный Паладин":
        hit_player_from_enemy(enemy, target, 12, match)
        print("Каменный Паладин наносит удар топором.")
    elif enemy.name == "Меха-Уничтожитель":
        hit_player_from_enemy(enemy, target, 20, match)
    else:
        hit_player_from_enemy(enemy, target, damage, match)
        print(f"{enemy.name} атакует {target.display_name()} на {damage} урона.")



def _set_roman_intoxication(player: Player, value: int, match: Optional[MatchState] = None) -> None:
    player.intoxication = max(0, min(3, int(value)))
    if (match is not None and getattr(match, "zombie_mode", False)
            and player.character == "Ромчег" and player.intoxication < 3
            and int(getattr(player, "infection", 0)) >= 99
            and not getattr(player, "turned_zombie", False)):
        _zombie_add_infection(player, 1, match=match)


def _zombie_add_infection(player: Player, amount: int, *, doubled: bool = False, match: Optional[MatchState] = None) -> None:
    if player.dead:
        return
    # Левас полностью защищён от заражения только в трансформированной форме
    # Чокобоя во время финального боя Акта 2.
    if (getattr(match, "zstory_act2", False)
            and getattr(player, "zstory_levas_npc", False)
            and getattr(player, "zstory_chokoboy_transformed", False)):
        return
    actual = amount * (2 if doubled else 1)
    cap = 99 if (getattr(match, "zombie_mode", False) and player.character == "Ромчег" and player.intoxication >= 3) else 100
    player.infection = min(cap, max(0, int(getattr(player, "infection", 0)) + actual))
    print(f"Заражение {player.display_name()}: +{actual}% (итого {player.infection}%).")
    if player.infection >= 100 and not getattr(player, "turned_zombie", False):
        player.turned_zombie = True
        player.infection_before_turn = player.infection
        player.hp_before_turn = player.hp
        if match is not None:
            converted = Enemy(name=f"Обращённый союзник: {player.display_name()}", hp=player.hp, max_hp=player.hp,
                              kind="story", attack=5, boss=False)
            converted.converted_player = player
            match.current_enemies.append(converted)
        print(f"{player.display_name()} полностью заражён и обращается против команды!")


def _zombie_enemy_attack(enemy: Enemy, players: list[Player], match: MatchState) -> None:
    alive = [p for p in players if not p.dead and not getattr(p, "turned_zombie", False)]
    if not alive:
        return
    target = choose_target(alive)
    if target is None:
        return
    others = [e for e in getattr(match, "current_enemies", []) if e.alive and e is not enemy]
    marked = bool(getattr(target, "zombie_marked_round", -1) == getattr(match, "zombie_round", 0))

    def hit(victim: Player, damage: int, infection: int, *, splash=False):
        multiplier = float(getattr(match, "zstory_damage_multiplier", 1.0))
        damage = math.ceil(damage * multiplier)
        shield_before = int(getattr(victim, "mana_shield", 0))
        was_invulnerable = int(getattr(victim, "invulnerable_rounds", 0)) > 0
        dealt = hit_player_from_enemy(enemy, victim, damage, match)
        # Успешное попадание заражает и сквозь манный щит: щит блокирует урон,
        # но не сам контакт с заражённым противником. Промах/неуязвимость не заражают.
        landed = bool(getattr(match, "ny_last_attack_hit", False)) and not was_invulnerable
        shield_contact = shield_before > int(getattr(victim, "mana_shield", 0))
        if landed and (dealt > 0 or shield_contact):
            _zombie_add_infection(victim, infection, doubled=bool(getattr(victim, "zombie_marked_round", -1) == getattr(match, "zombie_round", 0)), match=match)
        return dealt

    name = enemy.name
    if name == "Зомби Красный Ассасин":
        dealt = hit(target, 15, 20)
        if dealt and not target.dead:
            target.bleed_next += 5
            target.zombie_bleed_infection_next = getattr(target, "zombie_bleed_infection_next", 0) + 5
            print("Кровотечение: ещё 5 HP в начале следующего раунда; при срабатывании +5% заражения.")
        if any(e.alive and e.name == "Зомби Зелёный Ассасин" for e in others):
            print("Синергия ассасинов: Красный Ассасин усилен присутствием Зелёного.")
    elif name == "Зомби Зелёный Ассасин":
        if random.random() < 0.20:
            print("Зелёный Ассасин промахивается из-за Слепой ярости.")
        else:
            hit(target, 18, 15)
    elif name == "Зомби Мутант Зелёный Ассасин":
        for _ in range(2):
            if target.dead: break
            hit(target, 10, 15)
    elif name in {"Зомби Братья", "Заражённые Братья"}:
        hits = 2 if enemy.hp > 25 else 1
        for damage in ([12, 12][:hits]):
            if target.dead: break
            hit(target, damage, 15)
    elif name == "Зомби Злой Комп":
        hit(target, 8, 0)
        target.zombie_marked_round = getattr(match, "zombie_round", 0)
        print(f"{target.display_name()} помечен красным лучом: заражение от других зомби удвоено в этом раунде.")
    elif name == "Зомби ТНТино":
        if random.random() < 0.50:
            print("Зомби ТНТино совершает биологический подрыв!")
            hit(target, 25, 30)
            for ally in players:
                if ally is not target and not ally.dead:
                    hit(ally, 10, 30)
            enemy.hp = 0; enemy.alive = False
        else:
            hit(target, 15, 20)
    elif name == "Мутант Зомби ТНТино":
        if enemy.hp <= 27 and not getattr(enemy, "head_charge_used", False):
            enemy.head_charge_used = True
            victim = random.choice(alive)
            print("Нестабильный нарост: голова-шашка отстреливается в случайного союзника!")
            hit(victim, 15, 15)
        else:
            print("Мутант ТНТино готовит двойную детонацию!")
            hit(target, 35, 40)
            for ally in players:
                if ally is not target and not ally.dead:
                    hit(ally, 15, 40)
            enemy.hp = 0; enemy.alive = False
    elif name == "Зомби Каменный Паладин":
        hit(target, 15, 15)
    elif name == "Зомби Ракетчик":
        if enemy.hp <= 55:
            print("Ракетчик без пушки совершает чумной прыжок и распыляет вирус!")
            hit(target, 25, 25)
            for ally in players:
                if not ally.dead:
                    _zombie_add_infection(ally, 10, match=match)
        elif random.random() < 0.25:
            hit(target, 25, 25)
        else:
            for _ in range(2):
                if target.dead: break
                hit(target, 10, 15)
    elif name == "Зомби Нуар":
        if enemy.hp <= 40:
            hit(target, 15, 20)
        else:
            hit(target, 20, 25)


def run_zombie_battle(players: list[Player], enemy_names: list[str], match: MatchState,
                      manager: AccountManager, wave_number: int) -> bool:
    enemies = [create_enemy(name) for name in enemy_names]
    match.current_enemies = enemies
    match.players = players
    match.zombie_wave = wave_number
    setattr(match, "escaped", False)
    round_number = 0
    for player in players:
        if player.character == "Стасян":
            player.cap_used = False
    setattr(match, "team_guard_round", None)
    print("\n========== ЗОМБИ-ВОЛНА %d ==========" % wave_number)
    for enemy in enemies:
        print(f"- {enemy.name}: {enemy.hp} HP")
    while True:
        if all_enemies_dead(enemies):
            print("Волна полностью зачищена!")
            break
        if not any(not p.dead and not getattr(p, "turned_zombie", False) for p in players):
            print("Вся команда выбыла. Зомби-режим окончен.")
            return False
        round_number += 1
        match.zombie_round = round_number
        match.shared_mana += 10
        print(f"\n--- Раунд {round_number}; общая мана: {match.shared_mana} ---")
        for player in players:
            if player.dead or getattr(player, "turned_zombie", False): continue
            if player.bleed_next:
                bleed = player.bleed_next; player.bleed_next = 0
                deal_damage_to_player(player, bleed, match)
                bonus_infection = int(getattr(player, "zombie_bleed_infection_next", 0))
                player.zombie_bleed_infection_next = 0
                if bonus_infection:
                    _zombie_add_infection(player, bonus_infection, match=match)
            if player.dead: continue
            player_action(player, players, enemies, match, manager, round_number, len(players) == 1, allow_escape=True)
            if getattr(match, "escaped", False):
                return True
            if all_enemies_dead(enemies): break
        # Побеждённый обращённый союзник возвращается с прежним HP и очищенной шкалой.
        for converted in [e for e in enemies if getattr(e, "converted_player", None) is not None and not e.alive]:
            ally = converted.converted_player
            ally.turned_zombie = False
            ally.infection = 0
            ally.hp = max(1, int(getattr(ally, "hp_before_turn", ally.hp)))
            print(f"{ally.display_name()} возвращается в команду с {ally.hp} HP и 0% заражения!")
        if all_enemies_dead(enemies): break
        team_guard = getattr(match, "team_guard_round", None) == round_number
        if team_guard:
            print("Кепка Стасяна блокирует всю фазу зомби: команда не получает урон и заражение.")
        else:
            for enemy in list(enemies):
                if enemy.alive:
                    enemy_attack(enemy, players, match, round_number)
                    if not any(not p.dead and not getattr(p, "turned_zombie", False) for p in players): break
        if team_guard:
            setattr(match, "team_guard_round", None)
    if not any(not p.dead and not getattr(p, "turned_zombie", False) for p in players):
        return False
    # После отражения каждой волны есть отдельный 40% шанс найти один лечебный/манный расходник.
    if random.random() < 0.40:
        dropped_item = choose_zombie_loot()
        add_temp_item(match, dropped_item)
        print(f"После волны найден расходник: {dropped_item}!")
    # Награды за каждого противника; kind='story' исключает стандартную награду.
    for enemy in enemies:
        if enemy.name in {"Зомби Ракетчик", "Зомби Нуар"}:
            reward = 300
        elif enemy.name in {"Зомби ТНТино", "Мутант Зомби ТНТино", "Зомби Каменный Паладин"}:
            reward = random.randint(60, 70)
        else:
            reward = 25
        grant_copesips(players, reward)
        print(f"Награда за {enemy.name}: каждому участнику +{reward} копе-сипов.")
    return True


def zombie_use_infection_item(players: list[Player], stock: dict[str, int], *, item: str, match: Optional[MatchState] = None) -> bool:
    if stock.get(item, 0) <= 0:
        print(f"Нет предмета «{item}».")
        return False
    for i, ally in enumerate(players, 1):
        print(f"{i}. {ally.display_account_name()} / {ally.display_name()}: {ally.infection}% заражения" + (" [выбыл]" if ally.dead else ""))
    n = safe_int(ask("Кого обработать? "), 1, len(players))
    if n is None:
        return False
    target = players[n - 1]
    if item == "Антидот" and getattr(target, "turned_zombie", False):
        print("Не имеет смысла.")
        return False
    if item == "Антидот":
        target.infection = max(0, target.infection - 50)
    else:
        target.infection = 0 if target.infection >= 100 else max(0, target.infection - 50)
    if target.turned_zombie and item == "Аптечка":
        for enemy in getattr(match, "current_enemies", []) if match is not None else []:
            if getattr(enemy, "converted_player", None) is target:
                enemy.alive = False; enemy.hp = 0
        target.hp = max(1, int(getattr(target, "hp_before_turn", target.hp)))
        print(f"{target.display_name()} возвращается в команду после полного очищения!")
        target.turned_zombie = False
    elif not target.turned_zombie:
        target.turned_zombie = False
    stock[item] -= 1
    print(f"{target.display_name()}: заражение теперь {target.infection}%.")
    return True


def show_zombie_stats(players: list[Player], match: MatchState, *, x: int, y: int,
                      visited: dict[tuple[int, int], str], next_wave: int,
                      camp: Optional[tuple[int, int]], shop_used: bool,
                      stock: dict[str, int]) -> None:
    """Статистика Зомби-режима в структуре классического меню статистики."""
    print("\n========== СТАТИСТИКА ==========")
    print("Режим: Зомби — выживание")
    print("Карта: заброшенный город, 25×25")
    print(f"Текущие координаты: X={x}, Y={y}")
    print(f"Исследовано комнат: {len(visited)}/625")
    print(f"Осталось зачистить волн: {max(0, 10-next_wave)}")
    print(f"Зачищено волн: {next_wave}/10")
    print("Контрольные точки (посещённые комнаты):")
    if not visited:
        print("- Пока нет")
    for (cx, cy), room_type in sorted(visited.items(), key=lambda item: (item[0][1], item[0][0])):
        marks = []
        if camp == (cx, cy):
            marks.append("ЛАГЕРЬ")
        if room_type == "Магазин":
            marks.append("МАГАЗИН")
        if (cx, cy) == (x, y):
            marks.append("ТЕКУЩАЯ")
        suffix = f" [{', '.join(marks)}]" if marks else ""
        print(f"- ({cx}, {cy}): {room_type}{suffix}")
    meron = next((p for p in players if p.character == "Мерон"), None)
    if meron is not None:
        print(f"Шкала Форума Мерона: {meron.forum_gauge}%")
    print("Состояние персонажей:")
    for player in players:
        status = "МЁРТВ" if player.dead else f"{player.hp}/{player.max_hp} HP"
        if getattr(player, "turned_zombie", False):
            status += "; ОБРАЩЁН В ЗОМБИ"
        print(f"- {player.display_account_name()} / {player.display_name()}: {status}; Injured {player.injured}/{player.injured_max}; армор {player.armor}; заражение {player.infection}%")
        print(f"  Временные копесипы: {player.copesips} (получено {player.copesips_earned}, потрачено {player.copesips_spent})")
    print(f"Общая мана: {match.shared_mana}")
    print(f"Полученные SIP: {match.pending_sip}")
    print("Встреченные события:")
    print(f"- Комнаты с волнами: {getattr(match, 'zombie_rooms_with_waves', 0)}")
    print(f"- Найденные хилки: {sum(int(i.get('count', 1)) for i in match.temp_inventory)}")
    print(f"- Магазин найден: {'да' if shop_used else 'нет'}")
    print(f"- Лагерь: {f'({camp[0]}, {camp[1]})' if camp else 'не основан'}")
    print("Запас предметов:")
    for item, count in stock.items():
        print(f"- {item}: {count}")
    print("Временный инвентарь:")
    if not match.temp_inventory:
        print("- Пусто")
    for item in match.temp_inventory:
        print(f"- {item.get('name')} ×{item.get('count', 1)}")
    print("Полученные особые артефакты:")
    if not match.earned_items:
        print("- Пока нет")
    else:
        for item in match.earned_items:
            print(f"- {item}")


def open_zombie_checkpoints(players: list[Player], manager: AccountManager, match: MatchState,
                            visited: dict[tuple[int, int], str], current: tuple[int, int],
                            next_wave: int) -> tuple[int, int]:
    """Показывает все открытые точки и позволяет вернуться в посещённую комнату."""
    if not visited:
        print("Контрольных точек пока нет.")
        return current
    points = sorted(visited, key=lambda point: (point[1], point[0]))
    print("\n========== КОНТРОЛЬНЫЕ ТОЧКИ ==========")
    for number, (cx, cy) in enumerate(points, 1):
        label = visited[(cx, cy)]
        marks = []
        if (cx, cy) == current:
            marks.append("текущее положение")
        if label == "Магазин":
            marks.append("магазин")
        if label == "Лагерь":
            marks.append("лагерь")
        suffix = f" [{', '.join(marks)}]" if marks else ""
        print(f"{number}. ({cx}, {cy}) — {label}{suffix}")
    print("Выберите номер комнаты, чтобы вернуться туда. 0 — назад.")
    raw = ask()
    if raw == "0":
        return current
    number = safe_int(raw, 1, len(points))
    if number is None:
        print("Неверный номер контрольной точки.")
        return current
    destination = points[number - 1]
    if destination == current:
        print("Вы уже находитесь в этой комнате.")
        return current
    print(f"Перемещение из ({current[0]}, {current[1]}) в ({destination[0]}, {destination[1]}).")
    return destination


def run_zombie_mode(players: list[Player], manager: AccountManager) -> None:
    print("\n========== ЗОМБИ — ВЫЖИВАНИЕ ==========")
    print("Команда находится в заброшенном городе. Нужно найти и зачистить десять волн заражённых.")
    for player in players:
        player.hp = player.max_hp; player.dead = False; player.infection = 0
        player.turned_zombie = False; player.bleed_next = 0
    match = MatchState(location="Заброшенный город", difficulty="Зомби", route_length=0,
                       total_turns=0, total_branches=0, remaining_branches=0)
    match.players = players
    _load_account_consumables(match, players)
    match.zombie_mode = True
    for player in players:
        player._active_match = match
    stock = {"Аптечка": 0, "Антидот": 0}
    match.zombie_stock = stock
    visited = {(12, 12): "Стартовая комната"}
    wave_rooms: dict[tuple[int, int], int] = {}
    x = y = 12
    next_wave = 0
    camp = None
    shop_used = False
    current_room_empty = True
    while next_wave < 10:
        print(f"\nЛокация: сектор ({x}, {y}) | Посещено комнат: {len(visited)} | Следующая волна: {next_wave + 1}/10")
        print("Заражение команды: " + ", ".join(f"{p.display_name()} {p.infection}%" for p in players))
        print("Направления: 1 — влево, 2 — вправо, 3 — вперёд, 4 — назад")
        print("В — контрольные точки | С — статистика | И — инвентарь | А — прокачка армора")
        print("Л — разбить лагерь (если сектор исследован) | О — отдохнуть в лагере | 0 — сдаться")
        cmd = ask_menu("> ", {"1", "2", "3", "4", "В", "С", "И", "А", "Л", "О", "0"})
        if cmd == "0":
            print("Команда покинула город. Поражение.")
            return
        if cmd == "А":
            upgrade_armor(players, match)
            continue
        if cmd == "С":
            show_zombie_stats(players, match, x=x, y=y, visited=visited, next_wave=next_wave,
                              camp=camp, shop_used=shop_used, stock=stock)
            continue
        if cmd == "В":
            destination = open_zombie_checkpoints(players, manager, match, visited, (x, y), next_wave)
            if destination != (x, y):
                x, y = destination
                # Перемещение по открытым контрольным точкам не переигрывает событие комнаты.
                # Возможна отдельная засада; она не засчитывается как одна из десяти сюжетных волн.
                ambush_happened = random.random() < 0.20
                if ambush_happened:
                    print("Во время возвращения контрольный маршрут оказался небезопасен: ЗАСАДА!")
                    ambush_pool = [name for wave in ZOMBIE_WAVES for name in wave]
                    ambush_names = random.sample(ambush_pool, k=min(random.choice([1, 2]), len(ambush_pool)))
                    if not run_zombie_battle(players, ambush_names, match, manager, 0):
                        return
                    if getattr(match, "escaped", False):
                        print("Вы отступили от засады. Выбранная контрольная точка остаётся доступной.")
                else:
                    print(f"Вы вернулись в комнату ({x}, {y}). Её событие уже исследовано.")
                # Если в этой комнате осталась незачищенная фиксированная волна,
                # возвращение к ней снова запускает именно её, а не случайную новую.
                if wave_rooms.get((x, y)) == next_wave and not ambush_happened:
                    print(f"В этой комнате всё ещё находится незачищенная волна №{next_wave + 1}!")
                    if not run_zombie_battle(players, ZOMBIE_WAVES[next_wave], match, manager, next_wave + 1):
                        return
                    if not getattr(match, "escaped", False):
                        next_wave += 1
                        for ally in players:
                            if not ally.dead and not ally.turned_zombie:
                                ally.infection = max(0, ally.infection - 25)
                        print("После победы заражение выживших союзников снижено на 25 пунктов.")
            continue
        if cmd == "И":
            print("\nИнвентарь:")
            for item, count in stock.items(): print(f"- {item}: {count}")
            usable_items = [item for item in match.temp_inventory
                            if (item.get("name") in HEALING_ITEMS or item.get("name") == "МакГаффин")
                            and int(item.get("count", 1)) > 0]
            if usable_items:
                print("Лечебные и манные предметы:")
                for item in usable_items:
                    if item["name"] == "МакГаффин":
                        effect = "полное восстановление / воскрешение союзника"
                    else:
                        meta = HEALING_ITEMS[item["name"]]
                        effect = f"+{meta['amount']} HP" if meta["type"] == "hp" else f"+{meta['amount']} общей маны"
                    print(f"- {item['name']} ×{item.get('count', 1)} ({effect})")
            print("Н — антидот | Х — меню хилок (включая аптечку от заражения) | Enter — назад")
            action = ask("Действие: ").upper()
            if action == "Н": zombie_use_infection_item(players, stock, item="Антидот", match=match)
            elif action == "Х": use_healing_item(players, match, actor=player)
            continue
        if cmd == "О":
            if camp != (x, y):
                print("Отдыхать можно только в основанном лагере.")
            else:
                for p in players:
                    if not p.dead and not p.turned_zombie:
                        p.infection = max(0, p.infection - 20)
                        print(f"{p.display_name()}: заражение после отдыха — {p.infection}%.")
            continue
        if cmd == "Л":
            neighbors = {(x-1,y),(x+1,y),(x,y+1),(x,y-1)}
            if not current_room_empty:
                print("Разбить лагерь можно только в пустой комнате.")
            elif camp is not None:
                print(f"Лагерь уже разбит в секторе {camp}.")
            elif neighbors.issubset(visited):
                camp = (x, y)
                visited[(x, y)] = "Лагерь"
                print(f"Лагерь основан в секторе ({x}, {y})! Координаты лагеря сохранены.")
                print("В лагере доступно действие О — отдохнуть и снизить заражение на 20 пунктов. Вблизи лагеря зомби не появляются.")
            else:
                print("Лагерь можно разбить, только если все четыре соседние комнаты уже посещены.")
            continue
        dx, dy = {"1":(-1,0), "2":(1,0), "3":(0,1), "4":(0,-1)}[cmd]
        nx, ny = x + dx, y + dy
        if not (0 <= nx < 25 and 0 <= ny < 25):
            print("Дальше границы города (25×25) пройти нельзя.")
            continue
        x, y = nx, ny
        new_room = (x, y) not in visited
        if new_room:
            if not shop_used:
                event = random.choices(["empty", "wave", "heal", "medkit", "shop"],
                                       weights=[50, 30, 5, 5, 10], k=1)[0]
            else:
                event = random.choices(["empty", "wave", "heal", "medkit"],
                                       weights=[50, 30, 5, 5], k=1)[0]
        else:
            # Повторно исследованная комната не генерирует случайное новое событие.
            # Исключение — волна, от которой команда ранее сбежала.
            event = "wave" if wave_rooms.get((x, y)) == next_wave else "empty"
        if camp is not None and abs(x-camp[0]) + abs(y-camp[1]) <= 1 and event == "wave":
            print("Зона вокруг лагеря защищена: заражённые сюда не заходят.")
            event = "empty"
        if new_room:
            room_labels = {"empty": "Пустая комната", "wave": f"Волна №{next_wave + 1}",
                           "heal": "Хилка", "medkit": "Аптечка от заражения", "shop": "Магазин"}
            visited[(x, y)] = room_labels.get(event, "Исследованная комната")
            if event == "wave":
                wave_rooms[(x, y)] = next_wave
        current_room_empty = event == "empty"
        if event == "wave":
            match.zombie_rooms_with_waves = getattr(match, "zombie_rooms_with_waves", 0) + 1
            print(f"\nВ комнате обнаружена волна №{next_wave + 1}!")
            if not run_zombie_battle(players, ZOMBIE_WAVES[next_wave], match, manager, next_wave + 1):
                return
            if getattr(match, "escaped", False):
                print(f"Волна №{next_wave + 1} не зачтена. Она может встретиться снова; следующая волна пока заблокирована.")
                continue
            next_wave += 1
            for p in players:
                if not p.dead and not p.turned_zombie:
                    p.infection = max(0, p.infection - 25)
                    print(f"Пассивное очищение: {p.display_name()} — {p.infection}% заражения.")
            if next_wave >= 10:
                print("\n========== ПОБЕДА! ВСЕ 10 ВОЛН ЗАЧИЩЕНЫ! ==========")
                record_mode_completion(players, manager, "zombie")
                return
            print("\nМежду волнами доступны передышка, покупка антидота и прокачка армора.")
            while True:
                print("1 — продолжить исследование | 2 — купить антидот (150 копе-сипов) | 3 — использовать предмет | А — прокачать армор")
                choice = ask_menu("> ", {"1", "2", "3", "А"})
                if choice == "1": break
                if choice == "2":
                    buyers = [p for p in players if p.copesips >= 150]
                    if not buyers:
                        print("Ни у кого из команды нет 150 копе-сипов."); continue
                    for i,p in enumerate(players,1): print(f"{i}. {p.display_account_name()}: {p.copesips} копе-сипов")
                    n = safe_int(ask("Кто покупает? "),1,len(players))
                    if n is None or players[n-1].copesips < 150: print("Недостаточно средств."); continue
                    if stock["Антидот"] >= 3: print("Максимум 3 антидота в запасе."); continue
                    players[n-1].copesips -= 150; players[n-1].copesips_spent += 150; stock["Антидот"] += 1
                    print("Антидот куплен.")
                elif choice == "3":
                    print("Инвентарь команды:", stock)
                    action = ask("Н — антидот, Х — меню хилок (включая аптечку от заражения), Enter — назад: ").upper()
                    if action == "Н": zombie_use_infection_item(players, stock, item="Антидот", match=match)
                    elif action == "Х": use_healing_item(players, match, actor=player)
                elif choice == "А":
                    upgrade_armor(players, match)
        elif event == "heal":
            found_item = choose_zombie_loot()
            add_temp_item(match, found_item)
            if found_item == "МакГаффин":
                effect = "полное восстановление / воскрешение союзника"
            else:
                meta = HEALING_ITEMS[found_item]
                effect = f"+{meta['amount']} HP" if meta["type"] == "hp" else f"+{meta['amount']} общей маны"
            print(f"Найден расходник: {found_item} ({effect}).")
        elif event == "medkit":
            stock["Аптечка"] += 1; print("Найдена аптечка против заражения!")
        elif event == "shop":
            shop_used = True
            print("Вы нашли единственный магазин в городе.")
            event_shop(players, match, manager)
        else:
            print("Комната пуста. Можно продолжить исследование или разбить лагерь, когда исследованы все четыре соседние комнаты.")
    print("Зомби-режим завершён.")

def run_battle(players: list[Player], enemy_names: list[str], match: MatchState,
               manager: AccountManager, *, ambush: bool = True, boss_battle: bool = False,
               storage_guardian: bool = False) -> bool:
    match.players = players
    _load_account_consumables(match, players)
    if "Теневой Голем" in enemy_names and match.location != "Тьма":
        print("Теневой Голем может появиться только в локации Тьма.")
        return False
    if match.location == "Тьма" and any(name in {"Ракетчик", "Нуар", "Меха-Уничтожитель"} for name in enemy_names):
        print("В локации Тьма вместо классических боссов появляется Теневой Голем.")
        enemy_names = ["Теневой Голем"]
    global _ARMOR_MODE_BLOCKS_ACTIVE
    _ARMOR_MODE_BLOCKS_ACTIVE = bool(getattr(match, "armor_mode", False))
    enemies = [create_enemy(name) for name in enemy_names]
    if getattr(match, "zstory_act2", False):
        multiplier = float(getattr(match, "zstory_hp_multiplier", 1.5))
        for enemy in enemies:
            enemy.hp = math.ceil(enemy.hp * multiplier)
            enemy.max_hp = enemy.hp
    if getattr(match, "armor_mode", False):
        for enemy in enemies:
            if enemy.name == "Элитный Каменный Паладин":
                enemy.shield = 20
    if storage_guardian:
        for enemy in enemies:
            enemy.storage_guardian = True
    setattr(match, "current_enemies", enemies)
    setattr(match, "taunt_player", None)
    round_number = 0
    setattr(match, "escaped", False)
    print("\n========== НАЧАЛО БОЯ ==========")
    print("Противники:")
    for enemy in enemies:
        print(f"- {enemy.name}: {enemy.hp} HP")

    while True:
        if all_enemies_dead(enemies):
            print("\nПобеда в бою!")
            break
        if not any(not p.dead and (not getattr(match, "zstory_act2", False) or not getattr(p, "turned_zombie", False)) for p in players):
            print("\nКоманда проиграла бой.")
            return False
        round_number += 1
        if getattr(match, "zstory_act2", False):
            match.zombie_round = round_number
        setattr(match, "stasya_kills_this_round", 0)
        print(f"\n========== РАУНД {round_number} ==========")
        meron = next((p for p in players if p.character == "Мерон" and not p.dead), None)
        if meron is not None:
            print(f"Шкала Форума Мерона: {meron.forum_gauge}%")
        if getattr(match, "new_year_mode", False):
            match.ny_frost_guard_active = getattr(match, "ny_frost_guard_turns", 0) > 0
            for _enemy in enemies:
                if _enemy.name == "Пьяный Санта-Роман":
                    _enemy.ny_damage_this_round = 0
                    _enemy.ny_damage_stage_triggered = False
        solo_meron = len(players) == 1 and players[0].character == "Мерон"
        stasyan_first_turn = round_number == 1 and any(p.character == "Стасян" and p.armor >= 1 for p in players)
        mana_gain = 15 if solo_meron or stasyan_first_turn else 10
        frozen_pair_bonus = any(p.character == "Шкипер" and p.armor >= 3 and not p.dead for p in players) and any(e.alive and e.frozen >= 2 for e in enemies)
        if frozen_pair_bonus:
            mana_gain += 12
        match.shared_mana += mana_gain
        print(f"Команда получает {mana_gain} маны. Всего маны: {match.shared_mana}.")
        for player in players:
            if player.dead:
                continue
            dot = player.bleed_next + player.burn_next
            if dot:
                print(f"{player.display_name()} получает {dot} периодического урона.")
                player.hp = max(0, player.hp - dot)
                player.bleed_next = 0
                player.burn_next = 0
                update_player_death(player)

        retreated_this_round = False
        for player in players:
            if player.dead or (getattr(match, "zstory_act2", False) and getattr(player, "turned_zombie", False)):
                continue
            if getattr(player, "zstory_levas_npc", False):
                _zstory_levas_ai(player, players, enemies, match)
                if all_enemies_dead(enemies):
                    break
                continue
            if getattr(match, "new_year_mode", False) and _new_year_player_turn(player):
                continue
            if getattr(player, "skip_next_turn", False):
                setattr(player, "skip_next_turn", False)
                setattr(player, "charge_wait_done", True)
                print(f"{player.display_name()} пропускает ход для зарядки удара.")
                continue
            while True:
                mana_before_action = match.shared_mana
                try:
                    action_done = player_action(player, players, enemies, match, manager, round_number, len(players) == 1,
                                                allow_escape=(not getattr(match, "zstory_act2", False) and not ambush and not boss_battle and not any(e.boss for e in enemies)))
                except ActionCancelled:
                    # Отмена выбора цели не должна расходовать общую ману.
                    match.shared_mana = mana_before_action
                    print("Выбор цели отменён. Вернитесь к выбору действия.")
                    continue
                if action_done is False:
                    continue
                break
            if getattr(match, "armor_retreat_requested", False):
                setattr(match, "armor_retreat_requested", False)
                safe_action = ask_menu("Безопасное действие: С — статистика | Х — предмет: ", {"С", "Х"})
                if safe_action == "С":
                    show_stats(players, match)
                else:
                    use_healing_item(players, match, actor=player)
                print("Отступление завершено. Бой продолжается с прежним состоянием противников.")
                retreated_this_round = True
                break
            if getattr(match, "escaped", False):
                return True
            if all_enemies_dead(enemies):
                break

        if getattr(match, "zstory_act2", False):
            for converted in [e for e in enemies if getattr(e, "converted_player", None) is not None and not e.alive]:
                ally = converted.converted_player
                ally.turned_zombie = False
                ally.infection = 0
                ally.hp = max(1, int(getattr(ally, "hp_before_turn", ally.hp)))
                ally.dead = False
                print(f"{ally.display_name()} возвращается в команду с {ally.hp} HP и 0% заражения!")

        if getattr(match, "zstory_act2", False):
            for converted in [e for e in enemies if getattr(e, "converted_player", None) is not None and not e.alive]:
                ally = converted.converted_player
                ally.turned_zombie = False
                ally.infection = 0
                ally.hp = max(1, int(getattr(ally, "hp_before_turn", ally.hp)))
                ally.dead = False
                print(f"{ally.display_name()} возвращается в команду с {ally.hp} HP и 0% заражения!")
        if all_enemies_dead(enemies):
            print("Все противники повержены!")
            break
        if retreated_this_round:
            continue

        team_guard = getattr(match, "team_guard_round", None) == round_number
        for player in players:
            if player.dead:
                continue
            if getattr(player, "invulnerable_rounds", 0) > 0:
                player.invulnerable_rounds -= 1
        for enemy in enemies:
            if enemy.alive:
                if team_guard:
                    # Полная блокировка фазы врагов действует на весь отряд.
                    print("Кепка блокирует всю фазу атак противников!")
                    break
                enemy_attack(enemy, players, match, round_number)
                if not any(not p.dead for p in players):
                    break
        if getattr(match, "armor_mode", False) and getattr(match, "chokoboy_helper", False):
            living_enemies = [e for e in enemies if e.alive]
            if living_enemies:
                target = random.choice(living_enemies)
                print(f"Чокобой стреляет глазными лазерами по {target.name}: 20 урона!")
                # helper damage bypasses player armor mechanics but respects enemy defenses
                target.hp -= 20
                if target.hp <= 0:
                    target.hp = 0; target.alive = False
                    print(f"{target.name} уничтожен лазерами Чокобоя!")
        if getattr(match, "new_year_mode", False) and getattr(match, "ny_frost_guard_active", False):
            match.ny_frost_guard_turns = max(0, getattr(match, "ny_frost_guard_turns", 0) - 1)
            match.ny_frost_guard_active = False
        # Нуар возвращает обоих приспешников через три раунда после их совместного уничтожения.
        noir = next((e for e in enemies if e.name == "Нуар" and e.alive), None)
        if noir is not None:
            minions = [e for e in enemies if e.name in {"Чёрный Пиксель", "Теневой Шнырь"}]
            if minions and not any(e.alive for e in minions):
                timer = getattr(match, "noir_minion_respawn_timer", None)
                if timer is None:
                    match.noir_minion_respawn_timer = 3
                    timer = 3
                timer -= 1
                match.noir_minion_respawn_timer = timer
                if timer <= 0:
                    for minion_name in ("Чёрный Пиксель", "Теневой Шнырь"):
                        revived = create_enemy(minion_name)
                        enemies.append(revived)
                    match.noir_minion_respawn_timer = None
                    print("Нуар возрождает своих приспешников!")
        if getattr(match, "shadow_golem_transformed", False):
            awarded = grant_endless_shadow_point(players, manager)
            if awarded:
                for account_name in awarded:
                    match.earned_items.append(f"{account_name}: Шедоу-поинт")
                print("Игроки получили Шедоу-поинт: " + ", ".join(awarded))
            else:
                print("Шедоу-поинт уже есть у всех участников.")
            match.shadow_golem_transformed = False

        # Бонус Супер Куба действует только в текущую фазу атак, а не постоянно.
        if getattr(match, "supercube_bonus_active", False):
            for boosted_enemy in enemies:
                if getattr(boosted_enemy, "supercube_boosted", False):
                    boosted_enemy.attack = max(0, boosted_enemy.attack - 5)
                    setattr(boosted_enemy, "supercube_boosted", False)
            setattr(match, "supercube_bonus_active", False)
        if team_guard:
            setattr(match, "team_guard_round", None)
        for player in players:
            if getattr(player, "invulnerable_rounds", 0) > 0:
                player.invulnerable_rounds -= 1
            if getattr(player, "taunt_active", False):
                setattr(player, "taunt_active", False)
        setattr(match, "taunt_player", None)

    # После боя иногда выпадают дополнительные расходники.
    if not getattr(match, "new_year_mode", False) and not getattr(match, "armor_mode", False) and not getattr(match, "zstory_act2", False) and random.random() < (0.75 if boss_battle else 0.50):
        dropped = random.choice(["Блин", "Пельмени", "Малая аптечка", "Большая аптечка",
                                 "Клярка", "Энергетик", "Кристалл маны"])
        add_temp_item(match, dropped)
        print(f"После боя найден расходник: {dropped}!")
    # Награда за ключ: 5% за каждого побеждённого врага.
    for _ in ([] if getattr(match, "armor_mode", False) or getattr(match, "zstory_act2", False) else [name for name in enemy_names]):
        if random.random() < 0.05:
            add_temp_item(match, "Ключ")
            print("После победы выпал ключ от закрытого хранилища!")
    if storage_guardian:
        add_temp_item(match, "Ключ")
        print("Страж хранилища гарантированно оставил ключ!")
    _ARMOR_MODE_BLOCKS_ACTIVE = False
    return True


def resolve_ambush(players: list[Player], match: MatchState, manager: AccountManager) -> bool:
    pack = random.choice(AMBUSH_PACKS)
    print("\nЗАСАДА! На вас напали:")
    print(" + ".join(pack))
    return run_battle(players, pack, match, manager, ambush=True)


def resolve_storage(players: list[Player], match: MatchState, manager: AccountManager,
                    locked: bool = False) -> bool:
    if locked:
        print("Вы нашли закрытое хранилище.")
        match.locked_storage_found = True
        setattr(match, "last_storage_opened", False)
        if not consume_temp_item(match, "Ключ"):
            print("Нужен ключ. Можно вернуться позже.")
            return True
        setattr(match, "last_storage_opened", True)
        print("Ключ использован. Хранилище открыто.")
    else:
        setattr(match, "last_storage_opened", True)
        print("Вы нашли открытое хранилище.")

    reward = choose_storageresult()
    print(f"Результат хранилища: {reward}")
    if reward == "10 SIP":
        grant_group_resource(players, "sip", 10, manager)
        match.pending_sip += 10
    elif reward == "5 SIP":
        grant_group_resource(players, "sip", 5, manager)
        match.pending_sip += 5
    elif reward == "2 SIP":
        grant_group_resource(players, "sip", 2, manager)
        match.pending_sip += 2
    elif reward == "500 копесипов":
        grant_copesips(players, 500)
        print("Каждый участник получил по 500 временных копесипов.")
    elif reward == "МакГаффин":
        add_temp_item(match, "МакГаффин")
    elif reward == "Набор расходников":
        found = random.sample(list(HEALING_ITEMS), k=2)
        for item_name in found:
            add_temp_item(match, item_name)
        print("В хранилище найден набор расходников: " + ", ".join(found) + "!")
    elif reward == "Золотой слиток":
        for player in players:
            add_permanent_item(player.account, "Золотой слиток")
            match.earned_items.append(f"{player.account_name}: Золотой слиток")
        manager.save()
    elif reward == "Засада":
        return resolve_ambush(players, match, manager)
    elif reward == "Реактор":
        match.reactors_found += 1
        print("После матча потребуется отдельная прокрутка типа реактора: таблица типов пока не передана.")
    elif reward == "Закрытие в сейфе":
        print("Сработало событие «Закрытие в сейфе».")
    return True


def event_cell(players: list[Player], match: MatchState, manager: AccountManager) -> bool:
    print("\nВы обнаружили клетку.")
    decision = ask_menu("Д — подойти, Н — отказаться: ", {"Д", "Н"})
    if decision == "Н":
        print("Вы отказались подходить к клетке и продолжили путь.")
        return True
    outcome = weighted_choice([("Враги", 30), ("Лут", 40), ("Ничего", 29), ("Что-то", 1)])
    if outcome == "Враги":
        return run_battle(players, ["ТНТино", "Красный ассасин"], match, manager, ambush=True)
    if outcome == "Лут":
        add_temp_item(match, "Блин", 2)
        add_temp_item(match, "Клярка")
        if random.random() < 0.50:
            add_temp_item(match, random.choice(["Пельмени", "Малая аптечка", "Энергетик"]))
        print("Найдены расходники: 2 блина, Клярка и, возможно, дополнительная хилка.")
        return True
    if outcome == "Что-то":
        add_temp_item(match, "Что-то")
        print("В игровой инвентарь добавлен предмет «Что-то».")
        return True
    print("В клетке ничего не оказалось.")
    return True


FEDUK_WORDS = [
    "арбуз", "трактор", "лампа", "пельмень", "самолёт", "подушка", "чайник", "кактус", "ботинок", "сосиска",
    "комета", "снегирь", "картошка", "пылесос", "мандарин", "телевизор", "пароход", "воробей", "карандаш", "батон",
    "экскаватор", "облако", "кастрюля", "рюкзак", "огурец", "дракон", "скворечник", "мармелад", "будильник", "пингвин",
    "карамель", "велосипед", "кафель", "жираф", "каша", "компот", "дирижабль", "сапог", "фломастер", "аквариум",
    "бублик", "светофор", "космонавт", "пирожок", "батарейка", "глобус", "помидор", "гармошка", "трамвай", "сундучок",
]


def event_feduk_house(players: list[Player], match: MatchState, manager: AccountManager) -> bool:
    print("\nВы подошли к дому ФедукаАнальногоЧервя и постучали.")
    print("Федук произносит случайные слова. Ответьте Д или Н.")
    # В исходном ТЗ нет таблицы, по которой фраза считается правдой/ложью.
    # Поэтому прототип делает три рандомных вопроса с равновероятным ключом ответа.
    # Это временная заглушка, её нужно заменить настоящим правилом старшего разработчика.
    for index in range(3):
        phrase = " ".join(random.sample(FEDUK_WORDS, 5))
        correct = random.choice(["Д", "Н"])
        print(f"Федук: «{phrase}»")
        answer = ask_menu("Д/Н: ", {"Д", "Н"})
        if answer != correct:
            print("Федук недоволен ответом. Вы теряете 5 HP, и он прогоняет вас.")
            target = next((p for p in players if not p.dead), None)
            if target:
                deal_damage_to_player(target, 5, match)
            return True
    print("Три правильных ответа подряд! Федук хочет есть.")
    food_names = [item.get("name") for item in match.temp_inventory
                  if int(item.get("count", 1)) > 0 and (item.get("name") in HEALING_ITEMS or item.get("name") == "МакГаффин")]
    if not food_names:
        print("У команды нет хилок или МакГаффинов, чтобы принести еду. Событие завершилось.")
        return True
    print("Доступная еда:")
    for i, name in enumerate(food_names, 1):
        print(f"{i}. {name}")
    choice = safe_int(ask("Что принести? "), 1, len(food_names))
    if choice is None:
        print("Вы не выбрали еду. Федук закрывает дверь.")
        return True
    food = food_names[choice - 1]
    if food == "МакГаффин":
        chance = 0.70
    elif HEALING_ITEMS[food]["type"] == "mana":
        chance = 0.50
    elif HEALING_ITEMS[food]["amount"] <= 35:
        chance = 0.30
    else:
        chance = 0.50
    consume_temp_item(match, food)
    if random.random() < chance:
        print("Федук принимает еду и становится союзником до конца маршрута!")
        setattr(match, "feduk_ally", True)
    else:
        print("Федук съедает еду вместе с вами. Один участник теряет 90% текущего HP и возвращается к развилке.")
        for i, player in enumerate(players, 1):
            print(f"{i}. {player.display_account_name()} / {player.display_name()}")
        person = safe_int(ask("Кто принёс еду? "), 1, len(players))
        if person is not None:
            player = players[person - 1]
            loss = int(player.hp * 0.90)
            player.hp = max(1, player.hp - loss)
        setattr(match, "return_to_checkpoint", True)
    return True


def event_shop(players: list[Player], match: MatchState, manager: AccountManager) -> bool:
    print("\n========== МАГАЗИН МАКГАФФИНОВ ==========")
    if match.locked_storage_found:
        match.key_in_stock = random.random() < 0.25
    print("К — купить МакГаффин (10 SIP)")
    print("У — украсть МакГаффин")
    print("Х — купить хилку или манный предмет")
    print("О — отказаться и уйти")
    if match.key_in_stock:
        print("КЛ — купить ключ (5 SIP)")
    choices = {"К", "У", "Х", "О"}
    if match.key_in_stock:
        choices.add("КЛ")
    choice = ask_menu("> ", choices)
    if choice == "О":
        return True
    if choice == "Х":
        names = list(HEALING_ITEMS)
        print("Ассортимент:")
        for i, name in enumerate(names, 1):
            meta = HEALING_ITEMS[name]
            effect = f"+{meta['amount']} HP" if meta["type"] == "hp" else f"+{meta['amount']} маны"
            print(f"{i}. {name} — {effect}, {meta['price']} SIP")
        n = safe_int(ask("Что купить? "), 1, len(names))
        if n is None:
            return True
        item_name = names[n - 1]
        price = HEALING_ITEMS[item_name]["price"]
        print("Кто платит?")
        for i, player in enumerate(players, 1):
            print(f"{i}. {player.display_account_name()} — {player.account.get('sip', 0)} SIP")
        payer_no = safe_int(ask(), 1, len(players))
        if payer_no is None:
            print("Покупка отменена.")
            return True
        payer = players[payer_no - 1]
        if int(payer.account.get("sip", 0)) < price:
            print("Недостаточно SIP.")
            return True
        payer.account["sip"] = int(payer.account.get("sip", 0)) - price
        manager.save()
        add_temp_item(match, item_name)
        print(f"{item_name} куплен и добавлен в общий временный инвентарь.")
        return True
    if choice in {"К", "КЛ"}:
        cost = 10 if choice == "К" else 5
        print("Кто платит?")
        for i, player in enumerate(players, 1):
            print(f"{i}. {player.display_account_name()} — {player.account.get('sip', 0)} SIP")
        n = safe_int(ask(), 1, len(players))
        if n is None:
            print("Покупка отменена.")
            return True
        payer = players[n - 1]
        if int(payer.account.get("sip", 0)) < cost:
            print("Недостаточно SIP.")
            return True
        payer.account["sip"] = int(payer.account.get("sip", 0)) - cost
        manager.save()
        if choice == "К":
            add_temp_item(match, "МакГаффин")
            print("МакГаффин куплен и добавлен в общий временный инвентарь.")
        else:
            add_temp_item(match, "Ключ")
            match.key_in_stock = False
            print("Ключ куплен.")
        return True
    if choice == "У":
        roll = random.random()
        if roll < 0.40:
            target = choose_target(players)
            if target:
                deal_damage_to_player(target, 10, match)
            print("Вас поймали! МакГаффин не получен.")
            match.chase_seconds_left = 7
        elif roll < 0.70:
            target = choose_target(players)
            if target:
                deal_damage_to_player(target, 5, match)
            add_temp_item(match, "МакГаффин")
            print("Вы сбежали с МакГаффином, но получили 5 урона.")
            match.chase_seconds_left = 7
        else:
            add_temp_item(match, "МакГаффин")
            print("Идеальное ограбление! МакГаффин получен без последствий.")
    return True


def event_unique_artifact(players: list[Player], match: MatchState, manager: AccountManager) -> bool:
    artifact = UNIQUE_ARTIFACTS.get(match.location)
    if not artifact:
        print("В этой локации уникального артефакта нет.")
        return True
    print(f"Найден уникальный артефакт: {artifact}!")
    for player in players:
        add_permanent_item(player.account, artifact)
        match.earned_items.append(f"{player.account_name}: {artifact}")
    manager.save()
    return True


def event_storage_guardian_on_alt_path(players: list[Player], match: MatchState,
                                       manager: AccountManager) -> bool:
    if match.locked_storage_found and random.random() < 0.50:
        print("На другой тропе появился Страж хранилища!")
        return run_battle(players, ["Страж хранилища"], match, manager,
                          ambush=False, storage_guardian=True)
    return True


def run_branch_event(players: list[Player], match: MatchState, manager: AccountManager, *, endless: bool = False,
                     selected_event: Optional[str] = None) -> bool:
    # Одноразовые события исчерпываются на маршрут; магазин доступен дважды.
    if match.location == "Тьма":
        base = [("Засада", 70), ("Свободный проход", 5), ("Клетка", 5),
                ("Дом ФедукаАнальногоЧервя", 5), ("Магазин МакГаффинов", 5),
                ("Открытое хранилище", 5), ("Закрытое хранилище", 5)]
    else:
        base = [("Засада", 65), ("Свободный проход", 5), ("Клетка", 5),
                ("Дом ФедукаАнальногоЧервя", 5), ("Магазин МакГаффинов", 5),
                ("Открытое хранилище", 5), ("Закрытое хранилище", 5),
                ("Уникальный артефакт", 5)]
    available = []
    extra_to_ambush = 0
    for name, weight in base:
        count = match.seen_events.get(name, 0)
        limit = 2 if name == "Магазин МакГаффинов" else (10**9 if name in {"Засада", "Свободный проход"} else 1)
        if endless or count < limit:
            available.append((name, weight))
        elif name != "Засада":
            extra_to_ambush += weight
    if not endless:
        available = [(name, weight + extra_to_ambush if name == "Засада" else weight) for name, weight in available]
    event = selected_event or weighted_choice(available)
    if selected_event is None:
        match.seen_events[event] = match.seen_events.get(event, 0) + 1
    setattr(match, "last_branch_event", event)
    print(f"\nСобытие на развилке: {event}")
    if event == "Засада":
        return resolve_ambush(players, match, manager)
    if event == "Свободный проход":
        print("Путь свободен. Можно продолжать движение.")
        return True
    if event == "Клетка":
        return event_cell(players, match, manager)
    if event == "Дом ФедукаАнальногоЧервя":
        return event_feduk_house(players, match, manager)
    if event == "Магазин МакГаффинов":
        return event_shop(players, match, manager)
    if event == "Открытое хранилище":
        return resolve_storage(players, match, manager, locked=False)
    if event == "Закрытое хранилище":
        return resolve_storage(players, match, manager, locked=True)
    if event == "Уникальный артефакт":
        return event_unique_artifact(players, match, manager)
    return True


def create_checkpoint(players: list[Player], match: MatchState, manager: AccountManager,
                      *, is_alternative: bool = False, final_fork: bool = False) -> bool:
    trails = choose_trail_count(final_fork=final_fork)
    print("\n========== РАЗВИЛКА ==========")
    for i, trail in enumerate(trails, 1):
        print(f"{i}. {trail}")
    print("Для выбора тропы нажмите соответствующую цифру.")
    number = safe_int(ask(), 1, len(trails))
    while number is None:
        print("Неверный номер тропы.")
        number = safe_int(ask(), 1, len(trails))
    selected = trails[number - 1]

    if not is_alternative:
        match.branch_count += 1
        grant_copesips(players, COPESIPS_PER_FORK)
        checkpoint = Checkpoint(number=len(match.checkpoints) + 1, distance=match.distance,
                                trails=trails, chosen=selected)
        match.checkpoints.append(checkpoint)
    else:
        checkpoint = None

    print(f"Вы выбрали: {selected}.")
    if final_fork:
        # На обеих финальных тропах босс гарантирован: левая ведёт к Ракетчику,
        # правая — к Нуару. Выбор тропы и есть выбор финального босса.
        boss_by_trail = (
            {"Лево": "Теневой Голем", "Право": "Теневой Голем"}
            if match.location == "Тьма"
            else {"Лево": "Ракетчик", "Право": "Нуар"}
        )
        if checkpoint is not None:
            checkpoint.event_names.update(boss_by_trail)
        boss_name = boss_by_trail[selected]
        print(f"На выбранной финальной тропе вас ждёт босс: {boss_name}!")
        if boss_name == "Теневой Голем":
            success = run_battle(players, ["Теневой Голем"], match, manager,
                                 ambush=False, boss_battle=True)
        elif boss_name == "Нуар":
            print("Вместе с Нуаром выходят два его приспешника: Чёрный Пиксель и Теневой Шнырь.")
            success = run_battle(players, ["Нуар", "Чёрный Пиксель", "Теневой Шнырь"],
                                 match, manager, ambush=False, boss_battle=True)
        else:
            success = run_battle(players, ["Ракетчик"], match, manager,
                                 ambush=False, boss_battle=True)
    else:
        success = run_branch_event(players, match, manager)
        if checkpoint is not None:
            checkpoint.event_names[selected] = getattr(match, "last_branch_event", "Неизвестное событие")
    if checkpoint is not None:
        event_name = checkpoint.event_names.get(selected, boss_name if final_fork else "Событие")
        checkpoint.event_names[selected] = event_name
        if event_name == "Закрытое хранилище" and not getattr(match, "last_storage_opened", False):
            checkpoint.events[selected] = "заперто — нужен ключ"
        elif event_name in {"Закрытое хранилище", "Открытое хранилище"}:
            checkpoint.events[selected] = "открыто"
        else:
            checkpoint.events[selected] = "пройдено" if success else "поражение"
    if success and is_alternative:
        event_storage_guardian_on_alt_path(players, match, manager)
    return success


def open_checkpoints(players: list[Player], match: MatchState, manager: AccountManager) -> bool:
    if not match.checkpoints:
        print("Контрольных точек пока нет.")
        return True
    print("\n========== КОНТРОЛЬНЫЕ ТОЧКИ ==========")
    for checkpoint in match.checkpoints:
        print(f"{checkpoint.number}. Развилка на {checkpoint.distance} м")
        for trail in checkpoint.trails:
            event_name = checkpoint.event_names.get(trail, "ещё не исследовано")
            state = checkpoint.events.get(trail, "не посещено")
            print(f"   - {trail}: {event_name} — {state}")
    print("Для выбора контрольной точки нажмите соответствующую цифру. 0 — назад.")
    raw = ask()
    if raw == "0":
        return True
    number = safe_int(raw, 1, len(match.checkpoints))
    if number is None:
        print("Неверный номер контрольной точки.")
        return True
    checkpoint = match.checkpoints[number - 1]
    print(f"\nКонтрольная точка №{checkpoint.number}, {checkpoint.distance} м.")
    for i, trail in enumerate(checkpoint.trails, 1):
        event_name = checkpoint.event_names.get(trail, "не исследовано")
        state = checkpoint.events.get(trail, "не посещено")
        print(f"{i}. {trail} — {event_name}; {state}")
    print("Выберите любую тропу, в том числе уже посещённую. 0 — назад.")
    raw = ask()
    if raw == "0":
        return True
    choice = safe_int(raw, 1, len(checkpoint.trails))
    if choice is None:
        print("Неверный номер тропы.")
        return True
    trail = checkpoint.trails[choice - 1]
    event_name = checkpoint.event_names.get(trail)
    if event_name is None:
        print(f"Вы впервые исследуете тропу {trail}.")
        success = run_branch_event(players, match, manager)
        event_name = getattr(match, "last_branch_event", "Неизвестное событие")
        checkpoint.event_names[trail] = event_name
        if event_name == "Закрытое хранилище" and not getattr(match, "last_storage_opened", False):
            checkpoint.events[trail] = "заперто — нужен ключ"
        elif event_name in {"Закрытое хранилище", "Открытое хранилище"}:
            checkpoint.events[trail] = "открыто"
        else:
            checkpoint.events[trail] = "пройдено" if success else "поражение"
        if success:
            event_storage_guardian_on_alt_path(players, match, manager)
        return success

    if event_name in {"Ракетчик", "Нуар", "Теневой Голем"}:
        print(f"Вы вернулись на босс-тропу {trail}: {event_name}.")
        if checkpoint.events.get(trail) in {"пройдено", "открыто"}:
            print("Этот босс уже побеждён. Результат сохранён.")
            return True
        if event_name == "Нуар":
            success = run_battle(players, ["Нуар", "Чёрный Пиксель", "Теневой Шнырь"],
                                 match, manager, ambush=False, boss_battle=True)
        else:
            success = run_battle(players, [event_name], match, manager,
                                 ambush=False, boss_battle=True)
        checkpoint.events[trail] = "пройдено" if success else "поражение"
        return success

    print(f"Вы вернулись на тропу {trail}: {event_name}.")
    state = checkpoint.events.get(trail, "не посещено")
    # Запертое хранилище остаётся доступным до тех пор, пока игроки не принесут ключ.
    if event_name == "Закрытое хранилище" and "нужен ключ" in state:
        success = resolve_storage(players, match, manager, locked=True)
        checkpoint.events[trail] = "открыто" if getattr(match, "last_storage_opened", False) else "заперто — нужен ключ"
        return success
    # Магазин можно посещать повторно; остальные завершённые места показывают сохранённый результат.
    if event_name == "Магазин МакГаффинов":
        return event_shop(players, match, manager)
    if event_name == "Закрытое хранилище" and state == "открыто":
        print("Это хранилище уже открыто. Его награда получена ранее.")
        return True
    print(f"Здесь уже произошло событие: {event_name}. Статус: {state}.")
    return True


def upgrade_armor(players: list[Player], match: MatchState) -> None:
    print("\n========== ПРОКАЧКА АРМОРА ==========")
    for i, player in enumerate(players, 1):
        maximum = ARMOR_MAX_LEVELS.get(player.character, 0)
        armor_locked = not _armor_character_unlocked(player.account, player.character)
        next_level = player.armor + 1
        cost = ARMOR_COSTS.get(next_level)
        status = f"армор {player.armor}/{maximum}; копесипы {player.copesips}"
        if armor_locked:
            requirement = "нужна награда 23-го дня" if player.character == "Шкипер" else "нужен персональный квест Armor Mode"
            status += f"; прокачка закрыта — {requirement}"
        elif maximum and cost and player.armor < maximum:
            status += f"; следующий уровень — {cost}"
        elif not maximum:
            status += "; улучшения пока не описаны"
        else:
            status += "; максимальный уровень"
        print(f"{i}. {player.display_account_name()} / {player.display_name()}: {status}")
    print("Для выбора персонажа нажмите цифру. 0 — назад.")
    raw = ask()
    if raw == "0":
        return
    n = safe_int(raw, 1, len(players))
    if n is None:
        print("Неверный номер.")
        return
    player = players[n - 1]
    if not _armor_character_unlocked(player.account, player.character):
        if player.character == "Шкипер":
            print("Прокачка армора Шкипера закрыта. Получите награду 23-го дня ежедневных наград.")
        else:
            print(f"Прокачка армора {player.character} пока закрыта. Выполните персональный квест этого персонажа в Armor Mode.")
        return
    maximum = ARMOR_MAX_LEVELS.get(player.character, 0)
    next_level = player.armor + 1
    cost = ARMOR_COSTS.get(next_level)
    if not maximum or player.armor >= maximum or cost is None:
        print("Для этого персонажа улучшение пока недоступно.")
        return
    if player.copesips < cost:
        print(f"Недостаточно копесипов: нужно {cost}, есть {player.copesips}.")
        return
    confirm = ask_menu(f"Купить армор {next_level} за {cost} копесипов? Д/Н: ", {"Д", "Н"})
    if confirm == "Н":
        return
    player.copesips -= cost
    player.copesips_spent += cost
    player.armor = next_level
    if player.character == "Чокобой" and next_level == 1:
        player.max_hp += 10
    print(f"{player.display_name()} получил армор {player.armor}! Остаток: {player.copesips} копесипов.")


def show_stats(players: list[Player], match: MatchState) -> None:
    print("\n========== СТАТИСТИКА ==========")
    if match.difficulty == "Endless":
        print("Длина маршрута: бесконечная")
        print(f"Пройдено: {match.distance} м")
        print(f"Пройдено развилок: {match.branch_count}")
        print(f"Шанс следующей развилки: {endless_branch_probability(match.branch_count) * 100:.0f}%")
        feduk_expiry = getattr(match, "feduk_ally_until_branch", None)
        if getattr(match, "feduk_ally", False) and feduk_expiry is not None:
            remaining = max(0, feduk_expiry - match.branch_count)
            print(f"Федук прикрывает команду ещё {remaining} развилок.")
    else:
        print(f"Длина маршрута: {match.route_length} м")
        print(f"Пройдено: {match.distance} м")
        print(f"Осталось развилок: {match.remaining_branches}")
    print("Контрольные точки:")
    if not match.checkpoints:
        print("- Пока нет")
    for cp in match.checkpoints:
        trail_status = [f"{trail}: {cp.event_names.get(trail, 'не исследовано')} ({cp.events.get(trail, 'не посещено')})" for trail in cp.trails]
        print(f"- №{cp.number}, {cp.distance} м: " + "; ".join(trail_status))
    meron = next((p for p in players if p.character == "Мерон"), None)
    if meron is not None:
        print(f"Шкала Форума Мерона: {meron.forum_gauge}%")
    print("Здоровье персонажей:")
    for player in players:
        status = "МЁРТВ" if player.dead else f"{player.hp}/{player.max_hp} HP"
        print(f"- {player.display_account_name()} / {player.display_name()}: {status}; Injured {player.injured}/{player.injured_max}; армор {player.armor}")
        print(f"  Временные копесипы: {player.copesips} (получено {player.copesips_earned}, потрачено {player.copesips_spent})")
    print(f"Общая мана: {match.shared_mana}")
    print(f"Полученные SIP в событиях: {match.pending_sip}")
    print("Встреченные события:")
    for event_name, count in sorted(match.seen_events.items()):
        print(f"- {event_name}: {count}")
    print("Временный инвентарь:")
    if not match.temp_inventory:
        print("- Пусто")
    for item in match.temp_inventory:
        print(f"- {item.get('name')} ×{item.get('count', 1)}")
    print("Полученные особые артефакты:")
    for item in match.earned_items:
        owner_name, separator, detail = item.partition(": ")
        owner = next((pl for pl in players if pl.account_name == owner_name), None)
        if separator and owner is not None:
            item = f"{owner.display_account_name()}: {detail}"
        print(f"- {item}")
    if not match.earned_items:
        print("- Пока нет")


def handle_chase(players: list[Player], match: MatchState) -> None:
    if match.chase_seconds_left <= 0:
        return
    print(f"\nПОГОНЯ! До перехода в следующую комнату: {match.chase_seconds_left} секунд.")
    print("Введите количество секунд ожидания (0 — сразу перейти). За каждую лишнюю секунду каждый игрок теряет 5 HP.")
    raw = ask("Ожидание: ")
    seconds = safe_int(raw, 0, 60)
    if seconds is None:
        seconds = 0
    excess = max(0, seconds - match.chase_seconds_left)
    if excess:
        for player in players:
            if not player.dead:
                deal_damage_to_player(player, 5 * excess, match)
        print(f"Из-за задержки команда потеряла {5 * excess} HP на каждого участника.")
    match.chase_seconds_left = 0


def make_report(players: list[Player], match: MatchState, manager: AccountManager) -> list[str]:
    # Копесипы — временная валюта матча и после него не сохраняются.
    reports: list[str] = []
    for player in players:
        extras = []
        if match.pending_sip:
            extras.append(f"{match.pending_sip} SIP из хранилищ")
        if match.earned_items:
            names = [entry.split(": ", 1)[-1] for entry in match.earned_items if entry.startswith(player.account_name + ": ") and not entry.endswith(": Шедоу-поинт")]
            extras.extend(names)
        if match.reactors_found:
            extras.append(f"{match.reactors_found} реактор(а) — тип нужно определить отдельно")
        extra_text = ", ".join(extras) if extras else "нет"
        if match.location == "Тьма":
            got_shadow_point = any(entry == f"{player.account_name}: Шедоу-поинт" for entry in match.earned_items)
            reward_text = "Шедоу-поинт (уникальный артефакт)" if got_shadow_point else "прохождение Тьмы"
        else:
            reward_text = route_reward_text(match.difficulty)
        report = (
            f"Поздравляем! Игрок {player.display_account_name()} прошел {match.difficulty.lower()} маршрут "
            f"на персонаже {player.display_name()}.\n"
            f"Его награда: {reward_text}.\n"
            f"Армор на момент победы: {player.armor} (сбросится после матча).\n"
            f"А также: {extra_text}.\n"
            "Чтобы зачислить все выше перечисленные награды, сделайте скриншот этого сообщения и предъявите главному разработчику Стазу.\n"
            "Спасибо за игру. Желаем удачи в следующих матчах!"
        )
        reports.append(report)
    return reports


def write_reports(reports: list[str]) -> Optional[Path]:
    if not reports:
        return None
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = REPORTS_DIR / f"match_report_{stamp}.txt"
    content = "\n\n".join(reports)
    path.write_text(content, encoding="utf-8")
    return path


def complete_match(players: list[Player], match: MatchState, manager: AccountManager) -> None:
    match.completed = True
    if not match.route_reward_awarded and match.location != "Тьма":
        route_sip = route_sip_reward(match.difficulty)
        if route_sip:
            for player in players:
                player.account["sip"] = int(player.account.get("sip", 0)) + route_sip
        match.route_reward_awarded = True
    if match.location == "Тьма":
        # Шедоу-поинт выдаётся за превращение финального босса, а не автоматически
        # за любой способ завершить маршрут. Уникальность проверяется при выдаче.
        for player in players:
            player.account["dark_route_completed"] = True
    if not getattr(match, "armor_mode", False):
        record_mode_completion(players, manager, "classic")
    reports = make_report(players, match, manager)
    print("\n" + "=" * 58)
    print("МАТЧ ЗАВЕРШЁН ПОБЕДОЙ!")
    print("=" * 58)
    for report in reports:
        print("\n" + report)
    report_path = write_reports(reports)
    if report_path:
        print(f"\nКопия отчётов сохранена в файле: {report_path}")
    if match.location == "Тьма":
        print("Награда за Тьму зависит от превращения финального босса в Шедоу-поинт. Временные копесипы и арморы сброшены вместе с матчем.")
    else:
        print("Постоянные награды сохранены. Временные копесипы и арморы сброшены вместе с матчем.")


def run_classic(players: list[Player], manager: AccountManager) -> None:
    location, difficulty, length, branches = choose_route(players)
    total_turns = length // 50
    match = MatchState(location=location, difficulty=difficulty, route_length=length,
                       total_turns=total_turns, total_branches=branches,
                       remaining_branches=branches)
    match.players = players
    _load_account_consumables(match, players)
    print(f"\nМаршрут выбран. Длина: {length} м. Количество развилок скрыто от игроков.")
    while match.distance < match.route_length:
        if match.failed:
            break
        handle_chase(players, match)
        if getattr(match, "return_to_checkpoint", False):
            setattr(match, "return_to_checkpoint", False)
            if match.checkpoints:
                print(f"Возврат к ближайшей контрольной точке №{match.checkpoints[-1].number}.")
            else:
                print("Возврат к началу события.")
        print("\nД — идти дальше (+50 м) | В — контрольные точки | С — статистика | А — прокачка армора | Х — использовать хилку/предмет маны | 0 — завершить матч")
        command = ask_menu("> ", {"Д", "В", "С", "А", "Х", "0"})
        if command == "0":
            print("Матч завершён досрочно.")
            return
        if command == "В":
            if not open_checkpoints(players, match, manager):
                match.failed = True
            continue
        if command == "С":
            show_stats(players, match)
            continue
        if command == "А":
            upgrade_armor(players, match)
            continue
        if command == "Х":
            use_healing_item(players, match)
            continue

        turns_remaining_before = match.total_turns - match.turns_done
        if turns_remaining_before <= 0:
            break
        match.turns_done += 1
        match.distance = min(match.route_length, match.distance + 50)
        final_turn = turns_remaining_before == 1
        if final_turn:
            probability = 1.0
        elif match.remaining_branches <= 1:
            # Последнюю развилку резервируем для обязательной финальной.
            probability = 0.0
        else:
            probability = branch_probability(
                first_turn=(match.turns_done == 1),
                turns_remaining=turns_remaining_before,
                branches_remaining=match.remaining_branches,
            )
        print(f"Вы продвинулись на 50 м. Текущая дистанция: {match.distance}/{match.route_length} м.")
        appeared = final_turn or random.random() < probability
        if appeared:
            if match.remaining_branches > 0:
                match.remaining_branches -= 1
            print("Появилась финальная развилка!" if final_turn else "Появилась развилка!")
            if not create_checkpoint(players, match, manager, final_fork=final_turn):
                match.failed = True
                break
        else:
            print("Развилки нет. Путь продолжается.")

        if match.remaining_branches > match.total_turns - match.turns_done:
            raise RuntimeError("Внутренняя ошибка: оставшихся развилок больше, чем оставшихся ходов")

    if match.failed:
        print("Маршрут не пройден. Награда за успешное завершение не выдаётся.")
        return
    if match.distance >= match.route_length:
        complete_match(players, match, manager)


def create_endless_checkpoint(players: list[Player], match: MatchState,
                              manager: AccountManager) -> bool:
    """Одна бесконечная развилка: обычное событие или босс на каждом десятке."""
    trails = choose_trail_count()
    print("\n========== РАЗВИЛКА ENDLESS ==========")
    for i, trail in enumerate(trails, 1):
        print(f"{i}. {trail}")
    print("Для выбора тропы нажмите соответствующую цифру.")
    number = safe_int(ask(), 1, len(trails))
    while number is None:
        print("Неверный номер тропы.")
        number = safe_int(ask(), 1, len(trails))
    selected = trails[number - 1]
    match.branch_count += 1
    grant_copesips(players, COPESIPS_PER_FORK)
    checkpoint = Checkpoint(number=len(match.checkpoints) + 1, distance=match.distance,
                            trails=trails, chosen=selected)
    match.checkpoints.append(checkpoint)
    print(f"Вы выбрали: {selected}.")

    feduk_was_active = getattr(match, "feduk_ally", False)
    if endless_is_boss_branch(match.branch_count):
        boss_name = "Теневой Голем" if match.location == "Тьма" else random.choice(["Ракетчик", "Нуар", "Меха-Уничтожитель"])
        print(f"Босс-развилка №{match.branch_count // 10}! На выбранном пути появился {boss_name}!")
        if boss_name == "Теневой Голем":
            success = run_battle(players, ["Теневой Голем"], match, manager,
                                 ambush=False, boss_battle=True)
        elif boss_name == "Нуар":
            print("Вместе с Нуаром выходят два его приспешника: Чёрный Пиксель и Теневой Шнырь.")
            success = run_battle(players, ["Нуар", "Чёрный Пиксель", "Теневой Шнырь"],
                                 match, manager, ambush=False, boss_battle=True)
        else:
            success = run_battle(players, [boss_name], match, manager,
                                 ambush=False, boss_battle=True)
    else:
        success = run_branch_event(players, match, manager, endless=True)

    if not feduk_was_active and getattr(match, "feduk_ally", False):
        match.feduk_ally_until_branch = match.branch_count + 20
        print("Федук будет прикрывать команду в течение следующих 20 развилок.")
    checkpoint.events[selected] = "Событие пройдено" if success else "Поражение"
    if success:
        _award_endless_milestones(players, manager, match)

    return success


def run_endless(players: list[Player], manager: AccountManager) -> None:
    location = random.choices(["Город", "Поле", "Пустошь", "Тьма"],
                              weights=[33, 33, 33, 1], k=1)[0]
    match = MatchState(location=location, difficulty="Endless", route_length=0,
                       total_turns=0, total_branches=0, remaining_branches=0)
    match.players = players
    _load_account_consumables(match, players)
    print(f"\nВаша локация Endless: {location}")
    print("Маршрут бесконечный. Выбор длины и количества развилок не требуется.")

    while not match.failed:
        handle_chase(players, match)
        # Подсказки выводятся на каждом шаге, в том числе после завершения боя/события.
        print("\n========== ENDLESS: УПРАВЛЕНИЕ ==========")
        print("Д — идти дальше (+50 м)")
        print("С — статистика и контрольные точки")
        print("А — прокачка армора")
        print("Х — использовать хилку/предмет маны")
        print("0 — завершить матч")
        command = ask_menu("Выберите действие: ", {"Д", "С", "А", "Х", "0"})
        if command == "0":
            print(f"Вы завершили Endless после {match.branch_count} развилок.")
            record_endless_max_branches(players, manager, match.branch_count)
            print("Временные копесипы и арморы будут сброшены вместе с матчем.")
            return
        if command == "С":
            show_stats(players, match)
            continue
        if command == "А":
            upgrade_armor(players, match)
            continue
        if command == "Х":
            use_healing_item(players, match)
            continue

        match.distance += 50
        match.turns_done += 1
        probability = endless_branch_probability(match.branch_count)
        print(f"Вы продвинулись на 50 м. Текущая дистанция: {match.distance} м.")
        if random.random() < probability:
            print(f"Появилась развилка! Текущий шанс: {probability * 100:.0f}%.")
            if not create_endless_checkpoint(players, match, manager):
                match.failed = True
                break
        else:
            print(f"Развилки нет. Шанс следующей развилки: {probability * 100:.0f}%.")
            healing = grant_endless_path_heal(match)
            if healing:
                print(f"Гарантированная хилка за участок без развилки: {healing}.")

        if not any(not player.dead for player in players):
            match.failed = True
            break

    print(f"Endless завершён поражением после {match.branch_count} развилок.")
    record_endless_max_branches(players, manager, match.branch_count)
    print("Постоянные награды не начисляются. Временные копесипы и арморы сброшены вместе с матчем.")



# -------------------------- КЛАССИКА — СЮЖЕТ --------------------------

def story_print(text: str, delay: float = 3.0) -> None:
    """Выводит сюжет по одному предложению с паузой между ними."""
    for sentence in (part.strip() for part in text.split("|")):
        if sentence:
            print(sentence)
            if delay > 0:
                time.sleep(delay)


def story_wait() -> None:
    pause()


def story_timed_choice(prompt: str, valid: set[str], seconds: int = 7) -> Optional[str]:
    """Ожидает ввод ограниченное время; None означает истечение таймера."""
    deadline = time.monotonic() + seconds
    print(prompt, end="", flush=True)
    # Windows console input is not selectable; use its native keyboard API.
    if sys.platform == "win32":
        import msvcrt
        typed = ""
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                char = msvcrt.getwch()
                if char in ("\\r", "\n"):
                    choice = typed.strip().upper()
                    if choice in valid:
                        print()
                        return choice
                    typed = ""
                elif char == "\\b":
                    typed = typed[:-1]
                elif char.isprintable():
                    typed += char
            time.sleep(0.03)
        print()
        return None
    old_settings = None
    try:
        if sys.stdin.isatty():
            import termios
            import tty
            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)
            tty.setcbreak(fd)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    print()
                    return None
                readable, _, _ = select.select([sys.stdin], [], [], remaining)
                if not readable:
                    print()
                    return None
                char = sys.stdin.read(1).upper()
                if char in valid:
                    print(char)
                    return char
        else:
            # Поддержка перенаправленного stdin и тестов: строка завершается Enter.
            remaining = max(0.0, deadline - time.monotonic())
            readable, _, _ = select.select([sys.stdin], [], [], remaining)
            if not readable:
                print()
                return None
            value = sys.stdin.readline()
            choice = value.strip().upper()
            return choice if choice in valid else None
    except (OSError, ValueError, ImportError):
        print("\nТаймер ввода недоступен в этой консоли.")
        value = ask().upper()
        return value if value in valid else None
    finally:
        if old_settings is not None:
            import termios
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_settings)


def story_game_over(players: list[Player]) -> bool:
    """Возвращает True, если игроки хотят начать акт заново."""
    print("\n========== КОНЕЦ ПОПЫТКИ ==========")
    choice = ask_menu("1 — попробовать акт заново | 0 — выйти в меню: ", {"1", "0"})
    if choice == "1":
        for player in players:
            player.hp = player.max_hp
            player.dead = False
            player.intoxication = 0
        return True
    return False


def story_children_fight(players: list[Player]) -> bool:
    """Обучающий бой: уклонение защищает от всех детей в течение раунда."""
    hp = [20, 20, 20]
    names = ["Первый ребёнок", "Второй ребёнок", "Третий ребёнок"]
    consecutive_dodges = 0
    for player in players:
        player.story_children_hit = False
        player.story_children_secret = False
    story_print("Трое детей преграждают дорогу.|Похоже, без драки они тебя не пропустят.")
    while any(value > 0 for value in hp):
        living = [p for p in players if not p.dead]
        if not living:
            return False
        print(f"\n========== ДЕТИ — РАУНД {consecutive_dodges + 1} ==========")
        actions = {}
        for player in living:
            action = ask_menu("A — ударить (10 урона) | D — уклониться: ", {"A", "D"})
            actions[id(player)] = action
            if action == "A":
                consecutive_dodges = 0
                target = safe_int(ask("Кого атаковать? "), 1, 3)
                if target is None or hp[target-1] <= 0:
                    print("Цель недоступна. Ход потерян.")
                else:
                    hp[target-1] = max(0, hp[target-1] - 10)
                    print(f"Ты ударил: {names[target-1]}. Осталось {hp[target-1]} HP.")
            else:
                print(f"{player.display_name()} уклоняется от всех детей.")
        # В сюжетном режиме игрок один, но логика корректна и для нескольких.
        for player in living:
            if actions.get(id(player)) != "D":
                continue
            if len(living) == 1:
                consecutive_dodges += 1
            for child_name, child_hp in zip(names, hp):
                if child_hp > 0:
                    print(f"{child_name} пытается ударить, но ты увернулся.")
        for player in living:
            if actions.get(id(player)) == "D":
                continue
            active_children = [i for i, value in enumerate(hp) if value > 0]
            if active_children:
                # Все дети могут атаковать, но цель выбирается один раз на каждого.
                for i in active_children:
                    target = choose_target(players)
                    if target is None:
                        return False
                    if actions.get(id(target)) == "D":
                        print(f"{names[i]} пытается ударить, но ты увернулся.")
                        continue
                    target.hp = max(0, target.hp - 5)
                    target.story_children_hit = True
                    print(f"{names[i]} наносит {target.display_name()} 5 урона. ({target.hp}/{target.max_hp} HP)")
                    if target.hp <= 0:
                        target.dead = True
        if len(living) == 1 and consecutive_dodges >= 3:
            story_print("Дети пытаются тебя достать, но ты раз за разом уворачиваешься.|Им быстро надоедает эта игра.|— Да ну его, пошли отсюда! — бросает один из них.|Дети уходят, а ты теряешь ещё больше времени.")
            for player in living:
                player.story_children_secret = True
            return True
        if not any(not p.dead for p in players):
            return False
    story_print("Дети отступили.|Ты теряешь драгоценное время и наконец добираешься до студии.")
    return True


def story_ilya_boss(players: list[Player]) -> bool:
    """Погоня в другом зале; реакции на реплики меняют поведение преследователя."""
    round_no = 0
    escape_progress = 0
    story_print("Высокий худой мужчина появляется в дверях другого зала.|Он замечает тебя и начинает приближаться.")
    while any(not p.dead for p in players):
        if any(not p.dead and p.hp < 20 for p in players):
            story_print("Преследователь уже почти настигает тебя.|В этот момент испуганный мальчик неожиданно отвлекает его!|Твой новый знакомый хватает тебя за руку и вытаскивает из студии.|— Кирилл, нет! — бросает он через плечо.")
            if not any(getattr(p, "story_shkiper_known", False) for p in players):
                story_print("— Я Шкипер, кстати. Некогда объяснять, бежим!")
                for p in players:
                    p.story_shkiper_known = True
            return True
        round_no += 1
        print(f"\n========== ПОГОНЯ — ФАЗА {round_no} ==========")
        for player in players:
            if player.dead:
                continue
            action = ask_menu("A — попытаться ударить (1 урон) | D — уклониться | П — прорваться: ", {"A", "D", "П"})
            if action == "A":
                print("Ты наносишь преследователю 1 урон. Это почти не помогает.")
            elif action == "D":
                setattr(player, "story_dodge", True)
                print(f"{player.display_name()} готовится увернуться.")
            else:
                attentive = 0.25
                if getattr(player, "story_ilya_attentive", False):
                    attentive += 0.20
                if getattr(player, "story_ilya_distracted", False):
                    attentive -= 0.15
                if getattr(player, "story_ilya_glasses", False):
                    attentive += 0.25
                attentive = min(0.85, max(0.05, attentive))
                if getattr(player, "story_song_laugh", False) and random.random() < 0.20:
                    print("Ты вдруг вспоминаешь песню и начинаешь смеяться.|Преследователь оборачивается на звук!")
                    escape_progress = max(0, escape_progress - 1)
                    setattr(player, "story_caught_this_round", True)
                elif random.random() < attentive:
                    print("Преследователь предугадывает твой манёвр и почти хватает тебя!")
                    escape_progress = max(0, escape_progress - 1)
                    setattr(player, "story_caught_this_round", True)
                else:
                    escape_progress += 1
                    setattr(player, "story_caught_this_round", False)
                    print(f"Тебе удаётся вырваться! Прогресс побега: {escape_progress}/3.")
        if escape_progress >= 3:
            story_print("Ты проскальзываешь за декорацию и вырываешься из зала.|Преследователь теряет тебя из виду, но в коридоре тебя уже ждёт помощь.")
            return True
        phase = (round_no - 1) % 4
        attacks = [("А ну стой!", 10), ("Неуважение", 15), ("Перекрыть выход", 12), ("Догнать", 20)]
        attack_name, damage = attacks[phase]
        print(f"Преследователь использует «{attack_name}»!")
        for player in players:
            if player.dead:
                continue
            if getattr(player, "story_dodge", False):
                player.story_dodge = False
                print(f"{player.display_name()} уклоняется от атаки.")
                continue
            if getattr(player, "story_caught_this_round", False):
                dealt = min(damage + 5, max(0, player.hp - 1))
            else:
                dealt = min(damage + (5 if getattr(player, "story_ilya_enraged", False) else 0), max(0, player.hp - 1))
            player.hp -= dealt
            print(f"{player.display_name()} получает {dealt} урона. ({player.hp}/{player.max_hp} HP)")
            player.story_caught_this_round = False
        if any(not p.dead and p.hp < 20 for p in players):
            story_print("Преследователь готовится схватить тебя.|Мальчик неожиданно отвлекает его!|Твой новый знакомый хватает тебя за руку и вытаскивает из студии.|— Кирилл, нет! — бросает он через плечо.")
            if not any(getattr(p, "story_shkiper_known", False) for p in players):
                story_print("— Я Шкипер, кстати. Некогда объяснять, бежим!")
                for p in players:
                    p.story_shkiper_known = True
            return True
    return False


def story_ilya_reaction(phrase: str, players: list[Player]) -> str:
    """Обрабатывает секретные реплики. Возвращает 'restart' для немедленного рестарта."""
    normalized = " ".join(phrase.casefold().split())
    for player in players:
        if "игорь ильич" in normalized:
            story_print("— О нет, как он узнал!|К зданию подъезжает спецназ при поддержке вертолётов. Тебя забирают.")
            return "restart"
        if any(x in normalized for x in ("мария евгеньевна", "евгения мариевна", "евгеша", "мариша")):
            story_print("Мужчина застывает. Он смотрит прямо на тебя, по щеке медленно ползёт слеза.|— Всех нас когда-нибудь заменят...")
            player.story_ilya_enraged = True
        if "9" in normalized:
            story_print("Мужчина нагибается завязать шнурки.")
            player.story_ilya_attentive = True
        if "анастэйжа" in normalized or "anastasija" in normalized:
            story_print("Мужчина достаёт телефон и начинает записывать липсинк. Ты не разбираешь слов, но там что-то про парня и керосин.")
            player.story_ilya_distracted = True
        if "ульяна" in normalized:
            story_print("Мужчина надевает очки.")
            player.story_ilya_glasses = True
        if "огурчик даниэля" in normalized:
            story_print("— Да, хорошая пьеса была. Держи — реквизит.|Мужчина протягивает тебе солёный огурец.")
            inventory = player.account.setdefault("inventory", [])
            if "Солёный огурец" not in inventory:
                inventory.append("Солёный огурец")
                # AccountManager сохраняется вызывающей сценой после получения предмета.
            player.story_cucumber = True
        if any(x in normalized for x in ("роблокс", "roblox", "роблоксек")):
            story_print("Мужчина перестаёт шевелиться.|— Не напоминай мне...")
            for _ in range(10):
                print(" ".join(["Игорь Ильич"] * 20))
                time.sleep(0.2)
            return "restart"
        if "у всех тиммейтов есть дерьмо" in normalized:
            story_print("Мальчик: — Ыя, Ыя, ЕЁЁЁ! Я тоже знаю эту песню!")
            player.story_song_laugh = True
        if "полюшко-полеее" in normalized:
            story_print("Ты начинаешь напевать песню. Все смотрят на тебя как на идиота, а затем решают тебя побить.")
            player.hp = max(0, player.hp - 100)
            player.dead = player.hp <= 0
            return "restart"
    return "continue"

# -------------------------- КЛАССИКА — СЮЖЕТ: АКТ 2 --------------------------

ACT2_NPCS: dict[str, dict[str, Any]] = {
    "Губка-Боб": {"difficulty": "Лёгкая", "hint": "Маленькая девочка в жёлтой футболке. Попробуй задеть её словами."},
    "Аминь": {"difficulty": "Средняя", "hint": "Водяной пистолет может пригодиться. Вспомни разминку в начале смены."},
    "Максик": {"difficulty": "Лёгкая", "hint": "Иногда лучший способ найти единомышленника — нести полную чушь."},
    "Илюшка": {"difficulty": "Лёгкая", "hint": "Он дружит с Максиком. А ещё здесь явно замешан Юпитер 2011."},
    "Кейт": {"difficulty": "Средняя", "hint": "Не груби: попробуй несколько раз нормально поговорить."},
    "ДилДилыч": {"difficulty": "Средняя", "hint": "Можно сыграть в футбол или дважды похвалить его одежду и причёску. После проигрыша остаётся только краска."},
    "Тимоха": {"difficulty": "Трудная", "hint": "Разреши ему украсть кепку. Реагируй на букву У ровно через пять секунд."},
    "Савели": {"difficulty": "Трудная", "hint": "Правильного ответа нет. После любого ответа выбери «Успокоить»."},
    "Лёха": {"difficulty": "Средняя", "hint": "Левас может помочь. Иначе придётся показать боевые навыки."},
    "Шкипер": {"difficulty": "Трудная", "hint": "Шкипер — один из трёх участников Сквада. Доступна только дуэль красками."},
    "Левас": {"difficulty": "Трудная", "hint": "Левас — один из трёх участников Сквада. Доступна только дуэль красками."},
    "Федук": {"difficulty": "Трудная", "hint": "Федук — один из трёх участников Сквада. Доступна только дуэль красками."},
}
ACT2_SQUAD = {"Шкипер", "Левас", "Федук"}
ACT2_SAVELI_CORRECT_ANSWER = None
ACT2_DIFFICULTY_WINDOWS = {
    "Лёгкая": (0.5, 1.0),
    "Средняя": (0.4, 0.7),
    "Трудная": (0.3, 0.5),
}


def story_timed_key(prompt: str, expected: str, seconds: float) -> bool:
    """Ожидает одну конкретную клавишу в коротком реальном временном окне."""
    expected = expected.lower()
    print(prompt, end="", flush=True)
    deadline = time.monotonic() + seconds
    old_settings = None
    try:
        if sys.platform == "win32":
            import msvcrt
            while time.monotonic() < deadline:
                if msvcrt.kbhit():
                    key = msvcrt.getwch().lower()
                    print(key)
                    return key == expected
                time.sleep(0.005)
            print("(время вышло)")
            return False
        if sys.stdin.isatty():
            import termios
            import tty
            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)
            tty.setcbreak(fd)
            readable, _, _ = select.select([sys.stdin], [], [], max(0.0, deadline - time.monotonic()))
            if not readable:
                print("(время вышло)")
                return False
            key = sys.stdin.read(1).lower()
            print(key)
            return key == expected
        readable, _, _ = select.select([sys.stdin], [], [], max(0.0, deadline - time.monotonic()))
        if not readable:
            print("(время вышло)")
            return False
        key = sys.stdin.readline().strip().lower()
        print(key)
        return key == expected
    except (OSError, ValueError, ImportError):
        # В терминалах без поддержки короткого ввода остаётся честный ручной ввод.
        value = ask().strip().lower()
        return value == expected
    finally:
        if old_settings is not None:
            import termios
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_settings)


def _act2_has_item(account: dict[str, Any], item_name: str) -> bool:
    for item in account.get("inventory", []):
        if isinstance(item, dict) and item.get("name") == item_name:
            return True
        if isinstance(item, str) and item == item_name:
            return True
    return False


def _act2_add_turn(state: dict[str, Any], description: str) -> bool:
    state["turns"] += 1
    print(f"Ход фестиваля {state['turns']}/14: {description}")
    return state["turns"] >= 14


def _act2_difficulty(name: str) -> str:
    return ACT2_NPCS[name]["difficulty"]


def act2_paint_duel(name: str, state: dict[str, Any]) -> bool:
    """True — NPC закрашен и завербован; False — игрок закрашен."""
    difficulty = _act2_difficulty(name)
    throw_window, dodge_window = ACT2_DIFFICULTY_WINDOWS[difficulty]
    print(f"\nДУЭЛЬ КРАСКАМИ: {name}")
    print(f"Подсказка: повторно нажми строчную «к» за {throw_window:.1f} с.")
    print(f"После броска соперника подожди 3 секунды и нажми «у» за {dodge_window:.1f} с.")
    while True:
        while ask("Нажми К, чтобы бросить краску: ").strip().lower() not in {"к", "k"}:
            print("Для броска нужно нажать К.")
        player_hit = story_timed_key("БЫСТРО нажми строчную «к»: ", "к", throw_window)
        print(f"{name} бросает краску в ответ!")
        time.sleep(3)
        player_dodged = story_timed_key("УКЛОНИСЬ — нажми «у»: ", "у", dodge_window)
        npc_hit = not player_dodged
        _act2_add_turn(state, f"раунд дуэли красками с {name}")
        if player_hit and not npc_hit:
            print(f"Попадание! {name} полностью закрашен и присоединяется к тебе!")
            return True
        if npc_hit and not player_hit:
            print("Ты получил попадание. Тебя закрасили — этого NPC больше нельзя завербовать.")
            return False
        if player_hit and npc_hit:
            print("Вы оба попали. Дуэль продолжается!")
        else:
            print("Вы оба промахнулись. Дуэль продолжается!")
        if state["turns"] >= 14:
            print("Наступил 14-й ход. Дуэль прерывается появлением Биг Хита.")
            return False


def new_year_egg_duel() -> bool:
    """Дуэль с Тимохой в «Укради яйцо»: True — игрок победил."""
    throw_window, dodge_window = ACT2_DIFFICULTY_WINDOWS["Трудная"]
    print("\nДУЭЛЬ «УКРАДИ ЯЙЦО»")
    print("Сначала нажмите Я, чтобы приготовиться к краже, а затем быстро повторите строчную «я».")
    print("После попытки Тимоха попробует стащить ваше яйцо. Подождите 3 секунды и нажмите «у», чтобы увернуться.")
    while True:
        while ask("Нажмите Я, чтобы приготовиться к краже: ").strip().lower() != "я":
            print("Для начала попытки нужно нажать Я.")
        player_steals = story_timed_key("БЫСТРО нажмите строчную «я»: ", "я", throw_window)
        print("Тимоха резко тянется к вашему яйцу!")
        time.sleep(3)
        player_dodged = story_timed_key("УВЕРНИТЕСЬ — нажмите «у»: ", "у", dodge_window)
        timoha_steals = not player_dodged
        if player_steals and not timoha_steals:
            print("Успех! Вы ловко крадёте яйцо, а Тимоха не успевает перехватить ваше.")
            return True
        if timoha_steals and not player_steals:
            print("Тимоха оказался проворнее и стащил ваше яйцо. Дуэль проиграна.")
            return False
        if player_steals and timoha_steals:
            print("Вы оба успели схватить яйцо! Никто не уступает — дуэль продолжается.")
        else:
            print("Вы оба промахнулись. Попробуйте ещё раз!")


def _act2_npc_special(name: str, state: dict[str, Any], player: Player, manager: AccountManager) -> tuple[bool, bool]:
    """Возвращает (завербован, исчезает). Все повторения считаются отдельными ходами."""
    turns = state
    if name == "Губка-Боб":
        ask("Что скажешь Губке-Боб? ")
        _act2_add_turn(turns, "оскорбление Губки-Боб")
        print("Губка-Боб обижается и присоединяется к тебе.")
        return True, True

    if name == "Аминь":
        if not _act2_has_item(player.account, "Водяной пистолет"):
            print("У тебя нет водяного пистолета. Этот способ недоступен.")
            return False, False
        print("Ты достаёшь водяной пистолет и стреляешь в Аминя.")
        _act2_add_turn(turns, "выстрел из водяного пистолета")
        print("Аминь мгновенно присоединяется к тебе!")
        return True, True

    if name == "Максик":
        for attempt in range(2):
            ask("Неси хуйню: ")
            if _act2_add_turn(turns, f"«Нести хуйню» ({attempt + 1}/2)"):
                return False, True
        print("Максик решает, что нашёл себе подобного, и идёт за тобой.")
        return True, True

    if name == "Илюшка":
        if "Максик" in turns["recruited"]:
            print("Максик зовёт своего лучшего друга Илюшку.")
            _act2_add_turn(turns, "Максик зовёт Илюшку")
            return True, True
        ask("Махай руками как птица и говори, что летишь на планету Юпитер 2011: ")
        _act2_add_turn(turns, "полет на Юпитер 2011")
        print("Илюшка впечатлён и присоединяется.")
        return True, True

    if name == "Кейт":
        for attempt in range(3):
            ask(f"Нормально поговорить с Кейт ({attempt + 1}/3): ")
            if _act2_add_turn(turns, f"разговор с Кейт ({attempt + 1}/3)"):
                return False, True
        print("Вы узнаёте, что Кейт — хорошая вожатая и ей на самом деле 15 лет. Она присоединяется.")
        return True, True

    if name == "ДилДилыч":
        choice = ask_menu("1 — сыграть в футбол (50/50) | 2 — дважды похвалить одежду и причёску: ", {"1", "2"})
        if choice == "1":
            _act2_add_turn(turns, "футбол с ДилДилычем")
            if random.random() < 0.5:
                print("Ты побеждаешь в футболе. ДилДилыч присоединяется!")
                return True, True
            print("Ты проигрываешь футбол. ДилДилыч не исчезает, но теперь его можно завербовать только через дуэль красками.")
            return False, False
        for attempt in range(2):
            ask(f"Похвали одежду и причёску ({attempt + 1}/2): ")
            if _act2_add_turn(turns, f"похвала ДилДилыча ({attempt + 1}/2)"):
                return False, True
        print("ДилДилычу приятно, и он присоединяется.")
        return True, True

    if name == "Тимоха":
        print("Ты позволяешь Тимохе украсть кепку.")
        time.sleep(5)
        success = story_timed_key("Появилась буква У! Нажми её за 0,5 секунды: ", "у", 0.5)
        _act2_add_turn(turns, "проверка реакции с кепкой")
        if success:
            print("Ты успеваешь уклониться и вербуешь Тимоху!")
            return True, True
        print("Проверка провалена. Тимоха остаётся, но теперь его можно завербовать только краской.")
        return False, False

    if name == "Савели":
        ask("Савели: «Сколько всего частей Савельянуса?» Ответ: ")
        _act2_add_turn(turns, "ответ на вопрос Савели")
        print("Савели расстраивается. Правильного ответа на его вопрос нет.")
        ask_menu("Савели расстроен. 1 — успокоить: ", {"1"})
        _act2_add_turn(turns, "успокоить Савели")
        print("Ты напоминаешь, что, несмотря на то что Савели часто был на втором плане, компания всё равно считает его частью Сквада. Савели присоединяется.")
        return True, True

    if name == "Лёха":
        if "Левас" in turns["recruited"]:
            print("Левас зовёт Лёху, и тот присоединяется к компании.")
            _act2_add_turn(turns, "Левас зовёт Лёху")
            return True, True
        print("Начинается классический файт с Лёхой. У каждого по 50 HP. Лёха атакует бамбуковой палкой и наносит 10 урона.")
        _act2_add_turn(turns, "файт с Лёхой")
        previous_max_hp = player.max_hp
        previous_hp = player.hp
        player.max_hp = 50
        player.hp = 50
        player.dead = False
        mini_match = MatchState(
            location="Город", difficulty="Сюжет", route_length=0,
            total_turns=0, total_branches=0, remaining_branches=0,
        )
        won = run_battle([player], ["Лёха"], mini_match, manager, ambush=True)
        player.max_hp = previous_max_hp
        if won:
            print("Ты побеждаешь Лёху. Он присоединяется к тебе!")
            return True, True
        print("Ты проигрываешь файт. Лёха больше не появится.")
        return False, True

    return False, False


def act2_search_weights(remaining: list[str]) -> dict[str, float]:
    """16% — ничего; остальные 84% поровну между ещё не встреченными NPC."""
    if not remaining:
        return {"Никого": 100.0}
    share = 84.0 / len(remaining)
    return {"Никого": 16.0, **{name: share for name in remaining}}


def act2_festival(player: Player, manager: AccountManager) -> bool:
    """Фестиваль: поиск/вербовка NPC и финальный бой с Биг Хитом."""
    print("\n========== ФЕСТИВАЛЬ КРАСНОЙ КРАСКИ ХОЛЛИ ==========")
    print("Все участники изначально враги. Клавиша И — искать NPC.")
    print("Подсказка: каждый поиск, действие над NPC и полный раунд краской расходуют один ход.")
    state: dict[str, Any] = {
        "turns": 0,
        "remaining": list(ACT2_NPCS),
        "recruited": [],
        "eaten": set(),
        "stomach": [],
        "mana": 0,
        "painted": False,
    }
    while state["turns"] < 14:
        print(f"\nХод {state['turns'] + 1}/14 | Союзники: {len(state['recruited'])} | Осталось искать: {len(state['remaining'])}")
        print("Подсказка: если не знаешь, кого искать, нажми И — шанс каждого оставшегося NPC перераспределён автоматически.")
        command = ask_menu("И — искать NPC: ", {"И"})
        if command != "И":
            continue
        state["turns"] += 1
        search_weights = act2_search_weights(state["remaining"])
        found = random.choices(list(search_weights), weights=list(search_weights.values()), k=1)[0]
        if found == "Никого":
            print("Никого не удалось найти.")
            continue
        name = found
        print(f"Ты находишь NPC: {name}.")
        print("Подсказка: " + ACT2_NPCS[name]["hint"])
        if state["turns"] >= 14:
            print("Это был 14-й ход поиска. Появляется Биг Хит, поэтому взаимодействовать с найденным NPC уже некогда.")
            break
        if name in ACT2_SQUAD:
            print("Участник Сквада: специальная вербовка недоступна, только краска.")
            choice = "2"
        elif name == "Тимоха" and state.get("timoha_paint_only"):
            print("Тимоху теперь можно завербовать только краской.")
            choice = "2"
        elif name == "ДилДилыч" and state.get("dildilych_paint_only"):
            print("ДилДилыча теперь можно завербовать только краской.")
            choice = "2"
        elif name == "Аминь" and not _act2_has_item(player.account, "Водяной пистолет"):
            print("Без водяного пистолета остаётся только дуэль красками.")
            choice = "2"
        elif name == "Савели" and ACT2_SAVELI_CORRECT_ANSWER is None:
            print("Ответ для специальной вербовки пока не задан. Доступна дуэль красками.")
            choice = "2"
        elif name == "Лёха" and "Левас" not in state["recruited"]:
            print("Путь через классический файт ещё требует параметра атаки Лёхи. Пока доступна дуэль красками.")
            choice = "2"
        else:
            choice = ask_menu("1 — особое действие | 2 — дуэль красками: ", {"1", "2"})

        recruited = False
        remove_npc = True
        if choice == "2":
            recruited = act2_paint_duel(name, state)
        else:
            recruited, remove_npc = _act2_npc_special(name, state, player, manager)
            if player.dead:
                print("Ты выбыл из фестиваля после поражения в файте с Лёхой.")
                return False
            if not recruited and not remove_npc:
                if name == "Тимоха":
                    state["timoha_paint_only"] = True
                elif name == "ДилДилыч":
                    state["dildilych_paint_only"] = True
                print(f"{name} остаётся доступен для поиска, но теперь его можно завербовать только через дуэль красками.")
                # NPC не исчезает: он остаётся в пуле поиска до следующей встречи.
        if recruited:
            state["recruited"].append(name)
        if remove_npc and name in state["remaining"]:
            state["remaining"].remove(name)
        if state["turns"] >= 14:
            break

    print("\n14-й ход завершён. Появляется Биг Хит!")
    print("Все завербованные NPC вступают в бой на твоей стороне.")
    print("Биг Хит: 500 HP. Ты наносишь 25 урона за ход, каждый союзник — 10.")
    boss_hp = 500
    boss_turn = 0
    while boss_hp > 0 and player.hp > 0:
        boss_turn += 1
        turn = boss_turn
        active_allies = [n for n in state["recruited"] if n not in state["stomach"]]
        ally_damage = 10 * len(active_allies)
        dealt = 25 + ally_damage
        boss_hp = max(0, boss_hp - dealt)
        print(f"\nХод Биг Хита {turn}: игрок и союзники наносят {dealt} урона. Биг Хит: {boss_hp}/500 HP.")
        if boss_hp <= 0:
            break
        available_to_eat = [n for n in state["recruited"] if n not in state["eaten"]]
        if available_to_eat:
            victim = random.choice(available_to_eat)
            state["eaten"].add(victim)
            state["stomach"].append(victim)
            print(f"Биг Хит пожирает союзника: {victim}.")
        else:
            print("Биг Хит пожирает игрока!")
            player.hp = 0
            player.dead = True
            break
        state["mana"] += 10
        print(f"Ты восстанавливаешь 10 маны. Мана: {state['mana']}.")
        if state["stomach"] and state["mana"] >= 30:
            choice = ask_menu("1 — вытащить союзника из пуза за 30 маны | 0 — пропустить: ", {"1", "0"})
            if choice == "1":
                print("Внутри Биг Хита: " + ", ".join(state["stomach"]))
                for i, ally in enumerate(state["stomach"], 1):
                    print(f"{i}. {ally}")
                index = safe_int(ask("Кого вытаскиваем? "), 1, len(state["stomach"]))
                if index is not None:
                    ally = state["stomach"].pop(index - 1)
                    state["mana"] -= 30
                    print(f"Ты вытаскиваешь {ally}. Он возвращается в команду после хода Биг Хита и атакует со следующего хода.")
        # Если все союзники уже были съедены, Биг Хит на следующем ходе выберет игрока.
    if boss_hp <= 0 and player.hp > 0:
        print("Биг Хит повержен! Все участники, находящиеся в краске, прощаются до следующего лета.")
        print("Ты и Шкипер идёте в одну сторону, и он провожает тебя до дома.")
        return True
    print("Ты не смог победить Биг Хита.")
    return False


def _award_classic_act_two(players: list[Player], manager: AccountManager) -> None:
    """Однократно выдаёт +5 SIP за второй сюжетный акт."""
    seen: set[int] = set()
    for player in players:
        account = player.account
        if id(account) in seen:
            continue
        seen.add(id(account))
        progress = account.setdefault("progress", {})
        progress["classic_acts"] = max(2, int(progress.get("classic_acts", 0)))
        claimed = account.setdefault("classic_act_rewards", [])
        if 2 not in claimed:
            account["sip"] = int(account.get("sip", 0)) + 5
            claimed.append(2)
            print(f"{player.account_name} получает награду за Акт 2: +5 SIP!")
        else:
            print(f"{player.account_name}: награда за Акт 2 уже получена.")
    manager.save()


def run_classic_story_act_two(players: list[Player], manager: AccountManager, replaying: bool) -> None:
    """Сюжет и игровые события второй смены классики."""
    if len(players) != 1:
        print("Сюжетные акты доступны только в одиночной игре.")
        return
    player = players[0]
    player.hp = player.max_hp
    player.dead = False
    story_print("========== КЛАССИКА — СЮЖЕТ: АКТ 2 ==========" , delay=0)
    if replaying:
        print("Повторное прохождение Акта 2. Награда за повтор не выдаётся.")

    story_print("Вы бежите в Алсо.|После первого акта Стасяна приняли обратно, АС его простила, а Илья Игоревич сбежал из студии.|Ты оказываешься у двери в подвал. Время — 10:05.", delay=0.25)
    while ask_menu("Зайти в подвал? 1 — да | 2 — нет: ", {"1", "2"}) == "2":
        print("Ты пока остаёшься у двери.")
    story_print("В подвале ничего не видно. Ты снимаешь кофту и прыгаешь в зал.|Внутри полно детей. Ты прячешься в толпе, и опоздание остаётся незамеченным.|Среди людей ты замечаешь Игогошу, но выбраться к нему не получается.", delay=0.25)
    story_print("Ты знакомишься с парнем, разговариваешь о Brawl Stars и называешь его Димоном.|Вы сидите и болтаете четыре минуты. Затем дети выбегают из зала, и вас уже трое.", delay=0.25)
    if ask_menu("На часах 10:20. 1 — ещё посидеть | 2 — выйти: ", {"1", "2"}) == "1":
        print("Ты ещё немного сидишь, ничего особенного не происходит.")
    story_print("Ты наконец выходишь. Алсо почти пусто, сверху слышен шум.|Ты покидаешь Алсо и приходишь на коробку.", delay=0.25)

    warmup = ask_menu("АС предлагает разминку. Выполнить? 1 — согласиться | 2 — отказаться: ", {"1", "2"})
    if warmup == "1":
        print("Ты выполняешь разминку. АС выдаёт тебе водяной пистолет — постоянный артефакт.")
        if not _act2_has_item(player.account, "Водяной пистолет"):
            add_permanent_item(player.account, "Водяной пистолет")
            manager.save()
    else:
        player.hp = max(0, player.hp - 10)
        print("Ты отказываешься от разминки. АС наносит тебе 10 урона.")
        print("Друзья тоже отказываются и получают наказание.")
    story_print("Ты замечаешь парня, который хорошо разминается. Он представляется Фёдором, и ты называешь его Федуком.|Федук присоединяется к вашей компании.", delay=0.25)
    story_print("Всех загоняют в подвал и дают три часа свободного времени.|Если ты пытаешься выйти через дверь, АС замечает тебя и оттаскивает обратно, нанося 10 урона.", delay=0.25)
    free_choice = ask_menu("Свободное время: 1 — играть в УНО | 2 — поговорить | 3 — попробовать выйти: ", {"1", "2", "3"})
    if free_choice == "3":
        player.hp = max(0, player.hp - 10)
        print("АС замечает тебя и оттаскивает обратно. −10 HP.")
    story_print("Проходит 30 минут. Компания играет в УНО: ты проигрываешь, а Игогоша побеждает, потому что хорошо знает правила.|Проходит ещё час. Вы продолжаете разговаривать и играть. Федук смешно злится, когда проигрывает.|Димон показывает навыки с динозаврами, Федук подпевает в сторонке. За следующие два часа вы ещё сильнее сближаетесь.", delay=0.25)
    story_print("Всех зовут на обед. Еда находится прямо в Алсо.|Тебе предлагают помыть руки.", delay=0.25)
    if ask_menu("Помыть руки? 1 — да | 2 — нет: ", {"1", "2"}) == "1":
        print("Ты моешь руки и проходишь к еде.")
    else:
        print("Ты не моешь руки.")
    print("Друзей сначала не пускают, но в итоге их закидывают к тебе, и им снова дают леща.")
    story_print("Еда неожиданно вкусная. Во время обеда к вам пристают дети.|Начинается драка. Детей слишком много, чтобы разобраться, что происходит. Федука забирают.", delay=0.25)
    print("Доступные действия: 1 — Нести хуйню; 2 — Молить о помощи; 3 — Плясать; 4 — Сдаться.")
    action = ask_menu("Выбери действие: ", {"1", "2", "3", "4"})
    if action == "1":
        print("Ты несёшь хуйню. Дети ничего не понимают, будто говорят на другом языке.")
    elif action == "2":
        print("Ты молишь о помощи. Дети начинают смеяться над тобой.")
    elif action == "3":
        print("Ты начинаешь плясать. Дети развеселились, и им уже не хочется запирать вас в шкафчике.")
    else:
        print("Последствие действия «Сдаться» пока не задано. Выбери один из описанных вариантов.")
        action = ask_menu("1 — Нести хуйню | 2 — Молить о помощи | 3 — Плясать: ", {"1", "2", "3"})
        if action == "1":
            print("Ты несёшь хуйню. Дети ничего не понимают, будто говорят на другом языке.")
        elif action == "2":
            print("Ты молишь о помощи. Дети начинают смеяться над тобой.")
        else:
            print("Ты начинаешь плясать. Дети развеселились, и им уже не хочется запирать вас в шкафчике.")
    player.hp = max(0, player.hp - 30)
    print("Тебя забирают. −30 HP.")
    if action == "3":
        story_print("Дети так и не запирают вас в шкафчике.|Остаётся последний час. Вы разговариваете, хотя тебе не хочется уходить. Затем все расходятся по домам.", delay=0.25)
    else:
        story_print("Ты и Федук оказываетесь заперты в тёмном тесном шкафу.|Игогоша и Димон открывают шкаф и освобождают вас.|Остаётся последний час. Вы разговариваете, хотя тебе не хочется уходить. Затем все расходятся по домам.", delay=0.25)

    story_print("Проходит год. Начинается вторая смена.|Ты приходишь более уверенным и сильным, встречаешь Димона, Игогошу и Федука. Вы шутите и заходите в Алсо.|АС будто успокоилась. Встречаете вожатых, которые никогда не были сильной стороной смены.", delay=0.25)
    story_print("Вы играете в УНО: сначала ты побеждаешь, затем проигрываешь.|Разговариваете о Brawl. Димон советует тебе новую причёску — оказывается, волосы можно носить не только набок.|Федук подкалывает твою причёску, а Димон отвечает ему тем же насчёт причёски Федука.", delay=0.25)
    story_print("Весь день вы веселитесь. Свободного времени меньше, но предлагают фильм.|Вы идёте на просмотр, однако больше разговариваете с друзьями, чем смотрите фильм. Сам фильм неинтересный, но вам весело.|В конце дня все расходятся по домам.", delay=0.25)
    story_print("Наступает последний день второй смены. Вы выступаете на сцене и делаете шторки.|Ты сомневаешься насчёт причёски, но решаешь, что так нужнее. Номер получается весёлым.|Ты вспоминаешь футбол и шутки. От мысли, что смена заканчивается, становится не по себе.|Ты прощаешься с Димоном, Игогошей и Федуком: «До следующей смены!»", delay=0.25)

    story_print("Начинается третья смена — «Начало конца».|Ты приходишь в Алсо. На входе тебя встречают Федук и Игогоша.|Твоя причёска уже более-менее нормальная, ты стал сильнее, а атаки наносят нормальный урон.|Вы встречаете детей. Они давно знают Стасяна и компанию, поэтому вместо драки радостно обнимают вас.", delay=0.25)
    story_print("В первый день вы шутите, но Димона больше нет. Ты вспоминаешь прошлые смены и понимаешь, что эта смена не будет такой же.|Теперь в компании Левас: после ухода Ильи Игоревича старый коллектив расформировали, и Евгеша занималась вами тремя — Стасяном, Шкипером и Левасом.|Вы играете в УНО и шутите; ты часто выигрываешь.", delay=0.25)
    story_print("Появляется Биг Хит. Ты ему доверял, но он предаёт тебя, отдавая на растерзание АС и Кейт.|У тебя остаётся 1 HP, но тиммейты лечат тебя до 100 HP.", delay=0.25)
    player.hp = player.max_hp
    story_print("Ты замечаешь маленького парня, который ведёт себя необычно.|Позже вы рисуете яблоки. Твоё яблоко получается, а другой парень вместо яблока рисует Майкла Джексона в 9K. Он расстраивается и злится на педагога, остальные смеются.", delay=0.25)
    story_print("Вы ставите театр теней с Савельянусом, которого ставили и в предыдущих сменах.|Начинается боссфайт: Савельянус наносит 20 урона и пожирает Федука, Игогошу и Леваса.|Поднимаются деревья, дающие тебе силы. Ты наносишь панч на 1000 урона. Савельянус пожирает тебя, но ты успеваешь пырнуть его ножом.|Сценка заканчивается аплодисментами.", delay=0.25)
    story_print("Наступает День X. Вы приходите в Алсо и видите, что филиал затоплен.|Вы идёте в Глобус и готовитесь к выступлению. Левасу дают роль ведущего на первые две фразы: «На сцену вых......... А..........»", delay=0.25)
    if ask_menu("Хочешь что-нибудь сказать в микрофон? 1 — да | 2 — нет: ", {"1", "2"}) == "1":
        microphone_text = ask("Что ты скажешь? ").casefold()
        profanity = ("бля", "хуй", "пизд", "еба", "сука", "нах", "хер")
        if any(word in microphone_text for word in profanity):
            print("Ты материшься в микрофон. АС убивает тебя: −100 HP.")
            player.hp = 0
            player.dead = True
            print("Ты возрождаешься перед выступлением.")
            player.hp = player.max_hp
            player.dead = False
        else:
            print("Ты говоришь в микрофон без мата.")
    story_print("Ты объявляешь номер. Начинается дождь, и в итоге вы сбегаете на планету Юпитер 2011.|Ты разочарован концертом, но вы всё-таки выступаете. Затем ещё час сидите в Алсо.", delay=0.25)

    if not act2_festival(player, manager):
        print("Акт 2 не завершён. Прогресс и награда не начислены.")
        return
    if replaying:
        print("Повторное прохождение Акта 2 завершено. Прогресс и награды не изменились.")
    else:
        _award_classic_act_two(players, manager)
    print("========== АКТ 2 ПРОЙДЕН ==========")






# ---------------------- ЗОМБИ — СЮЖЕТНЫЙ АКТ 1 ----------------------
_ZSTORY_SESSION = None

def _award_zombie_act_one(players: list[Player], manager: AccountManager) -> None:
    """Однократно выдаёт +7 SIP за полное прохождение первого зомби-акта."""
    seen: set[int] = set()
    for player in players:
        account = player.account
        marker = id(account)
        if marker in seen:
            continue
        seen.add(marker)
        progress = account.setdefault("progress", {})
        progress["zombie_acts"] = max(1, int(progress.get("zombie_acts", 0)))
        claimed = account.setdefault("zombie_act_rewards", [])
        if 1 in claimed:
            print(f"{player.account_name}: награда за зомби-Акт 1 уже получена.")
            continue
        account["sip"] = int(account.get("sip", 0)) + 7
        claimed.append(1)
        print(f"{player.account_name} получает награду за зомби-Акт 1: +7 SIP!")
    manager.save()

def _zstory_pause_line(text: str) -> None:
    print("\n" + text)
    pause()

def _zstory_heal(player: Player, amount: int, label: str) -> None:
    healed = player.heal(amount)
    print(f"{label}: +{healed} HP. Сейчас {player.hp}/{player.max_hp} HP.")

def _zstory_open_medkit_menu() -> None:
    """Открывает инвентарь сюжетных аптечек по команде Х/H."""
    session = _ZSTORY_SESSION
    if session is None:
        return
    player = session["player"]
    medkits = session["medkits"]
    if not medkits:
        print("В инвентаре нет аптечек.")
        return
    if player.dead:
        print("Персонаж выбыл. Аптечки сохранены до восстановления.")
        return
    if player.hp >= player.max_hp:
        print(f"Здоровье уже полное: {player.hp}/{player.max_hp} HP. Аптечки сохранены.")
        return
    print("\nАПТЕЧКИ В ИНВЕНТАРЕ:")
    for index, (label, amount) in enumerate(medkits, 1):
        print(f"[{index}] {label} (+{amount} HP)")
    print("[0] Отмена")
    while True:
        try:
            choice = input("Какую аптечку использовать? ").strip()
        except (EOFError, KeyboardInterrupt):
            raise UserQuit
        act2_session = globals().get("_ZSTORY_ACT2_SESSION")
        if choice.upper() == "А" and act2_session is not None and not act2_session.get("in_armor_menu", False):
            act2_session["in_armor_menu"] = True
            try:
                _zstory_act2_armor_menu(act2_session["player"], act2_session["levas"], act2_session["state"])
            finally:
                act2_session["in_armor_menu"] = False
            continue
        if choice == "0":
            print("Аптечки остались в инвентаре.")
            return
        if choice.isdigit() and 1 <= int(choice) <= len(medkits):
            label, amount = medkits.pop(int(choice) - 1)
            _zstory_heal(player, amount, label)
            if medkits:
                print(f"Осталось аптечек: {len(medkits)}. В любой момент нажми Х (или H), чтобы открыть инвентарь.")
            return
        print("Выбери номер аптечки или 0 для отмены.")

def _zstory_use_found_heal(player: Player, amount: int, label: str) -> None:
    session = _ZSTORY_SESSION
    if session is None:
        print("Не удалось открыть сюжетный инвентарь; аптечка оставлена на месте.")
        return
    choice = ask_menu(
        f"{label} (+{amount} HP): 1 — использовать сейчас | 2 — оставить себе | 3 — не брать: ",
        {"1", "2", "3"},
    )
    if choice == "1":
        if player.dead or player.hp >= player.max_hp:
            reason = "Персонаж выбыл" if player.dead else "Здоровье уже полное"
            print(f"{reason}. Аптечка сохранена в инвентарь.")
            session["medkits"].append((label, amount))
        else:
            _zstory_heal(player, amount, label)
    elif choice == "2":
        session["medkits"].append((label, amount))
        print(f"{label} помещена в инвентарь. Использовать её можно в любой момент: нажми Х (или H) во время любого обычного ввода.")
    else:
        print("Шкипер оставляет аптечку на месте.")

def _zstory_combat(players: list[Player], manager: AccountManager, enemy_name: str,
                   enemy_hp: int, enemy_damage: int, *, knife_bonus: int = 0,
                   zombie_effects: bool = False) -> bool:
    """Сюжетная схватка; Act 2 ambushes use the real infection rules."""
    player = players[0]
    zombie_name_map = {
        "Красный Ассасин": "Зомби Красный Ассасин",
        "Зелёный Ассасин": "Зомби Зелёный Ассасин",
        "Мутант Зелёный Ассасин": "Зомби Мутант Зелёный Ассасин",
        "Братья": "Заражённые Братья",
        "Каменный Паладин": "Зомби Каменный Паладин",
    }
    actual_enemy_name = zombie_name_map.get(enemy_name, enemy_name) if zombie_effects else enemy_name
    enemy = Enemy(actual_enemy_name, enemy_hp, enemy_hp, "story", enemy_damage)
    combat_enemies = [enemy]
    match = MatchState("Город", "Сюжет", 0, 0, 0, 0)
    if zombie_effects:
        match.zombie_mode = True
        match.zstory_act2 = True
        match.zstory_damage_multiplier = 1.5
        match.zombie_round = 0
        match.zombie_stock = {}
    match.players = players
    _load_account_consumables(match, players)
    match.current_enemies = combat_enemies
    match.shared_mana = 30
    round_no = 0
    print(f"\n========== БОЙ: {enemy_name} ==========")
    if knife_bonus:
        print(f"У Шкипера есть нож: базовые удары получают +{knife_bonus} урона.")

    def restore_converted_allies() -> None:
        for converted in [foe for foe in combat_enemies
                          if getattr(foe, "converted_player", None) is not None and not foe.alive]:
            ally = converted.converted_player
            ally.turned_zombie = False
            ally.infection = 0
            ally.hp = max(1, int(getattr(ally, "hp_before_turn", ally.hp)))
            ally.dead = False
            print(f"{ally.display_name()} возвращается в команду с {ally.hp} HP и 0% заражения!")

    while (not all_enemies_dead(combat_enemies) if zombie_effects else enemy.alive) and any(
            not ally.dead and not getattr(ally, "turned_zombie", False) for ally in players):
        round_no += 1
        if zombie_effects:
            match.zombie_round = round_no
        main_alive = sum(1 for foe in combat_enemies if foe.alive)
        print(f"\nРаунд {round_no}. Противников: {main_alive}. {player.display_name()}: {player.hp}/{player.max_hp} HP. Мана: {match.shared_mana}.")
        match.shared_mana += 10
        if knife_bonus:
            print("A — обычная атака с ножом; остальные клавиши — способности персонажа.")
        if not player.dead and not getattr(player, "turned_zombie", False):
            player_action(player, players, combat_enemies, match, manager, round_no, len(players) == 1,
                          allow_escape=False)
        if any(foe.alive for foe in combat_enemies):
            for ally in players:
                if ally is not player and getattr(ally, "zstory_levas_npc", False) and not ally.dead and not getattr(ally, "turned_zombie", False):
                    _zstory_levas_ai(ally, players, combat_enemies, match)
        if zombie_effects:
            restore_converted_allies()
            if all_enemies_dead(combat_enemies) or not any(
                    not ally.dead and not getattr(ally, "turned_zombie", False) for ally in players):
                break
            for foe in list(combat_enemies):
                if foe.alive:
                    enemy_attack(foe, players, match, round_no)
                    if not any(not ally.dead and not getattr(ally, "turned_zombie", False) for ally in players):
                        break
            restore_converted_allies()
        else:
            if not enemy.alive or not any(not ally.dead for ally in players):
                break
            target = choose_target(players)
            if target is None:
                break
            print(f"{enemy_name} бросается вперёд!")
            dealt = deal_damage_to_player(target, enemy_damage, match)
            print(f"{target.display_name()} получает {dealt} урона. Осталось {target.hp} HP.")

    for ally in players:
        ally.dead = ally.hp <= 0
    team_alive = any(not ally.dead and not getattr(ally, "turned_zombie", False) for ally in players)
    enemies_defeated = all_enemies_dead(combat_enemies) if zombie_effects else not enemy.alive
    return team_alive and enemies_defeated

def _zstory_noise_check(segment_name: str, window: float, attack_table: dict[int, list[str]],
                        return_noise: bool = False) -> Optional[str] | tuple[Optional[str], int]:
    """Три проверки на участке; при необходимости возвращает также уровень шума."""
    noise = 0
    print(f"\n--- {segment_name} ---")
    print("ВНИМАНИЕ: скоро стелс-проверка!")
    print("Подготовь раскладку и наведи палец на клавишу T.")
    print("Начало проверки через 3 секунды...")
    time.sleep(3.0)
    print(f"На участке три проверки. Нажимай T в течение {window:.1f} секунды.")
    for check_no in range(1, 4):
        print(f"Проверка {check_no}/3.")
        if not story_timed_key("Нажми T: ", "T", window):
            noise += 1
            print(f"Шорох! Уровень шума: {noise}.")
        else:
            print("Тихо. Шум не увеличился.")
        if check_no < 3:
            print("Перезарядка стелс-проверки: 1 секунда.")
            time.sleep(1.0)
    chance = {0: 0, 1: 30, 2: 50, 3: 80}[noise]
    print(f"Итоговый уровень шума: {noise}. Вероятность нападения: {chance}%.")
    if chance and random.randint(1, 100) <= chance:
        name = random.choice(attack_table[noise])
        print(f"Из укрытия появляется один заражённый: {name}!")
        return (name, noise) if return_noise else name
    print("Никто не нападает. Уровень шума сбрасывается до нуля.")
    return (None, noise) if return_noise else None

def _zstory_ambush(players: list[Player], manager: AccountManager, enemy_name: str) -> bool:
    # В сюжетном режиме встречается ровно один противник; инфекционные эффекты отключены.
    stats = {
        "Красный Ассасин": (35, 15),
        "Зелёный Ассасин": (30, 18),
        "Мутант Зелёный Ассасин": (45, 20),
        "Братья": (55, 12),
        "Каменный Паладин": (60, 15),
        "Зомби ТНТино": (35, 15),
        "Мутант Зомби ТНТино": (55, 25),
    }
    hp, damage = stats[enemy_name]
    print("Заражение и его эффекты в сюжетном режиме не применяются.")
    return _zstory_combat(players, manager, enemy_name, hp, damage)

def _zstory_final_boss(players: list[Player], manager: AccountManager) -> bool:
    player = players[0]
    print("\n========== НЕИЗВЕСТНОЕ СУЩЕСТВО — ФИНАЛЬНЫЙ БОЙ ==========")
    story_print("Существо стоит на лестнице этажом выше.|Мирон и Шкипер решают идти напролом.")
    for hit_damage in (10, 15, 15):
        player.hp = max(0, player.hp - hit_damage)
        print(f"Удар существа: −{hit_damage} HP. Осталось {player.hp} HP.")
    if player.hp <= 0:
        player.dead = True
        return False
    story_print("Мирон превращает руку в клинок и заставляет существо отпустить Шкипера.|Начинается схватка.")

    # Фаза 1: три успешных уклонения после обязательного призыва Мирона.
    successes = 0
    while successes < 3:
        if ask_menu("Позвать Мирона на помощь? Д/Н: ", {"Д", "Н"}) == "Н":
            print("Без помощи Мирона уклониться не получается.")
            player.hp = max(1, player.hp - 10)
            print(f"Шкипер получает 10 урона. Осталось {player.hp} HP.")
            continue
        print("Мирон готов помочь. Следи за атакой!")
        if story_timed_key("Нажми T, чтобы уклониться: ", "T", 1.0):
            successes += 1
            print(f"Успешное уклонение: {successes}/3.")
        else:
            player.hp = max(1, player.hp - 15)
            print(f"Не успел! −15 HP. Осталось {player.hp} HP. Прогресс уклонений не сброшен.")

    # Фаза 2: наносим минимум 200 урона стандартными способностями выбранного персонажа.
    print("\nФАЗА 2: нанеси существу не менее 200 урона.")
    boss = Enemy("Неизвестное существо", 100000, 100000, "story", 0, boss=True)
    match = MatchState("Город", "Сюжетный босс", 0, 0, 0, 0)
    match.players = players
    _load_account_consumables(match, players)
    match.current_enemies = [boss]
    match.shared_mana = 50
    damage_total = 0
    while damage_total < 200 and player.hp > 0:
        before = boss.hp
        match.shared_mana += 10
        print(f"Нанесено {damage_total}/200. Твоё здоровье: {player.hp}/{player.max_hp}. Мана: {match.shared_mana}.")
        player_action(player, players, [boss], match, manager, 1, True, allow_escape=False)
        damage_total += max(0, before - boss.hp)
        if damage_total < 200:
            print("Существо отвечает ударом!")
            deal_damage_to_player(player, 8, match)
    if player.hp <= 0:
        player.hp = 1
        player.dead = False
    print("Существо готовит крайне сильную атаку!")
    player.hp = 1
    print("Шкипер остаётся с 1 HP.")

    # Фаза 3: вмешательство Мирона.
    print("Мирон бросается вперёд, превращает руку в клинок и наносит 33 урона.")
    damage_total += 33
    print(f"Суммарный урон по существу: {damage_total}.")

    # Фаза 4: последняя атака, реакция игрока.
    print("Существо делает последний выпад!")
    if not story_timed_key("Нажми T, чтобы среагировать: ", "T", 0.8):
        print("Мирон успевает прикрыть Шкипера в последний момент.")
    story_print("Существо кричит от боли и рассыпается.|Босс повержен.")
    return True

def _run_zombie_story_act_one_impl(players: list[Player], manager: AccountManager,
                                   replaying: bool = False) -> None:
    """Внутренняя реализация зомби-сюжетки; состояние аптечек задаёт обёртка."""
    if not players:
        return
    player = players[0]
    for p in players:
        p.hp = p.max_hp
        p.dead = False
        p.bleed_next = 0
        p.burn_next = 0
        p.mana_shield = 0

    story_print("========== ЗОМБИ — СЮЖЕТ: АКТ 1 ==========")
    story_print("Шкипер просыпается. Дома никого нет.|За окном раздаётся взрыв. На улице почти пусто, вдали виден огонь.")
    story_print("Шкипер берёт телефон, чтобы проверить сообщения, но экран не загорается. Телефон разряжен.")
    phone_charged = ask_menu("Поставить телефон на зарядку? Д — да, Н — нет: ", {"Д", "Н"}) == "Д"
    if phone_charged:
        story_print("Телефон подключён к зарядке. Шкипер включает телевизор.")
    else:
        story_print("Шкипер оставляет телефон выключенным и включает телевизор.")

    story_print("По телевизору выступает мэр Гамбургер. Он объявляет чрезвычайную ситуацию.|По улицам движутся существа около двух метров ростом, с вытянутыми конечностями и искажёнными пропорциями.|Они стремительно бросаются на людей и заражают их. Причина и слабость неизвестны.|Существа повторяют только одну фразу: «lock in». Шкипер продолжает смотреть новости.")
    story_print("Из подъезда доносится крик.")
    if ask_menu("Проверить, что происходит? Д — да, Н — нет: ", {"Д", "Н"}) == "Д":
        story_print("Шкипер подходит к двери. Снаружи слышится тихое: «lock in».")
        exit_choice = ask_menu("1 — выйти без оружия | 2 — взять нож и выйти | 3 — взять нож и вернуться к телевизору: ", {"1", "2", "3"})
    else:
        exit_choice = "4"
        story_print("Шкипер остаётся у телевизора. Крик в подъезде постепенно стихает.")
    has_knife = exit_choice in {"2", "3"}
    if exit_choice == "1":
        story_print("Шкипер открывает дверь, не взяв ничего для защиты.")
    elif exit_choice == "2":
        story_print("Шкипер берёт кухонный нож и выходит.")
    else:
        story_print("Шкипер берёт кухонный нож и возвращается к телевизору.")
        story_print("Передача заканчивается. На экране начинается «Лебединое озеро».|Изображение на секунду замирает.")
        while ask_menu("Остаться смотреть или выйти? 1 — остаться, 2 — выйти: ", {"1", "2"}) == "1":
            story_print("Шкипер продолжает смотреть на экран. Ничего не происходит.")
        story_print("Шкипер выходит из квартиры.")

    story_print("На площадке Шкипер замечает двух маленьких заражённых детей. Они приближаются.")
    # Два противника: общий боевой слот сохраняет возможность использовать весь набор персонажа.
    child_hp = [20, 20]
    print("\n========== ДВА ЗАРАЖЁННЫХ РЕБЁНКА ==========")
    while any(hp > 0 for hp in child_hp):
        print(f"Шкипер: {player.hp}/{player.max_hp} HP. Дети: {child_hp}.")
        print("\nДЕЙСТВИЯ — выбери одну отдельную клавишу:")
        print("[1] Ударить — нанести обычный удар выбранному ребёнку.")
        print("[2] Обнять — попытаться приблизиться по-доброму.")
        print("[3] Успокоить — попробовать остановить ребёнка словами.")
        print("[4] Пнуть — атаковать ногой, нанося немного больше урона.")
        action = ask_menu("Твой выбор [1–4]: ", {"1", "2", "3", "4"})
        living = [i for i, hp in enumerate(child_hp) if hp > 0]
        if action == "2":
            print("Шкипер пытается обнять ребёнка. Тот отстраняется и продолжает приближаться.")
        elif action == "3":
            idx = living[0]
            story_print("Шкипер осторожно говорит с ребёнком.|Тот тихо произносит: «это.. ж   прос..то сон...» и засыпает.")
            child_hp[idx] = 0
            if ask_menu("Добить заражённого или оставить? Д — добить, Н — оставить: ", {"Д", "Н"}) == "Д":
                print("Шкипер завершает схватку.")
            else:
                print("Шкипер оставляет его лежать.")
        else:
            idx = safe_int(ask("Кого атаковать? Введи 1 или 2: "), 1, 2)
            if idx is None or child_hp[idx-1] <= 0:
                print("Цель недоступна или уже не может быть выбрана.")
                continue
            dmg = 10 + (5 if has_knife else 0)
            if action == "4":
                dmg += 2
            child_hp[idx-1] = max(0, child_hp[idx-1] - dmg)
            print(f"Шкипер наносит {dmg} урона. Осталось у цели: {child_hp[idx-1]} HP.")
        if any(hp > 0 for hp in child_hp):
            player.hp = max(1, player.hp - 4 * sum(1 for hp in child_hp if hp > 0))
            print(f"Дети бросаются вперёд. Шкипер теряет здоровье: {player.hp}/{player.max_hp} HP.")
    story_print("Шкипер замечает признаки заражения после контакта.|Это первая стадия: она пока не влияет на состояние, а иммунитет должен справиться.")

    story_print("Еды дома надолго не хватит. Шкипер решает сходить в магазин за запасами.")
    if ask_menu("У порога приоткрыт шкафчик. Заглянуть? Д — да, Н — нет: ", {"Д", "Н"}) == "Д":
        story_print("В шкафчике лежит маленькая аптечка.")
        _zstory_use_found_heal(player, 20, "Маленькая аптечка")
    else:
        story_print("Шкипер проходит мимо шкафчика.")

    way = ask_menu("Спуститься на лифте или по лестнице? 1 — лифт, 2 — лестница: ", {"1", "2"})
    print("Шкипер выходит из подъезда.")
    pace = ask_menu("Как двигаться? 1 — медленно и тихо, 2 — быстро пробежать: ", {"1", "2"})
    if pace == "2":
        print("Шкипер пробегает двор. В этот раз пронесло.")
    else:
        print("Шкипер осторожно пересекает двор.")

    noise_table = {
        1: ["Красный Ассасин", "Зелёный Ассасин"],
        2: ["Красный Ассасин", "Зелёный Ассасин", "Мутант Зелёный Ассасин", "Братья"],
        3: ["Красный Ассасин", "Зелёный Ассасин", "Мутант Зелёный Ассасин", "Братья", "Каменный Паладин"],
    }
    # Пять отдельных проверок. Каждый промах даёт один шорох; сброс после каждого участка.
    segments = [("Двор жилого дома", 1.2), ("Улица по пути к Магниту", 1.0),
                ("Вход в Магнит", 0.8)]
    for name, window in segments:
        ambush_name = _zstory_noise_check(name, window, noise_table)
        if ambush_name:
            if not _zstory_ambush(players, manager, ambush_name):
                if story_game_over(players):
                    return run_zombie_story_act_one(players, manager, replaying)
                return

    story_print("Шкипер заходит в Магнит. Внутри очень тихо.|Кассы самообслуживания испачканы кровью.")
    print("Шкипер берёт 13 пачек доширака. В отделе воды осталось две бутылки по литру.")
    print("Чайника и пауэрбанка найти не удалось.")
    if ask_menu("Осмотреть отдел бытовой химии? Д — да, Н — нет: ", {"Д", "Н"}) == "Д":
        story_print("За коробками обнаруживается большая аптечка.")
        _zstory_use_found_heal(player, 40, "Большая аптечка")
    ambush_name = _zstory_noise_check("Выход из Магнита", 0.8, noise_table)
    if ambush_name:
        if not _zstory_ambush(players, manager, ambush_name):
            if story_game_over(players):
                return run_zombie_story_act_one(players, manager, replaying)
            return

    story_print("На выходе Шкипер слышит: «LOCK IN».|Можно попытаться убежать или остаться на месте.")
    if ask_menu("1 — бежать | 2 — остаться: ", {"1", "2"}) == "2":
        for count in range(10, 6, -1):
            print(count)
            time.sleep(0.15)
        print("Звук становится громче, затем резко стихает. Шкиперу становится плохо, и он теряет сознание.")
        if story_game_over(players):
            return run_zombie_story_act_one(players, manager, replaying)
        return
    print("Шкипер бросается бежать. Одна пачка доширака падает на землю.")
    story_print("У выхода он встречает Мирончега.|— Ты тоже не понимаешь, что здесь происходит? — спрашивает Мирон.")
    story_print("Шкипер забирает оставшиеся продукты и воду. Они вместе направляются домой.")

    # Обратный путь: подъездная проверка + маршрутная сцена с лифтом/лестницей.
    ambush_name = _zstory_noise_check("Подъезд при возвращении", 1.2, noise_table)
    if ambush_name:
        if not _zstory_ambush(players, manager, ambush_name):
            if story_game_over(players):
                return run_zombie_story_act_one(players, manager, replaying)
            return
    story_print("В подъезде заражённые бьются головами в дверь и пытаются разбить окно.|Через улицу уже не пройти. Нужно подняться на второй этаж на лифте, а дальше идти по лестнице.")
    story_print("На верхних этажах слышны странные звуки. Шкипер и Мирон замирают и ждут.")
    story_print("Мирон спрашивает, есть ли у Шкипера телефон.|Шкипер вспоминает, что оставил его дома на зарядке — или выключенным, если не заряжал с утра.")
    story_print("Над ними раздаётся сломанный мужской голос. Существо спокойно произносит непонятные слова со скрежетом.|Оно всё это время пряталось этажом выше.")
    if not _zstory_final_boss(players, manager):
        if story_game_over(players):
            return run_zombie_story_act_one(players, manager, replaying)
        return

    if ask_menu("Продолжить к квартире или выйти на балкон? 1 — квартира, 2 — балкон: ", {"1", "2"}) == "2":
        story_print("Шкипер выходит на балкон, но вскоре возвращается внутрь.")
    story_print("Перед квартирой лежат тела заражённых детей. Мирон тихо хихикает над ними.|Шкипер заходит домой.")
    if ask_menu("Пройти мимо телевизора или посмотреть? 1 — пройти, 2 — посмотреть: ", {"1", "2"}) == "2":
        story_print("В новостях сообщают, что вода из-под крана была заражена. Именно поэтому инфекция распространилась так быстро.")
    story_print("Мирон напоминает про телефон. Шкипер проверяет заряд: 8%.")
    if not phone_charged:
        while True:
            choice = ask_menu("Мирон просит поставить телефон на зарядку. Согласиться? Д — да, Н — нет: ", {"Д", "Н"})
            if choice == "Д":
                story_print("Шкипер подключает телефон. Мирон заметно успокаивается.")
                break
            print("Мирон терпеливо повторяет просьбу. Без зарядки продолжить сюжет нельзя.")
    else:
        story_print("Телефон уже заряжается.")

    contact = ask_menu("Кому позвонить? 1 — Леве | 2 — Стасу | 3 — Мирону: ", {"1", "2", "3"})
    if contact == "1":
        story_print("Шкипер звонит Леве. Вызов долго идёт, но ответа нет.|Мирон предлагает попробовать другой контакт.")
        contact = ask_menu("Позвонить ещё раз? 1 — Стасу | 2 — Мирону: ", {"1", "2"})
        contact = "2" if contact == "1" else "3"
    elif contact == "2":
        story_print("Шкипер звонит Стасу. Вызов долго идёт, но ответа нет.|Мирон предлагает попробовать другой контакт.")
        contact = ask_menu("Позвонить ещё раз? 1 — Леве | 2 — Мирону: ", {"1", "2"})
        contact = "1" if contact == "1" else "3"
    if contact in {"1", "2"}:
        story_print("Другой контакт тоже не отвечает.|Мирон советует позвонить ему.")

    story_print("Шкипер набирает Мирона. Из динамика раздаётся: «Да, Игорь?»|Шкипер оборачивается: настоящий Мирон всё ещё стоит рядом.")
    story_print("Поддельный Мирон резко нападает на Шкипера и забирает телефон.|— Спасибо за телефон, он мне очччегь пригадтся, хахахвхахаpdpdlxpd!")
    print("Поддельный Мирон выбрасывает Шкипера из окна.")
    story_print("Шкипер падает и понимает, что это был не настоящий Мирон.|Его последние мысли обрываются. Шкипер погибает.")
    if not replaying:
        _award_zombie_act_one(players, manager)
        print("========== ЗОМБИ — АКТ 1 ПРОЙДЕН ==========")
    else:
        print("Повторное прохождение завершено. Прогресс и награда не изменились.")

def run_zombie_story_act_one(players: list[Player], manager: AccountManager,
                             replaying: bool = False) -> None:
    """Запускает Акт 1 с временным инвентарём аптечек."""
    global _ZSTORY_SESSION, _ZSTORY_ACT2_LEVAS
    if not players:
        return
    owns_session = _ZSTORY_SESSION is None
    if owns_session:
        _ZSTORY_SESSION = {"player": players[0], "medkits": []}
    else:
        # При рестарте акта после поражения сохраняем найденные аптечки.
        _ZSTORY_SESSION["player"] = players[0]
    try:
        _run_zombie_story_act_one_impl(players, manager, replaying)
    finally:
        if owns_session:
            _ZSTORY_SESSION = None

# ---------------------- ЗОМБИ — СЮЖЕТНЫЙ АКТ 2 ----------------------
_ZSTORY_ACT2 = None
_ZSTORY_ACT2_LEVAS = None
_ZSTORY_ACT2_SESSION = None

ZSTORY_ACT2_WAVE_TITLES = [
    "Первая волна", "Взрывная волна", "Живая стена", "Мутация",
    "Мини-босс: Чумной обстрел", "Мясной штурм", "Тени инфекции",
    "Охота Нуара — второй босс", "Цепная реакция", "Финал: Судный день",
]

ZSTORY_ACT2_WAVES = [
    ["Зомби Зелёный Ассасин", "Зомби Зелёный Ассасин", "Зомби Красный Ассасин"],
    ["Зомби ТНТино", "Зомби ТНТино", "Зомби Зелёный Ассасин"],
    ["Зомби Каменный Паладин", "Зомби Злой Комп", "Зомби Красный Ассасин"],
    ["Зомби Мутант Зелёный Ассасин", "Заражённые Братья"],
    ["Зомби Ракетчик", "Зомби ТНТино", "Зомби Злой Комп"],
    ["Зомби Каменный Паладин", "Зомби Каменный Паладин", "Мутант Зомби ТНТино"],
    ["Зомби Братья", "Зомби Мутант Зелёный Ассасин", "Зомби Красный Ассасин", "Зомби Красный Ассасин", "Мутант Зомби ТНТино"],
    ["Зомби Нуар", "Зомби Злой Комп", "Мутант Зомби ТНТино"],
    ["Мутант Зомби ТНТино", "Мутант Зомби ТНТино", "Зомби Братья", "Зомби Злой Комп"],
    ["Зомби Нуар", "Зомби Ракетчик", "Мутант Зомби ТНТино"],
]


def _zstory_levas_ai(levas: Player, team: list[Player], enemies: list[Enemy], match: MatchState) -> None:
    """Автономный ход Леваса по приоритетам SmartBot; предметы лечения не использует."""
    foes = [e for e in enemies if e.alive]
    if not foes or levas.dead:
        return
    mana = match.shared_mana
    hp_pct = levas.hp / max(1, levas.max_hp)
    weakest = min((p for p in team if not p.dead and not getattr(p, "turned_zombie", False)),
                  key=lambda p: p.hp / max(1, p.max_hp), default=levas)
    boss = any(e.boss for e in foes)
    multiplier = int(getattr(match, "zstory_levas_damage_multiplier", 1))

    # C: лечение самого Леваса — только при заметной потере здоровья и достаточной мане.
    if hp_pct <= 0.60 and mana >= (35 if levas.armor >= 5 else 40):
        cost = 35 if levas.armor >= 4 else 40
        if spend_mana(match, cost):
            amount = 35 if levas.last_injured else 30
            healed = levas.heal(amount)
            print(f"Левас использует «Второе дыхание» и восстанавливает {healed} HP.")
            return

    # D: ульта танка против босса; броня 5 дополнительно заряжает реактор.
    if levas.armor >= 1 and not levas.levass_ultimate_used and boss:
        levas.levass_ultimate_used = True
        levas.invulnerable_rounds = 2
        print("Левас активирует ульту танка: неуязвимость на две фазы врагов.")
        if levas.armor >= 5:
            target = max(foes, key=lambda e: (e.boss, e.hp))
            damage_enemy(target, _generic_damage_bonus(levas, 25 * multiplier), levas, match)
            print("Реактор Чокобоя выпускает усиленный заряд!")
        return

    # A: прикрытие союзника полезно, поскольку в сюжетном бою Левас не один.
    if weakest is not levas and weakest.hp <= weakest.max_hp * 0.75 and mana >= 20:
        if spend_mana(match, 20):
            weakest.mana_shield += 25 if levas.armor >= 1 else 20
            print(f"Левас прикрывает {weakest.display_name()} щитом.")
            return

    # B: массовый урон, если на поле хотя бы два противника.
    if len(foes) >= 2 and mana >= (10 if levas.armor >= 3 else 15):
        cost = 10 if levas.armor >= 3 else 15
        if spend_mana(match, cost):
            for foe in foes:
                damage_enemy(foe, _generic_damage_bonus(levas, 10 * multiplier), levas, match)
            levas.taunt_active = True
            match.taunt_player = levas
            print("Левас провоцирует заражённых и принимает их внимание на себя.")
            return

    # C: второй порог лечения из SmartBot — не даёт тратить ману на мелкие царапины.
    if hp_pct <= 0.75 and mana >= 40:
        cost = 35 if levas.armor >= 4 else 40
        if spend_mana(match, cost):
            amount = 35 if levas.last_injured else 30
            healed = levas.heal(amount)
            print(f"Левас использует «Второе дыхание» и восстанавливает {healed} HP.")
            return

    # E: обычная атака — базовый выбор, когда способности не дают явного преимущества.
    def target_score(enemy: Enemy) -> float:
        threat = (35 if enemy.boss else 15 if enemy.name in {"Зомби Красный Ассасин", "Зомби Ракетчик"} else 8)
        finish = 18 if enemy.hp <= 20 else (10 if enemy.hp <= 35 else 0)
        frozen = 5 if enemy.frozen else 0
        return threat + finish - frozen
    target = max(foes, key=target_score)
    damage_enemy(target, _generic_damage_bonus(levas, 15 * multiplier), levas, match)
    print(f"Левас атакует {target.name}.")


def _zstory_act2_make_levas(owner: Player) -> Player:
    """Левас — отдельный боевой NPC; его имя в механиках персонажа — Чокобой."""
    levas = Player(
        account_name="Левас", account=owner.account, character="Чокобой", armor=0,
        max_hp=100, hp=100, injured_max=4,
    )
    levas.zstory_levas_npc = True
    levas.suppress_favorite_title = True
    levas.copesips = 0
    return levas


def _zstory_act2_armor_menu(player: Player, levas: Player, state: dict[str, Any]) -> None:
    """Клавиша А открывает прокачку игрового Стасяна и Леваса/Чокобоя."""
    print("\n========== АРМОР — ЗОМБИ-АКТ 2 ==========")
    print(f"Копесипы команды: {state['copesips']}")
    print(f"1. Игровой персонаж ({player.display_name()}): армор {player.armor}/{ARMOR_MAX_LEVELS.get(player.character, 0)}")
    print(f"2. Левас/Чокобой: армор {levas.armor}/5")
    print("0. Назад")
    choice = ask_menu("Кого улучшить? ", {"0", "1", "2"})
    if choice == "0":
        return
    target = player if choice == "1" else levas
    maximum = ARMOR_MAX_LEVELS.get(target.character, 0)
    next_level = target.armor + 1
    cost = ARMOR_COSTS.get(next_level)
    if not maximum or target.armor >= maximum or cost is None:
        print("Достигнут максимальный уровень или улучшение недоступно.")
        return
    if state["copesips"] < cost:
        print(f"Не хватает копесипов: нужно {cost}, есть {state['copesips']}.")
        return
    if ask_menu(f"Прокачать армор до {next_level} уровня за {cost} копесипов? Д/Н: ", {"Д", "Н"}) == "Н":
        return
    state["copesips"] -= cost
    target.armor = next_level
    if target.character == "Чокобой" and next_level == 1:
        target.max_hp += 10
        target.hp += 10
    print(f"Армор повышен до {target.armor}. Осталось копесипов: {state['copesips']}.")


def _zstory_act2_earn(state: dict[str, Any], amount: int, reason: str) -> None:
    state["copesips"] += amount
    print(f"{reason}: +{amount} копесипов. Всего: {state['copesips']}.")


def _zstory_act2_ambush(players: list[Player], manager: AccountManager, enemy_name: str) -> bool:
    """Засада Акта 2: базовые параметры зомби увеличены в 1,5 раза."""
    base = {
        "Красный Ассасин": (35, 15),
        "Зелёный Ассасин": (30, 18),
        "Мутант Зелёный Ассасин": (45, 20),
        "Братья": (55, 12),
        "Каменный Паладин": (60, 15),
        "Зомби ТНТино": (35, 15),
        "Мутант Зомби ТНТино": (55, 25),
    }
    hp, damage = base[enemy_name]
    hp, damage = math.ceil(hp * 1.5), math.ceil(damage * 1.5)
    print("Параметры противника Акта 2 усилены ×1,5.")
    team = list(players)
    if _ZSTORY_ACT2_LEVAS is not None:
        team.append(_ZSTORY_ACT2_LEVAS)
    return _zstory_combat(team, manager, enemy_name, hp, damage, zombie_effects=True)


def _zstory_act2_stealth(players: list[Player], manager: AccountManager, name: str,
                         window: float, state: dict[str, Any]) -> bool:
    # Каждый стелс-участок запускается только по отдельному подтверждению.
    # Это не даёт следующей QTE начаться, пока игрок читает сюжетный текст.
    print("\n========== СЮЖЕТНАЯ ПАУЗА ==========")
    print(f"Следующий игровой участок: «{name}».")
    print("Когда закончишь читать сюжет и будешь готов проходить участок, нажми Enter.")
    pause()
    table = {
        1: ["Красный Ассасин", "Зелёный Ассасин"],
        2: ["Красный Ассасин", "Зелёный Ассасин", "Мутант Зелёный Ассасин", "Братья", "Зомби ТНТино"],
        3: ["Красный Ассасин", "Зелёный Ассасин", "Мутант Зелёный Ассасин", "Братья", "Каменный Паладин", "Мутант Зомби ТНТино"],
    }
    enemy, noise = _zstory_noise_check(name, window, table, return_noise=True)
    _zstory_act2_earn(state, 50, "За завершение стелс-участка")
    if enemy is None:
        return True
    if not _zstory_act2_ambush(players, manager, enemy):
        return False
    # Награда определяется уровнем шума, а не тем, в каких таблицах
    # встречается имя врага: таблицы уровней вложены друг в друга.
    reward = {1: 25, 2: 50, 3: 100}[noise]
    _zstory_act2_earn(state, reward, f"За победу над {enemy} (уровень шума {noise})")
    return True


def _zstory_act2_qte(prompt: str, window: float = 1.0) -> bool:
    return story_timed_key(prompt + " Нажми T: ", "T", window)


def _zstory_act2_final_battle(players: list[Player], manager: AccountManager,
                              levas: Player, state: dict[str, Any]) -> bool:
    """Волны финала, поражение возвращает к побегу от Мимика."""
    wave_number = 1
    extension = 0
    survived = 0
    while True:
        if wave_number <= 10:
            enemies = list(ZSTORY_ACT2_WAVES[wave_number - 1])
            stage = 0
        else:
            # После десятой: волны 1+2, затем 1+2+3 и так далее.
            extension = wave_number - 9
            stage = extension - 1
            enemies = []
            for idx in range(extension):
                enemies.extend(ZSTORY_ACT2_WAVES[idx % 10])
        multiplier = 1.5 * (1.5 ** stage)
        match = MatchState("Город", "Зомби — Сюжет: Акт 2", 0, 0, 0, 0)
        match.players = players + [levas]
        _load_account_consumables(match, players)
        match.zombie_mode = True
        match.zstory_act2 = True
        match.zstory_hp_multiplier = multiplier
        match.zstory_damage_multiplier = multiplier
        match.zstory_levas_damage_multiplier = 3
        match.shared_mana = 30
        match.zombie_stock = {}
        levas.zstory_chokoboy_transformed = True
        if state.get("macguffin", False) and not state.get("macguffin_used", False):
            add_temp_item(match, "МакГаффин")
        wave_title = ZSTORY_ACT2_WAVE_TITLES[wave_number - 1] if wave_number <= 10 else f"Бесконечная серия {extension}"
        print(f"\n========== ВОЛНА {wave_number}: {wave_title} ==========")
        print("Противники: " + ", ".join(enemies))
        if not run_battle(players + [levas], enemies, match, manager,
                          ambush=False, boss_battle=any("Нуар" in x or "Ракетчик" in x for x in enemies)):
            print("Команда проиграла. Возвращаемся к моменту побега от Мимика.")
            # Израсходованные предметы не восстанавливаются; армор и найденное остаются.
            if state.get("macguffin", False) and not any(item.get("name") == "МакГаффин" for item in match.temp_inventory):
                state["macguffin_used"] = True
            state["copesips"] = 0
            for member in players + [levas]:
                member.hp = member.max_hp
                member.dead = False
                member.mana_shield = 0
                member.turned_zombie = False
                # Оставляем накопленное заражение, но не допускаем старт с уже
                # обращённым статусом: повторный бой должен быть играбельным.
                member.infection = min(99, max(0, int(getattr(member, "infection", 0))))
                member.bleed_next = 0
                member.burn_next = 0
                member.zombie_bleed_infection_next = 0
                member.zombie_marked_round = -1
                member.invulnerable_rounds = 0
                member.skip_next_turn = False
                member.taunt_active = False
                member.zombie_turned = False
            wave_number = 1
            extension = 0
            survived = 0
            continue
        survived += 1
        if state.get("macguffin", False) and any(item.get("name") == "МакГаффин" for item in match.temp_inventory):
            state["macguffin_used"] = False
        elif state.get("macguffin", False):
            state["macguffin_used"] = True
        for member in players + [levas]:
            if not member.dead:
                member.infection = max(0, member.infection - 15)
        # Концовка: игровой Стасян на последней травме после минимум пяти пережитых волн.
        playable_stasyan = next((p for p in players if p.character == "Стасян"), None)
        if (survived >= 5 and playable_stasyan is not None and playable_stasyan.last_injured
                and "Мутант Зомби ТНТино" in enemies):
            print("Чокобой хватает Мутант Зомби ТНТино и швыряет его высоко в небо!")
            print("Левас/Чокобой падает без сил и засыпает.")
            story_print("Вдалеке появляется вертолёт.|Стасян держит спящего Леваса на руках.|— Вы поплатитесь за Шкипера.|Стасян тоже засыпает. Вертолёт уносит их в неизвестном направлении.")
            return True
        print(f"Между волнами: копесипы {state['copesips']}.")
        if ask_menu("А — прокачать армор | Н — продолжить: ", {"А", "Н"}) == "А":
            _zstory_act2_armor_menu(players[0], levas, state)
        wave_number += 1
        if wave_number == 11:
            print("Первые десять волн завершены. Начинается бесконечное продолжение!")


def _run_zombie_story_act_two_impl(players: list[Player], manager: AccountManager,
                                   replaying: bool = False) -> bool:
    if not players:
        return False
    player = players[0]
    global _ZSTORY_ACT2_LEVAS
    levas = _zstory_act2_make_levas(player)
    _ZSTORY_ACT2_LEVAS = levas
    state: dict[str, Any] = {"copesips": 0, "medkits": [], "mira_branch": False,
                             "macguffin": False, "macguffin_used": False,
                             "checkpoint_mimic_escape": False}
    global _ZSTORY_ACT2_SESSION
    _ZSTORY_ACT2_SESSION = {"player": player, "levas": levas, "state": state, "in_armor_menu": False}
    print("\n[ПОДСКАЗКА] В любой момент обычного сюжетного выбора нажми «А», чтобы открыть прокачку армора.")
    player.hp = player.max_hp
    player.dead = False
    levas.hp = levas.max_hp
    story_print("========== ЗОМБИ-ИСТОРИЯ — АКТ 2 ==========")
    story_print("Стасян, Левас и Мира заперлись в забаррикадированной театральной студии «Алсо».|Стасян и Левас не помнят, как оказались здесь. Они не спали двое суток и по очереди охраняли дверь. Мира всё это время спала.|Стасян молча перечитывает последнее сообщение Шкипера. Еды и воды почти не осталось.")
    story_print("Левас предлагает сходить за припасами. Миру оставляют в запертой комнате.")
    pace = ask_menu("Как добираться до магазина? 1 — бегом, короткий и сложный путь | 2 — осторожно, длинный и более простой путь: ", {"1", "2"})
    if pace == "1":
        window = 0.45
        segments = [
            ("Двор по пути к Дороничам", window),
            ("Улица до магазина", window),
            ("Вход в магазин", window),
        ]
        print("Вы выбрали бег: 3 стелс-участка, по 3 проверки на каждом; окно реакции — 0,45 секунды.")
    else:
        window = 1.25
        segments = [
            ("Двор по пути к Дороничам", window),
            ("Переулок", window),
            ("Улица до магазина", window),
            ("Вход в магазин", window),
            ("Обход заражённых", window),
        ]
        print("Вы выбрали осторожный путь: 5 стелс-участков, по 3 проверки на каждом; окно реакции — 1,25 секунды.")
    for name, timing in segments:
        if not _zstory_act2_stealth(players, manager, name, timing, state):
            if story_game_over(players):
                return _run_zombie_story_act_two_impl(players, manager, replaying)
            return False
    story_print("В магазине Дороничи удаётся найти консервы и воду. Стасян и Левас набивают рюкзаки.")
    print("Сбор припасов завершён. Сюжетная сцена магазина окончена.")
    story_print("На обратном пути заражённые перекрывают дорогу.")
    if not _zstory_act2_stealth(players, manager, "Обратный путь от магазина", window, state):
        if story_game_over(players):
            return _run_zombie_story_act_two_impl(players, manager, replaying)
        return False
    story_print("Телефон Стасяна вибрирует. Сообщение от Шкипера пришло всего за три секунды и написано подозрительно грамотно:")
    print("«Я жив. Ранен, зажат в подвале магнита на 2-м этаже. Мирон со мной. Идите быстрее, припасы у нас.»")
    print("Левас подозревает подделку: Шкипер обычно так быстро не пишет и постоянно допускает ошибки.")
    choice = ask_menu("1 — вернуться к Мире, проверить её и оставить еду | 2 — сразу идти к Магниту: ", {"1", "2"})
    if choice == "1":
        state["mira_branch"] = True
        story_print("Вы возвращаетесь в Алсо, ждёте около десяти минут, оставляете еду и открываете комнату.|Мира уже не спит. Она дрожит, её взгляд мутный, а на полу лежит вскрытая упаковка еды.")
        story_print("Оставленная еда оказалась заражённой. Другие выжившие специально оставили её на виду, спрятав чистые продукты для себя.")
        print("Мира заражена: 40 HP, атака 10 урона за ход.")
        if not _zstory_combat(players + [levas], manager, "Заражённая Мира", 40, 10):
            if story_game_over(players):
                return _run_zombie_story_act_two_impl(players, manager, replaying)
            return False
        _zstory_act2_earn(state, 20, "Награда за спасение припасов и возвращение к Мире")
        story_print("Левас предлагает связать Миру и поискать способ остановить заражение.|Стасян считает, что она продолжит мутировать и станет опасной.")
        decision = ask_menu("Стасян должен прекратить мучения Миры? Д — да | Н — нет: ", {"Д", "Н"})
        if decision == "Н":
            print("Стасян мнётся и отводит взгляд. Но в итоге всё равно делает это сам, чтобы Левасу не пришлось убивать сестру.")
        else:
            print("Стасян сам берёт это на себя, чтобы Левасу не пришлось убивать сестру.")
        story_print("На полу разлита вода и разбросана еда. Припасы заражены и больше не пригодятся.")
    else:
        story_print("Стасян и Левас оставляют еду у двери и уходят к Магниту.")

    # Побочные медпункты: каждый охраняется случайным заражённым соответствующего уровня.
    if ask_menu("В жилом квартале видна старая медкомната. Осмотреть? Д/Н: ", {"Д", "Н"}) == "Д":
        first_guard = random.choice(["Красный Ассасин", "Зелёный Ассасин"])
        print(f"В медпункте кто-то шевелится: {first_guard} охраняет шкаф с припасами!")
        if not _zstory_act2_ambush(players, manager, first_guard):
            if story_game_over(players):
                return _run_zombie_story_act_two_impl(players, manager, replaying)
            return False
        _zstory_use_found_heal(player, 50, "Малая аптечка")
    if ask_menu("За шкафом обнаруживается люк в подземный туннель. Спуститься? Д/Н: ", {"Д", "Н"}) == "Д":
        if not _zstory_act2_stealth(players, manager, "Туннель под жилым кварталом", 0.9, state):
            if story_game_over(players):
                return _run_zombie_story_act_two_impl(players, manager, replaying)
            return False
        tunnel_guard = random.choice(["Зомби ТНТино", "Зелёный Ассасин"])
        print(f"В лабораторном отсеке обнаружен заражённый охранник: {tunnel_guard}.")
        if not _zstory_act2_ambush(players, manager, tunnel_guard):
            if story_game_over(players):
                return _run_zombie_story_act_two_impl(players, manager, replaying)
            return False
        _zstory_act2_earn(state, 100, "За зачистку лабораторного отсека и найденные припасы")
        story_print("В лаборатории удаётся найти чистые запасы воды и еды. Никакого лекарства от заражения здесь нет.|После лаборатории герои выходят уже на полпути к Магниту. Обратной дороги к Алсо больше нет.")
    if ask_menu("Осмотреть вторую медточку ближе к Магниту? Д/Н: ", {"Д", "Н"}) == "Д":
        second_guard = random.choice(["Зомби ТНТино", "Зелёный Ассасин"])
        print(f"В глубине медпункта прячется заражённый: {second_guard}!")
        if not _zstory_act2_ambush(players, manager, second_guard):
            if story_game_over(players):
                return _run_zombie_story_act_two_impl(players, manager, replaying)
            return False
        _zstory_use_found_heal(player, 80, "Большая аптечка")
    if ask_menu("На двери заброшенного хранилища табличка «ХРАНИЛИЩЕ». Попробовать открыть? Д/Н: ", {"Д", "Н"}) == "Д":
        story_print("Внутри запертый контейнер. Рядом обнаруживается зашифрованная записка и таблица-ключ.|В записке указан код 5832. На таблице написано: каждая цифра сдвинута на одну вперёд; чтобы получить исходный код, сдвинь каждую цифру на одну назад.")
        if ask_menu("Расшифровать код и ввести его на панели? Д/Н: ", {"Д", "Н"}) == "Д":
            code = ask("Введите расшифрованный четырёхзначный код: ")
            if code == "4721":
                print("Код принят. Контейнер открывается.")
                state["macguffin"] = True
                print("Получен МакГаффин: полное восстановление или воскрешение союзника.")
            else:
                print("Код неверный. Контейнер остаётся заперт.")

    story_print("Стасян и Левас подходят к Магниту. Путь перекрывают завалы и заражённые.")
    for idx, timing in enumerate((0.9, 0.8, 0.7, 0.8), 1):
        if not _zstory_act2_qte(f"Пробиться через завал, этап {idx}/4.", timing):
            print("Неудача: заражённые замечают героев.")
            if not _zstory_act2_ambush(players, manager, random.choice(["Красный Ассасин", "Зелёный Ассасин", "Братья"])):
                if story_game_over(players):
                    return _run_zombie_story_act_two_impl(players, manager, replaying)
                return False

    story_print("В подвале Магнита темно. Вдалеке стоит фигура, похожая на Шкипера.|Стасян делает шаг вперёд, но Левас останавливает его: Мирона рядом нет.|— Где Мирон? Ты заражён?|— Мирон ушёл.")
    print("Левас бьёт фигуру. Крови нет. Существо вытягивается и превращается в трёхметрового Мимика!")
    story_stasyan_hp = 100
    for idx in range(4):
        if not _zstory_act2_qte(f"Побег от Мимика, проверка {idx + 1}/4.", 0.85):
            story_stasyan_hp = max(0, story_stasyan_hp - 30)
            print(f"Мимик достаёт сюжетного Стасяна: −30 HP. Сюжетное здоровье: {story_stasyan_hp}/100. Параметры игрового персонажа не меняются.")
    story_print("Стасян и Левас вырываются наружу и запирают Мимика внутри Магнита.")
    state["checkpoint_mimic_escape"] = True
    _zstory_act2_earn(state, 150, "Награда за побег от Мимика")
    # После побега все предметы уже найдены; здоровье восстанавливается на контрольной точке.
    for member in players + [levas]:
        member.hp = member.max_hp
        member.dead = False
    story_print("На поле герои едва держатся на ногах. Их окружают заражённые.|Левас впервые превращается в Чокобоя.")
    print("В бою все атаки Леваса/Чокобоя наносят ×3 урона.")
    levas.zstory_levas_npc = True
    levas.zstory_chokoboy_transformed = True
    if state["macguffin"]:
        print("МакГаффин находится в запасе команды; его можно использовать через меню предметов в бою.")
    # Стелс-награды конвертируются в стартовый запас финальной подготовки.
    print(f"Копесипы перед финалом: {state['copesips']}.")
    if ask_menu("А — открыть меню армора | Н — продолжить: ", {"А", "Н"}) == "А":
        _zstory_act2_armor_menu(player, levas, state)
    if not _zstory_act2_final_battle(players, manager, levas, state):
        return False
    if not replaying:
        seen: set[int] = set()
        for member in players:
            if id(member.account) in seen:
                continue
            seen.add(id(member.account))
            progress = member.account.setdefault("progress", {})
            progress["zombie_acts"] = max(2, int(progress.get("zombie_acts", 0)))
        manager.save()
        print("Прогресс зомби-истории обновлён: пройден Акт 2.")
    else:
        print("Повторное прохождение завершено. Награда не выдаётся.")
    return True


def run_zombie_story_act_two(players: list[Player], manager: AccountManager,
                             replaying: bool = False) -> None:
    global _ZSTORY_SESSION, _ZSTORY_ACT2_LEVAS, _ZSTORY_ACT2_SESSION
    if not players:
        return
    owns_session = _ZSTORY_SESSION is None
    if owns_session:
        _ZSTORY_SESSION = {"player": players[0], "medkits": []}
    try:
        _run_zombie_story_act_two_impl(players, manager, replaying)
    finally:
        if owns_session:
            _ZSTORY_SESSION = None
        _ZSTORY_ACT2_LEVAS = None
        _ZSTORY_ACT2_SESSION = None


def run_zombie_story(players: list[Player], manager: AccountManager) -> None:
    """Выбор доступного зомби-сюжетного акта."""
    if not players:
        return
    account = players[0].account
    progress = int(account.setdefault("progress", {}).get("zombie_acts", 0))
    print("\n========== ВЫБОР ЗОМБИ-СЮЖЕТНОГО АКТА ==========")
    if progress <= 0:
        run_zombie_story_act_one(players, manager, replaying=False)
        return
    print("1. Акт 1 — переиграть")
    print("2. Акт 2" + (" — переиграть" if progress >= 2 else " — начать"))
    choice = ask_menu("Выбери акт: ", {"1", "2"})
    if choice == "1":
        run_zombie_story_act_one(players, manager, replaying=True)
    else:
        run_zombie_story_act_two(players, manager, replaying=(progress >= 2))

def _award_classic_act_one(players: list[Player], manager: AccountManager) -> None:
    """Однократно выдаёт каждому аккаунту награды за первый акт."""
    seen_accounts: set[int] = set()
    for player in players:
        account = player.account
        marker = id(account)
        if marker in seen_accounts:
            continue
        seen_accounts.add(marker)
        progress = account.setdefault("progress", {})
        progress["classic_acts"] = max(1, int(progress.get("classic_acts", 0)))
        claimed = account.setdefault("classic_act_rewards", [])
        if 1 in claimed:
            print(f"{player.account_name}: награда за Акт 1 уже была получена ранее.")
            continue
        account["sip"] = int(account.get("sip", 0)) + 10
        owned = account.setdefault("characters", [])
        available = [name for name in ALL_CHARACTERS if name not in owned]
        if available:
            character = random.choice(available)
            owned.append(character)
            print(f"{player.account_name} получает награду: +10 SIP и персонажа {character}!")
        else:
            print(f"{player.account_name} получает награду: +10 SIP. Все персонажи уже открыты.")
        claimed.append(1)
    manager.save()


def choose_classic_story_act(progress: int) -> int:
    """Показывает следующий акт и разрешённые для повтора пройденные акты."""
    progress = max(0, int(progress))
    next_act = progress + 1
    print("\n========== ВЫБОР СЮЖЕТНОГО АКТА ==========")
    print(f"{next_act}. Акт {next_act}" + (" — пока недоступен" if next_act >= 3 else ""))
    for act in range(1, progress + 1):
        print(f"{act}. Акт {act} — переиграть")
    allowed = {str(next_act), *(str(act) for act in range(1, progress + 1))}
    return int(ask_menu("Выбери акт: ", allowed))


def run_classic_story(players: list[Player], manager: AccountManager) -> None:
    """Сюжетные акты классики; прогресс и награды сохраняются по аккаунтам."""
    if not players:
        return
    account = players[0].account
    progress = int(account.setdefault("progress", {}).get("classic_acts", 0))
    selected_act = choose_classic_story_act(progress)
    if selected_act == progress + 1 and selected_act >= 3:
        print("Этот акт пока недоступен. Следующие главы появятся позже.")
        return
    if selected_act not in {1, 2}:
        print(f"Акт {selected_act} пока не добавлен в эту версию игры.")
        return
    if selected_act == 2:
        if progress < 1:
            print("Сначала необходимо пройти Акт 1.")
            return
        run_classic_story_act_two(players, manager, replaying=(selected_act <= progress))
        return
    replaying = selected_act <= progress
    if replaying:
        print("Повторное прохождение Акта 1. Награда за повтор не выдаётся.")
    while True:
        for player in players:
            player.hp = player.max_hp
            player.dead = False
        story_print("========== КЛАССИКА — СЮЖЕТ ==========" , delay=0)
        story_print("Сегодня твой первый день в новой театральной студии.|Ты смотришь на телефон: 18:58.|Начало ровно в 19:00. Нужно поторопиться.")
        if not story_children_fight(players):
            if story_game_over(players):
                continue
            return
        story_print("Ты врываешься в студию, но уже опоздал.|Администратор замечает тебя и ставит отметку в журнале опоздавших.|Перед тобой стоит высокий худой мужчина. Он молча протягивает тебе руку.")
        while True:
            handshake = ask_menu("Пожать руку? Д — да, Н — нет: ", {"Д", "Н"})
            if handshake == "Д":
                break
            story_print("Ты отказываешься.|Мужчина резко хватает тебя за руку. Ты погибаешь и оказываешься перед тем же выбором.")
            for player in players:
                player.hp = player.max_hp
                player.dead = False
        for player in players:
            player.hp = max(1, player.hp - 30)
        story_print("Рукопожатие оказалось неожиданно болезненным.|Мужчина ведёт тебя в зал.")
        story_wait()
        story_print("В комнате сидят притихшие дети.|Один из мальчиков замечает, что ты выглядишь неважно.")
        if any(getattr(player, "story_children_hit", False) for player in players):
            story_print("— Ты совсем бледный. Выпей тыквенного сока, тебе полегчает.|Отказаться не получается: мальчик уже протягивает тебе стакан.")
            for player in players:
                player.heal(player.max_hp)
            story_print("Сок оказывается неожиданно вкусным. Мальчик представляется: — Я Шкипер, кстати.")
            for player in players:
                player.story_shkiper_known = True
        else:
            story_print("Мальчик неловко кивает тебе, но не решается заговорить.")
        story_print("Мужчина объясняет постановку и ждёт твоей реакции.")
        phrase = ask("Что ты скажешь? ")
        reaction = story_ilya_reaction(phrase, players)
        manager.save()
        if reaction == "restart":
            for player in players:
                player.hp = player.max_hp
                player.dead = False
            continue
        print("Мужчина: «Чётко, мне нравится».")
        if any(getattr(player, "story_children_secret", False) for player in players):
            story_print("Из-за опоздания репетиция уже перешла к импровизации.|Тебя неожиданно назначают главным героем сцены, хотя ты даже не знаешь, что происходит.")
        story_print("Ты замечаешь выражение лица мужчины и невольно смеёшься.|Он злится и бросается за тобой!")
        escape = story_timed_choice("7 секунд! 1 — выбежать из комнаты: ", {"1"}, 7)
        if escape is None:
            story_print("Ты медлишь.|Преследователь настигает тебя. Попытка побега провалена.")
            if story_game_over(players):
                continue
            return
        story_print("Ты выскакиваешь из комнаты и оказываешься в коридоре.|На выходе тебя может заметить администратор.")
        corridor = ask_menu("1 — выйти на улицу | 2 — зайти в другой зал: ", {"1", "2"})
        if corridor == "1":
            story_print("Администратор останавливает тебя.|Преследователь настигает тебя. Попытка побега провалена.")
            if story_game_over(players):
                continue
            return
        story_print("В другом зале ты замечаешь испуганного мальчика.|Ты предлагаешь ему помочь, но он боится и не хочет вмешиваться.")
        if not story_ilya_boss(players):
            if story_game_over(players):
                continue
            return
        story_print("На улице твой новый знакомый говорит, что мальчик, который отвлёк преследователя, был хорошим пацаном.|Теперь ты знаешь его имя — Кирилл. Вы оба понимаете, что возвращаться туда сегодня не стоит.")
        final_choice = story_timed_choice("7 секунд! 1 — пойти домой к Шкиперу | 2 — пойти к себе домой: ", {"1", "2"}, 7)
        if final_choice is None:
            story_print("Ты не успеваешь принять решение.|Преследователь догоняет тебя.")
            if story_game_over(players):
                continue
            return
        if final_choice == "2":
            story_print("Ты решаешь пойти домой один.|Больше ты не возвращаешься в студию и не встречаешься со Шкипером.|Вы никогда не становитесь друзьями, не придумываете игру и S&I Fight не появляется на свет.|КОНЕЦ: «Игра, которой не было».")
            return
        story_print("Вы приходите к Шкиперу.|Вы просто проводите вечер за разговорами и играми. Ты пока чувствуешь себя гостем и ничего не трогаешь.")
        story_print("Позже вы выходите прогуляться.|На площадке Шкипер рассказывает о своих придуманных играх — Star Box и Motor Human.|Особенно тебе запоминается мужик из стали, который припаял себя к мотоциклу.")
        story_print("Вы расходитесь, договорившись ещё увидеться.|Так начинается ваша дружба — и история, которая однажды приведёт к созданию S&I Fight.")
        if not replaying:
            _award_classic_act_one(players, manager)
        else:
            story_print("Повторное прохождение завершено.|Прогресс и награды не изменились.")
        story_print("========== АКТ 1 ПРОЙДЕН ==========")
        return

def main() -> None:
    print("S&I Fight 2.3 Mobile version (python edition)")
    print("Облачные аккаунты Supabase + локальный резервный кэш.\n")
    manager = AccountManager()
    shop_state = load_shop_state()
    try:
        while True:
            account_name, account = manager.login()
            while True:
                manager.show_account(account_name, account)
                print("\n========== УПРАВЛЕНИЕ АККАУНТОМ ==========")
                print("1. Продолжить")
                print("2. Сменить пароль")
                print("3. Выйти из аккаунта")
                print("4. Выбрать любимый титул")
                print("5. Настроить быстрый вход" if not manager.quick_login_enabled() else "5. Отключить быстрый вход")
                print("6. Привязать локальный аккаунт к облаку" if not account.get("_cloud_email") else "6. Облачный аккаунт подключён")
                account_action = ask_menu("> ", {"1", "2", "3", "4", "5", "6"})
                if account_action == "2":
                    manager.change_password(account_name, account)
                    pause()
                    continue
                if account_action == "3":
                    print("Вы вышли из аккаунта.")
                    break
                if account_action == "4":
                    choose_favorite_title(account, manager)
                    pause()
                    continue
                if account_action == "5":
                    manager.configure_quick_login(account_name, account)
                    pause()
                    continue
                if account_action == "6":
                    if account.get("_cloud_email"):
                        print(f"Этот профиль уже привязан: {account.get('_cloud_email')}")
                    else:
                        manager.link_cloud_account(account_name, account)
                    pause()
                    continue
                mode = show_main_menu()
                armor_defeat_pause_done = False
                if mode == "8":
                    run_shop(manager, account_name, account, shop_state)
                    continue
                if mode == "9":
                    run_si_pass_page(manager, account_name, account)
                    continue
                if mode == "10":
                    run_daily_rewards_page(account)
                    continue
                if mode == "11":
                    run_mastery_page(account_name, account)
                    continue
                if mode in {"1", "2", "3", "4", "5", "6", "7"}:
                    players = choose_players(
                        manager, account_name, account, solo=(mode in {"2", "4"}),
                        allow_skins=mode not in {"2", "4"},
                    )
                    if not players:
                        print("Не удалось сформировать команду.")
                        continue
                    if mode == "1":
                        run_classic(players, manager)
                    elif mode == "2":
                        run_classic_story(players, manager)
                    elif mode == "3":
                        run_zombie_mode(players, manager)
                    elif mode == "4":
                        run_zombie_story(players, manager)
                    elif mode == "5":
                        armor_defeat_pause_done = (run_armor_mode(players, manager) is False)
                    elif mode == "7":
                        run_new_year_mode(players, manager)
                    else:
                        run_endless(players, manager)
                else:
                    labels = {
                        "3": "Зомби",
                        "4": "Зомби — Сюжет",
                        "5": "Армор",
                        "6": "Endless",
                    }
                    print(f"\n{labels[mode]}\n\nСКОРО БУДЕТ!")
                if not armor_defeat_pause_done:
                    pause()
                print("\nВозвращаемся к меню аккаунта...\n")
    except UserQuit:
        print("\nИгра закрыта. Сохранения записаны.")
    except Exception as exc:
        # Не скрываем ошибку: даём понятное сообщение и путь, где искать traceback.
        error_path = BASE_DIR / "last_error.txt"
        import traceback
        error_path.write_text(traceback.format_exc(), encoding="utf-8")
        print(f"\nПроизошла ошибка: {exc}")
        print(f"Подробный отчёт об ошибке сохранён в {error_path}")
        print("Сохранения, выполненные до ошибки, не должны потеряться.")


if __name__ == "__main__":
    main()
