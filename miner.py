#!/usr/bin/env python3
"""
Star Miner Bot — Telegram bot with passive mining, referrals,
manual withdrawals, verified PiarFlow, Tgrass and BotoHub tasks and BotoHub Views ads.

Python 3.11+
Framework: aiogram 3.x
Storage: SQLite via aiosqlite
Network: aiohttp
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote, urlencode

import math
from aiogram.types import WebAppInfo
import aiohttp  # noqa: E402
import aiosqlite  # noqa: E402
from aiogram import Bot, Dispatcher, F, Router  # noqa: E402
from aiogram.client.default import DefaultBotProperties  # noqa: E402
from aiogram.enums import ParseMode  # noqa: E402
from aiogram.exceptions import TelegramAPIError  # noqa: E402
from aiogram.filters import Command, CommandStart  # noqa: E402
from aiogram.fsm.context import FSMContext  # noqa: E402
from aiogram.fsm.state import State, StatesGroup  # noqa: E402
from aiogram.fsm.storage.memory import MemoryStorage  # noqa: E402
from aiogram.types import (  # noqa: E402
    CallbackQuery,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from dotenv import load_dotenv  # noqa: E402


async def _execute_fetchone(
    self: aiosqlite.Connection,
    sql: str,
    parameters: Iterable[Any] | None = None,
) -> aiosqlite.Row | None:
    cursor = await self.execute(sql, parameters or ())
    return await cursor.fetchone()


async def _execute_fetchall(
    self: aiosqlite.Connection,
    sql: str,
    parameters: Iterable[Any] | None = None,
) -> list[aiosqlite.Row]:
    cursor = await self.execute(sql, parameters or ())
    return await cursor.fetchall()


if not hasattr(aiosqlite.Connection, "execute_fetchone"):
    setattr(aiosqlite.Connection, "execute_fetchone", _execute_fetchone)

if not hasattr(aiosqlite.Connection, "execute_fetchall"):
    setattr(aiosqlite.Connection, "execute_fetchall", _execute_fetchall)


load_dotenv()
import antifraud as af
from guard import Guard, ALLOWED

APP_VERSION = "5.1.5"
TGRASS_DEFAULT_URL = "https://tgrass.space/offers"
TGRASS_RESET_DEFAULT_URL = "https://tgrass.space/reset_offers"
BOTOHUB_OP_DEFAULT_URL = "https://botohub.me/get-tasks"
BOTOHUB_VIEWS_DEFAULT_URL = "https://views.botohub.me/ad/SendPost"
PIARFLOW_DEFAULT_BASE_URL = "https://piarflow.com/v1"


def parse_admin_ids(raw: str) -> set[int]:
    result: set[int] = set()
    for chunk in re.split(r"[,\s]+", raw.strip()):
        if not chunk:
            continue
        try:
            result.add(int(chunk))
        except ValueError:
            logging.getLogger("star_miner_bot").warning(
                "Некорректный ADMIN_IDS элемент: %s", chunk
            )
    return result


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("star_miner_bot")


@dataclass(slots=True)
class Config:
    bot_token: str
    admin_ids: set[int]
    database_path: str

    @classmethod
    def from_env(cls) -> "Config":
        token = os.getenv("BOT_TOKEN", "").strip()
        if not token:
            raise RuntimeError("BOT_TOKEN не задан. Укажите токен бота в .env или env.")

        admin_ids = parse_admin_ids(os.getenv("ADMIN_IDS", ""))
        database_path = os.getenv("DATABASE_PATH", "star_miner.sqlite3")
        return cls(bot_token=token, admin_ids=admin_ids, database_path=database_path)


CONFIG = Config.from_env()

ENV_DEFAULTS: dict[str, str] = {
    "bot_name": os.getenv("BOT_NAME", "Star Miner"),
    "bot_username": os.getenv("BOT_USERNAME", ""),
    "tgrass_token": os.getenv("TGRASS_TOKEN", ""),
    "tgrass_url": os.getenv("TGRASS_URL", TGRASS_DEFAULT_URL),
    "tgrass_reset_url": os.getenv("TGRASS_RESET_URL", TGRASS_RESET_DEFAULT_URL),
    "tgrass_offers_limit": os.getenv("TGRASS_OFFERS_LIMIT", ""),
    "tgrass_reset_before_boost": os.getenv("TGRASS_RESET_BEFORE_BOOST", "1"),
    "botohub_token": os.getenv("BOTOHUB_TOKEN", os.getenv("BOTOHUB_OP_TOKEN", "")),
    "botohub_url": os.getenv(
        "BOTOHUB_URL", os.getenv("BOTOHUB_OP_URL", BOTOHUB_OP_DEFAULT_URL)
    ),
    "botohub_required_no_sponsors_access": os.getenv(
        "BOTOHUB_REQUIRED_NO_SPONSORS_ACCESS", "1"
    ),
    "botohub_boost_no_sponsors_access": os.getenv(
        "BOTOHUB_BOOST_NO_SPONSORS_ACCESS", "0"
    ),
    "botohub_bind_ttl_seconds": os.getenv("BOTOHUB_BIND_TTL_SECONDS", "180"),
    "trafix_enabled": "1",
    "op_rotation": os.getenv("OP_ROTATION", "1"),
    "op_rotation_limit": os.getenv("OP_ROTATION_LIMIT", "5"),
    "op_provider": os.getenv("OP_PROVIDER", "piarflow"),
    "op_fallback_provider": os.getenv("OP_FALLBACK_PROVIDER", ""),
    "piarflow_token": os.getenv("PIARFLOW_TOKEN", ""),
    "piarflow_base_url": os.getenv("PIARFLOW_BASE_URL", PIARFLOW_DEFAULT_BASE_URL),
    "piarflow_max_sponsors": os.getenv("PIARFLOW_MAX_SPONSORS", "5"),
    "piarflow_required_no_sponsors_access": os.getenv(
        "PIARFLOW_REQUIRED_NO_SPONSORS_ACCESS", "1"
    ),
    "piarflow_boost_no_sponsors_access": os.getenv(
        "PIARFLOW_BOOST_NO_SPONSORS_ACCESS", "0"
    ),
    "piarflow_session_ttl_seconds": os.getenv("PIARFLOW_SESSION_TTL_SECONDS", "1800"),
    "payout_channel_required": os.getenv("PAYOUT_CHANNEL_REQUIRED", "1"),
    "payout_channel_id": os.getenv("PAYOUT_CHANNEL_ID", ""),
    "payout_channel_url": os.getenv("PAYOUT_CHANNEL_URL", ""),
    "payout_channel_title": os.getenv("PAYOUT_CHANNEL_TITLE", "канал выплат"),
    "live_balance_enabled": os.getenv("LIVE_BALANCE_ENABLED", "0"),
    "live_balance_interval_seconds": os.getenv("LIVE_BALANCE_INTERVAL_SECONDS", "1"),
    "live_balance_lifetime_seconds": os.getenv("LIVE_BALANCE_LIFETIME_SECONDS", "600"),
    "botohub_views_token": os.getenv("BOTOHUB_VIEWS_TOKEN", ""),
    "botohub_views_url": os.getenv("BOTOHUB_VIEWS_URL", BOTOHUB_VIEWS_DEFAULT_URL),
    "botohub_views_enabled": os.getenv(
        "BOTOHUB_VIEWS_ENABLED",
        "1" if os.getenv("BOTOHUB_VIEWS_TOKEN", "").strip() else "0",
    ),
    "botohub_views_hi_enabled": os.getenv("BOTOHUB_VIEWS_HI_ENABLED", "1"),
    "botohub_views_action_interval": os.getenv("BOTOHUB_VIEWS_ACTION_INTERVAL", "5"),
    "botohub_views_min_interval_seconds": os.getenv(
        "BOTOHUB_VIEWS_MIN_INTERVAL_SECONDS", "300"
    ),
    "base_speed_per_hour": os.getenv("BASE_SPEED_PER_HOUR", "1"),
    "ref_speed_bonus": os.getenv("REF_SPEED_BONUS", "0.1"),
    "ref_bonus_mode": os.getenv("REF_BONUS_MODE", "tiered"),
    "ref_bonus_soft_cap": os.getenv("REF_BONUS_SOFT_CAP", "5"),
    "ref_bonus_tier_1_refs": os.getenv("REF_BONUS_TIER_1_REFS", "10"),
    "ref_bonus_tier_2_refs": os.getenv("REF_BONUS_TIER_2_REFS", "50"),
    "ref_bonus_tier_3_refs": os.getenv("REF_BONUS_TIER_3_REFS", "200"),
    "ref_bonus_tier_2_factor": os.getenv("REF_BONUS_TIER_2_FACTOR", "0.5"),
    "ref_bonus_tier_3_factor": os.getenv("REF_BONUS_TIER_3_FACTOR", "0.2"),
    "ref_bonus_tier_4_factor": os.getenv("REF_BONUS_TIER_4_FACTOR", "0.05"),
    "min_withdraw": os.getenv("MIN_WITHDRAW", "50"),
    "boost_multiplier": os.getenv("BOOST_MULTIPLIER", "2"),
    "boost_duration_seconds": os.getenv("BOOST_DURATION_SECONDS", "3600"),
    "ref_active_seconds": os.getenv("REF_ACTIVE_SECONDS", "86400"),
    "max_accrual_hours": os.getenv("MAX_ACCRUAL_HOURS", "24"),
    "offline_op_recheck_enabled": os.getenv("OFFLINE_OP_RECHECK_ENABLED", "1"),
    "mining_stop_notice_enabled": os.getenv("MINING_STOP_NOTICE_ENABLED", "1"),
    "mining_stop_notice_cooldown_seconds": os.getenv(
        "MINING_STOP_NOTICE_COOLDOWN_SECONDS", "21600"
    ),
    "max_ref_speed_bonus_refs": os.getenv("MAX_REF_SPEED_BONUS_REFS", "0"),
    "max_speed_per_hour": os.getenv("MAX_SPEED_PER_HOUR", "0"),
    # ------- Mining mechanics extensions -------
    # Multiplier for streak-based bonus: additional speed factor when the user accrues frequently.
    # Set to 0.0 to disable streak bonuses. For example, 0.5 adds up to 50% extra speed when delta is zero.
    "streak_bonus_factor": os.getenv("STREAK_BONUS_FACTOR", "0.5"),
    # Time window for the streak bonus, in hours. When the time since the last balance update is less than this value,
    # a linear bonus is applied that decreases to zero at the cutoff.
    "streak_cutoff_hours": os.getenv("STREAK_CUTOFF_HOURS", "12"),
    # Probability of triggering a random bonus event on each mining accrual (0.0–1.0). A small value like 0.01
    # corresponds to a 1% chance per accrual. Set to 0 to disable random bonuses.
    "bonus_event_probability": os.getenv("BONUS_EVENT_PROBABILITY", "0.01"),
    # Minimum amount of stars awarded during a bonus event.
    "bonus_event_min": os.getenv("BONUS_EVENT_MIN", "5"),
    # Maximum amount of stars awarded during a bonus event.
    "bonus_event_max": os.getenv("BONUS_EVENT_MAX", "20"),
    "notifications_chat_id": os.getenv("NOTIFICATIONS_CHAT_ID", ""),
    "withdraw_channel_id": os.getenv("WITHDRAW_CHANNEL_ID", ""),
    "currency_name": os.getenv("CURRENCY_NAME", "звёзд"),
    "premium_emoji_enabled": os.getenv("PREMIUM_EMOJI_ENABLED", "1"),
    "button_icons_enabled": os.getenv("BUTTON_ICONS_ENABLED", "1"),
    "required_op_enabled": os.getenv("REQUIRED_OP_ENABLED", "1"),
    "mining_requires_op": os.getenv("MINING_REQUIRES_OP", "1"),
    "captcha_enabled": os.getenv("CAPTCHA_ENABLED", "1"),
    "captcha_ttl_seconds": os.getenv("CAPTCHA_TTL_SECONDS", "600"),
    "captcha_max_attempts": os.getenv("CAPTCHA_MAX_ATTEMPTS", "3"),
    "country_collection_enabled": os.getenv("COUNTRY_COLLECTION_ENABLED", "0"),
    "mining_country_filter_enabled": os.getenv("MINING_COUNTRY_FILTER_ENABLED", "0"),
    "mining_allowed_countries": os.getenv("MINING_ALLOWED_COUNTRIES", "RU,UA,BY"),
    "ref_quality_guard_enabled": os.getenv("REF_QUALITY_GUARD_ENABLED", "0"),
    "ref_quality_max_bad_percent": os.getenv("REF_QUALITY_MAX_BAD_PERCENT", "30"),
    "ref_quality_min_referrals": os.getenv("REF_QUALITY_MIN_REFERRALS", "5"),
    "ref_quality_freeze_enabled": os.getenv("REF_QUALITY_FREEZE_ENABLED", "0"),
    "ref_quality_count_only_allowed_refs": os.getenv(
        "REF_QUALITY_COUNT_ONLY_ALLOWED_REFS", "1"
    ),
    "op_country_gate_enabled": os.getenv("OP_COUNTRY_GATE_ENABLED", "0"),
    "op_country_auto_ban_enabled": os.getenv("OP_COUNTRY_AUTO_BAN_ENABLED", "0"),
    "op_country_notify_admin_enabled": os.getenv(
        "OP_COUNTRY_NOTIFY_ADMIN_ENABLED", "0"
    ),
    "ref_quality_auto_ban_enabled": os.getenv("REF_QUALITY_AUTO_BAN_ENABLED", "0"),
    "ref_quality_notify_user_enabled": os.getenv(
        "REF_QUALITY_NOTIFY_USER_ENABLED", "0"
    ),
    "ref_quality_notify_admin_enabled": os.getenv(
        "REF_QUALITY_NOTIFY_ADMIN_ENABLED", "0"
    ),
    "ref_quality_count_banned_refs": os.getenv("REF_QUALITY_COUNT_BANNED_REFS", "1"),
    "ref_quality_startup_scan_enabled": os.getenv(
        "REF_QUALITY_STARTUP_SCAN_ENABLED", "0"
    ),
    "op_recheck_enabled": os.getenv("OP_RECHECK_ENABLED", "1"),
    "op_recheck_interval_seconds": os.getenv("OP_RECHECK_INTERVAL_SECONDS", "86400"),
    "withdraw_geo_check_enabled": os.getenv("WITHDRAW_GEO_CHECK_ENABLED", "0"),
    "withdraw_geo_required_percent": os.getenv("WITHDRAW_GEO_REQUIRED_PERCENT", "60"),
    "withdraw_geo_min_referrals": os.getenv("WITHDRAW_GEO_MIN_REFERRALS", "1"),
    "withdraw_geo_allowed_countries": os.getenv(
        "WITHDRAW_GEO_ALLOWED_COUNTRIES", "RU,UA,BY"
    ),
    "withdraw_phone_confirmation_enabled": os.getenv(
        "WITHDRAW_PHONE_CONFIRMATION_ENABLED", "1"
    ),
    "economy_auto_repair_on_startup": os.getenv("ECONOMY_AUTO_REPAIR_ON_STARTUP", "1"),
    "treasury_enabled": os.getenv("TREASURY_ENABLED", "1"),
    "treasury_balance": os.getenv("TREASURY_BALANCE", "0"),
    "treasury_min_reserve": os.getenv("TREASURY_MIN_RESERVE", "0"),
    "withdrawals_require_treasury": os.getenv("WITHDRAWALS_REQUIRE_TREASURY", "1"),
    "treasury_auto_deduct_on_approve": os.getenv(
        "TREASURY_AUTO_DEDUCT_ON_APPROVE", "1"
    ),
    "daily_payout_limit": os.getenv("DAILY_PAYOUT_LIMIT", "0"),
    "user_daily_payout_limit": os.getenv("USER_DAILY_PAYOUT_LIMIT", "0"),
    "antifraud_enabled": os.getenv("ANTIFRAUD_ENABLED", "0"),
    "antifraud_auto_freeze_enabled": os.getenv("ANTIFRAUD_AUTO_FREEZE_ENABLED", "0"),
    "antifraud_block_high_risk_withdrawals": os.getenv(
        "ANTIFRAUD_BLOCK_HIGH_RISK_WITHDRAWALS", "0"
    ),
    "antifraud_high_risk_score": os.getenv("ANTIFRAUD_HIGH_RISK_SCORE", "70"),
    "antifraud_medium_risk_score": os.getenv("ANTIFRAUD_MEDIUM_RISK_SCORE", "40"),
    "antifraud_referrals_day_limit": os.getenv("ANTIFRAUD_REFERRALS_DAY_LIMIT", "25"),
    "antifraud_referrals_total_limit": os.getenv(
        "ANTIFRAUD_REFERRALS_TOTAL_LIMIT", "100"
    ),
    "antifraud_withdrawals_day_limit": os.getenv(
        "ANTIFRAUD_WITHDRAWALS_DAY_LIMIT", "3"
    ),
    "antifraud_new_account_hours": os.getenv("ANTIFRAUD_NEW_ACCOUNT_HOURS", "6"),
    "antifraud_high_balance": os.getenv("ANTIFRAUD_HIGH_BALANCE", "500"),
    "antifraud_high_speed": os.getenv("ANTIFRAUD_HIGH_SPEED", "20"),
    "admin_cache_ttl_seconds": os.getenv("ADMIN_CACHE_TTL_SECONDS", "20"),
    "fraud_score_ttl_seconds": os.getenv("FRAUD_SCORE_TTL_SECONDS", "300"),
    "fraud_scan_limit": os.getenv("FRAUD_SCAN_LIMIT", "25"),
    "log_retention_days": os.getenv("LOG_RETENTION_DAYS", "14"),
    "op_session_retention_days": os.getenv("OP_SESSION_RETENTION_DAYS", "7"),
    "action_log_retention_days": os.getenv("ACTION_LOG_RETENTION_DAYS", "30"),
    "delete_webhook_on_startup": os.getenv("DELETE_WEBHOOK_ON_STARTUP", "0"),
    "drop_pending_updates_on_startup": os.getenv(
        "DROP_PENDING_UPDATES_ON_STARTUP", "0"
    ),
    "earning_events_retention_days": os.getenv("EARNING_EVENTS_RETENTION_DAYS", "90"),
}

EDITABLE_SETTINGS: dict[str, str] = {
    "bot_name": "Название бота",
    "bot_username": "Юзернейм бота без @",
    "tgrass_token": "Токен Tgrass ОП",
    "tgrass_url": "URL Tgrass /offers",
    "tgrass_reset_url": "URL Tgrass /reset_offers",
    "tgrass_offers_limit": "Лимит офферов Tgrass",
    "tgrass_reset_before_boost": "Сбрасывать офферы перед бустом: 1/0",
    "botohub_token": "Токен BotoHub ОП",
    "botohub_url": "URL BotoHub /get-tasks",
    "botohub_required_no_sponsors_access": "BotoHub: пускать без спонсоров: 1/0",
    "botohub_boost_no_sponsors_access": "BotoHub: буст без спонсоров: 1/0",
    "botohub_bind_ttl_seconds": "BotoHub: время привязки заданий, сек.",
    "trafix_token": "Trafix · задать или заменить ключ",
    "trafix_enabled": "Trafix · участие в автодоборе",
    "op_rotation": "Автодобор заданий ОП",
    "op_rotation_limit": "Всего заданий ОП (1–10)",
    "op_provider": "Буст и ручной режим ОП: tgrass / piarflow / botohub",
    "op_fallback_provider": "Fallback ОП: пусто / tgrass / piarflow / botohub",
    "piarflow_token": "Токен PiarFlow ОП",
    "piarflow_base_url": "URL PiarFlow API",
    "piarflow_max_sponsors": "Лимит спонсоров PiarFlow",
    "piarflow_required_no_sponsors_access": "PiarFlow: пускать без спонсоров: 1/0",
    "piarflow_boost_no_sponsors_access": "PiarFlow: буст без спонсоров: 1/0",
    "piarflow_session_ttl_seconds": "PiarFlow: срок сессии заданий, сек.",
    "payout_channel_required": "Подписка на канал выплат обязательна: 1/0",
    "payout_channel_id": "ID или @username канала выплат",
    "payout_channel_url": "Ссылка на канал выплат",
    "payout_channel_title": "Название канала выплат",
    "live_balance_enabled": "Живое обновление баланса отключено: 0",
    "live_balance_interval_seconds": "Интервал live-баланса, сек.",
    "live_balance_lifetime_seconds": "Сколько секунд обновлять меню",
    "botohub_views_token": "Токен BotoHub Views",
    "botohub_views_url": "URL BotoHub Views API",
    "botohub_views_enabled": "Показы BotoHub Views: 1/0",
    "botohub_views_hi_enabled": "Приветственный показ новым: 1/0",
    "botohub_views_action_interval": "Показ каждые N полезных действий",
    "botohub_views_min_interval_seconds": "Минимум между показами, сек.",
    "base_speed_per_hour": "Базовая скорость в час",
    "ref_speed_bonus": "Базовый бонус скорости за активного реферала",
    "ref_bonus_mode": "Модель реферального бонуса: fixed / tiered",
    "ref_bonus_soft_cap": "Мягкий лимит суммарного реф. бонуса, 0 без лимита",
    "ref_bonus_tier_1_refs": "Tier 1: сколько рефералов по 100% бонуса",
    "ref_bonus_tier_2_refs": "Tier 2: общий лимит рефералов по пониженному бонусу",
    "ref_bonus_tier_3_refs": "Tier 3: общий лимит рефералов по минимальному бонусу",
    "ref_bonus_tier_2_factor": "Tier 2: множитель бонуса",
    "ref_bonus_tier_3_factor": "Tier 3: множитель бонуса",
    "ref_bonus_tier_4_factor": "Tier 4: множитель сверх лимитов",
    "min_withdraw": "Минимальная сумма вывода",
    "boost_multiplier": "Множитель ускорения, фиксировано x2",
    "boost_duration_seconds": "Длительность ускорения, сек.",
    "ref_active_seconds": "Срок активности реферала, сек.",
    "max_accrual_hours": "Максимум офлайн-начисления, часов",
    "offline_op_recheck_enabled": "Требовать повторное ОП после максимального офлайна: 1/0",
    "mining_stop_notice_enabled": "Уведомлять об остановке майнинга: 1/0",
    "mining_stop_notice_cooldown_seconds": "Пауза между уведомлениями об остановке, сек.",
    "max_ref_speed_bonus_refs": "Максимум рефералов, дающих бонус скорости; 0 без лимита",
    "max_speed_per_hour": "Максимальная скорость майнинга в час; 0 без лимита",
    "notifications_chat_id": "Чат уведомлений админа",
    "withdraw_channel_id": "Канал/чат отчётов о выводах",
    "currency_name": "Название валюты",
    "premium_emoji_enabled": "Премиум-эмодзи в сообщениях: 1/0",
    "button_icons_enabled": "Премиум-иконки в кнопках: 1/0",
    "required_op_enabled": "ОП перед использованием бота: 1/0",
    "mining_requires_op": "Начислять майнинг только после ОП: 1/0",
    "captcha_enabled": "Капча перед доступом: 1/0",
    "captcha_ttl_seconds": "Капча: срок задания, сек.",
    "captcha_max_attempts": "Капча: попыток до обновления",
    "country_collection_enabled": "Ручной выбор страны отключён, страна авто: 0",
    "mining_country_filter_enabled": "Проверка региона майнинга",
    "mining_allowed_countries": "Страны, чьи рефералы дают бонус скорости",
    "ref_quality_guard_enabled": "Автоблокировка за geo-качество отключена: 0",
    "ref_quality_max_bad_percent": "Максимум некачественных рефералов, %",
    "ref_quality_min_referrals": "Мин. рефералов для проверки качества",
    "ref_quality_freeze_enabled": "Замораживать вывод за мусорный трафик: 1/0",
    "ref_quality_count_only_allowed_refs": "Бонус скорости только за разрешённые страны: 1/0",
    "op_country_gate_enabled": "Проверка региона ОП",
    "op_country_auto_ban_enabled": "Автобан пользователей вне разрешённых стран: 1/0",
    "op_country_notify_admin_enabled": "Уведомлять админа о geo-блокировке: 1/0",
    "ref_quality_auto_ban_enabled": "Автобан реферов за мусорный трафик: 1/0",
    "ref_quality_notify_user_enabled": "Уведомлять рефера об автобане: 1/0",
    "ref_quality_notify_admin_enabled": "Уведомлять админа об автобане рефера: 1/0",
    "ref_quality_count_banned_refs": "Считать забаненных рефералов в качестве трафика: 1/0",
    "ref_quality_startup_scan_enabled": "Сканировать и автобанить мусорных реферов при запуске: 1/0",
    "op_recheck_enabled": "Периодическое ОП для майнинга: 1/0",
    "op_recheck_interval_seconds": "Период действия ОП/буста, сек.",
    "withdraw_geo_check_enabled": "Проверка региона вывода",
    "withdraw_geo_required_percent": "Минимум RU/UA/BY рефералов, %",
    "withdraw_geo_min_referrals": "Минимум рефералов для гео-фильтра",
    "withdraw_geo_allowed_countries": "Разрешённые страны рефералов",
    "withdraw_phone_confirmation_enabled": "Подтверждение номера перед первым выводом: 1/0",
    "economy_auto_repair_on_startup": "Автоочистка балансов без ОП при запуске: 1/0",
    "treasury_enabled": "Казна включена: 1/0",
    "treasury_balance": "Баланс казны",
    "treasury_min_reserve": "Минимальный резерв казны",
    "withdrawals_require_treasury": "Запретить заявки без денег в казне: 1/0",
    "treasury_auto_deduct_on_approve": "Списывать казну при одобрении: 1/0",
    "daily_payout_limit": "Дневной лимит выплат системы, 0 без лимита",
    "user_daily_payout_limit": "Дневной лимит выплат на пользователя, 0 без лимита",
    "antifraud_enabled": "Антифрод PiarFlow /users/check: 1/0",
    "antifraud_auto_freeze_enabled": "Автозаморозка высокого риска: 1/0",
    "antifraud_block_high_risk_withdrawals": "Блокировать вывод высокого риска: 1/0",
    "antifraud_high_risk_score": "Порог высокого риска",
    "antifraud_medium_risk_score": "Порог среднего риска",
    "antifraud_referrals_day_limit": "Антифрод: рефералов за день",
    "antifraud_referrals_total_limit": "Антифрод: всего рефералов",
    "antifraud_withdrawals_day_limit": "Антифрод: заявок на вывод за день",
    "antifraud_new_account_hours": "Антифрод: новый аккаунт, часов",
    "antifraud_high_balance": "Антифрод: высокий баланс",
    "antifraud_high_speed": "Антифрод: высокая скорость",
    # --- Дополнительные параметры майнинга ---
    # Коэффициент бонуса за непрерывную активность (streak).
    # Например, 0.5 означает до 50% дополнительной скорости при быстром обновлении баланса.
    "streak_bonus_factor": "Максимальный коэффициент бонуса за активность",
    # Время (в часах), за которое бонус активности исчезает. Чем меньше времени прошло с
    # предыдущего обновления баланса, тем выше бонус, линейно затухающий до нуля к этому
    # пороговому значению.
    "streak_cutoff_hours": "Порог затухания бонуса активности, часов",
    # Вероятность (0–1) срабатывания случайного бонуса (метеоритный дождь) при каждом начислении.
    "bonus_event_probability": "Вероятность случайного бонуса при начислении (0–1)",
    # Минимальное значение случайного бонуса.
    "bonus_event_min": "Минимальная сумма случайного бонуса",
    # Максимальное значение случайного бонуса.
    "bonus_event_max": "Максимальная сумма случайного бонуса",
    "admin_cache_ttl_seconds": "Кэш админки, сек.",
    "fraud_score_ttl_seconds": "Кэш антифрод-оценок, сек.",
    "fraud_scan_limit": "PiarFlow антифрод: пользователей за пересчёт",
    "log_retention_days": "Хранить API-логи, дней",
    "op_session_retention_days": "Хранить ОП-сессии, дней",
    "action_log_retention_days": "Хранить действия админа, дней",
    "delete_webhook_on_startup": "Удалять webhook перед polling: 1/0",
    "drop_pending_updates_on_startup": "Сбрасывать pending updates при старте: 1/0",
    "earning_events_retention_days": "Хранить события заработка, дней",
}

SETTING_CATEGORIES: dict[str, dict[str, Any]] = {
    "main": {
        "title": "Основное",
        "description": "Название, username, валюта и оформление.",
        "keys": [
            "bot_name",
            "bot_username",
            "currency_name",
            "premium_emoji_enabled",
            "button_icons_enabled",
        ],
    },
    "access": {
        "title": "Доступ и канал выплат",
        "description": "Обязательное ОП, начало майнинга и канал выплат.",
        "keys": [
            "required_op_enabled",
            "mining_requires_op",
            "captcha_enabled",
            "captcha_ttl_seconds",
            "captcha_max_attempts",
            "country_collection_enabled",
            "mining_country_filter_enabled",
            "mining_allowed_countries",
            "op_recheck_enabled",
            "op_recheck_interval_seconds",
            "withdraw_geo_check_enabled",
            "withdraw_geo_required_percent",
            "withdraw_geo_min_referrals",
            "withdraw_geo_allowed_countries",
            "withdraw_phone_confirmation_enabled",
            "payout_channel_required",
            "payout_channel_id",
            "payout_channel_url",
            "payout_channel_title",
        ],
    },
    "trafix": {
        "title": "Trafix",
        "description": "Обязательная подписка после PiarFlow. Для буста Trafix не используется.",
        "keys": ["trafix_token", "trafix_enabled"],
    },
    "op": {
        "title": "ОП: PiarFlow / Trafix / Tgrass / BotoHub",
        "description": "Если заданий нет, меню доступно без начислений и буста.",
        "keys": [
            "op_rotation",
            "op_rotation_limit",
            "op_provider",
            "op_fallback_provider",
            "tgrass_token",
            "tgrass_url",
            "tgrass_reset_url",
            "tgrass_offers_limit",
            "tgrass_reset_before_boost",
            "botohub_token",
            "botohub_url",
            "botohub_bind_ttl_seconds",
            "piarflow_token",
            "piarflow_base_url",
            "piarflow_max_sponsors",
            "piarflow_session_ttl_seconds",
        ],
    },
    "economy": {
        "title": "Экономика майнинга",
        "description": "Скорость, рефералы, выводы, бусты и офлайн-начисление.",
        "keys": [
            "base_speed_per_hour",
            "ref_speed_bonus",
            "ref_bonus_mode",
            "ref_bonus_soft_cap",
            "ref_bonus_tier_1_refs",
            "ref_bonus_tier_2_refs",
            "ref_bonus_tier_3_refs",
            "ref_bonus_tier_2_factor",
            "ref_bonus_tier_3_factor",
            "ref_bonus_tier_4_factor",
            "min_withdraw",
            "boost_multiplier",
            "boost_duration_seconds",
            "ref_active_seconds",
            "max_accrual_hours",
            "offline_op_recheck_enabled",
            "mining_stop_notice_enabled",
            "mining_stop_notice_cooldown_seconds",
            "max_ref_speed_bonus_refs",
            "max_speed_per_hour",
            "economy_auto_repair_on_startup",
            # Расширенные настройки майнинга: бонус за активность и случайные награды
            "streak_bonus_factor",
            "streak_cutoff_hours",
            "bonus_event_probability",
            "bonus_event_min",
            "bonus_event_max",
        ],
    },
    "treasury": {
        "title": "Казна и лимиты",
        "description": "Фонд выплат, резерв и дневные лимиты.",
        "keys": [
            "treasury_enabled",
            "treasury_balance",
            "treasury_min_reserve",
            "withdrawals_require_treasury",
            "treasury_auto_deduct_on_approve",
            "daily_payout_limit",
            "user_daily_payout_limit",
        ],
    },
    "antifraud": {
        "title": "Антифрод",
        "description": "Проверка пользователей через PiarFlow /users/check.",
        "keys": [
            "antifraud_enabled",
            "antifraud_auto_freeze_enabled",
            "antifraud_block_high_risk_withdrawals",
            "piarflow_token",
            "piarflow_base_url",
            "fraud_score_ttl_seconds",
            "fraud_scan_limit",
        ],
    },
    "views": {
        "title": "BotoHub Views",
        "description": "Рекламные показы, интервалы и токен Views.",
        "keys": [
            "botohub_views_token",
            "botohub_views_url",
            "botohub_views_enabled",
            "botohub_views_hi_enabled",
            "botohub_views_action_interval",
            "botohub_views_min_interval_seconds",
        ],
    },
    "system": {
        "title": "Системные уведомления",
        "description": "Логи, каналы уведомлений и отключённый live-баланс.",
        "keys": [
            "notifications_chat_id",
            "withdraw_channel_id",
            "live_balance_enabled",
            "live_balance_interval_seconds",
            "live_balance_lifetime_seconds",
            "admin_cache_ttl_seconds",
            "fraud_score_ttl_seconds",
            "fraud_scan_limit",
            "log_retention_days",
            "op_session_retention_days",
            "action_log_retention_days",
            "delete_webhook_on_startup",
            "drop_pending_updates_on_startup",
            "earning_events_retention_days",
        ],
    },
}

BOOLEAN_SETTING_KEYS: set[str] = {
    "trafix_enabled",
    "op_rotation",
    "tgrass_reset_before_boost",
    "botohub_required_no_sponsors_access",
    "botohub_boost_no_sponsors_access",
    "piarflow_required_no_sponsors_access",
    "piarflow_boost_no_sponsors_access",
    "payout_channel_required",
    "live_balance_enabled",
    "botohub_views_enabled",
    "botohub_views_hi_enabled",
    "premium_emoji_enabled",
    "button_icons_enabled",
    "required_op_enabled",
    "mining_requires_op",
    "captcha_enabled",
    "country_collection_enabled",
    "mining_country_filter_enabled",
    "ref_quality_guard_enabled",
    "ref_quality_freeze_enabled",
    "ref_quality_count_only_allowed_refs",
    "op_country_gate_enabled",
    "op_country_auto_ban_enabled",
    "op_country_notify_admin_enabled",
    "ref_quality_auto_ban_enabled",
    "ref_quality_notify_user_enabled",
    "ref_quality_notify_admin_enabled",
    "ref_quality_count_banned_refs",
    "ref_quality_startup_scan_enabled",
    "op_recheck_enabled",
    "offline_op_recheck_enabled",
    "mining_stop_notice_enabled",
    "withdraw_geo_check_enabled",
    "withdraw_phone_confirmation_enabled",
    "delete_webhook_on_startup",
    "drop_pending_updates_on_startup",
    "economy_auto_repair_on_startup",
    "treasury_enabled",
    "withdrawals_require_treasury",
    "treasury_auto_deduct_on_approve",
    "antifraud_enabled",
    "antifraud_auto_freeze_enabled",
    "antifraud_block_high_risk_withdrawals",
}


CUSTOM_EMOJI_IDS: dict[str, str] = {
    "settings": "5870982283724328568",
    "profile": "5870994129244131212",
    "people": "5870772616305839506",
    "person_check": "5891207662678317861",
    "person_cross": "5893192487324880883",
    "file": "5870528606328852614",
    "smile": "5870764288364252592",
    "growth_chart": "5870930636742595124",
    "stats_chart": "5870921681735781843",
    "home": "5873147866364514353",
    "lock": "6037249452824072506",
    "unlock": "6037496202990194718",
    "megaphone": "6039422865189638057",
    "check": "5870633910337015697",
    "cross": "5870657884844462243",
    "pencil": "5870676941614354370",
    "trash": "5870875489362513438",
    "down_news": "5893057118545646106",
    "paperclip": "6039451237743595514",
    "link": "5769289093221454192",
    "info": "6028435952299413210",
    "bot": "6030400221232501136",
    "eye": "6037397706505195857",
    "hidden": "6037243349675544634",
    "send": "5963103826075456248",
    "download": "6039802767931871481",
    "bell": "6039486778597970865",
    "gift": "6032644646587338669",
    "clock": "5983150113483134607",
    "party": "6041731551845159060",
    "font": "5870801517140775623",
    "write": "5870753782874246579",
    "media": "6035128606563241721",
    "location": "6042011682497106307",
    "wallet": "5769126056262898415",
    "box": "5884479287171485878",
    "cryptobot": "5260752406890711732",
    "calendar": "5890937706803894250",
    "tag": "5886285355279193209",
    "time_passed": "5775896410780079073",
    "apps": "5778672437122045013",
    "brush": "6050679691004612757",
    "add_text": "5771851822897566479",
    "format": "5778479949572738874",
    "money": "5904462880941545555",
    "send_money": "5890848474563352982",
    "receive_money": "5879814368572478751",
    "code": "5940433880585605708",
    "loading": "5345906554510012647",
}


router = Router()
LIVE_BALANCE_TASKS: dict[int, asyncio.Task[Any]] = {}


class WithdrawStates(StatesGroup):
    phone = State()
    username = State()
    amount = State()


class AdminStates(StatesGroup):
    set_setting = State()
    find_user = State()
    add_balance = State()
    deduct_balance = State()
    treasury_add = State()
    treasury_deduct = State()
    admin_note = State()
    broadcast_message = State()
    broadcast_confirm = State()


class DbSession:
    def __init__(self, connection: aiosqlite.Connection) -> None:
        self.connection = connection

    async def __aenter__(self) -> aiosqlite.Connection:
        return self.connection

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.connection.close()


class Db:
    def __init__(self, path: str) -> None:
        self.path = path

    async def connect(self) -> DbSession:
        # timeout + busy_timeout защищают от кратковременных блокировок SQLite,
        # которые появляются при одновременных нажатиях кнопок / массовых операциях.
        db = await aiosqlite.connect(self.path, timeout=30)
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA busy_timeout=30000")
        await db.execute("PRAGMA foreign_keys=ON")
        return DbSession(db)

    async def init(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        async with await self.connect() as db:
            await db.execute("PRAGMA journal_mode=WAL")
            # For existing SQLite databases, add new columns before CREATE INDEX statements.
            # Otherwise SQLite crashes on indexes that reference columns added by migrations.
            await self.migrate(db)
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    telegram_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    language_code TEXT,
                    country_code TEXT NOT NULL DEFAULT '',
                    country_set_at INTEGER NOT NULL DEFAULT 0,
                    referrer_id INTEGER,
                    balance REAL NOT NULL DEFAULT 0,
                    held_balance REAL NOT NULL DEFAULT 0,
                    total_mined REAL NOT NULL DEFAULT 0,
                    boost_until INTEGER NOT NULL DEFAULT 0,
                    last_balance_update INTEGER NOT NULL DEFAULT 0,
                    last_seen INTEGER NOT NULL DEFAULT 0,
                    is_banned INTEGER NOT NULL DEFAULT 0,
                    withdraw_frozen INTEGER NOT NULL DEFAULT 0,
                    admin_note TEXT,
                    op_completed INTEGER NOT NULL DEFAULT 0,
                    op_completed_at INTEGER NOT NULL DEFAULT 0,
                    op_valid_until INTEGER NOT NULL DEFAULT 0,
                    last_periodic_task_at INTEGER NOT NULL DEFAULT 0,
                    captcha_passed INTEGER NOT NULL DEFAULT 0,
                    captcha_answer TEXT,
                    captcha_question TEXT,
                    captcha_until INTEGER NOT NULL DEFAULT 0,
                    captcha_attempts INTEGER NOT NULL DEFAULT 0,
                    captcha_passed_at INTEGER NOT NULL DEFAULT 0,
                    phone_verified INTEGER NOT NULL DEFAULT 0,
                    phone_number TEXT,
                    phone_verified_at INTEGER NOT NULL DEFAULT 0,
                    views_action_count INTEGER NOT NULL DEFAULT 0,
                    views_last_ad_at INTEGER NOT NULL DEFAULT 0,
                    views_hi_sent_at INTEGER NOT NULL DEFAULT 0,
                    mining_stop_notified_at INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_users_referrer
                    ON users(referrer_id);

                CREATE INDEX IF NOT EXISTS idx_users_ref_country
                    ON users(referrer_id, country_code, op_completed, is_banned);

                CREATE INDEX IF NOT EXISTS idx_users_op_valid
                    ON users(op_completed, op_valid_until, is_banned);

                CREATE TABLE IF NOT EXISTS withdrawals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    target_username TEXT NOT NULL,
                    amount REAL NOT NULL,
                    phone_number TEXT,
                    phone_verified_at INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'pending',
                    admin_id INTEGER,
                    comment TEXT,
                    created_at INTEGER NOT NULL,
                    processed_at INTEGER
                );

                CREATE INDEX IF NOT EXISTS idx_withdrawals_status
                    ON withdrawals(status);

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS action_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_id INTEGER,
                    action TEXT NOT NULL,
                    payload TEXT,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS treasury_transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER,
                    user_id INTEGER,
                    amount REAL NOT NULL,
                    kind TEXT NOT NULL,
                    comment TEXT,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS fraud_scores (
                    user_id INTEGER PRIMARY KEY,
                    score INTEGER NOT NULL DEFAULT 0,
                    risk TEXT NOT NULL DEFAULT 'low',
                    reasons_json TEXT NOT NULL DEFAULT '[]',
                    metrics_json TEXT NOT NULL DEFAULT '{}',
                    updated_at INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_fraud_scores_risk_score
                    ON fraud_scores(risk, score DESC, updated_at DESC);

                CREATE TABLE IF NOT EXISTS botohub_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    mode TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    response_json TEXT,
                    error TEXT,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS op_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    provider TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    links_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    response_json TEXT,
                    created_at INTEGER NOT NULL,
                    checked_at INTEGER
                );

                CREATE INDEX IF NOT EXISTS idx_op_sessions_user_mode
                    ON op_sessions(user_id, provider, mode, status, created_at);

                CREATE TABLE IF NOT EXISTS earning_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    amount REAL NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'mining',
                    created_at INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_earning_events_user_time
                    ON earning_events(user_id, created_at);

                CREATE TABLE IF NOT EXISTS star_mining_profiles (
                    user_id INTEGER PRIMARY KEY,
                    heat REAL NOT NULL DEFAULT 0,
                    drill_level INTEGER NOT NULL DEFAULT 1,
                    radiator_level INTEGER NOT NULL DEFAULT 1,
                    scanner_level INTEGER NOT NULL DEFAULT 1,
                    collector_level INTEGER NOT NULL DEFAULT 1,
                    stabilizer_level INTEGER NOT NULL DEFAULT 1,
                    current_sector TEXT NOT NULL DEFAULT 'quiet_belt',
                    expedition_started_at INTEGER NOT NULL DEFAULT 0,
                    expedition_ends_at INTEGER NOT NULL DEFAULT 0,
                    last_sector_reward_at INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_star_profiles_expedition
                    ON star_mining_profiles(expedition_ends_at, current_sector);

                CREATE TABLE IF NOT EXISTS star_artifacts (
                    user_id INTEGER NOT NULL,
                    artifact_key TEXT NOT NULL,
                    quantity INTEGER NOT NULL DEFAULT 0,
                    first_found_at INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(user_id, artifact_key)
                );

                CREATE INDEX IF NOT EXISTS idx_star_artifacts_user
                    ON star_artifacts(user_id, artifact_key);

                CREATE TABLE IF NOT EXISTS broadcasts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    total INTEGER NOT NULL DEFAULT 0,
                    sent INTEGER NOT NULL DEFAULT 0,
                    failed INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    finished_at INTEGER
                );

                CREATE INDEX IF NOT EXISTS idx_users_op_banned_seen
                    ON users(op_completed, is_banned, last_seen);

                CREATE INDEX IF NOT EXISTS idx_users_ref_op_seen
                    ON users(referrer_id, op_completed, is_banned, last_seen);

                CREATE INDEX IF NOT EXISTS idx_users_balance_admin
                    ON users(is_banned, op_completed, balance, held_balance);

                CREATE INDEX IF NOT EXISTS idx_users_created
                    ON users(created_at);

                CREATE INDEX IF NOT EXISTS idx_withdrawals_user_status_time
                    ON withdrawals(user_id, status, created_at);

                CREATE INDEX IF NOT EXISTS idx_withdrawals_status_created
                    ON withdrawals(status, created_at);

                CREATE INDEX IF NOT EXISTS idx_withdrawals_status_processed
                    ON withdrawals(status, processed_at);

                CREATE INDEX IF NOT EXISTS idx_treasury_created
                    ON treasury_transactions(created_at);

                CREATE INDEX IF NOT EXISTS idx_botohub_logs_user_mode_time
                    ON botohub_logs(user_id, mode, created_at);

                CREATE INDEX IF NOT EXISTS idx_action_logs_created
                    ON action_logs(created_at);

                CREATE INDEX IF NOT EXISTS idx_op_sessions_created
                    ON op_sessions(created_at);

                CREATE INDEX IF NOT EXISTS idx_earning_events_created
                    ON earning_events(created_at);
                """
            )
            await self.migrate(db)
            await db.commit()

    async def migrate(self, db: aiosqlite.Connection) -> None:
        async def table_exists(table_name: str) -> bool:
            row = await db.execute_fetchone(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table_name,),
            )
            return row is not None

        if await table_exists("users"):
            columns = await db.execute_fetchall("PRAGMA table_info(users)")
            existing = {row["name"] for row in columns}
            user_migrations = {
                "username": "ALTER TABLE users ADD COLUMN username TEXT",
                "first_name": "ALTER TABLE users ADD COLUMN first_name TEXT",
                "language_code": "ALTER TABLE users ADD COLUMN language_code TEXT",
                "referrer_id": "ALTER TABLE users ADD COLUMN referrer_id INTEGER",
                "balance": "ALTER TABLE users ADD COLUMN balance REAL NOT NULL DEFAULT 0",
                "held_balance": "ALTER TABLE users ADD COLUMN held_balance REAL NOT NULL DEFAULT 0",
                "total_mined": "ALTER TABLE users ADD COLUMN total_mined REAL NOT NULL DEFAULT 0",
                "boost_until": "ALTER TABLE users ADD COLUMN boost_until INTEGER NOT NULL DEFAULT 0",
                "last_balance_update": "ALTER TABLE users ADD COLUMN last_balance_update INTEGER NOT NULL DEFAULT 0",
                "last_seen": "ALTER TABLE users ADD COLUMN last_seen INTEGER NOT NULL DEFAULT 0",
                "is_banned": "ALTER TABLE users ADD COLUMN is_banned INTEGER NOT NULL DEFAULT 0",
                "created_at": "ALTER TABLE users ADD COLUMN created_at INTEGER NOT NULL DEFAULT 0",
                "op_completed": "ALTER TABLE users ADD COLUMN op_completed INTEGER NOT NULL DEFAULT 0",
                "op_completed_at": "ALTER TABLE users ADD COLUMN op_completed_at INTEGER NOT NULL DEFAULT 0",
                "views_action_count": "ALTER TABLE users ADD COLUMN views_action_count INTEGER NOT NULL DEFAULT 0",
                "views_last_ad_at": "ALTER TABLE users ADD COLUMN views_last_ad_at INTEGER NOT NULL DEFAULT 0",
                "views_hi_sent_at": "ALTER TABLE users ADD COLUMN views_hi_sent_at INTEGER NOT NULL DEFAULT 0",
                "mining_stop_notified_at": "ALTER TABLE users ADD COLUMN mining_stop_notified_at INTEGER NOT NULL DEFAULT 0",
                "withdraw_frozen": "ALTER TABLE users ADD COLUMN withdraw_frozen INTEGER NOT NULL DEFAULT 0",
                "admin_note": "ALTER TABLE users ADD COLUMN admin_note TEXT",
                "country_code": "ALTER TABLE users ADD COLUMN country_code TEXT NOT NULL DEFAULT ''",
                "country_set_at": "ALTER TABLE users ADD COLUMN country_set_at INTEGER NOT NULL DEFAULT 0",
                "op_valid_until": "ALTER TABLE users ADD COLUMN op_valid_until INTEGER NOT NULL DEFAULT 0",
                "last_periodic_task_at": "ALTER TABLE users ADD COLUMN last_periodic_task_at INTEGER NOT NULL DEFAULT 0",
                "captcha_passed": "ALTER TABLE users ADD COLUMN captcha_passed INTEGER NOT NULL DEFAULT 0",
                "captcha_answer": "ALTER TABLE users ADD COLUMN captcha_answer TEXT",
                "captcha_question": "ALTER TABLE users ADD COLUMN captcha_question TEXT",
                "captcha_until": "ALTER TABLE users ADD COLUMN captcha_until INTEGER NOT NULL DEFAULT 0",
                "captcha_attempts": "ALTER TABLE users ADD COLUMN captcha_attempts INTEGER NOT NULL DEFAULT 0",
                "captcha_passed_at": "ALTER TABLE users ADD COLUMN captcha_passed_at INTEGER NOT NULL DEFAULT 0",
                "phone_verified": "ALTER TABLE users ADD COLUMN phone_verified INTEGER NOT NULL DEFAULT 0",
                "phone_number": "ALTER TABLE users ADD COLUMN phone_number TEXT",
                "phone_verified_at": "ALTER TABLE users ADD COLUMN phone_verified_at INTEGER NOT NULL DEFAULT 0",
            }
            for column, sql in user_migrations.items():
                if column not in existing:
                    await db.execute(sql)

        if await table_exists("withdrawals"):
            columns = await db.execute_fetchall("PRAGMA table_info(withdrawals)")
            existing = {row["name"] for row in columns}
            withdrawal_migrations = {
                "user_id": "ALTER TABLE withdrawals ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0",
                "target_username": "ALTER TABLE withdrawals ADD COLUMN target_username TEXT NOT NULL DEFAULT ''",
                "amount": "ALTER TABLE withdrawals ADD COLUMN amount REAL NOT NULL DEFAULT 0",
                "status": "ALTER TABLE withdrawals ADD COLUMN status TEXT NOT NULL DEFAULT 'pending'",
                "admin_id": "ALTER TABLE withdrawals ADD COLUMN admin_id INTEGER",
                "comment": "ALTER TABLE withdrawals ADD COLUMN comment TEXT",
                "created_at": "ALTER TABLE withdrawals ADD COLUMN created_at INTEGER NOT NULL DEFAULT 0",
                "processed_at": "ALTER TABLE withdrawals ADD COLUMN processed_at INTEGER",
                "phone_number": "ALTER TABLE withdrawals ADD COLUMN phone_number TEXT",
                "phone_verified_at": "ALTER TABLE withdrawals ADD COLUMN phone_verified_at INTEGER NOT NULL DEFAULT 0",
            }
            for column, sql in withdrawal_migrations.items():
                if column not in existing:
                    await db.execute(sql)


DB = Db(CONFIG.database_path)

# SQLite допускает только одного писателя за раз.
# Lock защищает начисление баланса от параллельных апдейтов и `database is locked`.
BALANCE_ACCRUAL_LOCK = asyncio.Lock()


OP_KEYS = {
    "trafix_token": "TRAFIX_BOT_KEY",
    "piarflow_token": "PIARFLOW_TOKEN",
    "tgrass_token": "TGRASS_TOKEN",
    "botohub_token": "BOTOHUB_TOKEN",
}


def server_token(key):
    return os.getenv(OP_KEYS[key], "").strip() or (
        os.getenv("BOTOHUB_OP_TOKEN", "").strip() if key == "botohub_token" else ""
    )


class Settings:
    def __init__(self, db: Db) -> None:
        self.db = db
        self.cache: dict[str, str] = {}
        self.loaded = False

    async def load(self) -> None:
        async with await self.db.connect() as db:
            rows = await db.execute_fetchall("SELECT key, value FROM settings")
        self.cache = {row["key"]: row["value"] for row in rows}
        self.loaded = True

    async def get(self, key: str) -> str:
        if not self.loaded:
            await self.load()
        if key in LOCKED:
            return LOCKED[key]
        if key in OP_KEYS:
            return self.cache.get(key, "").strip() or server_token(key)
        return self.cache.get(key, ENV_DEFAULTS.get(key, ""))

    async def set(self, key: str, value: str) -> None:
        async with await self.db.connect() as db:
            await db.execute(
                """
                INSERT INTO settings(key, value, updated_at)
                VALUES(?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, value, now_ts()),
            )
            await db.commit()
        self.cache[key] = value
        self.loaded = True
        invalidate_admin_cache()

    async def number(self, key: str, default: float) -> float:
        value = await self.get(key)
        return safe_float(value, default)

    async def integer(self, key: str, default: int) -> int:
        value = await self.get(key)
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return default

    async def enabled(self, key: str, default: bool = False) -> bool:
        value = (await self.get(key)).strip().lower()
        if not value:
            return default
        return value in {"1", "true", "yes", "on", "да", "вкл"}


SETTINGS = Settings(DB)

ADMIN_CACHE: dict[str, tuple[int, Any]] = {}


def invalidate_admin_cache(prefix: str | None = None) -> None:
    if prefix is None:
        ADMIN_CACHE.clear()
        return
    for key in list(ADMIN_CACHE):
        if key.startswith(prefix):
            ADMIN_CACHE.pop(key, None)


async def cached_admin_value(
    key: str,
    factory: Any,
    *,
    ttl_key: str = "admin_cache_ttl_seconds",
    default_ttl: int = 20,
    force: bool = False,
) -> Any:
    ttl = max(await SETTINGS.integer(ttl_key, default_ttl), 0)
    ts = now_ts()
    if not force and ttl > 0:
        cached = ADMIN_CACHE.get(key)
        if cached and ts - cached[0] <= ttl:
            return cached[1]
    value = await factory()
    if ttl > 0:
        ADMIN_CACHE[key] = (ts, value)
    return value


class TgrassClient:
    def __init__(self, settings: Settings, db: Db) -> None:
        self.settings = settings
        self.db = db

    async def get_offers(
        self,
        tg_user: Any,
        *,
        mode: str = "required_op",
        offers_limit: int | None = None,
    ) -> dict[str, Any]:
        token = (await self.settings.get("tgrass_token")).strip()
        url = (await self.settings.get("tgrass_url")).strip() or TGRASS_DEFAULT_URL
        if not token:
            raise RuntimeError("Токен Tgrass не настроен")

        payload: dict[str, Any] = {
            "tg_user_id": int(tg_user.id),
            "tg_login": getattr(tg_user, "username", None),
            "lang": getattr(tg_user, "language_code", None) or "ru",
            "is_premium": bool(getattr(tg_user, "is_premium", False)),
        }
        if offers_limit is None:
            limit_setting = (await self.settings.get("tgrass_offers_limit")).strip()
            if limit_setting:
                try:
                    offers_limit = max(int(float(limit_setting)), 1)
                except ValueError:
                    offers_limit = None
        if offers_limit:
            payload["offers_limit"] = offers_limit

        headers = {
            "accept": "application/json",
            "Content-Type": "application/json",
            "Auth": token,
        }

        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    url, json=payload, headers=headers, allow_redirects=False
                ) as resp:
                    if resp.status != 200:
                        raise RuntimeError(f"Tgrass HTTP {resp.status}")
                    data = parse_json(await resp.text())
                    status = str(data.get("status", "")).lower()
                    await self.log(
                        int(tg_user.id),
                        mode,
                        status in {"ok", "no_offers"},
                        data,
                        None if status in {"ok", "no_offers"} else status,
                    )
                    return data
        except Exception as exc:
            await self.log(int(tg_user.id), mode, False, None, str(exc))
            raise

    async def reset_offers(self, user_id: int) -> dict[str, Any]:
        token = (await self.settings.get("tgrass_token")).strip()
        url = (
            await self.settings.get("tgrass_reset_url")
        ).strip() or TGRASS_RESET_DEFAULT_URL
        if not token:
            raise RuntimeError("Токен Tgrass не настроен")

        headers = {
            "accept": "application/json",
            "Content-Type": "application/json",
            "Auth": token,
        }
        payload = {"tg_user_id": int(user_id)}
        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    url, json=payload, headers=headers, allow_redirects=False
                ) as resp:
                    text = await resp.text()
                    data = parse_json(text)
                    if resp.status != 200:
                        raise RuntimeError(
                            f"Tgrass reset HTTP {resp.status}: {text[:300]}"
                        )
                    await self.log(user_id, "tgrass_reset", True, data, None)
                    return data
        except Exception as exc:
            await self.log(user_id, "tgrass_reset", False, None, str(exc))
            raise

    async def log(
        self,
        user_id: int,
        mode: str,
        success: bool,
        response: dict[str, Any] | None,
        error: str | None,
    ) -> None:
        async with await self.db.connect() as db:
            await db.execute(
                """
                INSERT INTO botohub_logs(
                    user_id, mode, success, response_json, error, created_at
                ) VALUES(?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    mode,
                    int(success),
                    json.dumps(response, ensure_ascii=False) if response else None,
                    error,
                    now_ts(),
                ),
            )
            await db.commit()


TGRASS = TgrassClient(SETTINGS, DB)


class BotoHubOpClient:
    def __init__(self, settings: Settings, db: Db) -> None:
        self.settings = settings
        self.db = db

    async def get_tasks(
        self,
        tg_user: Any,
        *,
        mode: str,
        is_task: bool = False,
        skip: bool = False,
        extended: bool = False,
        max_op: int | None = None,
    ) -> dict[str, Any]:
        token = (await self.settings.get("botohub_token")).strip()
        url = (await self.settings.get("botohub_url")).strip() or BOTOHUB_OP_DEFAULT_URL
        if not token:
            raise RuntimeError("Токен BotoHub ОП не настроен")

        payload: dict[str, Any] = {"chat_id": int(tg_user.id)}
        if extended:
            url = BOTOHUB_OP_DEFAULT_URL + "-extended"
            payload["only_has_check"] = True
            if max_op:
                payload["max_op"] = max_op
        if is_task:
            payload["is_task"] = True
        if skip:
            payload["skip"] = True

        headers = {
            "accept": "application/json",
            "Content-Type": "application/json",
            "Auth": token,
        }

        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    url, json=payload, headers=headers, allow_redirects=False
                ) as resp:
                    if resp.status != 200:
                        raise RuntimeError(f"BotoHub OP HTTP {resp.status}")
                    data = parse_json(await resp.text())
                    await self.log(int(tg_user.id), mode, True, data, None)
                    return data
        except Exception as exc:
            await self.log(int(tg_user.id), mode, False, None, str(exc))
            raise

    async def log(
        self,
        user_id: int,
        mode: str,
        success: bool,
        response: dict[str, Any] | None,
        error: str | None,
    ) -> None:
        async with await self.db.connect() as db:
            await db.execute(
                """
                INSERT INTO botohub_logs(
                    user_id, mode, success, response_json, error, created_at
                ) VALUES(?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    mode,
                    int(success),
                    json.dumps(response, ensure_ascii=False) if response else None,
                    error,
                    now_ts(),
                ),
            )
            await db.commit()


BOTOHUB_OP = BotoHubOpClient(SETTINGS, DB)


class PiarFlowClient:
    def __init__(self, settings: Settings, db: Db) -> None:
        self.settings = settings
        self.db = db

    async def _request(
        self,
        endpoint: str,
        payload: dict[str, Any],
        *,
        user_id: int,
        mode: str,
    ) -> dict[str, Any]:
        token = (await self.settings.get("piarflow_token")).strip()
        base_url = (
            (await self.settings.get("piarflow_base_url")).strip()
            or PIARFLOW_DEFAULT_BASE_URL
        ).rstrip("/")
        if not token:
            raise RuntimeError("Токен PiarFlow не настроен")

        headers = {
            "accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        }
        url = f"{base_url}/{endpoint.lstrip('/')}"

        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    url, json=payload, headers=headers, allow_redirects=False
                ) as resp:
                    text = await resp.text()
                    if resp.status != 200:
                        raise RuntimeError(f"PiarFlow HTTP {resp.status}")
                    if len(token) > 10 and token in text:
                        raise RuntimeError("Unexpected credential in PiarFlow response")
                    data = parse_json(text)
                    status = str(data.get("status", "")).lower()
                    success = status in {"ok", "register"}
                    await self.log(
                        user_id,
                        mode,
                        success,
                        data,
                        None if success else status or f"HTTP {resp.status}",
                    )
                    return data
        except Exception as exc:
            await self.log(user_id, mode, False, None, str(exc))
            raise

    async def get_sponsors(
        self,
        tg_user: Any,
        chat_id: int,
        *,
        mode: str,
        max_sponsors: int | None = None,
    ) -> dict[str, Any]:
        if max_sponsors is None:
            max_sponsors = max(
                await self.settings.integer("piarflow_max_sponsors", 5), 1
            )
        payload = {
            "user_id": int(tg_user.id),
            "chat_id": int(chat_id),
            "max_sponsors": int(max_sponsors),
        }
        return await self._request(
            "sponsors",
            payload,
            user_id=int(tg_user.id),
            mode=mode,
        )

    async def check_sponsors(
        self,
        user_id: int,
        links: list[str],
        *,
        mode: str,
    ) -> dict[str, Any]:
        payload = {"user_id": int(user_id), "links": links}
        return await self._request(
            "sponsors/check",
            payload,
            user_id=int(user_id),
            mode=mode,
        )

    async def check_user(
        self,
        user_id: int,
        *,
        mode: str = "check_user",
    ) -> dict[str, Any]:
        """Check PiarFlow user by user_id. Returns API response.

        The endpoint /users/check returns a JSON with keys:
        status, user_id, exists, is_fake.
        """
        payload = {"user_id": int(user_id)}
        return await self._request(
            "users/check",
            payload,
            user_id=int(user_id),
            mode=mode,
        )

    async def log(
        self,
        user_id: int,
        mode: str,
        success: bool,
        response: dict[str, Any] | None,
        error: str | None,
    ) -> None:
        async with await self.db.connect() as db:
            await db.execute(
                """
                INSERT INTO botohub_logs(
                    user_id, mode, success, response_json, error, created_at
                ) VALUES(?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    mode,
                    int(success),
                    json.dumps(response, ensure_ascii=False) if response else None,
                    error,
                    now_ts(),
                ),
            )
            await db.commit()


PIARFLOW = PiarFlowClient(SETTINGS, DB)


def normalize_op_provider(value: str) -> str:
    value = (value or "").strip().lower()
    if value in {"piarflow", "piar", "pf"}:
        return "piarflow"
    if value in {"botohub", "boto", "bh", "botohub_op"}:
        return "botohub"
    return "tgrass"


async def selected_op_provider() -> str:
    primary = normalize_op_provider(await SETTINGS.get("op_provider"))
    for name in (primary, *NAMES):
        if (await SETTINGS.get(name + "_token")).strip():
            return name
    return primary


async def fallback_op_provider() -> str | None:
    name = (await SETTINGS.get("op_fallback_provider")).lower().strip()
    if name in NAMES and name != await selected_op_provider():
        return name
    return None


async def save_op_session(
    user_id: int,
    provider: str,
    mode: str,
    links: list[str],
    response: dict[str, Any] | None = None,
) -> int:
    ts = now_ts()
    async with await DB.connect() as db:
        await db.execute(
            """
            UPDATE op_sessions
            SET status = 'replaced', checked_at = ?
            WHERE user_id = ? AND provider = ? AND mode = ? AND status = 'pending'
            """,
            (ts, user_id, provider, mode),
        )
        cursor = await db.execute(
            """
            INSERT INTO op_sessions(
                user_id, provider, mode, links_json, status, response_json, created_at
            ) VALUES(?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                user_id,
                provider,
                mode,
                json.dumps(links, ensure_ascii=False),
                json.dumps(response, ensure_ascii=False) if response else None,
                ts,
            ),
        )
        session_id = int(cursor.lastrowid)
        await db.commit()
    return session_id


async def get_latest_op_session(
    user_id: int,
    provider: str,
    mode: str,
) -> dict[str, Any] | None:
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT * FROM op_sessions
            WHERE user_id = ? AND provider = ? AND mode = ? AND status = 'pending'
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (user_id, provider, mode),
        )
    if not row:
        return None
    item = dict(row)
    try:
        item["links"] = json.loads(item.get("links_json") or "[]")
    except json.JSONDecodeError:
        item["links"] = []
    return item


async def finish_op_session(
    session_id: int,
    status: str,
    response: dict[str, Any] | None = None,
) -> None:
    async with await DB.connect() as db:
        await db.execute(
            """
            UPDATE op_sessions
            SET status = ?, checked_at = ?, response_json = ?
            WHERE id = ?
            """,
            (
                status,
                now_ts(),
                json.dumps(response, ensure_ascii=False) if response else None,
                session_id,
            ),
        )
        await db.commit()


BOTOHUB_VIEW_CODES: dict[int, str] = {
    1: "Success",
    2: "RevokedTokenError",
    3: "UserForbiddenError",
    4: "ToManyRequestsError",
    5: "OtherBotApiError",
    6: "OtherError",
    7: "AdLimited",
    8: "NoAds",
    9: "BotIsNotEnabled",
    10: "Banned",
    11: "InReview",
}


class BotoHubViewsClient:
    def __init__(self, settings: Settings, db: Db) -> None:
        self.settings = settings
        self.db = db

    async def send_ad(self, user_id: int, is_hi: bool = False) -> dict[str, Any]:
        token = (await self.settings.get("botohub_views_token")).strip()
        url = (
            await self.settings.get("botohub_views_url")
        ).strip() or BOTOHUB_VIEWS_DEFAULT_URL
        if not token:
            raise RuntimeError("Токен BotoHub Views не настроен")

        payload = {"SendToChatId": user_id, "hi": bool(is_hi)}
        headers = {"Authorization": token, "Content-Type": "application/json"}

        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    url, json=payload, headers=headers, allow_redirects=False
                ) as resp:
                    text = await resp.text()
                    data = parse_json(text)
                    result_code = int(data.get("SendPostResult", 0) or 0)
                    data["ResultName"] = BOTOHUB_VIEW_CODES.get(result_code, "Unknown")
                    if resp.status != 200:
                        raise RuntimeError(
                            f"BotoHub Views HTTP {resp.status}: {text[:300]}"
                        )
                    await self.log(
                        user_id,
                        "views_hi" if is_hi else "views_ad",
                        result_code == 1,
                        data,
                        None if result_code == 1 else data["ResultName"],
                    )
                    return data
        except Exception as exc:
            await self.log(
                user_id,
                "views_hi" if is_hi else "views_ad",
                False,
                None,
                str(exc),
            )
            raise

    async def log(
        self,
        user_id: int,
        mode: str,
        success: bool,
        response: dict[str, Any] | None,
        error: str | None,
    ) -> None:
        async with await self.db.connect() as db:
            await db.execute(
                """
                INSERT INTO botohub_logs(
                    user_id, mode, success, response_json, error, created_at
                ) VALUES(?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    mode,
                    int(success),
                    json.dumps(response, ensure_ascii=False) if response else None,
                    error,
                    now_ts(),
                ),
            )
            await db.commit()


BOTOHUB_VIEWS = BotoHubViewsClient(SETTINGS, DB)


def now_ts() -> int:
    return int(time.time())


def parse_json(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Некорректный JSON: {text[:300]}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("Сервис вернул не объект JSON")
    return data


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if isinstance(value, str):
            value = value.replace(",", ".").strip()
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError, OverflowError):
        return default


def safe_bool(value: Any, default: bool = False) -> bool:
    """Convert API/config values to bool safely.

    Important for external APIs: bool("false") is True in Python, so direct
    bool(value) is unsafe for string payloads.
    """
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if not normalized:
            return default
        if normalized in {"1", "true", "yes", "on", "да", "вкл", "y"}:
            return True
        if normalized in {"0", "false", "no", "off", "нет", "выкл", "n"}:
            return False
    return default


def format_amount(value: float, max_digits: int = 4) -> str:
    rounded = round(float(value), max_digits)
    text = f"{rounded:.{max_digits}f}".rstrip("0").rstrip(".")
    return text or "0"


def format_duration(seconds: int) -> str:
    total_minutes = max((int(seconds) + 59) // 60, 1)
    hours, minutes = divmod(total_minutes, 60)
    if hours and minutes:
        return f"{hours} ч. {minutes} мин."
    if hours:
        return f"{hours} ч."
    return f"{minutes} мин."


# ---------------------------------------------------------------------------
# Star Expeditions: sectors, heat, station, artifacts and global anomalies.
# ---------------------------------------------------------------------------

STAR_SECTORS: dict[str, dict[str, Any]] = {
    "quiet_belt": {
        "title": "🪐 Тихий пояс",
        "short": "Тихий пояс",
        "description": "Стабильная зона для спокойной добычи без риска перегрева.",
        "duration": 2 * 3600,
        "income_mult": 1.00,
        "heat_per_hour": 0.8,
        "artifact_chance": 0.03,
        "risk": "низкий",
    },
    "meteor_stream": {
        "title": "☄️ Метеоритный поток",
        "short": "Метеоритный поток",
        "description": "Быстрая добыча и шанс найти осколки кометы. Нагрев заметный.",
        "duration": 3 * 3600,
        "income_mult": 1.55,
        "heat_per_hour": 8.0,
        "artifact_chance": 0.12,
        "risk": "средний",
    },
    "dark_zone": {
        "title": "🌑 Тёмная зона",
        "short": "Тёмная зона",
        "description": "Опасный сектор с высокой добычей и лучшим шансом редких находок.",
        "duration": 4 * 3600,
        "income_mult": 2.05,
        "heat_per_hour": 13.0,
        "artifact_chance": 0.18,
        "risk": "высокий",
    },
    "ice_field": {
        "title": "🧊 Ледяное поле",
        "short": "Ледяное поле",
        "description": "Зона обслуживания. Добыча ниже, зато станция активно охлаждается.",
        "duration": 2 * 3600,
        "income_mult": 0.70,
        "heat_per_hour": -12.0,
        "artifact_chance": 0.05,
        "risk": "низкий",
    },
}

STAR_STATION_MODULES: dict[str, dict[str, Any]] = {
    "drill": {
        "title": "⚙️ Буровое ядро",
        "column": "drill_level",
        "base_cost": 35,
        "description": "+4% к добыче за уровень.",
    },
    "radiator": {
        "title": "❄️ Радиатор",
        "column": "radiator_level",
        "base_cost": 30,
        "description": "Снижает нагрев и ускоряет охлаждение.",
    },
    "scanner": {
        "title": "📡 Сканер",
        "column": "scanner_level",
        "base_cost": 40,
        "description": "+2% к шансу артефакта за уровень.",
    },
    "collector": {
        "title": "🧲 Сборщик",
        "column": "collector_level",
        "base_cost": 45,
        "description": "+3% к шансу артефакта за уровень.",
    },
    "stabilizer": {
        "title": "🛡 Стабилизатор",
        "column": "stabilizer_level",
        "base_cost": 50,
        "description": "Снижает штрафы от перегрева.",
    },
}

STAR_ARTIFACTS: dict[str, dict[str, Any]] = {
    "comet_shard": {
        "title": "🔹 Осколок кометы",
        "description": "+3% к добыче в Метеоритном потоке за штуку, максимум +15%.",
        "weight": 42,
    },
    "coolant_crystal": {
        "title": "🧊 Кристалл холода",
        "description": "Снижает весь нагрев станции на 2% за штуку, максимум 12%.",
        "weight": 30,
    },
    "old_circuit": {
        "title": "🛰 Плата старого спутника",
        "description": "+1% к общей добыче за штуку, максимум +8%.",
        "weight": 22,
    },
    "mirror_lens": {
        "title": "🪞 Зеркальная линза",
        "description": "Усиливает бонус глобальной аномалии на 3% за штуку, максимум 12%.",
        "weight": 12,
    },
    "black_beacon": {
        "title": "⚫ Чёрный маяк",
        "description": "Редкий артефакт. Увеличивает шанс особых находок в Тёмной зоне.",
        "weight": 4,
    },
}

STAR_ANOMALIES: tuple[dict[str, Any], ...] = (
    {
        "key": "meteor_rain",
        "title": "☄️ Метеоритный дождь",
        "description": "+35% к добыче в Метеоритном потоке, но нагрев x1.25.",
        "sector_key": "meteor_stream",
        "income_mult": 1.35,
        "heat_factor": 1.25,
        "artifact_bonus": 0.05,
    },
    {
        "key": "cold_silence",
        "title": "🧊 Холодная тишина",
        "description": "Все сектора греют станцию на 35% слабее. Ледяное поле даёт +20% добычи.",
        "sector_key": None,
        "income_mult": 1.00,
        "heat_factor": 0.65,
        "artifact_bonus": 0.02,
        "bonus_sector_key": "ice_field",
        "bonus_sector_mult": 1.20,
    },
    {
        "key": "void_pulse",
        "title": "🌑 Импульс бездны",
        "description": "+45% к добыче в Тёмной зоне и +8% к редким находкам. Нагрев x1.35.",
        "sector_key": "dark_zone",
        "income_mult": 1.45,
        "heat_factor": 1.35,
        "artifact_bonus": 0.08,
    },
    {
        "key": "mirror_storm",
        "title": "🪞 Зеркальная буря",
        "description": "+12% к добыче во всех секторах. Зеркальные линзы усиливают эффект.",
        "sector_key": None,
        "income_mult": 1.12,
        "heat_factor": 1.00,
        "artifact_bonus": 0.03,
    },
)

STAR_ANOMALY_PERIOD_SECONDS = 6 * 3600
STAR_STATION_MAX_LEVEL = 10


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(min(float(value), maximum), minimum)


def active_star_anomaly(ts: int | None = None) -> dict[str, Any]:
    """Return deterministic global anomaly for the current 6-hour window."""
    current_ts = int(ts or now_ts())
    window = current_ts // STAR_ANOMALY_PERIOD_SECONDS
    rng = random.Random(window + 83017)
    anomaly = dict(rng.choice(STAR_ANOMALIES))
    started_at = window * STAR_ANOMALY_PERIOD_SECONDS
    anomaly["started_at"] = started_at
    anomaly["ends_at"] = started_at + STAR_ANOMALY_PERIOD_SECONDS
    return anomaly


def anomaly_applies_to_sector(anomaly: dict[str, Any], sector_key: str) -> bool:
    required_sector = anomaly.get("sector_key")
    return required_sector is None or required_sector == sector_key


def sector_title(sector_key: str) -> str:
    return str(STAR_SECTORS.get(sector_key, STAR_SECTORS["quiet_belt"])["title"])


def module_upgrade_cost(module_key: str, current_level: int) -> int:
    module = STAR_STATION_MODULES[module_key]
    next_level = max(int(current_level or 1) + 1, 2)
    return int(round(float(module["base_cost"]) * (next_level**1.65)))


def default_star_mining_profile(user_id: int) -> dict[str, Any]:
    ts = now_ts()
    return {
        "user_id": user_id,
        "heat": 0.0,
        "drill_level": 1,
        "radiator_level": 1,
        "scanner_level": 1,
        "collector_level": 1,
        "stabilizer_level": 1,
        "current_sector": "quiet_belt",
        "expedition_started_at": 0,
        "expedition_ends_at": 0,
        "last_sector_reward_at": 0,
        "created_at": ts,
        "updated_at": ts,
    }


async def load_star_mining_profile(user_id: int) -> dict[str, Any]:
    async with await DB.connect() as conn:
        row = await conn.execute_fetchone(
            "SELECT * FROM star_mining_profiles WHERE user_id = ?",
            (user_id,),
        )
    return dict(row) if row else default_star_mining_profile(user_id)


async def ensure_star_mining_profile(
    user_id: int, db: aiosqlite.Connection | None = None
) -> dict[str, Any]:
    """Create and return star expedition profile for a user."""
    ts = now_ts()

    async def _ensure(conn: aiosqlite.Connection) -> dict[str, Any]:
        row = await conn.execute_fetchone(
            "SELECT * FROM star_mining_profiles WHERE user_id = ?",
            (user_id,),
        )
        if row:
            return dict(row)
        await conn.execute(
            """
            INSERT INTO star_mining_profiles(
                user_id, heat, drill_level, radiator_level, scanner_level,
                collector_level, stabilizer_level, current_sector,
                expedition_started_at, expedition_ends_at, last_sector_reward_at,
                created_at, updated_at
            ) VALUES(?, 0, 1, 1, 1, 1, 1, 'quiet_belt', 0, 0, 0, ?, ?)
            """,
            (user_id, ts, ts),
        )
        return default_star_mining_profile(user_id)

    if db is not None:
        return await _ensure(db)
    async with await DB.connect() as conn:
        profile = await _ensure(conn)
        await conn.commit()
        return profile


async def get_user_artifacts(
    user_id: int, db: aiosqlite.Connection | None = None
) -> dict[str, int]:
    async def _load(conn: aiosqlite.Connection) -> dict[str, int]:
        rows = await conn.execute_fetchall(
            "SELECT artifact_key, quantity FROM star_artifacts WHERE user_id = ?",
            (user_id,),
        )
        return {str(row["artifact_key"]): int(row["quantity"] or 0) for row in rows}

    if db is not None:
        return await _load(db)
    async with await DB.connect() as conn:
        return await _load(conn)


def artifact_quantity(artifacts: dict[str, int], key: str) -> int:
    return max(int(artifacts.get(key, 0) or 0), 0)


async def add_user_artifact(
    db: aiosqlite.Connection,
    user_id: int,
    artifact_key: str,
    quantity: int = 1,
) -> None:
    if artifact_key not in STAR_ARTIFACTS:
        return
    ts = now_ts()
    quantity = max(int(quantity or 0), 1)
    await db.execute(
        """
        INSERT INTO star_artifacts(user_id, artifact_key, quantity, first_found_at, updated_at)
        VALUES(?, ?, ?, ?, ?)
        ON CONFLICT(user_id, artifact_key) DO UPDATE SET
            quantity = quantity + excluded.quantity,
            updated_at = excluded.updated_at
        """,
        (user_id, artifact_key, quantity, ts, ts),
    )


def choose_artifact_for_sector(sector_key: str) -> str:
    weights: list[tuple[str, int]] = []
    for key, item in STAR_ARTIFACTS.items():
        weight = int(item.get("weight", 1) or 1)
        if sector_key == "meteor_stream" and key == "comet_shard":
            weight += 24
        if sector_key == "ice_field" and key == "coolant_crystal":
            weight += 28
        if sector_key == "dark_zone" and key in {"mirror_lens", "black_beacon"}:
            weight += 18
        weights.append((key, max(weight, 1)))
    total = sum(weight for _key, weight in weights)
    pick = random.randint(1, total)
    cursor = 0
    for key, weight in weights:
        cursor += weight
        if pick <= cursor:
            return key
    return weights[0][0]


def active_sector_key(profile: dict[str, Any], ts: int | None = None) -> str:
    current_ts = int(ts or now_ts())
    sector_key = str(profile.get("current_sector") or "quiet_belt")
    if sector_key not in STAR_SECTORS:
        return "quiet_belt"
    ends_at = int(profile.get("expedition_ends_at") or 0)
    if ends_at > current_ts:
        return sector_key
    return "quiet_belt"


def expedition_remaining(profile: dict[str, Any], ts: int | None = None) -> int:
    current_ts = int(ts or now_ts())
    return max(int(profile.get("expedition_ends_at") or 0) - current_ts, 0)


async def star_game_speed_multiplier(
    user_id: int, sector_key: str | None = None
) -> float:
    profile = await load_star_mining_profile(user_id)
    artifacts = await get_user_artifacts(user_id)
    current_ts = now_ts()
    sector_key = sector_key or active_sector_key(profile, current_ts)
    sector = STAR_SECTORS.get(sector_key, STAR_SECTORS["quiet_belt"])
    anomaly = active_star_anomaly(current_ts)

    multiplier = float(sector["income_mult"])
    multiplier *= 1.0 + (max(int(profile.get("drill_level", 1) or 1), 1) - 1) * 0.04
    multiplier *= 1.0 + min(artifact_quantity(artifacts, "old_circuit") * 0.01, 0.08)

    if sector_key == "meteor_stream":
        multiplier *= 1.0 + min(
            artifact_quantity(artifacts, "comet_shard") * 0.03, 0.15
        )

    if anomaly_applies_to_sector(anomaly, sector_key):
        anomaly_mult = float(anomaly.get("income_mult", 1.0) or 1.0)
        if anomaly_mult > 1.0:
            anomaly_mult += min(
                artifact_quantity(artifacts, "mirror_lens") * 0.03, 0.12
            )
        multiplier *= anomaly_mult

    if anomaly.get("bonus_sector_key") == sector_key:
        multiplier *= float(anomaly.get("bonus_sector_mult", 1.0) or 1.0)

    heat = float(profile.get("heat", 0.0) or 0.0)
    stabilizer = max(int(profile.get("stabilizer_level", 1) or 1), 1)
    if heat >= 80.0:
        raw_penalty = min((heat - 80.0) / 20.0 * 0.35, 0.35)
        penalty = raw_penalty * max(0.35, 1.0 - (stabilizer - 1) * 0.07)
        multiplier *= max(1.0 - penalty, 0.35)

    return max(multiplier, 0.05)


async def star_game_heat_delta(
    profile: dict[str, Any],
    artifacts: dict[str, int],
    sector_key: str,
    hours: float,
) -> float:
    sector = STAR_SECTORS.get(sector_key, STAR_SECTORS["quiet_belt"])
    anomaly = active_star_anomaly()
    heat_per_hour = float(sector.get("heat_per_hour", 0.0) or 0.0)
    if anomaly_applies_to_sector(anomaly, sector_key):
        heat_per_hour *= float(anomaly.get("heat_factor", 1.0) or 1.0)
    radiator = max(int(profile.get("radiator_level", 1) or 1), 1)
    coolant_reduction = 1.0 - min(
        artifact_quantity(artifacts, "coolant_crystal") * 0.02, 0.12
    )
    delta = heat_per_hour * max(hours, 0.0) * coolant_reduction
    # Passive cooling from radiators works even in hot sectors.
    delta -= (radiator - 1) * 1.15 * max(hours, 0.0)
    return delta


async def process_star_expedition_accrual(
    db: aiosqlite.Connection,
    user_id: int,
    *,
    period_start: int,
    period_end: int,
    earned: float,
) -> None:
    profile = await ensure_star_mining_profile(user_id, db)
    artifacts = await get_user_artifacts(user_id, db)
    ends_at = int(profile.get("expedition_ends_at") or 0)
    sector_key = str(profile.get("current_sector") or "quiet_belt")
    if sector_key not in STAR_SECTORS:
        sector_key = "quiet_belt"

    active_until = min(period_end, ends_at) if ends_at > period_start else period_end
    effective_sector = sector_key if ends_at > period_start else "quiet_belt"
    hours = max(active_until - period_start, 0) / 3600
    if hours <= 0:
        hours = max(period_end - period_start, 0) / 3600
        effective_sector = "quiet_belt"

    heat = float(profile.get("heat", 0.0) or 0.0)
    heat += await star_game_heat_delta(profile, artifacts, effective_sector, hours)
    heat = clamp(heat, 0.0, 100.0)

    # Completed expedition: award an artifact once. Reward is automatic to keep
    # mobile UX simple: user receives the find on the next balance refresh.
    completed = (
        ends_at > 0
        and ends_at <= period_end
        and int(profile.get("last_sector_reward_at") or 0) < ends_at
    )
    if completed:
        sector = STAR_SECTORS.get(sector_key, STAR_SECTORS["quiet_belt"])
        anomaly = active_star_anomaly(ends_at)
        scanner = max(int(profile.get("scanner_level", 1) or 1), 1)
        collector = max(int(profile.get("collector_level", 1) or 1), 1)
        chance = float(sector.get("artifact_chance", 0.0) or 0.0)
        chance += (scanner - 1) * 0.02 + (collector - 1) * 0.03
        if anomaly_applies_to_sector(anomaly, sector_key):
            chance += float(anomaly.get("artifact_bonus", 0.0) or 0.0)
        if (
            sector_key == "dark_zone"
            and artifact_quantity(artifacts, "black_beacon") > 0
        ):
            chance += 0.05
        chance = clamp(chance, 0.0, 0.65)
        if random.random() < chance:
            artifact_key = choose_artifact_for_sector(sector_key)
            await add_user_artifact(db, user_id, artifact_key, 1)
            await db.execute(
                """
                INSERT INTO earning_events(user_id, amount, kind, created_at)
                VALUES(?, 0, ?, ?)
                """,
                (user_id, f"artifact:{artifact_key}", now_ts()),
            )
        await db.execute(
            """
            UPDATE star_mining_profiles
            SET last_sector_reward_at = ?, current_sector = 'quiet_belt',
                expedition_started_at = 0, expedition_ends_at = 0,
                updated_at = ?
            WHERE user_id = ?
            """,
            (ends_at, now_ts(), user_id),
        )

    if heat >= 100.0:
        # Overheat is a soft failure: the station discharges and mining continues,
        # but the user loses momentum because heat is set to a dangerous value.
        heat = 86.0
        await db.execute(
            """
            INSERT INTO earning_events(user_id, amount, kind, created_at)
            VALUES(?, 0, 'overheat', ?)
            """,
            (user_id, now_ts()),
        )

    await db.execute(
        """
        UPDATE star_mining_profiles
        SET heat = ?, updated_at = ?
        WHERE user_id = ?
        """,
        (heat, now_ts(), user_id),
    )


async def star_status_line(user_id: int) -> str:
    profile = await ensure_star_mining_profile(user_id)
    current_ts = now_ts()
    sector_key = active_sector_key(profile, current_ts)
    remaining = expedition_remaining(profile, current_ts)
    anomaly = active_star_anomaly(current_ts)
    sector = STAR_SECTORS.get(sector_key, STAR_SECTORS["quiet_belt"])
    heat = float(profile.get("heat", 0.0) or 0.0)
    station_level = sum(
        int(profile.get(STAR_STATION_MODULES[key]["column"], 1) or 1)
        for key in STAR_STATION_MODULES
    )
    expedition_text = (
        f"{h(sector['short'])}, ещё {h(format_duration(remaining))}"
        if remaining > 0
        else "нет активной экспедиции"
    )
    return (
        f"\n\n<b>Звёздные экспедиции</b>\n"
        f"├ Сектор — <b>{expedition_text}</b>\n"
        f"├ Нагрев станции — <b>{format_amount(heat, 1)}%</b>\n"
        f"├ Уровень станции — <b>{station_level}</b>\n"
        f"└ Аномалия — <b>{h(str(anomaly['title']))}</b> до {h(format_duration(int(anomaly['ends_at']) - current_ts))}"
    )


async def star_sectors_text(user_id: int) -> str:
    await accrue_balance(user_id)
    profile = await ensure_star_mining_profile(user_id)
    current_ts = now_ts()
    remaining = expedition_remaining(profile, current_ts)
    anomaly = active_star_anomaly(current_ts)
    header = (
        "<b>🪐 Карта секторов</b>\n\n"
        f"Станция: нагрев <b>{format_amount(float(profile.get('heat', 0.0) or 0.0), 1)}%</b>.\n"
        f"Глобальная аномалия: <b>{h(str(anomaly['title']))}</b>\n"
        f"{h(str(anomaly['description']))}\n\n"
    )
    if remaining > 0:
        sector_key = str(profile.get("current_sector") or "quiet_belt")
        return (
            header
            + f"Текущая экспедиция: <b>{h(STAR_SECTORS.get(sector_key, STAR_SECTORS['quiet_belt'])['title'])}</b>\n"
            f"До завершения: <b>{h(format_duration(remaining))}</b>\n\n"
            "Новый сектор можно выбрать после завершения экспедиции."
        )
    lines = [header, "Выберите сектор для следующей экспедиции:\n"]
    for key, sector in STAR_SECTORS.items():
        mult = float(sector["income_mult"])
        if anomaly_applies_to_sector(anomaly, key):
            mult *= float(anomaly.get("income_mult", 1.0) or 1.0)
        if anomaly.get("bonus_sector_key") == key:
            mult *= float(anomaly.get("bonus_sector_mult", 1.0) or 1.0)
        lines.append(
            f"<b>{h(sector['title'])}</b>\n"
            f"├ Время: {h(format_duration(int(sector['duration'])))}\n"
            f"├ Доход: x{format_amount(mult, 2)}\n"
            f"├ Нагрев: {format_amount(float(sector['heat_per_hour']), 1)}%/час\n"
            f"└ Риск: {h(sector['risk'])}\n"
        )
    return "\n".join(lines)


async def star_sectors_keyboard(user_id: int) -> InlineKeyboardMarkup:
    profile = await ensure_star_mining_profile(user_id)
    remaining = expedition_remaining(profile)
    rows: list[list[InlineKeyboardButton]] = []
    if remaining <= 0:
        for key, sector in STAR_SECTORS.items():
            rows.append(
                [
                    ibutton(
                        f"Отправить: {sector['short']}",
                        callback_data=f"game:sector:{key}",
                    )
                ]
            )
    rows.append(
        [
            ibutton("⚙️ Станция", callback_data="game:station"),
            ibutton("🧩 Артефакты", callback_data="game:artifacts"),
        ]
    )
    rows.append([ibutton("◁ В меню", callback_data="menu:refresh")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def start_star_sector(user_id: int, sector_key: str) -> tuple[bool, str]:
    if sector_key not in STAR_SECTORS:
        return False, "Сектор не найден."
    await accrue_balance(user_id)
    profile = await ensure_star_mining_profile(user_id)
    remaining = expedition_remaining(profile)
    if remaining > 0:
        return False, f"Экспедиция уже активна. Осталось: {format_duration(remaining)}."
    sector = STAR_SECTORS[sector_key]
    ts = now_ts()
    ends_at = ts + int(sector["duration"])
    async with await DB.connect() as db:
        await ensure_star_mining_profile(user_id, db)
        await db.execute(
            """
            UPDATE star_mining_profiles
            SET current_sector = ?, expedition_started_at = ?, expedition_ends_at = ?,
                updated_at = ?
            WHERE user_id = ?
            """,
            (sector_key, ts, ends_at, ts, user_id),
        )
        await db.commit()
    return True, (
        f"Экспедиция запущена: {sector['title']}\n"
        f"Длительность: {format_duration(int(sector['duration']))}\n"
        f"Доход сектора: x{format_amount(float(sector['income_mult']), 2)}\n"
        f"Нагрев: {format_amount(float(sector['heat_per_hour']), 1)}%/час"
    )


async def star_station_text(user_id: int) -> str:
    await accrue_balance(user_id)
    profile = await ensure_star_mining_profile(user_id)
    stats = await get_user_stats(user_id, accrue=False)
    currency = await SETTINGS.get("currency_name")
    heat = float(profile.get("heat", 0.0) or 0.0)
    lines = [
        "<b>⚙️ Станция</b>",
        "",
        f"Баланс: <b>{format_amount(stats['user']['balance'])}</b> {h(currency)}",
        f"Нагрев: <b>{format_amount(heat, 1)}%</b>",
        "",
    ]
    for key, module in STAR_STATION_MODULES.items():
        column = str(module["column"])
        level = max(int(profile.get(column, 1) or 1), 1)
        if level >= STAR_STATION_MAX_LEVEL:
            cost_text = "макс."
        else:
            cost_text = f"улучшение: {module_upgrade_cost(key, level)} {h(currency)}"
        lines.append(
            f"<b>{h(module['title'])}</b> — ур. {level}/{STAR_STATION_MAX_LEVEL}\n"
            f"├ {h(module['description'])}\n"
            f"└ {cost_text}"
        )
    return "\n\n".join(lines)


async def star_station_keyboard(can_upgrade=True) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for key, module in STAR_STATION_MODULES.items():
        if not can_upgrade:
            rows.append([ibutton("Задания для майнинга", callback_data="op:check")])
            break
        rows.append(
            [
                ibutton(
                    f"Улучшить: {module['title']}", callback_data=f"game:upgrade:{key}"
                )
            ]
        )
    rows.append(
        [
            ibutton("🪐 Карта", callback_data="game:sectors"),
            ibutton("🧩 Артефакты", callback_data="game:artifacts"),
        ]
    )
    rows.append([ibutton("◁ В меню", callback_data="menu:refresh")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def upgrade_star_station_module(
    user_id: int, module_key: str
) -> tuple[bool, str]:
    if module_key not in STAR_STATION_MODULES:
        return False, "Модуль не найден."
    await accrue_balance(user_id)
    module = STAR_STATION_MODULES[module_key]
    column = str(module["column"])
    async with await DB.connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        profile = await ensure_star_mining_profile(user_id, db)
        user = await db.execute_fetchone(
            "SELECT balance FROM users WHERE telegram_id = ?", (user_id,)
        )
        if not user:
            await db.rollback()
            return False, "Пользователь не найден."
        level = max(int(profile.get(column, 1) or 1), 1)
        if level >= STAR_STATION_MAX_LEVEL:
            await db.rollback()
            return False, "Модуль уже на максимальном уровне."
        cost = module_upgrade_cost(module_key, level)
        balance = float(user["balance"] or 0.0)
        if balance + 1e-9 < cost:
            await db.rollback()
            return (
                False,
                f"Недостаточно звёзд. Нужно {cost}, доступно {format_amount(balance)}.",
            )
        await db.execute(
            "UPDATE users SET balance = balance - ? WHERE telegram_id = ?",
            (cost, user_id),
        )
        await db.execute(
            f"UPDATE star_mining_profiles SET {column} = {column} + 1, updated_at = ? WHERE user_id = ?",
            (now_ts(), user_id),
        )
        await db.execute(
            """
            INSERT INTO earning_events(user_id, amount, kind, created_at)
            VALUES(?, ?, ?, ?)
            """,
            (user_id, -float(cost), f"station_upgrade:{module_key}", now_ts()),
        )
        await db.commit()
    return True, f"{module['title']} улучшен до уровня {level + 1}. Списано: {cost}."


async def star_artifacts_text(user_id: int) -> str:
    await accrue_balance(user_id)
    artifacts = await get_user_artifacts(user_id)
    lines = ["<b>🧩 Артефакты</b>", ""]
    total = sum(artifacts.values())
    if total <= 0:
        lines.append(
            "Артефактов пока нет. Отправляйте экспедиции в опасные сектора, чтобы находить редкости."
        )
    else:
        lines.append(f"Всего найдено: <b>{total}</b>\n")
        for key, item in STAR_ARTIFACTS.items():
            qty = artifact_quantity(artifacts, key)
            if qty <= 0:
                continue
            lines.append(
                f"<b>{h(item['title'])}</b> × {qty}\n└ {h(item['description'])}"
            )
    return "\n\n".join(lines)


async def star_artifacts_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [ibutton("🪐 Карта секторов", callback_data="game:sectors")],
            [
                ibutton("⚙️ Станция", callback_data="game:station"),
                ibutton("🌌 Аномалия", callback_data="game:anomaly"),
            ],
            [ibutton("◁ В меню", callback_data="menu:refresh")],
        ]
    )


async def star_anomaly_text(user_id: int) -> str:
    anomaly = active_star_anomaly()
    remaining = max(int(anomaly["ends_at"]) - now_ts(), 0)
    scope = (
        "все сектора"
        if anomaly.get("sector_key") is None
        else sector_title(str(anomaly["sector_key"]))
    )
    return (
        "<b>🌌 Глобальная аномалия</b>\n\n"
        f"Активно: <b>{h(str(anomaly['title']))}</b>\n"
        f"Действует на: <b>{h(scope)}</b>\n"
        f"Осталось: <b>{h(format_duration(remaining))}</b>\n\n"
        f"{h(str(anomaly['description']))}\n\n"
        "Аномалия меняется каждые 6 часов и влияет на доход, нагрев и шанс артефактов."
    )


async def star_anomaly_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [ibutton("🪐 Выбрать сектор", callback_data="game:sectors")],
            [
                ibutton("⚙️ Станция", callback_data="game:station"),
                ibutton("🧩 Артефакты", callback_data="game:artifacts"),
            ],
            [ibutton("◁ В меню", callback_data="menu:refresh")],
        ]
    )


FIXED_BOOST_MULTIPLIER = 2.0


async def boost_multiplier_value() -> float:
    # По просьбе владельца буст фиксированно x2. Настройку оставляем в
    # админке для совместимости со старыми БД/.env, но расчёт всегда x2.
    return FIXED_BOOST_MULTIPLIER


async def enforce_fixed_boost_multiplier() -> None:
    current = (await SETTINGS.get("boost_multiplier")).strip()
    if current != "2":
        await SETTINGS.set("boost_multiplier", "2")


class BoostAlreadyActive(RuntimeError):
    def __init__(self, remaining_seconds: int) -> None:
        self.remaining_seconds = max(int(remaining_seconds), 0)
        super().__init__("Ускорение уже активно")


def h(value: Any) -> str:
    return html.escape(str(value), quote=False)


def mask_secret(value: str, visible: int = 4) -> str:
    if not value:
        return "не задан"
    if len(value) <= visible * 2:
        return "••••"
    return f"{value[:visible]}••••{value[-visible:]}"


def normalize_emoji_fallback(value: str) -> str:
    # Telegram custom emoji HTML tags render more reliably when the inner
    # fallback is a real emoji sequence with the variation selector.
    replacements = {
        "⚙": "⚙️",
        "✔": "✔️",
        "✖": "✖️",
    }
    return replacements.get(value, value)


async def emoji(name: str, fallback: str) -> str:
    fallback = normalize_emoji_fallback(fallback)
    if not await SETTINGS.enabled("premium_emoji_enabled", True):
        return h(fallback)
    emoji_id = CUSTOM_EMOJI_IDS.get(name)
    if not emoji_id:
        return h(fallback)
    return f'<tg-emoji emoji-id="{emoji_id}">{h(fallback)}</tg-emoji>'


async def button_text(text: str, icon: str = "") -> str:
    # В тексте кнопок не используем обычные эмодзи.
    # Премиум-иконки передаются через icon_custom_emoji_id в ibutton().
    return text


def custom_emoji_id(name_or_id: str | None) -> str | None:
    if not name_or_id:
        return None
    emoji_id = CUSTOM_EMOJI_IDS.get(name_or_id, name_or_id)
    emoji_id = str(emoji_id).strip()
    if not re.fullmatch(r"\d{12,25}", emoji_id):
        logger.warning("Некорректный icon_custom_emoji_id: %s", name_or_id)
        return None
    return emoji_id


def cached_bool_setting(key: str, default: bool = False) -> bool:
    value = SETTINGS.cache.get(key, ENV_DEFAULTS.get(key, ""))
    value = str(value).strip().lower()
    if not value:
        return default
    return value in {"1", "true", "yes", "on", "да", "вкл"}


def ibutton(
    text: str,
    *,
    callback_data: str | None = None,
    url: str | None = None,
    icon: str | None = None,
) -> InlineKeyboardButton:
    payload: dict[str, Any] = {"text": text}
    if callback_data is not None:
        payload["callback_data"] = callback_data
    if url is not None:
        payload["url"] = url
    emoji_id = (
        custom_emoji_id(icon)
        if cached_bool_setting("button_icons_enabled", True)
        else None
    )
    if emoji_id:
        payload["icon_custom_emoji_id"] = emoji_id
    return InlineKeyboardButton(**payload)


async def is_admin(user_id: int) -> bool:
    if user_id in CONFIG.admin_ids:
        return True
    return False


async def log_action(
    actor_id: int | None,
    action: str,
    payload: dict[str, Any] | None = None,
) -> None:
    async with await DB.connect() as db:
        await db.execute(
            """
            INSERT INTO action_logs(actor_id, action, payload, created_at)
            VALUES(?, ?, ?, ?)
            """,
            (
                actor_id,
                action,
                json.dumps(payload, ensure_ascii=False) if payload else None,
                now_ts(),
            ),
        )
        await db.commit()


async def ensure_user(message: Message, referrer_id: int | None = None) -> bool:
    user = message.from_user
    if not user:
        return False

    username = user.username or ""
    first_name = user.first_name or ""
    language_code = (getattr(user, "language_code", None) or "").lower()
    country_code = await auto_assign_user_country(user)
    ts = now_ts()
    clean_referrer = await normalize_referrer(user.id, referrer_id)

    async with await DB.connect() as db:
        existing = await db.execute_fetchone(
            "SELECT telegram_id, referrer_id FROM users WHERE telegram_id = ?",
            (user.id,),
        )
        is_new_user = existing is None
        if existing:
            await db.execute(
                """
                UPDATE users
                SET username = ?,
                    first_name = ?,
                    language_code = ?,
                    country_code = ?,
                    country_set_at = ?,
                    last_seen = ?,
                    referrer_id = CASE
                        WHEN referrer_id IS NULL AND ? IS NOT NULL THEN ?
                        ELSE referrer_id
                    END
                WHERE telegram_id = ?
                """,
                (
                    username,
                    first_name,
                    language_code,
                    country_code,
                    ts,
                    ts,
                    clean_referrer,
                    clean_referrer,
                    user.id,
                ),
            )
        else:
            await db.execute(
                """
                INSERT INTO users(
                    telegram_id, username, first_name, language_code, country_code,
                    country_set_at, referrer_id, last_balance_update, last_seen, created_at
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user.id,
                    username,
                    first_name,
                    language_code,
                    country_code,
                    ts,
                    clean_referrer,
                    ts,
                    ts,
                    ts,
                ),
            )
        await db.commit()
    return is_new_user


async def normalize_referrer(user_id: int, referrer_id: int | None) -> int | None:
    if not referrer_id or referrer_id == user_id or referrer_id >= 2**53:
        return None
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            "SELECT telegram_id FROM users WHERE telegram_id = ?",
            (referrer_id,),
        )
    return referrer_id if row else None


async def user_is_banned(user_id: int) -> bool:
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            "SELECT is_banned FROM users WHERE telegram_id = ?",
            (user_id,),
        )
    return bool(row and row["is_banned"])


async def update_last_seen(user_id: int) -> None:
    async with await DB.connect() as db:
        await db.execute(
            "UPDATE users SET last_seen = ? WHERE telegram_id = ?",
            (now_ts(), user_id),
        )
        await db.commit()


COUNTRY_LABELS: dict[str, str] = {
    "RU": "Россия",
    "UA": "Украина",
    "BY": "Беларусь",
    "OTHER": "Другая страна",
    "AM": "Армения",
    "AZ": "Азербайджан",
    "KZ": "Казахстан",
    "KG": "Кыргызстан",
    "UZ": "Узбекистан",
    "TM": "Туркменистан",
    "TJ": "Таджикистан",
    "MD": "Молдова",
}


def normalize_country_code(value: str) -> str:
    code = (value or "").strip().upper()
    aliases = {
        "RUS": "RU",
        "RUSSIA": "RU",
        "РОССИЯ": "RU",
        "UKR": "UA",
        "UKRAINE": "UA",
        "УКРАИНА": "UA",
        "BLR": "BY",
        "BELARUS": "BY",
        "БЕЛАРУСЬ": "BY",
        "BELARUSI": "BY",
        "OTHER": "OTHER",
        "ДРУГАЯ": "OTHER",
    }
    code = aliases.get(code, code)
    return code if code in COUNTRY_LABELS else "OTHER"


async def auto_assign_user_country(tg_user):
    row = await GUARD.state(tg_user.id)
    return row["region"] if row else "OTHER"


async def captcha_passed(user_id: int) -> bool:
    if await is_admin(user_id):
        return True
    if not await SETTINGS.enabled("captcha_enabled", True):
        return True
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            "SELECT captcha_passed FROM users WHERE telegram_id = ?",
            (user_id,),
        )
    return bool(row and int(row["captcha_passed"] or 0))


async def mark_captcha_passed(user_id: int) -> None:
    ts = now_ts()
    async with await DB.connect() as db:
        await db.execute(
            """
            UPDATE users
            SET captcha_passed = 1,
                captcha_answer = NULL,
                captcha_question = NULL,
                captcha_until = 0,
                captcha_attempts = 0,
                captcha_passed_at = ?
            WHERE telegram_id = ?
            """,
            (ts, user_id),
        )
        await db.commit()


async def captcha_challenge(user_id: int, *, force_new: bool = False) -> str:
    ts = now_ts()
    ttl = max(await SETTINGS.integer("captcha_ttl_seconds", 600), 60)
    if not force_new:
        async with await DB.connect() as db:
            row = await db.execute_fetchone(
                """
                SELECT captcha_question, captcha_until
                FROM users
                WHERE telegram_id = ?
                """,
                (user_id,),
            )
        if (
            row
            and str(row["captcha_question"] or "").strip()
            and int(row["captcha_until"] or 0) >= ts
        ):
            return str(row["captcha_question"])

    left = random.randint(2, 12)
    right = random.randint(2, 12)
    question = f"{left} + {right}"
    answer = str(left + right)
    async with await DB.connect() as db:
        await db.execute(
            """
            UPDATE users
            SET captcha_answer = ?,
                captcha_question = ?,
                captcha_until = ?,
                captcha_attempts = 0
            WHERE telegram_id = ?
            """,
            (answer, question, ts + ttl, user_id),
        )
        await db.commit()
    return question


async def captcha_prompt_text(question: str) -> str:
    lock = await emoji("lock", "🔒")
    return (
        f"{lock} <b>ПРОВЕРКА</b>\n\n"
        "Чтобы защитить майнинг от ботов, решите простую капчу.\n\n"
        f"Сколько будет <b>{h(question)}</b>?\n\n"
        "Отправьте ответ одним сообщением."
    )


async def ensure_captcha_message(message: Message, bot: Bot) -> bool:
    if not message.from_user:
        return False
    user_id = message.from_user.id
    if await is_admin(user_id) or not await SETTINGS.enabled("captcha_enabled", True):
        await mark_captcha_passed(user_id)
        return True

    ts = now_ts()
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT captcha_passed, captcha_answer, captcha_question,
                   captcha_until, captcha_attempts
            FROM users
            WHERE telegram_id = ?
            """,
            (user_id,),
        )
    if row and int(row["captcha_passed"] or 0):
        return True

    answer = str(row["captcha_answer"] or "").strip() if row else ""
    until = int(row["captcha_until"] or 0) if row else 0
    text = (message.text or "").strip()
    if answer and until >= ts and re.fullmatch(r"\d+", text):
        if text == answer:
            await mark_captcha_passed(user_id)
            await message.answer("<b>Капча пройдена.</b>")
            return True

        attempts = (int(row["captcha_attempts"] or 0) if row else 0) + 1
        max_attempts = max(await SETTINGS.integer("captcha_max_attempts", 3), 1)
        if attempts >= max_attempts:
            question = await captcha_challenge(user_id, force_new=True)
            await message.answer(
                "Ответ неверный. Задание обновлено.\n\n"
                + await captcha_prompt_text(question)
            )
            return False
        async with await DB.connect() as db:
            await db.execute(
                "UPDATE users SET captcha_attempts = ? WHERE telegram_id = ?",
                (attempts, user_id),
            )
            await db.commit()
        await message.answer(
            "Ответ неверный. Попробуйте ещё раз.\n\n"
            + await captcha_prompt_text(str(row["captcha_question"] or ""))
        )
        return False

    question = await captcha_challenge(user_id, force_new=not answer or until < ts)
    await message.answer(await captcha_prompt_text(question))
    return False


async def ensure_captcha_callback(callback: CallbackQuery) -> bool:
    user_id = callback.from_user.id
    if await captcha_passed(user_id):
        return True
    question = await captcha_challenge(user_id)
    await callback.answer("Сначала пройдите капчу", show_alert=True)
    if callback.message:
        await callback.message.answer(await captcha_prompt_text(question))
    return False


async def country_required(user_id: int) -> bool:
    # Ручной выбор страны отключён. Страна назначается автоматически из
    # доступных Telegram-данных при /start и перед доступом к боту.
    return False


async def country_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[])


async def country_prompt_text() -> str:
    return ""


async def set_user_country(user_id: int, country_code: str) -> None:
    code = normalize_country_code(country_code)
    ts = now_ts()
    async with await DB.connect() as db:
        await db.execute(
            """
            UPDATE users
            SET country_code = ?,
                country_set_at = ?,
                last_seen = ?
            WHERE telegram_id = ?
            """,
            (code, ts, ts, user_id),
        )
        await db.commit()


async def ensure_country_message(message: Message, bot: Bot) -> bool:
    if not message.from_user:
        return False
    await auto_assign_user_country(message.from_user)
    return True


async def ensure_country_callback(callback: CallbackQuery) -> bool:
    await auto_assign_user_country(callback.from_user)
    return True


async def op_validity_ttl_seconds() -> int:
    return min(
        86400, max(300, await SETTINGS.integer("op_recheck_interval_seconds", 86400))
    )


async def send_bh_views_hi_if_needed(user_id: int, is_new_user: bool) -> None:
    if not is_new_user:
        return
    if await is_admin(user_id):
        return
    if not await SETTINGS.enabled("botohub_views_enabled", False):
        return
    if not await SETTINGS.enabled("botohub_views_hi_enabled", True):
        return

    ts = now_ts()
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            "SELECT views_hi_sent_at FROM users WHERE telegram_id = ?",
            (user_id,),
        )
        last_hi = int(row["views_hi_sent_at"] or 0) if row else 0
        if last_hi and ts - last_hi < 86400:
            return
        await db.execute(
            "UPDATE users SET views_hi_sent_at = ? WHERE telegram_id = ?",
            (ts, user_id),
        )
        await db.commit()

    try:
        await BOTOHUB_VIEWS.send_ad(user_id, is_hi=True)
    except Exception as exc:
        logger.warning("BotoHub Views hi error for %s: %s", user_id, exc)


async def maybe_send_bh_views_ad(user_id: int) -> None:
    if await is_admin(user_id):
        return
    if not await SETTINGS.enabled("botohub_views_enabled", False):
        return

    interval = max(await SETTINGS.integer("botohub_views_action_interval", 5), 1)
    min_interval = max(
        await SETTINGS.integer("botohub_views_min_interval_seconds", 300), 0
    )
    ts = now_ts()
    should_send = False

    async with await DB.connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        row = await db.execute_fetchone(
            """
            SELECT views_action_count, views_last_ad_at
            FROM users
            WHERE telegram_id = ?
            """,
            (user_id,),
        )
        if not row:
            await db.rollback()
            return
        action_count = int(row["views_action_count"] or 0) + 1
        last_ad_at = int(row["views_last_ad_at"] or 0)
        if action_count % interval == 0 and ts - last_ad_at >= min_interval:
            should_send = True
            last_ad_at = ts
        await db.execute(
            """
            UPDATE users
            SET views_action_count = ?,
                views_last_ad_at = ?
            WHERE telegram_id = ?
            """,
            (action_count, last_ad_at, user_id),
        )
        await db.commit()

    if not should_send:
        return

    try:
        await BOTOHUB_VIEWS.send_ad(user_id, is_hi=False)
    except Exception as exc:
        logger.warning("BotoHub Views ad error for %s: %s", user_id, exc)


def log_background_task_error(task: asyncio.Task[Any]) -> None:
    try:
        task.result()
    except asyncio.CancelledError:
        return
    except Exception as exc:
        logger.warning("Фоновая задача завершилась ошибкой: %s", exc)


def queue_bh_views_hi(user_id: int, is_new_user: bool) -> None:
    try:
        task = asyncio.create_task(send_bh_views_hi_if_needed(user_id, is_new_user))
        task.add_done_callback(log_background_task_error)
    except RuntimeError:
        logger.warning("Не удалось поставить hi-показ BotoHub Views в очередь")


def queue_bh_views_ad(user_id: int) -> None:
    try:
        task = asyncio.create_task(maybe_send_bh_views_ad(user_id))
        task.add_done_callback(log_background_task_error)
    except RuntimeError:
        logger.warning("Не удалось поставить показ BotoHub Views в очередь")


async def count_active_referrals(user_id: int) -> int:
    ref_active_seconds = await SETTINGS.integer("ref_active_seconds", 86400)
    since = now_ts() - max(ref_active_seconds, 0)
    ts = now_ts()
    params: list[Any] = [user_id, since]
    valid_clause = ""
    if (
        await SETTINGS.enabled("op_recheck_enabled", True)
        and await op_validity_ttl_seconds() > 0
    ):
        valid_clause = " AND (op_valid_until = 0 OR op_valid_until > ?)"
        params.append(ts)
    country_clause, country_params = await referral_country_bonus_clause()
    params.extend(country_params)
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            f"""
            SELECT COUNT(*) AS count
            FROM users
            WHERE referrer_id = ?
              AND is_banned = 0
              AND op_completed = 1
              AND last_seen >= ?
              {valid_clause}
              {country_clause}
            """,
            tuple(params),
        )
    return int(row["count"] if row else 0)


async def count_all_referrals(user_id: int) -> int:
    ts = now_ts()
    params: list[Any] = [user_id]
    valid_clause = ""
    if (
        await SETTINGS.enabled("op_recheck_enabled", True)
        and await op_validity_ttl_seconds() > 0
    ):
        valid_clause = " AND (op_valid_until = 0 OR op_valid_until > ?)"
        params.append(ts)
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            f"""
            SELECT COUNT(*) AS count
            FROM users
            WHERE referrer_id = ?
              AND op_completed = 1
              AND is_banned = 0
              AND telegram_id IN (SELECT uid FROM af_valid)
              {valid_clause}
            """,
            tuple(params),
        )
    return int(row["count"] if row else 0)


def referral_bonus_value(
    refs_counted: int,
    ref_bonus: float,
    *,
    mode: str = "tiered",
    tier_1_refs: int = 10,
    tier_2_refs: int = 50,
    tier_3_refs: int = 200,
    tier_2_factor: float = 0.5,
    tier_3_factor: float = 0.2,
    tier_4_factor: float = 0.05,
    ref_bonus_soft_cap: float = 0.0,
) -> float:
    refs = max(int(refs_counted or 0), 0)
    base_bonus = max(float(ref_bonus or 0.0), 0.0)
    if refs <= 0 or base_bonus <= 0:
        return 0.0

    mode = (mode or "tiered").strip().lower()
    if mode == "fixed":
        bonus = refs * base_bonus
    else:
        tier_1_refs = max(int(tier_1_refs or 0), 0)
        tier_2_refs = max(int(tier_2_refs or 0), tier_1_refs)
        tier_3_refs = max(int(tier_3_refs or 0), tier_2_refs)
        bonus = 0.0
        first = min(refs, tier_1_refs)
        bonus += first * base_bonus
        if refs > tier_1_refs:
            second = min(refs, tier_2_refs) - tier_1_refs
            bonus += max(second, 0) * base_bonus * max(float(tier_2_factor), 0.0)
        if refs > tier_2_refs:
            third = min(refs, tier_3_refs) - tier_2_refs
            bonus += max(third, 0) * base_bonus * max(float(tier_3_factor), 0.0)
        if refs > tier_3_refs:
            fourth = refs - tier_3_refs
            bonus += max(fourth, 0) * base_bonus * max(float(tier_4_factor), 0.0)

    if ref_bonus_soft_cap > 0:
        bonus = min(bonus, float(ref_bonus_soft_cap))
    return max(bonus, 0.0)


def speed_with_policy(
    active_refs: int,
    boost_until: int,
    ts: int,
    *,
    base_speed: float,
    ref_bonus: float,
    multiplier: float,
    max_ref_bonus_refs: int = 0,
    max_speed_per_hour: float = 0.0,
    ref_bonus_mode: str = "tiered",
    ref_bonus_soft_cap: float = 0.0,
    ref_bonus_tier_1_refs: int = 10,
    ref_bonus_tier_2_refs: int = 50,
    ref_bonus_tier_3_refs: int = 200,
    ref_bonus_tier_2_factor: float = 0.5,
    ref_bonus_tier_3_factor: float = 0.2,
    ref_bonus_tier_4_factor: float = 0.05,
) -> tuple[float, int]:
    """Apply economy limits to mining speed.

    The default model is tiered: early referrals are valuable, then every next
    tier gives a smaller marginal speed bonus. This keeps invitations attractive
    while preventing unlimited referral farms from exploding emission.
    """
    refs_counted = max(int(active_refs or 0), 0)
    if max_ref_bonus_refs > 0:
        refs_counted = min(refs_counted, max_ref_bonus_refs)

    referral_bonus = referral_bonus_value(
        refs_counted,
        ref_bonus,
        mode=ref_bonus_mode,
        tier_1_refs=ref_bonus_tier_1_refs,
        tier_2_refs=ref_bonus_tier_2_refs,
        tier_3_refs=ref_bonus_tier_3_refs,
        tier_2_factor=ref_bonus_tier_2_factor,
        tier_3_factor=ref_bonus_tier_3_factor,
        tier_4_factor=ref_bonus_tier_4_factor,
        ref_bonus_soft_cap=ref_bonus_soft_cap,
    )
    speed = max(float(base_speed) + referral_bonus, 0.0)
    if int(boost_until or 0) > ts:
        speed *= max(float(multiplier), 0.0)
    if max_speed_per_hour > 0:
        speed = min(speed, max_speed_per_hour)
    return max(speed, 0.0), refs_counted


async def economy_speed_policy() -> dict[str, float | int | str]:
    return {
        "base_speed": await SETTINGS.number("base_speed_per_hour", 1.0),
        "ref_bonus": await SETTINGS.number("ref_speed_bonus", 0.1),
        "ref_bonus_mode": (await SETTINGS.get("ref_bonus_mode")).strip().lower()
        or "tiered",
        "ref_bonus_soft_cap": max(
            await SETTINGS.number("ref_bonus_soft_cap", 5.0), 0.0
        ),
        "ref_bonus_tier_1_refs": max(
            await SETTINGS.integer("ref_bonus_tier_1_refs", 10), 0
        ),
        "ref_bonus_tier_2_refs": max(
            await SETTINGS.integer("ref_bonus_tier_2_refs", 50), 0
        ),
        "ref_bonus_tier_3_refs": max(
            await SETTINGS.integer("ref_bonus_tier_3_refs", 200), 0
        ),
        "ref_bonus_tier_2_factor": max(
            await SETTINGS.number("ref_bonus_tier_2_factor", 0.5), 0.0
        ),
        "ref_bonus_tier_3_factor": max(
            await SETTINGS.number("ref_bonus_tier_3_factor", 0.2), 0.0
        ),
        "ref_bonus_tier_4_factor": max(
            await SETTINGS.number("ref_bonus_tier_4_factor", 0.05), 0.0
        ),
        "multiplier": await boost_multiplier_value(),
        "max_ref_bonus_refs": max(
            await SETTINGS.integer("max_ref_speed_bonus_refs", 0), 0
        ),
        "max_speed_per_hour": max(
            await SETTINGS.number("max_speed_per_hour", 0.0), 0.0
        ),
    }


async def get_speed_per_hour(user_id: int, boost_until: int | None = None) -> float:
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            "SELECT boost_until, country_code FROM users WHERE telegram_id = ?",
            (user_id,),
        )
    if not row:
        return 0.0
    if boost_until is None:
        boost_until = int(row["boost_until"] or 0)

    country_ok, _country_code, _allowed = await user_mining_country_check(
        user_id,
        str(row["country_code"] or ""),
    )
    if not country_ok:
        return 0.0
    quality_ok, _quality_message, _quality_report = await referral_quality_policy_check(
        user_id,
        freeze=False,
    )
    if not quality_ok:
        return 0.0

    active_refs = await count_active_referrals(user_id)
    policy = await economy_speed_policy()
    speed, _refs_counted = speed_with_policy(
        active_refs,
        int(boost_until or 0),
        now_ts(),
        base_speed=float(policy["base_speed"]),
        ref_bonus=float(policy["ref_bonus"]),
        multiplier=float(policy["multiplier"]),
        max_ref_bonus_refs=int(policy["max_ref_bonus_refs"]),
        max_speed_per_hour=float(policy["max_speed_per_hour"]),
        ref_bonus_mode=str(policy["ref_bonus_mode"]),
        ref_bonus_soft_cap=float(policy["ref_bonus_soft_cap"]),
        ref_bonus_tier_1_refs=int(policy["ref_bonus_tier_1_refs"]),
        ref_bonus_tier_2_refs=int(policy["ref_bonus_tier_2_refs"]),
        ref_bonus_tier_3_refs=int(policy["ref_bonus_tier_3_refs"]),
        ref_bonus_tier_2_factor=float(policy["ref_bonus_tier_2_factor"]),
        ref_bonus_tier_3_factor=float(policy["ref_bonus_tier_3_factor"]),
        ref_bonus_tier_4_factor=float(policy["ref_bonus_tier_4_factor"]),
    )
    speed *= await star_game_speed_multiplier(user_id)
    return max(speed, 0.0)


async def confirmed_window(db, row):
    g = await GUARD.state(row["telegram_id"], db)
    return bool(
        g
        and g["phone"]
        and g["reason"] == "ok"
        and not await af.hard_stop(db, row["telegram_id"], now_ts())
        and g["region"] in ALLOWED
        and 0 < g["paid"] == row["op_valid_until"] <= g["until_ts"]
        and g["paid"] > row["last_balance_update"]
        and row["op_completed"]
    )


async def accrue_balance(user_id: int) -> None:
    """Начислить баланс пользователю без гонок и без заработка после истечения ОП."""
    ts = now_ts()
    async with BALANCE_ACCRUAL_LOCK:
        async with await DB.connect() as db:
            row = await db.execute_fetchone(
                """
                SELECT telegram_id, balance, total_mined, boost_until,
                       last_balance_update, is_banned, op_completed,
                       op_completed_at, op_valid_until, country_code
                FROM users
                WHERE telegram_id = ?
                """,
                (user_id,),
            )
            if not row or int(row["is_banned"]):
                return

            # A previously confirmed interval can close after its deadline.
            country_ok = await confirmed_window(db, row)
            (
                quality_ok,
                _quality_message,
                _quality_report,
            ) = await referral_quality_policy_check(
                user_id,
                freeze=True,
            )
            if not country_ok or not quality_ok:
                return

            mining_requires_op = await SETTINGS.enabled("mining_requires_op", True)
            op_completed = int(row["op_completed"] or 0)
            op_completed_at = int(row["op_completed_at"] or 0)
            op_valid_until = int(row["op_valid_until"] or 0)
            last_update = int(row["last_balance_update"] or ts)

            if mining_requires_op and not op_completed:
                await db.execute(
                    """
                    UPDATE users
                    SET last_balance_update = ?,
                        last_seen = ?
                    WHERE telegram_id = ?
                    """,
                    (ts, ts, user_id),
                )
                await db.commit()
                return

            if (
                mining_requires_op
                and op_completed_at > 0
                and last_update < op_completed_at
            ):
                last_update = op_completed_at

            earning_ts = ts
            if mining_requires_op and await SETTINGS.enabled(
                "op_recheck_enabled", True
            ):
                ttl = await op_validity_ttl_seconds()
                if ttl > 0:
                    if op_valid_until <= 0:
                        op_valid_until = ts + ttl
                        await db.execute(
                            """
                            UPDATE users
                            SET op_valid_until = ?,
                                last_periodic_task_at = CASE
                                    WHEN last_periodic_task_at > 0 THEN last_periodic_task_at
                                    ELSE ?
                                END
                            WHERE telegram_id = ? AND op_valid_until = 0
                            """,
                            (op_valid_until, ts, user_id),
                        )
                    if op_valid_until <= last_update:
                        await db.execute(
                            """
                            UPDATE users
                            SET last_balance_update = ?,
                                last_seen = ?
                            WHERE telegram_id = ?
                            """,
                            (ts, ts, user_id),
                        )
                        await db.commit()
                        return
                    earning_ts = min(ts, op_valid_until)

            delta = max(earning_ts - last_update, 0)
            max_hours = await SETTINGS.number("max_accrual_hours", 24.0)
            if max_hours > 0:
                delta = min(delta, int(max_hours * 3600))
                earning_ts = last_update + delta

            if delta <= 0:
                await db.execute(
                    "UPDATE users SET last_seen = ? WHERE telegram_id = ?",
                    (ts, user_id),
                )
                await db.commit()
                return

            earned, _current_speed = await calculate_pending_earning(
                row, earning_ts, closing=True
            )
            await db.execute("BEGIN IMMEDIATE")
            if (
                not math.isfinite(earned)
                or earned < 0
                or not await confirmed_window(db, row)
            ):
                return
            if not await db.execute_fetchone(
                "SELECT 1 FROM users WHERE telegram_id=? AND is_banned=0 AND last_balance_update=? AND boost_until=?",
                (user_id, row["last_balance_update"], row["boost_until"]),
            ):
                return
            await db.execute(
                """
                UPDATE users
                SET balance = balance + ?,
                    total_mined = total_mined + ?,
                    last_balance_update = ?,
                    last_seen = ?
                WHERE telegram_id = ?
                """,
                (earned, earned, ts, ts, user_id),
            )
            if earned > 0:
                await db.execute(
                    """
                    INSERT INTO earning_events(user_id, amount, kind, created_at)
                    VALUES(?, ?, 'mining', ?)
                    """,
                    (user_id, earned, ts),
                )

            await process_star_expedition_accrual(
                db,
                user_id,
                period_start=earning_ts - delta,
                period_end=earning_ts,
                earned=earned,
            )

            await db.commit()


async def calculate_pending_earning(
    row: aiosqlite.Row | dict[str, Any],
    ts: int | None = None,
    *,
    closing=False,
) -> tuple[float, float]:
    """Return pending earning since last DB accrual and current speed.

    The old version applied one unlimited speed to the whole period. This version
    keeps the same default behaviour, but supports two admin economy safeguards:
    a cap on referral bonuses and a cap on final speed after boost.
    """
    requested_ts = ts or now_ts()
    earning_ts = requested_ts
    user_id = int(row["telegram_id"])
    mining_requires_op = await SETTINGS.enabled("mining_requires_op", True)
    op_completed = int(row["op_completed"] or 0)
    op_completed_at = int(row["op_completed_at"] or 0)
    try:
        has_op_valid_until = "op_valid_until" in row.keys()
    except AttributeError:
        has_op_valid_until = "op_valid_until" in row
    op_valid_until = int(row["op_valid_until"] or 0) if has_op_valid_until else 0
    try:
        has_country_code = "country_code" in row.keys()
    except AttributeError:
        has_country_code = "country_code" in row
    country_code = str(row["country_code"] or "") if has_country_code else ""

    country_ok, _country_code, _allowed = await user_mining_country_check(
        user_id, country_code
    )
    if not country_ok and not closing:
        return 0.0, 0.0
    quality_ok, _quality_message, _quality_report = await referral_quality_policy_check(
        user_id,
        freeze=False,
    )
    if not quality_ok:
        return 0.0, 0.0

    active_refs = await count_active_referrals(user_id)
    policy = await economy_speed_policy()
    base_speed = float(policy["base_speed"])
    ref_bonus = float(policy["ref_bonus"])
    multiplier = float(policy["multiplier"])
    max_ref_bonus_refs = int(policy["max_ref_bonus_refs"])
    max_speed_per_hour = float(policy["max_speed_per_hour"])
    ref_bonus_mode = str(policy["ref_bonus_mode"])
    ref_bonus_soft_cap = float(policy["ref_bonus_soft_cap"])
    ref_bonus_tier_1_refs = int(policy["ref_bonus_tier_1_refs"])
    ref_bonus_tier_2_refs = int(policy["ref_bonus_tier_2_refs"])
    ref_bonus_tier_3_refs = int(policy["ref_bonus_tier_3_refs"])
    ref_bonus_tier_2_factor = float(policy["ref_bonus_tier_2_factor"])
    ref_bonus_tier_3_factor = float(policy["ref_bonus_tier_3_factor"])
    ref_bonus_tier_4_factor = float(policy["ref_bonus_tier_4_factor"])

    boost_until = int(row["boost_until"] or 0)
    expired = False
    if mining_requires_op and await SETTINGS.enabled("op_recheck_enabled", True):
        ttl = await op_validity_ttl_seconds()
        if ttl > 0 and op_valid_until > 0 and requested_ts > op_valid_until:
            earning_ts = op_valid_until
            expired = True

    normal_speed, refs_counted = speed_with_policy(
        active_refs,
        0,
        requested_ts,
        base_speed=base_speed,
        ref_bonus=ref_bonus,
        multiplier=multiplier,
        max_ref_bonus_refs=max_ref_bonus_refs,
        max_speed_per_hour=max_speed_per_hour,
        ref_bonus_mode=ref_bonus_mode,
        ref_bonus_soft_cap=ref_bonus_soft_cap,
        ref_bonus_tier_1_refs=ref_bonus_tier_1_refs,
        ref_bonus_tier_2_refs=ref_bonus_tier_2_refs,
        ref_bonus_tier_3_refs=ref_bonus_tier_3_refs,
        ref_bonus_tier_2_factor=ref_bonus_tier_2_factor,
        ref_bonus_tier_3_factor=ref_bonus_tier_3_factor,
        ref_bonus_tier_4_factor=ref_bonus_tier_4_factor,
    )
    boosted_speed, _ = speed_with_policy(
        refs_counted,
        requested_ts + 1,
        requested_ts,
        base_speed=base_speed,
        ref_bonus=ref_bonus,
        multiplier=multiplier,
        max_ref_bonus_refs=0,
        max_speed_per_hour=max_speed_per_hour,
        ref_bonus_mode=ref_bonus_mode,
        ref_bonus_soft_cap=ref_bonus_soft_cap,
        ref_bonus_tier_1_refs=ref_bonus_tier_1_refs,
        ref_bonus_tier_2_refs=ref_bonus_tier_2_refs,
        ref_bonus_tier_3_refs=ref_bonus_tier_3_refs,
        ref_bonus_tier_2_factor=ref_bonus_tier_2_factor,
        ref_bonus_tier_3_factor=ref_bonus_tier_3_factor,
        ref_bonus_tier_4_factor=ref_bonus_tier_4_factor,
    )
    current_speed = (
        0.0
        if expired
        else (boosted_speed if boost_until > requested_ts else normal_speed)
    )

    # Apply a dynamic multiplier based on the user's activity streak.
    # The shorter the time since the last balance update, the larger the bonus.
    # This encourages frequent interaction and makes mining feel more dynamic.
    try:
        last_balance_update_raw = int(row["last_balance_update"] or 0)
    except Exception:
        last_balance_update_raw = 0
    delta_since_last_update = max(requested_ts - last_balance_update_raw, 0)
    streak_bonus_factor = await SETTINGS.number("streak_bonus_factor", 0.0)
    streak_cutoff_hours = await SETTINGS.number("streak_cutoff_hours", 12.0)
    # Convert hours to seconds and guard against invalid values
    cutoff_seconds = 0
    try:
        cutoff_seconds = int(float(streak_cutoff_hours) * 3600)
    except Exception:
        cutoff_seconds = 0
    dynamic_bonus = 0.0
    if (
        streak_bonus_factor > 0.0
        and cutoff_seconds > 0
        and delta_since_last_update < cutoff_seconds
    ):
        # Linear decay of bonus from full value at delta=0 to zero at cutoff.
        dynamic_bonus = streak_bonus_factor * (
            1.0 - (delta_since_last_update / cutoff_seconds)
        )
    dynamic_multiplier = 1.0 + max(dynamic_bonus, 0.0)

    # Scale speeds by the dynamic multiplier. This must be done after speeds are computed.
    # Note: normal_speed and boosted_speed were calculated earlier in the function.
    normal_speed *= dynamic_multiplier
    boosted_speed *= dynamic_multiplier
    current_speed *= dynamic_multiplier

    # Star Expeditions layer: current sector, station upgrades, artifacts,
    # heat penalties and the active global anomaly modify final mining speed.
    game_multiplier = await star_game_speed_multiplier(user_id)
    normal_speed *= game_multiplier
    boosted_speed *= game_multiplier
    current_speed *= game_multiplier

    if mining_requires_op and not op_completed:
        return 0.0, current_speed

    last_update = int(row["last_balance_update"] or earning_ts)
    if mining_requires_op and op_completed_at > 0 and last_update < op_completed_at:
        last_update = op_completed_at

    delta = max(earning_ts - last_update, 0)
    max_hours = await SETTINGS.number("max_accrual_hours", 24.0)
    if max_hours > 0:
        delta = min(delta, int(max_hours * 3600))
    if delta <= 0:
        return 0.0, current_speed

    period_start = earning_ts - delta
    boosted_seconds = 0
    if boost_until > period_start:
        boosted_seconds = max(min(boost_until, earning_ts) - period_start, 0)
    normal_seconds = max(delta - boosted_seconds, 0)
    earned = (normal_seconds * normal_speed + boosted_seconds * boosted_speed) / 3600
    return max(earned, 0.0), current_speed


async def get_user_stats(
    user_id: int,
    *,
    accrue: bool = True,
    projected: bool = False,
) -> dict[str, Any]:
    if accrue:
        await accrue_balance(user_id)
    async with await DB.connect() as db:
        user = await db.execute_fetchone(
            "SELECT * FROM users WHERE telegram_id = ?",
            (user_id,),
        )
        pending = await db.execute_fetchone(
            """
            SELECT COALESCE(SUM(amount), 0) AS amount, COUNT(*) AS count
            FROM withdrawals
            WHERE user_id = ? AND status = 'pending'
            """,
            (user_id,),
        )
    if not user:
        raise RuntimeError("Пользователь не найден")

    display_user = dict(user)
    pending_earning = 0.0
    projected_speed = None
    if projected:
        pending_earning, projected_speed = await calculate_pending_earning(user)
        display_user["balance"] = float(display_user["balance"] or 0) + pending_earning
        display_user["total_mined"] = (
            float(display_user["total_mined"] or 0) + pending_earning
        )

    active_refs = await count_active_referrals(user_id)
    all_refs = await count_all_referrals(user_id)
    speed = projected_speed
    if speed is None:
        speed = await get_speed_per_hour(user_id, int(user["boost_until"] or 0))
    return {
        "user": display_user,
        "active_refs": active_refs,
        "all_refs": all_refs,
        "speed": speed,
        "pending_amount": float(pending["amount"] if pending else 0),
        "pending_count": int(pending["count"] if pending else 0),
        "pending_earning": pending_earning,
    }


async def get_boost_remaining(user_id: int) -> int:
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            "SELECT boost_until FROM users WHERE telegram_id = ?",
            (user_id,),
        )
    if not row:
        return 0
    return max(int(row["boost_until"] or 0) - now_ts(), 0)


async def get_approved_payouts_since(
    since_ts: int,
    user_id: int | None = None,
) -> float:
    query = """
        SELECT COALESCE(SUM(amount), 0) AS amount
        FROM withdrawals
        WHERE status = 'approved'
          AND COALESCE(processed_at, created_at) >= ?
    """
    params: list[Any] = [since_ts]
    if user_id is not None:
        query += " AND user_id = ?"
        params.append(user_id)
    async with await DB.connect() as db:
        row = await db.execute_fetchone(query, tuple(params))
    return float(row["amount"] or 0) if row else 0.0


async def pending_withdrawals_amount() -> float:
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT COALESCE(SUM(amount), 0) AS amount
            FROM withdrawals
            WHERE status = 'pending'
            """
        )
    return float(row["amount"] or 0) if row else 0.0


async def treasury_balance() -> float:
    return await SETTINGS.number("treasury_balance", 0.0)


async def set_treasury_balance(value: float) -> None:
    await SETTINGS.set("treasury_balance", format_amount(max(value, 0.0), 6))


async def treasury_db(db):
    value = await db.execute_fetchone(
        "SELECT value FROM settings WHERE key='treasury_balance'"
    )
    return safe_float(
        value["value"] if value else ENV_DEFAULTS.get("treasury_balance", 0)
    )


async def adjust_treasury(
    amount_delta: float,
    *,
    admin_id: int | None,
    user_id: int | None = None,
    kind: str,
    comment: str | None = None,
) -> float:
    """Change treasury setting and write a simple ledger entry."""
    if not math.isfinite(amount_delta):
        raise ValueError("Некорректная сумма")
    ts = now_ts()
    async with await DB.connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        current = await treasury_db(db)
        new_value = max(current + amount_delta, 0.0)
        await db.execute(
            """
            INSERT INTO settings(key, value, updated_at)
            VALUES('treasury_balance', ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (format_amount(new_value, 6), ts),
        )
        await db.execute(
            """
            INSERT INTO treasury_transactions(
                admin_id, user_id, amount, kind, comment, created_at
            ) VALUES(?, ?, ?, ?, ?, ?)
            """,
            (admin_id, user_id, amount_delta, kind, comment, ts),
        )
        await db.commit()
    SETTINGS.cache["treasury_balance"] = format_amount(new_value, 6)
    SETTINGS.loaded = True
    invalidate_admin_cache()
    return new_value


async def _treasury_overview_uncached() -> dict[str, Any]:
    ts = now_ts()
    today_start = ts - 86400
    balance = await treasury_balance()
    min_reserve = await SETTINGS.number("treasury_min_reserve", 0.0)
    daily_limit = await SETTINGS.number("daily_payout_limit", 0.0)
    user_daily_limit = await SETTINGS.number("user_daily_payout_limit", 0.0)
    pending = await pending_withdrawals_amount()
    paid_today = await get_approved_payouts_since(today_start)
    stats = await admin_stats()
    hard_available = max(balance - min_reserve - pending, 0.0)
    if daily_limit > 0:
        hard_available = min(hard_available, max(daily_limit - paid_today, 0.0))
    liabilities = stats["balances"] + stats["held_balances"]
    coverage = (balance / liabilities * 100) if liabilities > 0 else 100.0
    async with await DB.connect() as db:
        recent = await db.execute_fetchall(
            """
            SELECT * FROM treasury_transactions
            ORDER BY created_at DESC
            LIMIT 5
            """
        )
    return {
        "balance": balance,
        "min_reserve": min_reserve,
        "pending": pending,
        "paid_today": paid_today,
        "daily_limit": daily_limit,
        "user_daily_limit": user_daily_limit,
        "available": hard_available,
        "liabilities": liabilities,
        "coverage": coverage,
        "recent": [dict(row) for row in recent],
    }


async def fraud_report_from_cache(
    user_id: int, ttl_seconds: int
) -> dict[str, Any] | None:
    if ttl_seconds <= 0:
        return None
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT score, risk, reasons_json, metrics_json, updated_at
            FROM fraud_scores
            WHERE user_id = ?
            """,
            (user_id,),
        )
    if not row or now_ts() - int(row["updated_at"] or 0) > ttl_seconds:
        return None
    try:
        reasons = json.loads(row["reasons_json"] or "[]")
    except json.JSONDecodeError:
        reasons = []
    try:
        metrics = json.loads(row["metrics_json"] or "{}")
    except json.JSONDecodeError:
        metrics = {}
    return {
        "score": int(row["score"] or 0),
        "risk": row["risk"] or "low",
        "reasons": reasons if isinstance(reasons, list) else [],
        "metrics": metrics if isinstance(metrics, dict) else {},
    }


async def save_fraud_score(user_id: int, report: dict[str, Any]) -> None:
    async with await DB.connect() as db:
        await db.execute(
            """
            INSERT INTO fraud_scores(
                user_id, score, risk, reasons_json, metrics_json, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                score = excluded.score,
                risk = excluded.risk,
                reasons_json = excluded.reasons_json,
                metrics_json = excluded.metrics_json,
                updated_at = excluded.updated_at
            """,
            (
                user_id,
                int(report.get("score", 0) or 0),
                str(report.get("risk", "low")),
                json.dumps(report.get("reasons", []), ensure_ascii=False),
                json.dumps(report.get("metrics", {}), ensure_ascii=False),
                now_ts(),
            ),
        )
        if report.get("metrics", {}).get("is_fake") is True:
            await db.execute(
                "UPDATE gate SET until_ts=0,paid=0,reason='review' WHERE uid=?",
                (user_id,),
            )
        await db.commit()
    invalidate_admin_cache("antifraud")


async def calculate_fraud_report(
    user_id: int,
    *,
    force: bool = False,
) -> dict[str, Any]:
    ttl = max(await SETTINGS.integer("fraud_score_ttl_seconds", 300), 0)
    if not force:
        cached = await fraud_report_from_cache(user_id, ttl)
        if cached is not None:
            return cached
    report = await _calculate_fraud_report_uncached(user_id)
    await save_fraud_score(user_id, report)
    return report


async def refresh_fraud_scores(limit: int | None = None) -> int:
    """Refresh fraud scores using only PiarFlow /users/check.

    The old heuristic antifraud scan was intentionally removed from the runtime
    path. This function only selects candidate users and delegates the actual
    check to calculate_fraud_report(..., force=True), which calls PiarFlow.
    """
    scan_limit = limit or await SETTINGS.integer("fraud_scan_limit", 25)
    scan_limit = max(min(int(scan_limit), 250), 1)

    token = (await SETTINGS.get("piarflow_token")).strip()
    if not token:
        logger.warning(
            "PiarFlow antifraud scan skipped: PIARFLOW_TOKEN is not configured"
        )
        return 0

    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            """
            SELECT telegram_id
            FROM users
            WHERE is_banned = 0
            ORDER BY
                withdraw_frozen DESC,
                (balance + held_balance) DESC,
                created_at DESC
            LIMIT ?
            """,
            (scan_limit,),
        )

    processed = 0
    for row in rows:
        try:
            await calculate_fraud_report(int(row["telegram_id"]), force=True)
            processed += 1
        except Exception as exc:
            logger.warning(
                "PiarFlow antifraud check failed for user %s: %s",
                row["telegram_id"],
                exc,
            )

    invalidate_admin_cache("antifraud")
    return processed


async def _calculate_fraud_report_uncached(user_id: int) -> dict[str, Any]:
    """Calculate antifraud report using only PiarFlow /users/check."""
    async with await DB.connect() as db:
        user = await db.execute_fetchone(
            """
            SELECT telegram_id, is_banned, withdraw_frozen
            FROM users
            WHERE telegram_id = ?
            """,
            (user_id,),
        )

    if not user:
        return {
            "score": 0,
            "risk": "unknown",
            "reasons": ["Пользователь не найден в локальной базе"],
            "metrics": {"provider": "piarflow", "checked": False},
        }

    if int(user["is_banned"] or 0):
        return {
            "score": 100,
            "risk": "high",
            "reasons": ["пользователь забанен локально"],
            "metrics": {"provider": "local", "checked": True, "is_banned": True},
        }

    token = (await SETTINGS.get("piarflow_token")).strip()
    if not token:
        return {
            "score": 0,
            "risk": "unknown",
            "reasons": ["PiarFlow токен не настроен"],
            "metrics": {"provider": "piarflow", "checked": False},
        }

    try:
        data = await PIARFLOW.check_user(
            user_id=int(user_id), mode="antifraud_check_user"
        )
    except Exception as exc:
        return {
            "score": 0,
            "risk": "unknown",
            "reasons": [f"Ошибка проверки PiarFlow: {exc}"],
            "metrics": {"provider": "piarflow", "checked": False},
        }

    exists = safe_bool(data.get("exists"), default=False)
    is_fake = safe_bool(data.get("is_fake"), default=False)
    metrics = {
        "provider": "piarflow",
        "checked": True,
        "exists": exists,
        "is_fake": is_fake,
        "status": str(data.get("status", "")),
    }

    if is_fake:
        return {
            "score": 100,
            "risk": "high",
            "reasons": ["PiarFlow отметил пользователя как фейка / нарушителя"],
            "metrics": metrics,
        }

    if not exists:
        return {
            "score": 0,
            "risk": "unknown",
            "reasons": ["Пользователь отсутствует в базе PiarFlow"],
            "metrics": metrics,
        }

    reasons: list[str] = []
    if int(user["withdraw_frozen"] or 0):
        reasons.append("вывод заморожен администратором")

    return {
        "score": 0,
        "risk": "low",
        "reasons": reasons,
        "metrics": metrics,
    }


async def fraud_risk_label(report: dict[str, Any]) -> str:
    risk = report.get("risk")
    if risk == "high":
        return "высокий"
    if risk == "medium":
        return "средний"
    if risk == "low":
        return "низкий"
    return "неизвестно"


def parse_country_codes(raw: str) -> set[str]:
    result: set[str] = set()
    for chunk in re.split(r"[,;\s]+", raw.strip().upper()):
        if not chunk:
            continue
        result.add(normalize_country_code(chunk))
    result.discard("OTHER")
    return result or {"RU", "UA", "BY"}


async def mining_allowed_countries() -> set[str]:
    return parse_country_codes(await SETTINGS.get("mining_allowed_countries"))


async def user_mining_country_check(
    user_id: int,
    country_code: str | None,
) -> tuple[bool, str, set[str]]:
    return await GUARD.eligible(user_id), country_code, ALLOWED


async def referral_country_bonus_clause():
    return (
        " AND telegram_id IN (SELECT uid FROM af_valid)",
        (),
    )


def quality_country_label_list(countries: Iterable[str]) -> str:
    return ", ".join(COUNTRY_LABELS.get(code, code) for code in sorted(countries))


async def referral_geo_report(user_id: int) -> dict[str, Any]:
    allowed = parse_country_codes(await SETTINGS.get("withdraw_geo_allowed_countries"))
    ts = now_ts()
    params: list[Any] = [user_id]
    valid_clause = ""
    if (
        await SETTINGS.enabled("op_recheck_enabled", True)
        and await op_validity_ttl_seconds() > 0
    ):
        valid_clause = " AND (op_valid_until = 0 OR op_valid_until > ?)"
        params.append(ts)
    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            f"""
            SELECT country_code, COUNT(*) AS count
            FROM users
            WHERE referrer_id = ?
              AND op_completed = 1
              AND is_banned = 0
              AND telegram_id IN (SELECT uid FROM af_valid)
              {valid_clause}
            GROUP BY country_code
            """,
            tuple(params),
        )
    total = 0
    allowed_count = 0
    by_country: dict[str, int] = {}
    for row in rows:
        code = normalize_country_code(str(row["country_code"] or "OTHER"))
        count = int(row["count"] or 0)
        total += count
        by_country[code] = by_country.get(code, 0) + count
        if code in allowed:
            allowed_count += count
    percent = allowed_count / total * 100 if total else 0.0
    return {
        "total": total,
        "allowed_count": allowed_count,
        "percent": percent,
        "allowed": sorted(allowed),
        "by_country": by_country,
    }


async def referral_quality_report(user_id: int) -> dict[str, Any]:
    """Traffic-quality report for referrals.

    The report intentionally counts all referred users, not only users who
    completed OP. This catches blocked/low-quality traffic before sponsor
    providers see it and before such users can become "completed" referrals.
    """
    allowed = await mining_allowed_countries()
    include_banned = await SETTINGS.enabled("ref_quality_count_banned_refs", True)
    banned_clause = "" if include_banned else "AND is_banned = 0"
    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            f"""
            SELECT country_code, COUNT(*) AS count
            FROM users
            WHERE referrer_id = ?
              {banned_clause}
            GROUP BY country_code
            """,
            (user_id,),
        )

    total = 0
    good = 0
    by_country: dict[str, int] = {}
    for row in rows:
        code = normalize_country_code(str(row["country_code"] or "OTHER"))
        count = int(row["count"] or 0)
        total += count
        by_country[code] = by_country.get(code, 0) + count
        if code in allowed:
            good += count

    bad = max(total - good, 0)
    bad_percent = bad / total * 100 if total else 0.0
    max_bad_percent = max(
        await SETTINGS.number("ref_quality_max_bad_percent", 30.0), 0.0
    )
    min_refs = max(await SETTINGS.integer("ref_quality_min_referrals", 5), 0)
    violation = total >= min_refs and bad_percent > max_bad_percent + 1e-9
    return {
        "total": total,
        "good": good,
        "bad": bad,
        "good_percent": good / total * 100 if total else 0.0,
        "bad_percent": bad_percent,
        "max_bad_percent": max_bad_percent,
        "min_refs": min_refs,
        "allowed": sorted(allowed),
        "by_country": by_country,
        "violation": violation,
    }


async def get_user_geo_profile(user_id: int) -> dict[str, Any] | None:
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT telegram_id, username, first_name, country_code,
                   referrer_id, is_banned, withdraw_frozen
            FROM users
            WHERE telegram_id = ?
            """,
            (user_id,),
        )
    return dict(row) if row else None


async def safe_send_user_notice(bot: Bot | None, user_id: int, text: str) -> None:
    if bot is None:
        return
    try:
        await bot.send_message(user_id, text)
    except TelegramAPIError as exc:
        logger.warning("Не удалось уведомить пользователя %s: %s", user_id, exc)


async def user_public_label(user: dict[str, Any] | None, user_id: int) -> str:
    if not user:
        return f"<code>{user_id}</code>"
    username = str(user.get("username") or "").strip()
    first_name = str(user.get("first_name") or "").strip()
    if username:
        return f"@{h(username)} / <code>{user_id}</code>"
    if first_name:
        return f"{h(first_name)} / <code>{user_id}</code>"
    return f"<code>{user_id}</code>"


async def block_country_notice_text(code: str, allowed: Iterable[str]) -> str:
    allowed_labels = quality_country_label_list(allowed)
    country_label = COUNTRY_LABELS.get(normalize_country_code(code), "Не указана")
    return (
        "<b>Доступ к заданиям ограничен.</b>\n\n"
        "ОП, майнинг и реферальные начисления доступны только для пользователей "
        f"из разрешённых стран: <b>{h(allowed_labels)}</b>.\n"
        f"Ваша страна: <b>{h(country_label)}</b>."
    )


async def ensure_op_country_gate(
    user_id: int,
    bot: Bot | None = None,
    *,
    source: str = "required_op",
) -> tuple[bool, str]:
    return await GUARD.eligible(
        user_id, paid=False
    ), "Необходимо повторить проверку /start."


async def referral_quality_block_message(report: dict[str, Any]) -> str:
    allowed_labels = quality_country_label_list(report.get("allowed", []))
    return (
        "Заработок и доступ к боту остановлены: слишком высокая доля "
        "некачественного реферального трафика. "
        f"Допустимо до {format_amount(report['max_bad_percent'])}% вне {h(allowed_labels)}, "
        f"сейчас {format_amount(report['bad_percent'])}% "
        f"({report['bad']}/{report['total']})."
    )


async def enforce_referral_quality_policy(
    user_id: int,
    bot: Bot | None = None,
    *,
    source: str = "ref_quality",
) -> tuple[bool, str, dict[str, Any]]:
    # Не баним и не морозим за страну/качество рефералов. Некачественные страны
    # просто не засчитываются в скорость через referral_country_bonus_clause().
    report = await referral_quality_report(user_id)
    return True, "ok", report


async def referral_quality_policy_check(
    user_id: int,
    *,
    freeze: bool = True,
) -> tuple[bool, str, dict[str, Any]]:
    report = await referral_quality_report(user_id)
    return True, "ok", report


async def withdrawal_geo_policy_check(user_id: int) -> tuple[bool, str]:
    return await GUARD.eligible(user_id), "Необходимо подтвердить доступ /start."


def mask_phone_number(value: Any) -> str:
    phone = str(value or "").strip()
    if not phone:
        return "—"
    digits = re.sub(r"\D+", "", phone)
    if len(digits) <= 4:
        return "••••"
    prefix = "+" if phone.startswith("+") else ""
    if len(digits) <= 7:
        return f"{prefix}{digits[:1]}••••{digits[-2:]}"
    return f"{prefix}{digits[:1]}••••{digits[-4:]}"


def normalize_phone_number(value: Any) -> str:
    phone = str(value or "").strip()
    phone = re.sub(r"[^\d+]", "", phone)
    if phone.count("+") > 1:
        phone = phone.replace("+", "")
    if "+" in phone and not phone.startswith("+"):
        phone = phone.replace("+", "")
    return phone[:32]


async def phone_confirmation_required_for_user(user_id: int) -> bool:
    if await is_admin(user_id):
        return False
    return await SETTINGS.enabled("withdraw_phone_confirmation_enabled", True)


async def get_user_phone_status(user_id: int) -> dict[str, Any]:
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT phone_verified, phone_number, phone_verified_at
            FROM users
            WHERE telegram_id = ?
            """,
            (user_id,),
        )
    if not row:
        return {"verified": False, "phone_number": "", "verified_at": 0}
    return {
        "verified": bool(int(row["phone_verified"] or 0)),
        "phone_number": row["phone_number"] or "",
        "verified_at": int(row["phone_verified_at"] or 0),
    }


async def withdrawal_phone_policy_check(user_id: int) -> tuple[bool, str]:
    if not await phone_confirmation_required_for_user(user_id):
        return True, "ok"
    status = await get_user_phone_status(user_id)
    if status["verified"]:
        return True, "ok"
    return False, "Перед первым выводом подтвердите номер телефона кнопкой Telegram."


async def save_verified_phone(user_id: int, phone_number: str) -> None:
    phone_number = normalize_phone_number(phone_number)
    if not phone_number:
        raise RuntimeError(
            "Telegram не передал номер телефона. Нажмите кнопку ещё раз."
        )
    ts = now_ts()
    async with await DB.connect() as db:
        await db.execute(
            """
            UPDATE users
            SET phone_verified = 1,
                phone_number = ?,
                phone_verified_at = ?
            WHERE telegram_id = ?
            """,
            (phone_number, ts, user_id),
        )
        await db.commit()


def phone_request_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Отправить номер", request_contact=True)],
            [KeyboardButton(text="Отмена")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
        selective=True,
    )


async def payout_referrals(uid, db=None):
    """Count direct referrals once, including clones caught before user creation."""
    if db is None:
        async with await DB.connect() as conn:
            return await payout_referrals(uid, conn)
    row = await db.execute_fetchone(
        """
        WITH refs(id) AS (
            SELECT telegram_id FROM users WHERE referrer_id=:uid AND telegram_id<>:uid
            UNION ALL
            SELECT g.uid FROM gate g WHERE g.referral=:uid AND g.uid<>:uid
            AND NOT EXISTS(SELECT 1 FROM users u WHERE u.telegram_id=g.uid)
        ), assessed AS (
            SELECT r.id,
                (u.telegram_id IS NOT NULL AND
                  (g.uid IS NULL OR g.phone IS NOT NULL OR u.captcha_passed=1 OR u.op_completed=1)) registered,
                CASE
                  WHEN u.is_banned=1 OR a.kind='deny' OR p.expires>:ts THEN 1
                  WHEN f.updated_at>:ts-86400 AND
                    CASE WHEN json_valid(f.metrics_json) THEN json_type(f.metrics_json,'$.is_fake')='true' ELSE 0 END THEN 1
                  WHEN a.kind='allow' THEN 0
                  WHEN EXISTS (SELECT 1 FROM af_events e WHERE e.uid=r.id
                      AND e.stamp>:ts-2592000 AND (
                        (e.event='contact' AND e.detail='повтор номера' AND e.score>=100)
                        OR (e.event='deny' AND e.score>=75 AND
                          (e.detail LIKE '%метка устройства%' OR e.detail LIKE '%автоматизация%'))
                      )) THEN 1
                  ELSE 0 END bad
            FROM refs r
            LEFT JOIN users u ON u.telegram_id=r.id
            LEFT JOIN gate g ON g.uid=r.id
            LEFT JOIN af_list a ON a.uid=r.id
            LEFT JOIN provider_flags p ON p.uid=r.id
            LEFT JOIN fraud_scores f ON f.user_id=r.id
        )
        SELECT count(*) total,coalesce(sum(bad),0) bad FROM assessed WHERE registered OR bad
    """,
        {"uid": uid, "ts": now_ts()},
    )
    return row["bad"], row["total"]


async def referral_payout_error(uid, db=None):
    bad, total = await payout_referrals(uid, db)
    if bad * 10 <= total:
        return ""
    return (
        f"Вывод временно недоступен. Проверку не прошли {bad} из {total} приглашённых. "
        "Вывод откроется, когда доля снизится до 10% или меньше. Если это ошибка, обратитесь в поддержку."
    )


async def withdrawal_policy_check(user_id: int, amount: float) -> tuple[bool, str]:
    phone_allowed, phone_message = await withdrawal_phone_policy_check(user_id)
    if not phone_allowed:
        return False, phone_message

    geo_allowed, geo_message = await withdrawal_geo_policy_check(user_id)
    if not geo_allowed:
        return False, geo_message

    error = await referral_payout_error(user_id)
    if error:
        return False, error

    async with await DB.connect() as db:
        user = await db.execute_fetchone(
            "SELECT withdraw_frozen FROM users WHERE telegram_id = ?",
            (user_id,),
        )
    if user and int(user["withdraw_frozen"] or 0):
        return False, "Вывод временно заморожен администратором."

    day_ago = now_ts() - 86400
    user_daily_limit = await SETTINGS.number("user_daily_payout_limit", 0.0)
    if user_daily_limit > 0:
        user_paid_today = await get_approved_payouts_since(day_ago, user_id)
        if user_paid_today + amount > user_daily_limit + 1e-9:
            return False, (
                "Превышен дневной лимит вывода для пользователя. "
                f"Доступно сегодня: {format_amount(max(user_daily_limit - user_paid_today, 0))}."
            )

    daily_limit = await SETTINGS.number("daily_payout_limit", 0.0)
    if daily_limit > 0:
        paid_today = await get_approved_payouts_since(day_ago)
        if paid_today + amount > daily_limit + 1e-9:
            return False, "Дневной лимит выплат системы исчерпан. Попробуйте позже."

    if await SETTINGS.enabled("treasury_enabled", True) and await SETTINGS.enabled(
        "withdrawals_require_treasury", False
    ):
        overview = await treasury_overview()
        if amount > overview["available"] + 1e-9:
            return False, (
                "В казне сейчас недостаточно средств для новой заявки. "
                "Попробуйте позже."
            )
    return True, "ok"


async def withdrawal_limits_check_db(
    db: aiosqlite.Connection,
    user_id: int,
    amount: float,
) -> tuple[bool, str]:
    day_ago = now_ts() - 86400

    user_daily_limit = await SETTINGS.number("user_daily_payout_limit", 0.0)
    if user_daily_limit > 0:
        row = await db.execute_fetchone(
            """
            SELECT COALESCE(SUM(amount), 0) AS amount
            FROM withdrawals
            WHERE status = 'approved'
              AND user_id = ?
              AND COALESCE(processed_at, created_at) >= ?
            """,
            (user_id, day_ago),
        )
        paid = float(row["amount"] or 0) if row else 0.0
        if paid + amount > user_daily_limit + 1e-9:
            return False, (
                "Превышен дневной лимит вывода для пользователя. "
                f"Доступно сегодня: {format_amount(max(user_daily_limit - paid, 0))}."
            )

    daily_limit = await SETTINGS.number("daily_payout_limit", 0.0)
    if daily_limit > 0:
        row = await db.execute_fetchone(
            """
            SELECT COALESCE(SUM(amount), 0) AS amount
            FROM withdrawals
            WHERE status = 'approved'
              AND COALESCE(processed_at, created_at) >= ?
            """,
            (day_ago,),
        )
        paid = float(row["amount"] or 0) if row else 0.0
        if paid + amount > daily_limit + 1e-9:
            return False, "Дневной лимит выплат системы исчерпан. Попробуйте позже."

    if await SETTINGS.enabled("treasury_enabled", True) and await SETTINGS.enabled(
        "withdrawals_require_treasury", False
    ):
        treasury = await treasury_db(db)
        min_reserve = await SETTINGS.number("treasury_min_reserve", 0.0)
        pending_row = await db.execute_fetchone(
            """
            SELECT COALESCE(SUM(amount), 0) AS amount
            FROM withdrawals
            WHERE status = 'pending'
            """,
        )
        pending = float(pending_row["amount"] or 0) if pending_row else 0.0
        available = max(treasury - min_reserve - pending, 0.0)
        if daily_limit > 0:
            paid_today_row = await db.execute_fetchone(
                """
                SELECT COALESCE(SUM(amount), 0) AS amount
                FROM withdrawals
                WHERE status = 'approved'
                  AND COALESCE(processed_at, created_at) >= ?
                """,
                (day_ago,),
            )
            paid_today = float(paid_today_row["amount"] or 0) if paid_today_row else 0.0
            available = min(available, max(daily_limit - paid_today, 0.0))
        if amount > available + 1e-9:
            return False, (
                "В казне сейчас недостаточно средств для новой заявки. "
                "Попробуйте позже."
            )
    return True, "ok"


async def create_withdrawal(
    user_id: int,
    target_username: str,
    amount: float,
) -> int:
    if not math.isfinite(amount) or amount <= 0:
        raise RuntimeError("Некорректная сумма")
    allowed, message = await withdrawal_policy_check(user_id, amount)
    if not allowed:
        raise RuntimeError(message)

    ts = now_ts()
    async with await DB.connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        if not await GUARD.eligible(user_id, db):
            raise RuntimeError("Подтвердите доступ через /start.")
        error = await referral_payout_error(user_id, db)
        if error:
            raise RuntimeError(error)
        if await db.execute_fetchone(
            "SELECT 1 FROM withdrawals WHERE user_id=? AND status='pending'", (user_id,)
        ):
            raise RuntimeError("У вас уже есть активная заявка.")
        user = await db.execute_fetchone(
            """
            SELECT balance, is_banned, withdraw_frozen,
                   phone_verified, phone_number, phone_verified_at
            FROM users
            WHERE telegram_id = ?
            """,
            (user_id,),
        )
        if not user or int(user["is_banned"]):
            await db.rollback()
            raise RuntimeError("Пользователь заблокирован или не найден")
        if int(user["withdraw_frozen"] or 0):
            await db.rollback()
            raise RuntimeError("Вывод временно заморожен администратором")
        if await phone_confirmation_required_for_user(user_id) and not int(
            user["phone_verified"] or 0
        ):
            await db.rollback()
            raise RuntimeError(
                "Перед первым выводом подтвердите номер телефона кнопкой Telegram."
            )
        if float(user["balance"]) + 1e-9 < amount:
            await db.rollback()
            raise RuntimeError("Недостаточно средств на балансе")

        allowed_inside, message_inside = await withdrawal_limits_check_db(
            db, user_id, amount
        )
        if not allowed_inside:
            await db.rollback()
            raise RuntimeError(message_inside)

        await db.execute(
            """
            UPDATE users
            SET balance = balance - ?, held_balance = held_balance + ?
            WHERE telegram_id = ?
            """,
            (amount, amount, user_id),
        )
        cursor = await db.execute(
            """
            INSERT INTO withdrawals(
                user_id, target_username, amount,
                phone_number, phone_verified_at, created_at
            ) VALUES(?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                target_username,
                amount,
                user["phone_number"] if int(user["phone_verified"] or 0) else None,
                int(user["phone_verified_at"] or 0),
                ts,
            ),
        )
        withdrawal_id = int(cursor.lastrowid)
        await db.commit()
    invalidate_admin_cache()
    return withdrawal_id


async def process_withdrawal(
    withdrawal_id: int,
    admin_id: int,
    approve: bool,
    comment: str | None = None,
) -> tuple[bool, dict[str, Any] | None]:
    ts = now_ts()
    new_status = "approved" if approve else "declined"
    treasury_delta = 0.0
    async with await DB.connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        withdrawal = await db.execute_fetchone(
            "SELECT * FROM withdrawals WHERE id = ?",
            (withdrawal_id,),
        )
        if not withdrawal or withdrawal["status"] != "pending":
            await db.rollback()
            return False, dict(withdrawal) if withdrawal else None

        amount = float(withdrawal["amount"])
        user_id = int(withdrawal["user_id"])
        if admin_id not in CONFIG.admin_ids or not math.isfinite(amount) or amount <= 0:
            return False, None
        if approve and (
            not await GUARD.eligible(user_id, db)
            or not await db.execute_fetchone(
                "SELECT 1 FROM users WHERE telegram_id=? AND withdraw_frozen=0 AND held_balance>=?-1e-9",
                (user_id, amount),
            )
        ):
            return False, dict(
                withdrawal, error="Проверьте доступ, заморозку и резерв пользователя."
            )
        if approve:
            error = await referral_payout_error(user_id, db)
            if error:
                return False, dict(withdrawal, error=error)
            for setting, who in [
                ("daily_payout_limit", None),
                ("user_daily_payout_limit", user_id),
            ]:
                limit = await SETTINGS.number(setting, 0)
                if limit > 0:
                    used = await db.execute_fetchone(
                        """SELECT coalesce(sum(amount),0) n FROM withdrawals
                        WHERE status='approved' AND processed_at>=? AND (? IS NULL OR user_id=?)""",
                        (ts - 86400, who, who),
                    )
                    if used["n"] + amount > limit + 1e-9:
                        return False, dict(
                            withdrawal, error="Превышен дневной лимит выплат."
                        )
        if (
            approve
            and await SETTINGS.enabled("treasury_enabled", True)
            and await SETTINGS.enabled("treasury_auto_deduct_on_approve", True)
        ):
            current_treasury = await treasury_db(db)
            min_reserve = await SETTINGS.number("treasury_min_reserve", 0.0)
            if (
                await SETTINGS.enabled("withdrawals_require_treasury", False)
                and current_treasury - amount < min_reserve - 1e-9
            ):
                result = dict(withdrawal)
                result["error"] = "В казне недостаточно средств для одобрения заявки."
                await db.rollback()
                return False, result
        if approve:
            await db.execute(
                """
                UPDATE users
                SET held_balance = MAX(held_balance - ?, 0)
                WHERE telegram_id = ?
                """,
                (amount, user_id),
            )
            if await SETTINGS.enabled(
                "treasury_enabled", True
            ) and await SETTINGS.enabled("treasury_auto_deduct_on_approve", True):
                current_treasury = await treasury_db(db)
                new_treasury = max(current_treasury - amount, 0.0)
                await db.execute(
                    """
                    INSERT INTO settings(key, value, updated_at)
                    VALUES('treasury_balance', ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = excluded.updated_at
                    """,
                    (format_amount(new_treasury, 6), ts),
                )
                await db.execute(
                    """
                    INSERT INTO treasury_transactions(
                        admin_id, user_id, amount, kind, comment, created_at
                    ) VALUES(?, ?, ?, 'withdraw_approve', ?, ?)
                    """,
                    (admin_id, user_id, -amount, f"withdrawal #{withdrawal_id}", ts),
                )
                treasury_delta = -amount
        else:
            await db.execute(
                """
                UPDATE users
                SET balance = balance + ?, held_balance = MAX(held_balance - ?, 0)
                WHERE telegram_id = ?
                """,
                (amount, amount, user_id),
            )
        await db.execute(
            """
            UPDATE withdrawals
            SET status = ?, admin_id = ?, comment = ?, processed_at = ?
            WHERE id = ?
            """,
            (new_status, admin_id, comment, ts, withdrawal_id),
        )
        await db.commit()
        if treasury_delta:
            SETTINGS.cache["treasury_balance"] = format_amount(new_treasury, 6)
    invalidate_admin_cache()
    result = dict(withdrawal)
    result["treasury_delta"] = treasury_delta
    return True, result


async def get_bot_username(bot: Bot) -> str:
    username = (await SETTINGS.get("bot_username")).strip().lstrip("@")
    if username:
        return username
    me = await bot.get_me()
    username = me.username or ""
    if username:
        await SETTINGS.set("bot_username", username)
    return username


async def referral_link(bot: Bot, user_id: int) -> str:
    username = await get_bot_username(bot)
    if not username:
        return ""
    return f"https://t.me/{username}?start={user_id}"


async def referral_bonus_public_description(currency: str) -> str:
    policy = await economy_speed_policy()
    ref_bonus = float(policy["ref_bonus"])
    mode = str(policy["ref_bonus_mode"])
    if mode == "fixed":
        return (
            f"+{format_amount(ref_bonus)} {h(currency)}/час за каждого активного "
            "реферала из разрешённых стран."
        )
    tier_1 = int(policy["ref_bonus_tier_1_refs"])
    factor_2 = float(policy["ref_bonus_tier_2_factor"])
    soft_cap = float(policy["ref_bonus_soft_cap"])
    cap_text = (
        f" Лимит суммарного реф. бонуса — {format_amount(soft_cap)} {h(currency)}/час."
        if soft_cap > 0
        else ""
    )
    return (
        f"За активных рефералов из разрешённых стран: первые {tier_1} дают "
        f"+{format_amount(ref_bonus)} {h(currency)}/час, далее бонус плавно снижается "
        f"(следующий tier: x{format_amount(factor_2)}).{cap_text}"
    )


async def main_menu_text(
    bot: Bot,
    user_id: int,
    *,
    projected: bool = False,
) -> str:
    stats = await get_user_stats(user_id, accrue=not projected, projected=projected)
    user = stats["user"]
    ref_link = await referral_link(bot, user_id)
    currency = await SETTINGS.get("currency_name")
    referral_bonus_line = await referral_bonus_public_description(currency)
    boost_until = int(user["boost_until"] or 0)
    boost_line = ""
    if boost_until > now_ts():
        minutes = max((boost_until - now_ts()) // 60, 1)
        boost_line = f"\n├ Ускорение x2 активно ещё — <b>{minutes} мин.</b>"

    mining_block_line = ""
    if await offline_op_recheck_due(user_id, user):
        mining_block_line = (
            "\n├ Майнинг — <b>остановлен</b> (пройдите ОП для продолжения)"
        )
    country_ok, country_code, allowed_countries = await user_mining_country_check(
        user_id,
        str(user.get("country_code", "") or "")
        if isinstance(user, dict)
        else str(user["country_code"] or ""),
    )
    if not mining_block_line and not country_ok:
        mining_block_line = (
            "\n├ Майнинг — <b>не начисляется</b> "
            f"(страна: {h(country_label(country_code))}; разрешены: "
            f"{h(quality_country_label_list(allowed_countries))})"
        )
    else:
        (
            quality_ok,
            _quality_message,
            quality_report,
        ) = await referral_quality_policy_check(
            user_id,
            freeze=False,
        )
        if not mining_block_line and not quality_ok:
            mining_block_line = (
                "\n├ Майнинг — <b>приостановлен</b> "
                f"(некачественных рефералов: {format_amount(quality_report['bad_percent'])}%)"
            )

    pick = await emoji("settings", "⚙️")
    people = await emoji("people", "👥")
    gift = await emoji("gift", "🎁")

    return (
        f"{pick} <b>МАЙНИНГ АКТИВЕН</b>\n"
        f"{gift} <b>Доступное ускорение: x2</b>\n\n"
        f"├ Баланс — <b>{format_amount(user['balance'])}</b> {h(currency)}\n"
        f"├ В заявках — <b>{format_amount(user['held_balance'])}</b> {h(currency)}\n"
        f"├ Скорость — <b>{format_amount(stats['speed'])}</b> {h(currency)}/час\n"
        f"├ Активных рефералов — <b>{stats['active_refs']}</b>"
        f"{boost_line}"
        f"{mining_block_line}\n\n"
        f"<blockquote>Ваша реферальная ссылка:\n"
        f"<code>{h(ref_link or 'Укажите BOT_USERNAME в настройках')}</code>\n\n"
        f"{referral_bonus_line}\n"
        f"{people} Приглашайте друзей, чтобы увеличить скорость.</blockquote>"
    )


async def invitation_button(link: str) -> InlineKeyboardButton:
    policy = await economy_speed_policy()
    base, _ = speed_with_policy(0, 0, 0, **policy)
    first, _ = speed_with_policy(1, 0, 0, **policy)
    bonus = max(0, first - base)
    currency = (await SETTINGS.get("currency_name")).strip() or "⭐"
    if currency.lower() in {
        "звёзд",
        "звезд",
        "звезда",
        "звёзды",
        "звезды",
        "stars",
        "⭐",
    }:
        currency = "⭐"

    def amount(value):
        return f"{format_amount(value).replace('.', ',')} {currency}"

    name = (await SETTINGS.get("bot_name")).strip() or "Star Miner"
    lines = [
        f"🚀 Присоединяйся ко мне в {name}!",
        "",
        f"⛏ Базовая скорость — {amount(base)} в час",
    ]
    if round(bonus, 4) > 0:
        lines.append(f"👥 За первого активного друга — +{amount(bonus)} в час")
    if any(
        [
            await SETTINGS.get(key)
            for key in ("piarflow_token", "tgrass_token", "botohub_token")
        ]
    ):
        duration = max(60, await SETTINGS.integer("boost_duration_seconds", 3600))
        lines.append(
            f"⚡ Буст ×{format_amount(policy['multiplier'])} на {format_duration(duration)}"
        )
    minimum = await SETTINGS.number("min_withdraw", 50)
    if minimum > 0:
        lines.append(f"💸 Вывод от {amount(minimum)}")
    lines.extend(
        [
            "",
            "Переходи по ссылке, пройди проверку и выполни задания, чтобы запустить майнинг.",
        ]
    )
    query = urlencode({"url": link, "text": "\n".join(lines)}, quote_via=quote)
    return ibutton(
        "Пригласить друга", url="https://t.me/share/url?" + query, icon="people"
    )


async def main_menu_keyboard(bot: Bot, user_id: int) -> InlineKeyboardMarkup:
    link = await referral_link(bot, user_id)
    keyboard = [
        [ibutton("Обновить баланс", callback_data="menu:refresh", icon="loading")],
        [ibutton("Карта секторов", callback_data="game:sectors", icon="apps")],
        [
            ibutton("Станция", callback_data="game:station", icon="settings"),
            ibutton("Артефакты", callback_data="game:artifacts", icon="box"),
        ],
        [
            ibutton(
                "Глобальная аномалия", callback_data="game:anomaly", icon="growth_chart"
            )
        ],
        [
            ibutton(
                f"Активировать буст ×2 на {format_duration(max(60, await SETTINGS.integer('boost_duration_seconds', 3600)))}",
                callback_data="boost:start",
                icon="gift",
            )
        ],
        [ibutton("Вывести", callback_data="withdraw:start", icon="send_money")],
        [ibutton("Топ пользователей", callback_data="top:menu", icon="stats_chart")],
    ]
    if link:
        keyboard.append([await invitation_button(link)])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


async def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[ibutton("◁ Назад", callback_data="menu:refresh")]]
    )


async def show_menu(message: Message, bot: Bot) -> None:
    """Show menu and accrue balance once.

    Баланс обновляется только при /start, /menu и кнопке
    «Обновить баланс». Фоновое live-редактирование отключено, чтобы не ловить
    Telegram Flood Control.
    """
    if not message.from_user:
        return
    stop_live_balance(message.from_user.id)
    text = await main_menu_text(bot, message.from_user.id)
    keyboard = await main_menu_keyboard(bot, message.from_user.id)
    await message.answer(text, reply_markup=keyboard)


async def edit_or_answer_menu(callback: CallbackQuery, bot: Bot) -> None:
    """Refresh menu and accrue balance once."""
    if not callback.from_user or not callback.message:
        return
    stop_live_balance(callback.from_user.id)
    text = await main_menu_text(bot, callback.from_user.id)
    keyboard = await main_menu_keyboard(bot, callback.from_user.id)
    try:
        await callback.message.edit_text(text, reply_markup=keyboard)
    except TelegramAPIError:
        await callback.message.answer(text, reply_markup=keyboard)


def stop_live_balance(user_id: int) -> None:
    old_task = LIVE_BALANCE_TASKS.pop(user_id, None)
    if old_task and not old_task.done():
        old_task.cancel()


def start_live_balance(bot: Bot, user_id: int, chat_id: int, message_id: int) -> None:
    # Live-обновление отключено из-за Telegram Flood Control.
    stop_live_balance(user_id)
    return


async def live_balance_updater(
    bot: Bot,
    user_id: int,
    chat_id: int,
    message_id: int,
) -> None:
    if not await SETTINGS.enabled("live_balance_enabled", True):
        return
    interval = max(await SETTINGS.integer("live_balance_interval_seconds", 1), 1)
    lifetime = max(await SETTINGS.integer("live_balance_lifetime_seconds", 600), 30)
    end_at = now_ts() + lifetime
    last_text = ""
    while now_ts() < end_at:
        await asyncio.sleep(interval)
        if not await SETTINGS.enabled("live_balance_enabled", True):
            return
        if await user_is_banned(user_id):
            return
        async with await DB.connect() as db:
            row = await db.execute_fetchone(
                "SELECT op_completed FROM users WHERE telegram_id = ?",
                (user_id,),
            )
        if not row or not int(row["op_completed"] or 0):
            return
        text = await main_menu_text(bot, user_id, projected=True)
        if text == last_text:
            continue
        keyboard = await main_menu_keyboard(bot, user_id)
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=keyboard,
            )
            last_text = text
        except TelegramAPIError as exc:
            message = str(exc).lower()
            if "message is not modified" in message:
                last_text = text
                continue
            return


def row_value(
    row: aiosqlite.Row | dict[str, Any] | None, key: str, default: Any = None
) -> Any:
    if row is None:
        return default
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


async def offline_op_recheck_due(
    user_id: int,
    row: aiosqlite.Row | dict[str, Any] | None = None,
) -> bool:
    if await is_admin(user_id):
        return False
    if not await SETTINGS.enabled("offline_op_recheck_enabled", True):
        return False
    if not await SETTINGS.enabled("mining_requires_op", True):
        return False
    if not await SETTINGS.enabled("op_recheck_enabled", True):
        return False
    max_hours = await SETTINGS.number("max_accrual_hours", 24.0)
    if max_hours <= 0:
        return False

    if row is None:
        async with await DB.connect() as db:
            row = await db.execute_fetchone(
                """
                SELECT op_completed, last_balance_update
                FROM users
                WHERE telegram_id = ?
                """,
                (user_id,),
            )
    if not row or not int(row_value(row, "op_completed", 0) or 0):
        return False
    last_update = int(row_value(row, "last_balance_update", 0) or 0)
    if last_update <= 0:
        return False
    return now_ts() - last_update >= int(max_hours * 3600)


async def mining_stopped_notice_text(user_id: int) -> str:
    if await is_admin(user_id):
        return ""
    if not await SETTINGS.enabled("mining_stop_notice_enabled", True):
        return ""
    if not await SETTINGS.enabled("mining_requires_op", True):
        return ""

    ts = now_ts()
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT op_completed, op_valid_until, last_balance_update,
                   mining_stop_notified_at
            FROM users
            WHERE telegram_id = ?
            """,
            (user_id,),
        )
        if not row or not int(row["op_completed"] or 0):
            return ""

        reasons: list[str] = []
        ttl = await op_validity_ttl_seconds()
        op_valid_until = int(row["op_valid_until"] or 0)
        if (
            await SETTINGS.enabled("op_recheck_enabled", True)
            and ttl > 0
            and op_valid_until > 0
            and op_valid_until <= ts
        ):
            reasons.append("истёк период обязательной подписки")

        max_hours = await SETTINGS.number("max_accrual_hours", 24.0)
        last_update = int(row["last_balance_update"] or 0)
        if (
            max_hours > 0
            and last_update > 0
            and ts - last_update >= int(max_hours * 3600)
        ):
            reasons.append(
                f"закончился максимум офлайн-начисления: {format_duration(int(max_hours * 3600))}"
            )

        if not reasons:
            return ""

        cooldown = max(
            await SETTINGS.integer("mining_stop_notice_cooldown_seconds", 21600), 0
        )
        last_notice = int(row["mining_stop_notified_at"] or 0)
        if cooldown > 0 and last_notice and ts - last_notice < cooldown:
            return ""

        await db.execute(
            "UPDATE users SET mining_stop_notified_at = ? WHERE telegram_id = ?",
            (ts, user_id),
        )
        await db.commit()

    clock = await emoji("clock", "⏱️")
    return (
        f"{clock} <b>МАЙНИНГ ОСТАНОВЛЕН</b>\n\n"
        "Причина: " + "; ".join(h(reason) for reason in reasons) + ".\n\n"
        "Чтобы снова запустить начисление, пройдите обязательную подписку ниже."
    )


async def send_mining_stopped_notice_if_needed(
    target: Message | CallbackQuery, user_id: int
) -> None:
    text = await mining_stopped_notice_text(user_id)
    if not text:
        return
    try:
        if isinstance(target, CallbackQuery):
            if target.message:
                await target.message.answer(text)
        else:
            await target.answer(text)
    except TelegramAPIError as exc:
        logger.warning(
            "Не удалось отправить уведомление об остановке майнинга %s: %s",
            user_id,
            exc,
        )


async def has_required_op_access(user_id: int) -> bool:
    return await GUARD.eligible(user_id)


async def ensure_required_op_message(message: Message, bot: Bot) -> bool:
    if not message.from_user:
        return False
    if await has_required_op_access(message.from_user.id):
        return True
    await send_required_op_tasks_message(message, bot)
    return False


async def ensure_required_op_callback(callback: CallbackQuery) -> bool:
    if await has_required_op_access(callback.from_user.id):
        return True
    await callback.answer("Сначала пройдите обязательную подписку", show_alert=True)
    if callback.message:
        await send_required_op_tasks_callback(callback)
    return False


def is_placeholder_channel_value(value: str) -> bool:
    normalized = value.strip().lower().rstrip("/")
    return normalized in {
        "@your_payout_channel",
        "your_payout_channel",
        "https://t.me/your_payout_channel",
        "http://t.me/your_payout_channel",
    }


def normalize_channel_id(value: str) -> int | str | None:
    value = value.strip()
    if not value or is_placeholder_channel_value(value):
        return None
    value = value.rstrip("/")
    match = re.search(r"(?:https?://)?(?:t\.me|telegram\.me)/([^/?#]+)", value)
    if match:
        username = match.group(1).strip()
        return username if username.startswith("@") else f"@{username}"
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if value.startswith("@"):
        return value
    # Если админ указал просто username без @ — Telegram Bot API принимает @username.
    if re.fullmatch(r"[A-Za-z0-9_]{5,32}", value):
        return f"@{value}"
    return value


async def payout_channel_url() -> str:
    url = (await SETTINGS.get("payout_channel_url")).strip()
    if is_placeholder_channel_value(url):
        url = ""
    if url:
        if url.startswith(("http://", "https://")):
            return url
        if url.startswith("@"):
            return "https://t.me/" + url[1:]
        if re.fullmatch(r"[A-Za-z0-9_]{5,32}", url):
            return "https://t.me/" + url
        return url
    channel_id_raw = (await SETTINGS.get("payout_channel_id")).strip()
    channel_id = normalize_channel_id(channel_id_raw)
    if isinstance(channel_id, str) and channel_id.startswith("@"):
        return "https://t.me/" + channel_id[1:]
    return ""


async def payout_channel_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    url = await payout_channel_url()
    if url:
        rows.append([ibutton("Канал выплат", url=url, icon="megaphone")])
    rows.append(
        [ibutton("Проверить подписку", callback_data="payout:check", icon="check")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def has_payout_channel_access(user_id: int, bot: Bot) -> bool:
    if await is_admin(user_id):
        return True
    if not await SETTINGS.enabled("payout_channel_required", True):
        return True
    raw_channel_id = (await SETTINGS.get("payout_channel_id")).strip()
    channel_id = normalize_channel_id(raw_channel_id)
    if channel_id is None:
        return False
    try:
        member = await bot.get_chat_member(channel_id, user_id)
    except TelegramAPIError as exc:
        logger.warning(
            "Не удалось проверить подписку на канал выплат %s -> %s для %s: %s",
            raw_channel_id,
            channel_id,
            user_id,
            exc,
        )
        return False
    status = getattr(member.status, "value", str(member.status)).lower()
    return status in {"creator", "administrator", "member"} or bool(
        getattr(member, "is_member", False)
    )


async def payout_channel_required_text() -> str:
    lock = await emoji("lock", "🔒")
    title = (await SETTINGS.get("payout_channel_title")).strip() or "канал выплат"
    channel_id = (await SETTINGS.get("payout_channel_id")).strip()
    if not channel_id or is_placeholder_channel_value(channel_id):
        return (
            f"{lock} <b>КАНАЛ ВЫПЛАТ НЕ НАСТРОЕН</b>\n\n"
            "Администратор должен указать <code>PAYOUT_CHANNEL_ID</code> "
            "или настроить канал выплат в админ-панели."
        )
    url = await payout_channel_url()
    link_line = f"\nСсылка: {h(url)}\n" if url else ""
    return (
        f"{lock} <b>ПОДПИШИТЕСЬ НА КАНАЛ ВЫПЛАТ</b>\n\n"
        f"Для использования бота и подачи заявок на вывод нужна подписка на "
        f"<b>{h(title)}</b>.\n"
        f"{link_line}\n"
        "После подписки нажмите «Проверить подписку».\n\n"
        "<blockquote>Если после подписки проверка не проходит, добавьте бота "
        "администратором в канал выплат или укажите корректный @username / ID "
        "канала в настройках.</blockquote>"
    )


async def ensure_payout_channel_message(message: Message, bot: Bot) -> bool:
    if not message.from_user:
        return False
    if await has_payout_channel_access(message.from_user.id, bot):
        return True
    await message.answer(
        await payout_channel_required_text(),
        reply_markup=await payout_channel_keyboard(),
    )
    return False


async def ensure_payout_channel_callback(callback: CallbackQuery, bot: Bot) -> bool:
    if await has_payout_channel_access(callback.from_user.id, bot):
        return True
    await callback.answer("Сначала подпишитесь на канал выплат", show_alert=True)
    if callback.message:
        try:
            await callback.message.edit_text(
                await payout_channel_required_text(),
                reply_markup=await payout_channel_keyboard(),
            )
        except TelegramAPIError:
            await callback.message.answer(
                await payout_channel_required_text(),
                reply_markup=await payout_channel_keyboard(),
            )
    return False


async def ensure_user_access_message(message: Message, bot: Bot) -> bool:
    if not await ensure_captcha_message(message, bot):
        return False
    if not await ensure_country_message(message, bot):
        return False
    if message.from_user:
        quality_allowed, quality_message, _ = await enforce_referral_quality_policy(
            message.from_user.id,
            bot,
            source="access_message",
        )
        if not quality_allowed:
            await message.answer(quality_message)
            return False
        country_allowed, country_message = await ensure_op_country_gate(
            message.from_user.id,
            bot,
            source="access_message",
        )
        if not country_allowed:
            await message.answer(country_message)
            return False
    if not public_command(message) and not await ensure_required_op_message(
        message, bot
    ):
        return False
    return await ensure_payout_channel_message(message, bot)


async def ensure_user_access_callback(callback: CallbackQuery, bot: Bot) -> bool:
    if not await ensure_captcha_callback(callback):
        return False
    if not await ensure_country_callback(callback):
        return False
    quality_allowed, quality_message, _ = await enforce_referral_quality_policy(
        callback.from_user.id,
        bot,
        source="access_callback",
    )
    if not quality_allowed:
        await callback.answer("Доступ ограничен антифрод-системой", show_alert=True)
        if callback.message:
            await callback.message.answer(quality_message)
        return False
    country_allowed, country_message = await ensure_op_country_gate(
        callback.from_user.id,
        bot,
        source="access_callback",
    )
    if not country_allowed:
        await callback.answer("ОП недоступно для вашей страны", show_alert=True)
        if callback.message:
            await callback.message.answer(country_message)
        return False
    if not game_access(callback.data) and not await ensure_required_op_callback(
        callback
    ):
        return False
    return await ensure_payout_channel_callback(callback, bot)


@router.callback_query(F.data == "payout:check")
async def cb_payout_check(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer("Проверяю...")
    if not await ensure_captcha_callback(callback):
        return
    if not await ensure_country_callback(callback):
        return
    if not await ensure_required_op_callback(callback):
        return
    if await ensure_payout_channel_callback(callback, bot):
        await edit_or_answer_menu(callback, bot)


@router.callback_query(F.data.startswith("country:set:"))
async def cb_country_set(callback: CallbackQuery, bot: Bot) -> None:
    code = await auto_assign_user_country(callback.from_user)
    await callback.answer("Страна определяется автоматически", show_alert=True)
    if callback.message:
        await callback.message.answer(
            "<b>Ручной выбор страны отключён.</b>\n\n"
            f"Страна назначена автоматически: <b>{h(COUNTRY_LABELS[code])}</b>."
        )
    if not await ensure_required_op_callback(callback):
        return
    if not await ensure_payout_channel_callback(callback, bot):
        return
    await edit_or_answer_menu(callback, bot)


async def build_op_keyboard(
    offers: list[Any],
    check_callback: str,
    include_back: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for index, offer in enumerate(offers, start=1):
        link = offer_link(offer)
        if not link or not link.startswith(("http://", "https://")):
            continue
        row.append(
            ibutton(
                sponsor_button_label(offer, index),
                url=link,
                icon=sponsor_button_icon(offer),
            )
        )
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([ibutton("Проверить", callback_data=check_callback, icon="check")])
    if include_back:
        rows.append([ibutton("◁ Назад", callback_data="menu:refresh")])
    elif check_callback == "op:check":
        rows.append([ibutton("Главное меню", callback_data="op:menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


GUARD = Guard(DB, CONFIG.bot_token)
from providers import (
    NAMES,
    rotation_keys,
    clean,
    flagged,
    confirmed,
    issued,
    valid_result as valid_result,
)

LOCKED = {
    "bonus_event_probability": "0",
    "botohub_url": BOTOHUB_OP_DEFAULT_URL,
    "tgrass_url": TGRASS_DEFAULT_URL,
    "tgrass_reset_url": TGRASS_RESET_DEFAULT_URL,
    "mining_country_filter_enabled": "1",
    "op_country_gate_enabled": "1",
    "withdraw_geo_check_enabled": "1",
    "botohub_required_no_sponsors_access": "0",
    "botohub_boost_no_sponsors_access": "0",
    "required_op_enabled": "1",
    "mining_requires_op": "1",
    "op_recheck_enabled": "1",
    "mining_allowed_countries": ",".join(sorted(ALLOWED)),
    "ref_quality_count_only_allowed_refs": "1",
    "piarflow_base_url": PIARFLOW_DEFAULT_BASE_URL,
    "piarflow_boost_no_sponsors_access": "0",
    "piarflow_required_no_sponsors_access": "0",
    "economy_auto_repair_on_startup": "0",
}


def game_access(callback_data):
    return callback_data in {
        "game:sectors",
        "game:station",
        "game:artifacts",
        "game:anomaly",
        "top:menu",
    } or (callback_data or "").startswith(("top:view:", "game:sector:"))


def public_command(message):
    return (message.text or "").partition(" ")[0].partition("@")[0] in {"/help", "/top"}


async def gate_update(handler, event, data):
    u = event.from_user
    cb = isinstance(event, CallbackQuery)
    msg = event.message if cb else event
    if (
        not u
        or u.is_bot
        or not isinstance(msg, Message)
        or msg.chat.type != "private"
        or msg.chat.id != u.id
    ):
        return
    uid = u.id
    if (
        cb
        and uid in CONFIG.admin_ids
        and (event.data or "").startswith(
            ("admin:set:", "admin:setvalue:", "admin:toggle:")
        )
        and event.data.split(":")[2] in LOCKED
    ):
        return await event.answer("Настройка закреплена защитой.", show_alert=True)
    if uid in CONFIG.admin_ids and (
        (cb and (event.data or "").startswith("admin:"))
        or (
            not cb
            and (
                (event.text or "").split("@")[0] == "/admin"
                or (event.text or "").startswith("/af ")
                or str(data.get("raw_state", "")).startswith("AdminStates:")
            )
        )
    ):
        if (
            cb
            and data.get("raw_state") == AdminStates.set_setting.state
            and data.get("state")
        ):
            await data["state"].clear()
        return await handler(event, data)
    async with GUARD.locks[uid % 256]:
        if await user_is_banned(uid):
            return await msg.answer("Доступ ограничен.")
        async with await DB.connect() as c:
            if await af.hard_stop(c, uid, now_ts()):
                if cb:
                    await event.answer()
                return await msg.answer(
                    "Доступ ограничен. Обратитесь к администратору."
                )
            row = await GUARD.state(uid, c)
        if not row or row["until_ts"] <= now_ts():
            if cb:
                await event.answer()
            if row and row["paid"]:
                await accrue_balance(uid)
            if not row:
                match = re.fullmatch(r"/start(?:@\w+)?\s+([0-9]{1,16})", msg.text or "")
                await GUARD.remember(uid, int(match[1]) if match else None)
            if data.get("state"):
                await data["state"].clear()
            return await msg.answer(
                "<b>Проверка входа</b>\nОткройте Mini App, пройдите проверку и нажмите «Продолжить».",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="Пройти проверку",
                                web_app=WebAppInfo(url=GUARD.url + "/"),
                            )
                        ],
                        [
                            InlineKeyboardButton(
                                text="Продолжить", callback_data="gate:next"
                            )
                        ],
                    ]
                ),
            )
        if not row["phone"]:
            if cb:
                await event.answer()
            if not cb and msg.text in ("/cancel", "Отмена"):
                async with await DB.connect() as c:
                    await c.execute(
                        "UPDATE gate SET until_ts=0 WHERE uid=? AND phone IS NULL",
                        (uid,),
                    )
                    await c.commit()
                return await msg.answer(
                    "Проверка отменена. Для нового входа нажмите /start.",
                    reply_markup=ReplyKeyboardRemove(),
                )
            if cb or not msg.contact or msg.forward_origin:
                return await msg.answer(
                    "Поделитесь своим контактом кнопкой Telegram. Страна номера должна совпадать с регионом подключения.",
                    reply_markup=phone_request_keyboard(),
                )
            new = await ensure_user(msg, row["referral"])
            if not await GUARD.contact(uid, msg.contact):
                return await msg.answer(
                    "Контакт не прошёл проверку региона или уже используется.",
                    reply_markup=phone_request_keyboard(),
                )
            await msg.answer("Проверка пройдена.", reply_markup=ReplyKeyboardRemove())
            queue_bh_views_hi(uid, new)
            return await sponsor_flow(msg, u, False, False)
        if row["paid"] <= now_ts():
            if (cb and game_access(event.data)) or (not cb and public_command(msg)):
                if await GUARD.eligible(uid, paid=False):
                    return await handler(event, data)
                return await msg.answer("Повторите вход через /start.")
            if (cb and event.data in {"menu:refresh", "op:menu"}) or (
                not cb and msg.text == "/menu"
            ):
                if cb:
                    await event.answer()
                return await show_idle_menu(
                    msg, uid, "Откройте задания для запуска начислений."
                )
        if row["paid"] <= now_ts() or (
            cb and event.data in {"gate:next", "op:check", "op:menu"}
        ):
            if cb:
                await event.answer()
            if row["paid"] > now_ts():
                if await ensure_payout_channel_message_for_id(msg, uid):
                    return await show_verified(msg, uid)
                return
            if row["paid"]:
                await accrue_balance(uid)
            return await sponsor_flow(msg, u, False, cb and event.data == "op:check")
        return await handler(event, data)


async def show_verified(msg, uid):
    await msg.answer(
        await main_menu_text(msg.bot, uid),
        reply_markup=await main_menu_keyboard(msg.bot, uid),
    )


async def ensure_payout_channel_message_for_id(msg, uid):
    if await has_payout_channel_access(uid, msg.bot):
        return True
    await msg.answer(
        await payout_channel_required_text(),
        reply_markup=await payout_channel_keyboard(),
    )
    return False


router.message.outer_middleware(gate_update)
router.callback_query.outer_middleware(gate_update)


async def grant(session, result):
    uid, sid, p = session["user_id"], session["id"], session["provider"]
    boost = session["mode"] == "v4_boost"
    if boost:
        await accrue_balance(uid)
    else:
        async with await DB.connect() as c:
            parent = await c.execute_fetchone(
                "SELECT referrer_id FROM users WHERE telegram_id=?", (uid,)
            )
        if parent and parent["referrer_id"]:
            await accrue_balance(parent["referrer_id"])
    async with await DB.connect() as c:
        await c.execute("BEGIN IMMEDIATE")
        ts = now_ts()
        s = await c.execute_fetchone(
            "SELECT * FROM op_sessions WHERE id=? AND user_id=? AND provider=? AND mode=? AND status='pending'",
            (sid, uid, p, session["mode"]),
        )
        if (
            not s
            or s["mode"] not in ("v4_access", "v4_boost")
            or not await GUARD.eligible(uid, c, boost)
        ):
            return False
        g = await GUARD.state(uid, c)
        if s["created_at"] < max(g["last_ts"], ts - await session_ttl(p)) or (
            not boost and g["paid"] > ts
        ):
            return False
        offer = json.loads(s["response_json"])
        links = json.loads(s["links_json"])
        if p == "rotation" and (
            result != [part.get("check") for part in offer["parts"]]
            or offer["bot"] != CONFIG.bot_token.split(":")[0]
            or any("check" not in part for part in offer["parts"])
        ):
            return False
        if not confirmed(p, boost, offer, links, result):
            return False
        keys = receipt_keys(p, offer, boost)
        for key in keys:
            if key.startswith("trafix:"):
                global_key = f"{offer['bot']}:{key}"
                inserted = await c.execute(
                    "INSERT OR IGNORE INTO receipts VALUES(0,?,?)", (global_key, sid)
                )
                if not inserted.rowcount:
                    return False
            cur = await c.execute(
                "INSERT OR IGNORE INTO receipts VALUES(?,?,?)", (uid, key, sid)
            )
            if not cur.rowcount:
                return False
        await c.execute(
            "INSERT INTO payments VALUES(?,?,?,0)", (f"auto:{sid}", sid, ts)
        )
        if boost:
            duration = max(60, await SETTINGS.integer("boost_duration_seconds", 3600))
            cur = await c.execute(
                "UPDATE users SET boost_until=? WHERE telegram_id=? AND boost_until<=?",
                (min(ts + duration, g["paid"]), uid, ts),
            )
            if not cur.rowcount:
                return False
        else:
            until = min(ts + await op_validity_ttl_seconds(), g["until_ts"])
            await c.execute("UPDATE gate SET paid=? WHERE uid=?", (until, uid))
            await c.execute(
                """UPDATE users SET op_completed=1,op_completed_at=?,op_valid_until=?,
              last_periodic_task_at=?,last_balance_update=?,last_seen=? WHERE telegram_id=?""",
                (ts, until, ts, ts, ts, uid),
            )
        await c.execute(
            "UPDATE op_sessions SET status='done',checked_at=?,response_json=? WHERE id=?",
            (ts, json.dumps(dict(offer=offer, check=result)), sid),
        )
        await c.commit()
        return True


def receipt_keys(p, d, boost):
    if p == "rotation":
        return rotation_keys(d)
    entries = issued(p, d, boost)
    return list(entries) + [f"{p}:{v}" for v in entries.values() if v is not None]


async def session_ttl(p):
    if p == "botohub":
        return max(
            1, min(1800, await SETTINGS.integer("botohub_bind_ttl_seconds", 180))
        )
    if p == "piarflow":
        return max(
            1, min(1800, await SETTINGS.integer("piarflow_session_ttl_seconds", 1800))
        )
    return 1800


async def raw_request_tasks(p, u, mode, boost, links=None, limit=None, session_id=None):
    if p == "trafix":
        return await trafix_request(u.id, limit, session_id)
    if p == "piarflow":
        if links:
            return await PIARFLOW.check_sponsors(u.id, links, mode=mode)
        if limit:
            limit = min(
                limit, max(1, await SETTINGS.integer("piarflow_max_sponsors", 5))
            )
        return await PIARFLOW.get_sponsors(u, u.id, mode=mode, max_sponsors=limit)
    if p == "botohub":
        return await BOTOHUB_OP.get_tasks(
            u, mode=mode, is_task=boost, extended=not boost, max_op=limit
        )
    if p == "tgrass":
        if (
            boost
            and not links
            and await SETTINGS.enabled("tgrass_reset_before_boost", True)
        ):
            await TGRASS.reset_offers(u.id)
        if limit:
            cap = await SETTINGS.integer("tgrass_offers_limit", 0)
            if cap > 0:
                limit = min(limit, cap)
        return await TGRASS.get_offers(u, mode=mode, offers_limit=limit)
    raise ValueError("provider")


async def request_tasks(p, u, mode, boost, links=None, limit=None, session_id=None):
    outcome = ""
    try:
        result = await raw_request_tasks(p, u, mode, boost, links, limit, session_id)
        records = [
            item
            for field in ("sponsors", "offers", "tasks")
            for item in (result.get(field) or [])
            if isinstance(item, dict)
        ]
        if any(flagged(x) for x in [result, *records]):
            outcome = "ограничение"
        elif any(
            x.get("status") == "not_counted"
            or x.get("counted") is False
            or x.get("paid") is False
            for x in [result, *records]
        ):
            outcome = "не оплачено"
        elif not clean(result):
            outcome = "пропуск или отказ"
        elif (
            not links
            and result.get("status") != "register"
            and not issued(p, result, boost)
        ):
            outcome = "нет заданий"
        return result
    except Exception:
        outcome = "ошибка запроса"
        raise
    finally:
        if outcome:
            async with await DB.connect() as c:
                await af.log(c, u.id, "api", p + " · " + outcome)
                await c.commit()


async def block_flag(uid):
    async with await DB.connect() as c:
        await c.execute(
            "UPDATE gate SET paid=0,until_ts=0,reason='review' WHERE uid=?", (uid,)
        )
        await c.execute(
            "UPDATE op_sessions SET status='blocked' WHERE user_id=? AND status='pending'",
            (uid,),
        )
        await c.execute(
            "INSERT OR REPLACE INTO provider_flags VALUES(?,?)", (uid, now_ts() + 86400)
        )
        await c.commit()


async def show_idle_menu(msg, uid, notice="Сейчас нет доступных заданий."):
    """Gameplay is separate from the confirmed earning interval."""
    if not await GUARD.eligible(uid, paid=False):
        return await msg.answer("Повторите вход через /start.")
    if not await ensure_payout_channel_message_for_id(msg, uid):
        return
    stop_live_balance(uid)
    async with await DB.connect() as c:
        user = await c.execute_fetchone(
            "SELECT balance, held_balance FROM users WHERE telegram_id=?", (uid,)
        )
    currency = h(await SETTINGS.get("currency_name"))
    active = await count_active_referrals(uid)
    text = (
        "⭐ <b>Главное меню</b>\n\n"
        f"Баланс — <b>{format_amount(user['balance'])}</b> {currency}\n"
        f"В заявках — <b>{format_amount(user['held_balance'])}</b> {currency}\n"
        f"Активных рефералов — <b>{active}</b>\n\n"
        f"{h(notice)}\nМайнинг на паузе. Можно запустить экспедицию. "
        "Звёзды начнут начисляться только после подтверждения заданий."
    )
    buttons = [
        [ibutton("Задания для майнинга", callback_data="op:check", icon="loading")],
        [ibutton("Карта секторов", callback_data="game:sectors", icon="apps")],
        [
            ibutton("Станция", callback_data="game:station"),
            ibutton("Артефакты", callback_data="game:artifacts"),
        ],
        [
            ibutton("Аномалия", callback_data="game:anomaly"),
            ibutton("Топ пользователей", callback_data="top:menu"),
        ],
    ]
    if await is_admin(uid):
        buttons.append([ibutton("Админ-панель", callback_data="admin:home")])
    link = await referral_link(msg.bot, uid)
    if link:
        text += f"\n\nВаша ссылка для приглашения\n<code>{h(link)}</code>"
        buttons.append([await invitation_button(link)])
    return await msg.answer(
        text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )


class TrafixHTTPError(RuntimeError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"Trafix HTTP {status}")


_trafix_retry = 0.0


async def trafix_request(uid, limit=None, session_id=None):
    global _trafix_retry
    key = await SETTINGS.get("trafix_token")
    if not key or time.monotonic() < _trafix_retry:
        raise RuntimeError("Trafix unavailable")
    headers = {"Authorization": "Bearer " + key}
    if key.startswith("tfx_test_"):
        headers["X-Trafix-Mock-Scenario"] = os.getenv("TRAFIX_MOCK_SCENARIO", "ok")
    if session_id:
        path = "check"
        body = dict(user_id=uid, session_id=session_id)
    else:
        path = "sponsors"
        body = dict(
            user=dict(id=uid, chat_id=uid), max_sponsors=limit, excluded_resource_ids=[]
        )
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as client:
        for attempt in range(2):
            try:
                async with client.post(
                    "https://ref.trafixapp.xyz/v1/mandatory/" + path,
                    headers=headers,
                    json=body,
                    allow_redirects=False,
                ) as response:
                    if response.status == 429:
                        try:
                            info = await response.json()
                            wait = max(
                                float(response.headers.get("Retry-After", "0")),
                                float(info.get("retry_after_ms", 0)) / 1000,
                            )
                        except (
                            ValueError,
                            TypeError,
                            AttributeError,
                            aiohttp.ClientError,
                        ):
                            wait = 60
                        _trafix_retry = time.monotonic() + max(1, wait)
                        raise RuntimeError("Trafix cooldown")
                    if session_id and response.status in (404, 410):
                        return {"status": "session_expired"}
                    if response.status >= 500 and session_id and not attempt:
                        raise aiohttp.ClientError()
                    if response.status != 200:
                        raise TrafixHTTPError(response.status)
                    data = await response.json()
                    if not isinstance(data, dict):
                        raise RuntimeError("Invalid response")
                    if key.startswith("tfx_test_") and session_id:
                        data["sandbox"] = True
                    return data
            except (TimeoutError, aiohttp.ClientError):
                if attempt or not session_id:
                    raise
                await asyncio.sleep(0.4)


async def rotation_limit():
    return max(1, min(10, await SETTINGS.integer("op_rotation_limit", 5)))


def denied(data):
    return flagged(data) or any(
        flagged(item) or item.get("credit_status") == "antifraud_rejected"
        for field in ("sponsors", "offers", "tasks", "results")
        for item in (data.get(field) or [])
        if isinstance(item, dict)
    )


def batch_links(parts):
    return [
        link for part in parts for link in issued(part["name"], part["offer"], False)
    ]


async def already_used(uid, keys):
    async with await DB.connect() as c:
        for key in keys:
            if key.startswith("trafix:") and await c.execute_fetchone(
                "SELECT 1 FROM receipts WHERE uid=0 AND link=?",
                (CONFIG.bot_token.split(":")[0] + ":" + key,),
            ):
                return True
        return await c.execute_fetchone(
            "SELECT 1 FROM receipts WHERE uid=? AND link IN ("
            + ",".join("?" for _ in keys)
            + ")",
            (uid, *keys),
        )


async def show_batch(msg, batch, notice=""):
    offers = []
    for part in batch["parts"]:
        if "check" in part:
            continue
        if part["name"] == "trafix":
            offers.extend(
                x
                for x in part["offer"]["sponsors"]
                if not x["completed"] and x["offer_id"] not in part.get("finished", [])
            )
        else:
            offers.extend(
                session_sponsors_from_links(
                    list(issued(part["name"], part["offer"], False))
                )
            )
    return await msg.answer(
        notice + "Для запуска майнинга выполните задания и нажмите «Проверить».",
        reply_markup=await build_op_keyboard(offers, "op:check"),
    )


def op_problem(exc):
    if isinstance(exc, TimeoutError):
        return "тайм-аут"
    if isinstance(exc, TrafixHTTPError):
        return f"HTTP {exc.status}"
    if isinstance(exc, aiohttp.ClientError):
        return "ошибка соединения или формата ответа"
    code = re.search(r"HTTP (\d{3})", str(exc))
    if code:
        return "HTTP " + code[1]
    if str(exc) == "Trafix cooldown":
        return "HTTP 429"
    return "ошибка API"


def empty_reason(name, data):
    if (
        data.get("error")
        or data.get("ok") is False
        or data.get("success") is False
        or data.get("status") in {"error", "failed", "blocked"}
    ):
        return "ошибка API"
    if (
        data.get("status") in {"completed", "no_offers"}
        or data.get("skip") is True
        or data.get("completed") is True
    ):
        return "нет новых заданий"
    field = {
        "piarflow": "sponsors",
        "trafix": "sponsors",
        "tgrass": "offers",
        "botohub": "tasks",
    }[name]
    rows = data.get(field)
    if rows == []:
        return "пустой список"
    if isinstance(rows, list) and rows:
        if name == "piarflow" and all(isinstance(x, dict) for x in rows):
            pending = [x for x in rows if x.get("status") == "unsubscribed"]
            if not pending and all(x.get("status") == "subscribed" for x in rows):
                return "все подписки уже выполнены"
            if pending and all(x.get("price") == 0 for x in pending):
                return "только задания с нулевой ценой"
            if issued(name, data, False):
                return "задания уже засчитаны"
        return f"получено {len(rows)}, нет новых оплачиваемых заданий с проверкой"
    return "неожиданный формат ответа"


async def select_piarflow(uid, data, limit):
    # PiarFlow accepts a list of links on check, so a repeat need not drop the entire batch.
    selected = []
    async with await DB.connect() as c:
        candidates = (data.get("sponsors") or [])[:50]
        urls = [
            x.get("link")
            for x in candidates
            if isinstance(x, dict) and isinstance(x.get("link"), str)
        ]
        if not urls:
            return dict(data, sponsors=[])
        used = {
            row["link"]
            for row in await c.execute_fetchall(
                "SELECT link FROM receipts WHERE uid=? AND link IN ("
                + ",".join("?" for _ in urls)
                + ")",
                (uid, *urls),
            )
        }
    for item in candidates:
        if not isinstance(item, dict):
            continue
        one = dict(data, sponsors=[item])
        links = list(issued("piarflow", one, False))
        if (
            links
            and links[0] not in [x["link"] for x in selected]
            and links[0] not in used
        ):
            selected.append(item)
        if len(selected) >= limit:
            break
    return dict(data, sponsors=selected)


async def collect_rotation(msg, u):
    uid = u.id
    target = await rotation_limit()
    others = []
    for name in ("trafix", "tgrass", "botohub"):
        if name == "trafix" and not await SETTINGS.enabled("trafix_enabled", True):
            continue
        if (await SETTINGS.get(name + "_token")).strip():
            others.append(name)
    if others:
        async with await DB.connect() as c:
            row = await c.execute_fetchone(
                "SELECT COUNT(*) AS n FROM op_sessions WHERE user_id=? AND provider='rotation'",
                (uid,),
            )
        start = (uid + row["n"]) % len(others)
        others = others[start:] + others[:start]
    order = (
        ["piarflow"] if (await SETTINGS.get("piarflow_token")).strip() else []
    ) + others
    parts = []
    failed = False
    for index, name in enumerate(order):
        used = batch_links(parts)
        remaining = target - len(used)
        if remaining <= 0:
            break
        limit = (
            remaining
            if name == "piarflow"
            else max(1, remaining // (len(order) - index))
        )
        try:
            async with asyncio.timeout(7):
                data = await request_tasks(name, u, "v4_access", False, limit=limit)
            if denied(data):
                await block_flag(uid)
                return await msg.answer(
                    "Партнёр ограничил доступ. Повторите вход через сутки."
                )
            if name == "piarflow" and data.get("status") == "register":
                return await msg.answer(
                    await piarflow_register_text(),
                    reply_markup=await piarflow_register_keyboard("op:check", data),
                )
            original = data
            if name == "piarflow":
                data = await select_piarflow(uid, data, remaining)
            links = list(issued(name, data, False))
            if not links:
                failed |= empty_reason(name, original) in {
                    "ошибка API",
                    "неожиданный формат ответа",
                }
                continue
            if set(used).intersection(links) or len(links) > remaining:
                continue
            if await already_used(uid, receipt_keys(name, data, False)):
                continue
            ttl = await session_ttl(name)
            if name == "trafix":
                ttl = min(ttl, data["expires_in"])
            parts.append(dict(name=name, offer=data, until=now_ts() + ttl, limit=limit))
        except (
            aiohttp.ClientError,
            TimeoutError,
            RuntimeError,
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
        ) as exc:
            failed = True
            logger.warning("Rotation %s: %s", name, op_problem(exc))
    if not parts:
        notice = (
            "Не удалось загрузить задания. Попробуйте позже."
            if failed or not order
            else "Сейчас нет новых заданий."
        )
        return await show_idle_menu(msg, uid, notice)
    batch = dict(parts=parts, bot=CONFIG.bot_token.split(":")[0], target=target)
    await save_op_session(uid, "rotation", "v4_access", batch_links(parts), batch)
    return await show_batch(msg, batch)


async def store_batch(sid, batch):
    async with await DB.connect() as c:
        await c.execute(
            "UPDATE op_sessions SET response_json=?,links_json=? WHERE id=? AND status='pending' AND provider='rotation'",
            (json.dumps(batch), json.dumps(batch_links(batch["parts"])), sid),
        )
        await c.commit()


async def check_rotation(msg, u, session, checking):
    uid, sid = u.id, session["id"]
    batch = json.loads(session["response_json"])
    parts = batch["parts"]

    async def close(reason):
        await finish_op_session(sid, reason, batch)
        return await show_idle_menu(
            msg, uid, "Список устарел или не был засчитан. Запросите новые задания."
        )

    state = await GUARD.state(uid)
    if (
        batch["bot"] != CONFIG.bot_token.split(":")[0]
        or session["created_at"] < state["last_ts"]
        or any("check" not in p and p["until"] <= now_ts() for p in parts)
    ):
        await finish_op_session(sid, "expired", batch)
        return await collect_rotation(msg, u)
    if not checking:
        return await show_batch(msg, batch)
    for part in parts:
        if "check" in part:
            continue
        name, offer = part["name"], part["offer"]
        links = list(issued(name, offer, False))
        try:
            async with asyncio.timeout(14):
                result = await request_tasks(
                    name,
                    u,
                    "v4_access",
                    False,
                    links,
                    limit=part["limit"],
                    session_id=offer.get("session_id"),
                )
        except (RuntimeError, TimeoutError, aiohttp.ClientError, ValueError):
            return await show_batch(
                msg,
                batch,
                "Не удалось проверить задания. Попробуйте позже.\n",
            )
        if denied(result):
            await block_flag(uid)
            return await msg.answer(
                "Партнёр ограничил доступ. Повторите вход через сутки."
            )
        if name == "piarflow" and clean(result):
            rows = result.get("sponsors") or []
            refused = {
                x.get("link")
                for x in rows
                if isinstance(x, dict) and x.get("status") == "not_counted"
            }
            if refused:
                if any(
                    x.get("reason") == "block_twink"
                    for x in rows
                    if isinstance(x, dict)
                ):
                    return await close("unpaid")
                keep = [x for x in offer["sponsors"] if x["link"] not in refused]
                if not keep:
                    return await close("unpaid")
                offer["sponsors"] = keep
                links = list(issued(name, offer, False))
                result = dict(
                    result, sponsors=[x for x in rows if x.get("link") not in refused]
                )
        if name == "trafix":
            if result.get("sandbox"):
                return await close("sandbox")
            rows = result.get("results", [])
            if (
                not isinstance(rows, list)
                or any(
                    not isinstance(x, dict) or not isinstance(x.get("offer_id"), str)
                    for x in rows
                )
                or len({x["offer_id"] for x in rows}) != len(rows)
            ):
                return await show_batch(
                    msg, batch, "Не удалось проверить задания. Попробуйте позже.\n"
                )
            statuses = {x.get("credit_status") for x in rows}
            if result.get("status") in ("session_expired", "no_offers") or statuses & {
                "expired",
                "revoked",
            }:
                return await close("expired")
            nxt = result.get("next_session")
            if nxt and denied(nxt):
                await block_flag(uid)
                return await msg.answer("Партнёр ограничил доступ.")
            if (
                nxt
                and nxt.get("status") == "pending"
                and all(x["type"] == "register" for x in offer["sponsors"])
                and confirmed(name, False, offer, links, result)
            ):
                new_links = issued(name, nxt, False)
                rest = batch_links([p for p in parts if p is not part])
                if (
                    not new_links
                    or set(new_links).intersection(rest)
                    or len(rest) + len(new_links) > batch["target"]
                    or await already_used(uid, receipt_keys(name, nxt, False))
                ):
                    return await close("expired")
                part.update(
                    offer=nxt,
                    until=now_ts() + min(1800, nxt["expires_in"]),
                    finished=[],
                )
                await store_batch(sid, batch)
                return await show_batch(msg, batch)
            part["finished"] = [
                x["offer_id"] for x in rows if x.get("completed") is True
            ]
            paid = set(part.get("paid", []))
            if (
                clean(result)
                and result.get("ok", True) is True
                and result.get("status") in ("completed", "incomplete")
            ):
                paid.update(
                    x["offer_id"]
                    for x in rows
                    if x.get("completed") is True
                    and x.get("credit_status") == "paid"
                    and x["offer_id"] in issued(name, offer, False).values()
                )
            part["paid"] = sorted(paid)
            if "hold" in statuses:
                await store_batch(sid, batch)
                return await show_batch(
                    msg, batch, "Задание ещё проверяется. Попробуйте позже.\n"
                )
            for x in rows:
                if x.get("credit_status") == "already_paid" and x["offer_id"] in paid:
                    x["credit_status"] = "paid"
        if confirmed(name, False, offer, links, result):
            part["check"] = result
        elif (
            result.get("status") == "not_counted"
            or result.get("paid") is False
            or result.get("counted") is False
        ):
            return await close("unpaid")
        await store_batch(sid, batch)
    if not all("check" in p for p in parts):
        return await show_batch(msg, batch, "Остались неподтверждённые задания.\n")
    if await grant(session, [p["check"] for p in parts]):
        if await ensure_payout_channel_message_for_id(msg, uid):
            return await show_verified(msg, uid)
        return
    return await close("unpaid")


async def sponsor_flow(msg, u, boost, checking):
    uid = u.id
    if not await GUARD.eligible(uid, paid=boost):
        return await msg.answer("Повторите вход через /start.")
    if boost and await get_boost_remaining(uid) > 0:
        return await msg.answer("Ускорение уже действует.")
    mode = "v4_boost" if boost else "v4_access"
    action = "boost:check" if boost else "op:check"
    async with await DB.connect() as c:
        row = await c.execute_fetchone(
            "SELECT provider FROM op_sessions WHERE user_id=? AND mode=? AND status='pending' ORDER BY id DESC LIMIT 1",
            (uid, mode),
        )
    session = await get_latest_op_session(uid, row["provider"], mode) if row else None
    if session and now_ts() - session["created_at"] > await session_ttl(
        session["provider"]
    ):
        await finish_op_session(session["id"], "expired")
        session = None
    try:
        if not session or checking:
            async with await DB.connect() as c:
                cur = await c.execute(
                    """INSERT INTO api_cooldown(uid,ts) VALUES(?,unixepoch())
                    ON CONFLICT(uid) DO UPDATE SET ts=unixepoch() WHERE ts<=unixepoch()-3""",
                    (uid,),
                )
                await c.commit()
            if not cur.rowcount:
                if not boost and not session and not checking:
                    return await show_idle_menu(msg, uid)
                return await msg.answer("Подождите три секунды и повторите проверку.")
        if session and session["provider"] == "rotation":
            return await check_rotation(msg, u, session, checking)
        if not session and not boost and await SETTINGS.enabled("op_rotation", True):
            return await collect_rotation(msg, u)
        if session:
            p, links = session["provider"], session["links"]
            if checking:
                result = await request_tasks(p, u, mode, boost, links)
                if flagged(result) or any(
                    flagged(item)
                    for field in ("sponsors", "offers", "tasks")
                    for item in (result.get(field) or [])
                    if isinstance(item, dict)
                ):
                    await block_flag(uid)
                    return await msg.answer(
                        "Партнёр ограничил доступ. Повторите вход через сутки."
                    )
                if await grant(session, result):
                    if boost:
                        return await msg.answer("Ускорение включено. /menu")
                    if await ensure_payout_channel_message_for_id(msg, uid):
                        await show_verified(msg, uid)
                    return
                if isinstance(result, dict) and (
                    not clean(result)
                    or result.get("prev_outdated") is True
                    or any(
                        not clean(i)
                        for i in result.get("sponsors", [])
                        if isinstance(i, dict)
                    )
                ):
                    await finish_op_session(session["id"], "unpaid", result)
                    return await msg.answer(
                        "Партнёр не подтвердил задание. Начисления нет. Попробуйте позже."
                    )
        else:
            for p in (await selected_op_provider(), await fallback_op_provider()):
                if not p or not (await SETTINGS.get(p + "_token")).strip():
                    continue
                try:
                    result = await request_tasks(p, u, mode, boost)
                except (aiohttp.ClientError, TimeoutError, RuntimeError) as exc:
                    logger.warning("Task request %s: %s", p, type(exc).__name__)
                    continue
                if flagged(result) or any(
                    flagged(item)
                    for field in ("sponsors", "offers", "tasks")
                    for item in (result.get(field) or [])
                    if isinstance(item, dict)
                ):
                    await block_flag(uid)
                    return await msg.answer(
                        "Партнёр ограничил доступ. Повторите вход через сутки."
                    )
                if p == "piarflow" and result.get("status") == "register":
                    return await msg.answer(
                        await piarflow_register_text(),
                        reply_markup=await piarflow_register_keyboard(action, result),
                    )
                if (
                    result.get("status") == "not_counted"
                    or result.get("paid") is False
                    or result.get("counted") is False
                    or any(
                        not clean(item)
                        for field in ("sponsors", "offers", "tasks")
                        for item in (result.get(field) or [])
                        if isinstance(item, dict)
                    )
                ):
                    return await msg.answer("Партнёр не подтвердил задание.")
                links = list(issued(p, result, boost))
                if not links:
                    continue
                keys = receipt_keys(p, result, boost)
                async with await DB.connect() as c:
                    dup = await c.execute_fetchone(
                        "SELECT 1 FROM receipts WHERE uid=? AND link IN ("
                        + ",".join("?" for _ in keys)
                        + ")",
                        (uid, *keys),
                    )
                if dup:
                    continue
                await save_op_session(uid, p, mode, links, result)
                break
            else:
                if not boost:
                    return await show_idle_menu(msg, uid)
                return await msg.answer("Новых заданий пока нет. Попробуйте позже.")
        return await msg.answer(
            ("Для ускорения" if boost else "Для запуска майнинга")
            + " выполните задания и нажмите «Проверить».",
            reply_markup=await build_op_keyboard(
                session_sponsors_from_links(links), action, boost
            ),
        )
    except Exception as exc:
        logger.warning("Sponsor flow failed: %s", type(exc).__name__)
        return await msg.answer("Не удалось подтвердить задания. Попробуйте позже.")


async def send_required_op_tasks_message(message, bot):
    await sponsor_flow(message, message.from_user, False, False)


async def send_required_op_tasks_callback(callback):
    await sponsor_flow(callback.message, callback.from_user, False, True)


async def send_op_tasks(callback, checking=False):
    await sponsor_flow(callback.message, callback.from_user, True, checking)


@router.message(CommandStart())
async def cmd_start(message: Message, bot: Bot) -> None:
    is_new_user = await ensure_user(message)
    if message.from_user:
        queue_bh_views_hi(message.from_user.id, is_new_user)
    if message.from_user and await user_is_banned(message.from_user.id):
        await message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_message(message, bot):
        return
    await show_menu(message, bot)


@router.message(Command("menu"))
async def cmd_menu(message: Message, bot: Bot) -> None:
    await ensure_user(message)
    if message.from_user and await user_is_banned(message.from_user.id):
        await message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_message(message, bot):
        return
    await show_menu(message, bot)


@router.message(Command("help"))
async def cmd_help(message: Message, bot: Bot) -> None:
    await ensure_user(message)
    if not await ensure_user_access_message(message, bot):
        return
    currency = await SETTINGS.get("currency_name")
    text = (
        "<b>Как работает бот</b>\n\n"
        f"Баланс {h(currency)} начисляется автоматически по скорости в час. "
        "Рефералы увеличивают скорость, если они активны. "
        "Кнопка ускорения открывает задания выбранного ОП-провайдера. "
        "После выполнения всех заданий скорость временно умножается.\n\n"
        "Команды: /start, /menu, /top, /help"
    )
    await message.answer(text)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=ReplyKeyboardRemove())


@router.callback_query(F.data == "menu:refresh")
async def cb_refresh(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, bot):
        return
    await edit_or_answer_menu(callback, bot)
    queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data == "boost:start")
async def cb_boost_start(callback: CallbackQuery) -> None:
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, callback.bot):
        return
    await send_op_tasks(callback)
    queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data == "boost:check")
async def cb_boost_check(callback: CallbackQuery) -> None:
    await callback.answer("Проверяю выполнение...")
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, callback.bot):
        return
    await send_op_tasks(callback, checking=True)
    queue_bh_views_ad(callback.from_user.id)


async def edit_or_answer_callback(
    callback: CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
) -> None:
    if not callback.message:
        return
    try:
        await callback.message.edit_text(text, reply_markup=keyboard)
    except TelegramAPIError:
        await callback.message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "game:sectors")
async def cb_game_sectors(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, bot):
        return
    text = await star_sectors_text(callback.from_user.id)
    keyboard = await star_sectors_keyboard(callback.from_user.id)
    await edit_or_answer_callback(callback, text, keyboard)
    queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data.startswith("game:sector:"))
async def cb_game_sector_start(callback: CallbackQuery, bot: Bot) -> None:
    sector_key = str(callback.data or "").split(":", 2)[-1]
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, bot):
        return
    ok, message = await start_star_sector(callback.from_user.id, sector_key)
    prefix = "<b>Экспедиция запущена</b>" if ok else "<b>Экспедиция не запущена</b>"
    if not await GUARD.eligible(callback.from_user.id):
        prefix += "\nНачисления на паузе до подтверждения заданий."
    text = f"{prefix}\n\n{h(message)}\n\n" + await star_sectors_text(
        callback.from_user.id
    )
    keyboard = await star_sectors_keyboard(callback.from_user.id)
    await edit_or_answer_callback(callback, text, keyboard)
    queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data == "game:station")
async def cb_game_station(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, bot):
        return
    await edit_or_answer_callback(
        callback,
        await star_station_text(callback.from_user.id),
        await star_station_keyboard(await GUARD.eligible(callback.from_user.id)),
    )
    queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data.startswith("game:upgrade:"))
async def cb_game_station_upgrade(callback: CallbackQuery, bot: Bot) -> None:
    module_key = str(callback.data or "").split(":", 2)[-1]
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, bot):
        return
    ok, message = await upgrade_star_station_module(callback.from_user.id, module_key)
    status = "✅" if ok else "⚠️"
    text = f"{status} {h(message)}\n\n" + await star_station_text(callback.from_user.id)
    await edit_or_answer_callback(callback, text, await star_station_keyboard())
    queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data == "game:artifacts")
async def cb_game_artifacts(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, bot):
        return
    await edit_or_answer_callback(
        callback,
        await star_artifacts_text(callback.from_user.id),
        await star_artifacts_keyboard(),
    )
    queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data == "game:anomaly")
async def cb_game_anomaly(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, bot):
        return
    await edit_or_answer_callback(
        callback,
        await star_anomaly_text(callback.from_user.id),
        await star_anomaly_keyboard(),
    )
    queue_bh_views_ad(callback.from_user.id)


def piarflow_registration_url(data: dict[str, Any]) -> str:
    additional = data.get("additional") or {}
    if isinstance(additional, dict):
        url = str(additional.get("registration_url") or "").strip()
        if url:
            return url
    return "https://t.me/PiarFlowBot"


async def piarflow_register_text() -> str:
    lock = await emoji("lock", "🔒")
    return (
        f"{lock} <b>НУЖНА РЕГИСТРАЦИЯ В PIARFLOW</b>\n\n"
        "Перед выполнением заданий запустите PiarFlowBot, затем вернитесь "
        "в этот бот и нажмите кнопку проверки ещё раз."
    )


async def piarflow_register_keyboard(
    check_callback: str,
    data: dict[str, Any],
    *,
    include_back: bool = False,
) -> InlineKeyboardMarkup:
    rows = [
        [
            ibutton(
                "Запустить PiarFlowBot", url=piarflow_registration_url(data), icon="bot"
            )
        ],
        [ibutton("Проверить снова", callback_data=check_callback, icon="check")],
    ]
    if include_back:
        rows.append([ibutton("◁ Назад", callback_data="menu:refresh")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def session_sponsors_from_links(links: list[str]) -> list[dict[str, Any]]:
    return [
        {"link": str(link), "status": "unsubscribed", "type": offer_type(str(link))}
        for link in links
        if str(link).startswith(("http://", "https://"))
    ]


def offer_link(offer: Any) -> str:
    if isinstance(offer, dict):
        return str(offer.get("link") or "")
    return str(offer or "")


def offer_type(offer: Any) -> str:
    if isinstance(offer, dict):
        return str(offer.get("type") or "").lower()
    link = offer_link(offer).lower()
    if "startapp" in link or "app" in link:
        return "resource"
    if "bot" in link:
        return "bot"
    if "t.me" in link or "telegram" in link:
        return "channel"
    return "resource"


def sponsor_button_label(offer: Any, index: int) -> str:
    kind = offer_type(offer)
    if kind == "register":
        return (
            "Заполнить профиль"
            if "register_profile" in offer_link(offer)
            else "Регистрация"
        )
    if kind == "channel":
        return f"Канал {index}"
    if kind == "bot":
        return f"Бот {index}"
    if kind == "folder":
        return f"Папка {index}"
    return f"Ресурс {index}"


def sponsor_button_icon(offer: Any) -> str:
    kind = offer_type(offer)
    if kind == "bot":
        return "bot"
    if kind == "folder":
        return "apps"
    if kind == "resource":
        return "link"
    return "megaphone"


PERIODS: dict[str, tuple[str, int | None]] = {
    "all": ("за всё время", None),
    "day": ("за день", 86400),
    "week": ("за неделю", 7 * 86400),
    "month": ("за месяц", 30 * 86400),
}

TOP_METRICS: dict[str, str] = {
    "refs": "рефералам",
    "speed": "скорости майнинга",
    "earned": "заработку",
}


def period_since(period: str) -> int | None:
    item = PERIODS.get(period)
    if not item:
        return None
    seconds = item[1]
    return None if seconds is None else now_ts() - seconds


async def refresh_leaderboard_balances(limit: int = 500) -> None:
    """Не пересчитываем сотни пользователей при открытии топа.

    Массовое начисление в callback-кнопке создавало много последовательных
    записей в SQLite и могло блокировать весь бот ошибкой `database is locked`.
    Баланс теперь начисляется пользователю при его действиях, а топы читают уже
    сохранённые значения.
    """
    return


async def top_menu_text() -> str:
    chart = await emoji("stats_chart", "📊")
    return (
        f"{chart} <b>ТОП ПОЛЬЗОВАТЕЛЕЙ</b>\n\n"
        "Выберите метрику рейтинга.\n"
        "Периодные топы по заработку начинают собираться после установки этой версии."
    )


async def top_menu_keyboard(admin_mode: bool = False) -> InlineKeyboardMarkup:
    back_callback = "admin:home" if admin_mode else "menu:refresh"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ibutton(
                    "По рефералам", callback_data="top:view:refs:all", icon="people"
                ),
                ibutton(
                    "По скорости",
                    callback_data="top:view:speed:all",
                    icon="growth_chart",
                ),
            ],
            [
                ibutton(
                    "По заработку", callback_data="top:view:earned:all", icon="money"
                )
            ],
            [ibutton("◁ Назад", callback_data=back_callback)],
        ]
    )


async def top_period_keyboard(
    metric: str, admin_mode: bool = False
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if metric == "speed":
        rows.append(
            [ibutton("Обновить", callback_data="top:view:speed:all", icon="loading")]
        )
    else:
        rows.extend(
            [
                [
                    ibutton("Всё время", callback_data=f"top:view:{metric}:all"),
                    ibutton("День", callback_data=f"top:view:{metric}:day"),
                ],
                [
                    ibutton("Неделя", callback_data=f"top:view:{metric}:week"),
                    ibutton("Месяц", callback_data=f"top:view:{metric}:month"),
                ],
            ]
        )
    back_callback = "admin:home" if admin_mode else "menu:refresh"
    rows.append([ibutton("◁ К топам", callback_data="top:menu")])
    rows.append([ibutton("◁ Назад", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def public_user_link(row: aiosqlite.Row | dict[str, Any]) -> str:
    user_id = int(row["telegram_id"])
    username = row["username"] if row["username"] else ""
    first_name = row["first_name"] if row["first_name"] else ""
    label = f"@{username}" if username else first_name or f"Пользователь {user_id}"
    return f'<a href="tg://user?id={user_id}">{h(label)}</a>'


async def get_top_referrals(period: str, limit: int = 10) -> list[dict[str, Any]]:
    since = period_since(period)
    condition = ""
    params: list[Any] = []
    if since is not None:
        condition = "AND COALESCE(NULLIF(r.op_completed_at, 0), r.created_at) >= ?"
        params.append(since)
    params.append(limit)
    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            f"""
            SELECT u.telegram_id, u.username, u.first_name,
                   COUNT(r.telegram_id) AS metric
            FROM users u
            LEFT JOIN users r
                ON r.referrer_id = u.telegram_id
               AND r.op_completed = 1
               AND r.telegram_id IN (SELECT uid FROM af_valid)
               AND r.is_banned = 0
               {condition}
            WHERE u.is_banned = 0
              AND u.op_completed = 1
            GROUP BY u.telegram_id
            HAVING metric > 0
            ORDER BY metric DESC, u.created_at ASC
            LIMIT ?
            """,
            tuple(params),
        )
    return [dict(row) for row in rows]


async def get_top_earned(period: str, limit: int = 10) -> list[dict[str, Any]]:
    if period == "all":
        async with await DB.connect() as db:
            rows = await db.execute_fetchall(
                """
                SELECT telegram_id, username, first_name, total_mined AS metric
                FROM users
                WHERE is_banned = 0
                  AND op_completed = 1
                  AND total_mined > 0
                ORDER BY total_mined DESC, created_at ASC
                LIMIT ?
                """,
                (limit,),
            )
        return [dict(row) for row in rows]

    since = period_since(period) or 0
    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            """
            SELECT u.telegram_id, u.username, u.first_name,
                   COALESCE(SUM(e.amount), 0) AS metric
            FROM users u
            JOIN earning_events e ON e.user_id = u.telegram_id
            WHERE u.is_banned = 0
              AND u.op_completed = 1
              AND e.kind = 'mining'
              AND e.created_at >= ?
            GROUP BY u.telegram_id
            HAVING metric > 0
            ORDER BY metric DESC, u.created_at ASC
            LIMIT ?
            """,
            (since, limit),
        )
    return [dict(row) for row in rows]


async def get_top_speed(limit: int = 10) -> list[dict[str, Any]]:
    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            """
            SELECT telegram_id, username, first_name, boost_until, created_at
            FROM users
            WHERE is_banned = 0 AND op_completed = 1
            ORDER BY last_seen DESC
            LIMIT 1000
            """
        )
    result: list[dict[str, Any]] = []
    for row in rows:
        speed = await get_speed_per_hour(
            int(row["telegram_id"]),
            int(row["boost_until"] or 0),
        )
        result.append({**dict(row), "metric": speed})
    result.sort(key=lambda item: (-float(item["metric"]), int(item["created_at"] or 0)))
    return result[:limit]


async def leaderboard_text(metric: str, period: str) -> str:
    await refresh_leaderboard_balances()
    currency = await SETTINGS.get("currency_name")
    chart = await emoji("stats_chart", "📊")
    title_metric = TOP_METRICS.get(metric, "рейтингу")
    title_period = PERIODS.get(period, PERIODS["all"])[0]

    if metric == "refs":
        rows = await get_top_referrals(period)
        value_suffix = "реф."
    elif metric == "speed":
        rows = await get_top_speed()
        value_suffix = f"{h(currency)}/час"
        title_period = "на текущий момент"
    else:
        rows = await get_top_earned(period)
        value_suffix = h(currency)

    lines = [
        f"{chart} <b>ТОП ПО {h(title_metric.upper())}</b>",
        f"Период: <b>{h(title_period)}</b>",
        "",
    ]
    if not rows:
        lines.append("Пока нет данных для этого рейтинга.")
    else:
        for index, row in enumerate(rows, start=1):
            metric_value = float(row["metric"] or 0)
            value = (
                format_amount(metric_value)
                if metric != "refs"
                else str(int(metric_value))
            )
            lines.append(
                f"{index}. {public_user_link(row)} — <b>{value}</b> {value_suffix}"
            )

    if metric == "earned" and period != "all":
        lines.append(
            "\n<blockquote>Периодная статистика заработка учитывается "
            "с момента обновления файла.</blockquote>"
        )
    return "\n".join(lines)


@router.message(Command("top"))
async def cmd_top(message: Message, bot: Bot) -> None:
    await ensure_user(message)
    is_user_admin = bool(message.from_user and await is_admin(message.from_user.id))
    if not is_user_admin:
        if message.from_user and await user_is_banned(message.from_user.id):
            await message.answer("Доступ к боту ограничен.")
            return
        if not await ensure_user_access_message(message, bot):
            return
    await message.answer(
        await top_menu_text(),
        reply_markup=await top_menu_keyboard(admin_mode=is_user_admin),
    )


@router.callback_query(F.data == "top:menu")
async def cb_top_menu(callback: CallbackQuery) -> None:
    await callback.answer()
    is_user_admin = await is_admin(callback.from_user.id)
    if not is_user_admin:
        if await user_is_banned(callback.from_user.id):
            await callback.message.answer("Доступ к боту ограничен.")
            return
        if not await ensure_user_access_callback(callback, callback.bot):
            return
    try:
        await callback.message.edit_text(
            await top_menu_text(),
            reply_markup=await top_menu_keyboard(admin_mode=is_user_admin),
        )
    except TelegramAPIError:
        await callback.message.answer(
            await top_menu_text(),
            reply_markup=await top_menu_keyboard(admin_mode=is_user_admin),
        )
    if not is_user_admin:
        queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data.startswith("top:view:"))
async def cb_top_view(callback: CallbackQuery) -> None:
    await callback.answer()
    is_user_admin = await is_admin(callback.from_user.id)
    if not is_user_admin:
        if await user_is_banned(callback.from_user.id):
            await callback.message.answer("Доступ к боту ограничен.")
            return
        if not await ensure_user_access_callback(callback, callback.bot):
            return
    parts = callback.data.split(":")
    metric = parts[2] if len(parts) > 2 else "earned"
    period = parts[3] if len(parts) > 3 else "all"
    if metric not in TOP_METRICS:
        metric = "earned"
    if period not in PERIODS:
        period = "all"
    try:
        text = await leaderboard_text(metric, period)
        keyboard = await top_period_keyboard(metric, admin_mode=is_user_admin)
    except Exception as exc:
        logger.exception("Ошибка формирования топа: %s", exc)
        await callback.message.answer(
            "Не удалось открыть топ. Попробуйте ещё раз через несколько секунд."
        )
        return
    try:
        await callback.message.edit_text(text, reply_markup=keyboard)
    except TelegramAPIError:
        await callback.message.answer(text, reply_markup=keyboard)
    if not is_user_admin:
        queue_bh_views_ad(callback.from_user.id)


@router.callback_query(F.data == "withdraw:start")
async def cb_withdraw_start(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    if await user_is_banned(callback.from_user.id):
        await callback.message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_callback(callback, callback.bot):
        return
    error = await referral_payout_error(callback.from_user.id)
    if error:
        return await callback.message.answer(
            error, reply_markup=await back_to_menu_keyboard()
        )
    await accrue_balance(callback.from_user.id)
    stats = await get_user_stats(callback.from_user.id)
    user = stats["user"]
    min_withdraw = await SETTINGS.number("min_withdraw", 50)
    currency = await SETTINGS.get("currency_name")
    if float(user["balance"]) + 1e-9 < min_withdraw:
        await callback.message.answer(
            "<b>ВЫВОД</b>\n\n"
            f"Минимум — <b>{format_amount(min_withdraw)}</b> {h(currency)}.\n"
            f"Ваш баланс — <b>{format_amount(user['balance'])}</b> {h(currency)}.",
            reply_markup=await back_to_menu_keyboard(),
        )
        return

    geo_allowed, geo_message = await withdrawal_geo_policy_check(callback.from_user.id)
    if not geo_allowed:
        await callback.message.answer(
            f"<b>ВЫВОД</b>\n\n{geo_message}",
            reply_markup=await back_to_menu_keyboard(),
        )
        return

    phone_status = await get_user_phone_status(callback.from_user.id)
    if (
        await phone_confirmation_required_for_user(callback.from_user.id)
        and not phone_status["verified"]
    ):
        await state.set_state(WithdrawStates.phone)
        await callback.message.answer(
            "<b>ВЫВОД</b>\n\n"
            "Шаг 1/3 — подтвердите номер телефона.\n\n"
            "Нажмите кнопку <b>Отправить номер</b>. Бот примет только номер, "
            "который Telegram привязал к вашему аккаунту.\n\n"
            "<blockquote>Ручной ввод или чужой контакт не подойдут.</blockquote>",
            reply_markup=phone_request_keyboard(),
        )
        queue_bh_views_ad(callback.from_user.id)
        return

    await state.set_state(WithdrawStates.username)
    await callback.message.answer(
        "<b>ВЫВОД</b>\n\n"
        "Шаг 1/2 — на какой юзернейм вывести?\n\n"
        "<blockquote>Отправьте юзернейм следующим сообщением.\n"
        "Например: <code>@username</code></blockquote>",
        reply_markup=await back_to_menu_keyboard(),
    )
    queue_bh_views_ad(callback.from_user.id)


@router.message(WithdrawStates.phone)
async def withdraw_phone(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    if (message.text or "").strip().lower() in {"отмена", "/cancel", "cancel"}:
        await state.clear()
        await message.answer("Действие отменено.", reply_markup=ReplyKeyboardRemove())
        return
    if not await ensure_user_access_message(message, message.bot):
        return
    contact = message.contact
    if not contact:
        await message.answer(
            "Нужно нажать кнопку <b>Отправить номер</b>. Ручной ввод не принимается.",
            reply_markup=phone_request_keyboard(),
        )
        return
    if getattr(contact, "user_id", None) != message.from_user.id:
        await message.answer(
            "Этот контакт не принадлежит вашему Telegram-аккаунту. "
            "Нажмите кнопку <b>Отправить номер</b> именно со своего аккаунта.",
            reply_markup=phone_request_keyboard(),
        )
        return
    try:
        await save_verified_phone(message.from_user.id, contact.phone_number)
    except RuntimeError as exc:
        await message.answer(str(exc), reply_markup=phone_request_keyboard())
        return

    await state.update_data(phone_step_done=True)
    await state.set_state(WithdrawStates.username)
    await message.answer("Номер подтверждён.", reply_markup=ReplyKeyboardRemove())
    await message.answer(
        "<b>ВЫВОД</b>\n\n"
        "Шаг 2/3 — на какой юзернейм вывести?\n\n"
        "<blockquote>Отправьте юзернейм следующим сообщением.\n"
        "Например: <code>@username</code></blockquote>",
        reply_markup=await back_to_menu_keyboard(),
    )


@router.message(WithdrawStates.username)
async def withdraw_username(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    if not await ensure_user_access_message(message, message.bot):
        return
    username = normalize_username(message.text or "")
    if not username:
        await message.answer(
            "Отправьте корректный юзернейм в формате <code>@username</code>."
        )
        return
    data = await state.get_data()
    phone_step_done = bool(data.get("phone_step_done"))
    await state.update_data(target_username=username)
    await state.set_state(WithdrawStates.amount)
    min_withdraw = await SETTINGS.number("min_withdraw", 50)
    currency = await SETTINGS.get("currency_name")
    step_label = "Шаг 3/3" if phone_step_done else "Шаг 2/2"
    await message.answer(
        "<b>ВЫВОД</b>\n\n"
        f"{step_label} — сколько {h(currency)} вывести?\n\n"
        f"├ Юзернейм — <b>{h(username)}</b>\n"
        f"└ Минимум — <b>{format_amount(min_withdraw)}</b> {h(currency)}\n\n"
        "<blockquote>Отправьте сумму следующим сообщением.</blockquote>",
        reply_markup=await back_to_menu_keyboard(),
    )


@router.message(WithdrawStates.amount)
async def withdraw_amount(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    if not await ensure_user_access_message(message, message.bot):
        return
    amount = safe_float(message.text, 0)
    min_withdraw = await SETTINGS.number("min_withdraw", 50)
    currency = await SETTINGS.get("currency_name")
    if amount < min_withdraw:
        await message.answer(
            f"Минимальная сумма вывода — {format_amount(min_withdraw)} {h(currency)}."
        )
        return

    await accrue_balance(message.from_user.id)
    data = await state.get_data()
    target_username = data.get("target_username", "")
    try:
        withdrawal_id = await create_withdrawal(
            message.from_user.id,
            target_username,
            amount,
        )
    except RuntimeError as exc:
        await message.answer(str(exc), reply_markup=await back_to_menu_keyboard())
        return

    await state.clear()
    await message.answer(
        "<b>ЗАЯВКА НА ВЫВОД СОЗДАНА</b>\n\n"
        f"Номер заявки: <code>#{withdrawal_id}</code>\n"
        f"Юзернейм: <b>{h(target_username)}</b>\n"
        f"Сумма: <b>{format_amount(amount)}</b> {h(currency)}\n\n"
        "Баланс зарезервирован до обработки администратором.",
        reply_markup=await back_to_menu_keyboard(),
    )
    await notify_withdrawal_admins(message.bot, withdrawal_id)


def normalize_username(text: str) -> str | None:
    value = text.strip().split()[0] if text.strip() else ""
    if value.startswith("https://t.me/"):
        value = "@" + value.rstrip("/").split("/")[-1]
    if not value.startswith("@"):
        value = "@" + value
    if re.fullmatch(r"@[A-Za-z0-9_]{5,32}", value):
        return value
    return None


async def notify_admins(
    bot: Bot,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    chat_id_setting = (await SETTINGS.get("notifications_chat_id")).strip()
    targets: set[int] = set(CONFIG.admin_ids)
    if chat_id_setting:
        try:
            targets.add(int(chat_id_setting))
        except ValueError:
            pass
    for admin_id in targets:
        try:
            await bot.send_message(admin_id, text, reply_markup=reply_markup)
        except TelegramAPIError as exc:
            logger.warning(
                "Не удалось отправить уведомление админу %s: %s", admin_id, exc
            )


async def notify_withdrawal_admins(bot: Bot, withdrawal_id: int) -> None:
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT w.*, u.username, u.first_name
            FROM withdrawals w
            LEFT JOIN users u ON u.telegram_id = w.user_id
            WHERE w.id = ?
            """,
            (withdrawal_id,),
        )
    if not row:
        return
    currency = await SETTINGS.get("currency_name")
    user_link = user_mention(int(row["user_id"]), row["first_name"], row["username"])
    phone_line = ""
    if row["phone_number"]:
        phone_line = (
            f"Телефон: <code>{h(mask_phone_number(row['phone_number']))}</code>\n"
        )
    text = (
        "<b>Новая заявка на вывод</b>\n\n"
        f"ID: <code>#{row['id']}</code>\n"
        f"Пользователь: {user_link}\n"
        f"Куда: <b>{h(row['target_username'])}</b>\n"
        f"{phone_line}"
        f"Сумма: <b>{format_amount(row['amount'])}</b> {h(currency)}\n\n"
        "После реального вывода нажмите «Одобрить»."
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Одобрить",
                    callback_data=f"admin:wd:approve:{withdrawal_id}",
                ),
                InlineKeyboardButton(
                    text="Отклонить",
                    callback_data=f"admin:wd:decline:{withdrawal_id}",
                ),
            ]
        ]
    )
    await notify_admins(bot, text, keyboard)


def user_mention(user_id: int, first_name: str | None, username: str | None) -> str:
    label = first_name or username or str(user_id)
    return f'<a href="tg://user?id={user_id}">{h(label)}</a> <code>{user_id}</code>'


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(
        await admin_panel_text(), reply_markup=await admin_panel_keyboard()
    )


async def admin_panel_text() -> str:
    stats = await admin_stats()
    provider = await selected_op_provider()
    token_key = {"piarflow": "piarflow_token", "botohub": "botohub_token"}.get(
        provider, "tgrass_token"
    )
    token = await SETTINGS.get(token_key)
    payout_channel = await SETTINGS.get("payout_channel_id")
    treasury = await treasury_overview()
    antifraud = await antifraud_quick_counts()
    return (
        "<b>АДМИН-ПАНЕЛЬ</b>\n\n"
        f"Версия: <code>{APP_VERSION}</code>\n"
        "Проверка заданий · автоматически\n"
        f"Пользователей: <b>{stats['users']}</b>\n"
        f"Майнеров после ОП: <b>{stats['miners']}</b>\n"
        f"Активны за 24ч: <b>{stats['active_24h']}</b>, за 7д: <b>{stats['active_7d']}</b>\n"
        f"Стран заполнено: <b>{stats['countries_known']}</b>, не указали: <b>{stats['countries_missing']}</b>\n"
        f"Заявок на вывод: <b>{stats['pending_withdrawals']}</b>\n"
        f"Активных ускорений: <b>{stats['active_boosts']}</b>\n"
        f"Казна: <b>{format_amount(treasury['balance'])}</b>, доступно: "
        f"<b>{format_amount(treasury['available'])}</b>\n"
        f"Антифрод: высокий риск — <b>{antifraud['high']}</b>, "
        f"заморожено — <b>{antifraud['frozen']}</b>\n"
        f"Канал выплат: <code>{h(payout_channel or 'не настроен')}</code>\n"
        f"Автодобор ОП — {'включён' if await SETTINGS.enabled('op_rotation', True) else 'выключен'} · лимит {await rotation_limit()}\n"
        f"Буст и ручной режим ОП: <b>{h(provider.upper())}</b>\n"
        f"Токен ОП: <code>{h(mask_secret(token))}</code>"
    )


async def admin_panel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Статистика", callback_data="admin:stats"),
                InlineKeyboardButton(text="Экономика", callback_data="admin:economy"),
            ],
            [
                InlineKeyboardButton(text="Выводы", callback_data="admin:withdrawals"),
                InlineKeyboardButton(text="Казна", callback_data="admin:treasury"),
            ],
            [
                InlineKeyboardButton(text="Антифрод", callback_data="admin:antifraud"),
                InlineKeyboardButton(text="Прогноз", callback_data="admin:forecast"),
            ],
            [
                InlineKeyboardButton(text="Пользователь", callback_data="admin:user"),
                InlineKeyboardButton(text="Настройки", callback_data="admin:settings"),
            ],
            [
                InlineKeyboardButton(text="Рассылка", callback_data="admin:broadcast"),
                InlineKeyboardButton(text="ОП / Views", callback_data="admin:tgrass"),
            ],
            [trafix_button()],
            [op_test_button()],
            [
                InlineKeyboardButton(text="Страны", callback_data="admin:countries"),
                InlineKeyboardButton(
                    text="Топ пользователей", callback_data="top:menu"
                ),
            ],
        ]
    )


async def admin_back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")]
        ]
    )


async def admin_stats(force: bool = False) -> dict[str, Any]:
    return await cached_admin_value(
        "admin_stats",
        _admin_stats_uncached,
        default_ttl=20,
        force=force,
    )


async def treasury_overview(force: bool = False) -> dict[str, Any]:
    return await cached_admin_value(
        "treasury_overview",
        _treasury_overview_uncached,
        default_ttl=20,
        force=force,
    )


async def economy_forecast(force: bool = False) -> dict[str, Any]:
    return await cached_admin_value(
        "economy_forecast",
        _economy_forecast_uncached,
        default_ttl=30,
        force=force,
    )


async def economy_audit(force: bool = False) -> dict[str, Any]:
    return await cached_admin_value(
        "economy_audit",
        _economy_audit_uncached,
        default_ttl=30,
        force=force,
    )


async def country_stats(force: bool = False) -> dict[str, Any]:
    return await cached_admin_value(
        "country_stats",
        _country_stats_uncached,
        default_ttl=30,
        force=force,
    )


def country_label(code: str) -> str:
    normalized = normalize_country_code(code) if code else ""
    return COUNTRY_LABELS.get(normalized, "Не указана") if normalized else "Не указана"


async def _country_stats_uncached() -> dict[str, Any]:
    ts = now_ts()
    active_24h = ts - 86400
    active_7d = ts - 7 * 86400
    valid_clause = ""
    params: list[Any] = []
    if (
        await SETTINGS.enabled("op_recheck_enabled", True)
        and await op_validity_ttl_seconds() > 0
    ):
        valid_clause = " AND (op_valid_until = 0 OR op_valid_until > ?)"
        params.append(ts)
    params.extend([active_24h, active_7d, active_24h, active_7d, ts])
    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            f"""
            SELECT
                COALESCE(NULLIF(country_code, ''), 'UNKNOWN') AS country_code,
                COUNT(*) AS users,
                SUM(CASE WHEN is_banned = 0 THEN 1 ELSE 0 END) AS alive_users,
                SUM(CASE WHEN is_banned = 1 THEN 1 ELSE 0 END) AS banned_users,
                SUM(CASE WHEN is_banned = 0 AND op_completed = 1 THEN 1 ELSE 0 END) AS miners,
                SUM(CASE WHEN is_banned = 0 AND op_completed = 1 {valid_clause} THEN 1 ELSE 0 END) AS valid_miners,
                SUM(CASE WHEN is_banned = 0 AND last_seen >= ? THEN 1 ELSE 0 END) AS active_24h,
                SUM(CASE WHEN is_banned = 0 AND last_seen >= ? THEN 1 ELSE 0 END) AS active_7d,
                SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS new_24h,
                SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS new_7d,
                COALESCE(SUM(CASE WHEN is_banned = 0 AND op_completed = 1 THEN balance ELSE 0 END), 0) AS balance,
                COALESCE(SUM(CASE WHEN is_banned = 0 AND op_completed = 1 THEN held_balance ELSE 0 END), 0) AS held_balance,
                COALESCE(SUM(CASE WHEN is_banned = 0 AND op_completed = 1 THEN total_mined ELSE 0 END), 0) AS total_mined,
                SUM(CASE WHEN is_banned = 0 AND op_completed = 1 AND boost_until > ? THEN 1 ELSE 0 END) AS boosts
            FROM users
            GROUP BY COALESCE(NULLIF(country_code, ''), 'UNKNOWN')
            ORDER BY users DESC, miners DESC
            """,
            tuple(params),
        )
        withdrawal_rows = await db.execute_fetchall(
            """
            SELECT
                COALESCE(NULLIF(u.country_code, ''), 'UNKNOWN') AS country_code,
                SUM(CASE WHEN w.status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                COALESCE(SUM(CASE WHEN w.status = 'pending' THEN w.amount ELSE 0 END), 0) AS pending_amount,
                SUM(CASE WHEN w.status = 'approved' THEN 1 ELSE 0 END) AS approved_count,
                COALESCE(SUM(CASE WHEN w.status = 'approved' THEN w.amount ELSE 0 END), 0) AS approved_amount
            FROM withdrawals w
            JOIN users u ON u.telegram_id = w.user_id
            GROUP BY COALESCE(NULLIF(u.country_code, ''), 'UNKNOWN')
            """
        )
    withdrawals = {str(row["country_code"]): dict(row) for row in withdrawal_rows}
    items: list[dict[str, Any]] = []
    totals = {
        "users": 0,
        "alive_users": 0,
        "banned_users": 0,
        "miners": 0,
        "valid_miners": 0,
        "active_24h": 0,
        "active_7d": 0,
        "new_24h": 0,
        "new_7d": 0,
        "balance": 0.0,
        "held_balance": 0.0,
        "total_mined": 0.0,
        "boosts": 0,
        "pending_count": 0,
        "pending_amount": 0.0,
        "approved_count": 0,
        "approved_amount": 0.0,
    }
    for row in rows:
        code = str(row["country_code"] or "UNKNOWN")
        wd = withdrawals.get(code, {})
        item = {
            "country_code": code,
            "label": "Не указана" if code == "UNKNOWN" else country_label(code),
            "users": int(row["users"] or 0),
            "alive_users": int(row["alive_users"] or 0),
            "banned_users": int(row["banned_users"] or 0),
            "miners": int(row["miners"] or 0),
            "valid_miners": int(row["valid_miners"] or 0),
            "active_24h": int(row["active_24h"] or 0),
            "active_7d": int(row["active_7d"] or 0),
            "new_24h": int(row["new_24h"] or 0),
            "new_7d": int(row["new_7d"] or 0),
            "balance": float(row["balance"] or 0),
            "held_balance": float(row["held_balance"] or 0),
            "total_mined": float(row["total_mined"] or 0),
            "boosts": int(row["boosts"] or 0),
            "pending_count": int(wd.get("pending_count") or 0),
            "pending_amount": float(wd.get("pending_amount") or 0),
            "approved_count": int(wd.get("approved_count") or 0),
            "approved_amount": float(wd.get("approved_amount") or 0),
        }
        for key in totals:
            totals[key] += item[key]
        items.append(item)
    known = sum(item["users"] for item in items if item["country_code"] != "UNKNOWN")
    missing = sum(item["users"] for item in items if item["country_code"] == "UNKNOWN")
    return {"items": items, "totals": totals, "known": known, "missing": missing}


async def _admin_stats_uncached() -> dict[str, Any]:
    ts = now_ts()
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT
                COUNT(*) AS users,
                SUM(CASE WHEN is_banned = 0 AND op_completed = 1 THEN 1 ELSE 0 END)
                    AS miners,
                SUM(CASE WHEN is_banned = 0 AND op_completed = 0 THEN 1 ELSE 0 END)
                    AS no_op_users,
                SUM(CASE WHEN is_banned = 1 THEN 1 ELSE 0 END) AS banned_users,
                SUM(CASE
                    WHEN is_banned = 0 AND op_completed = 1 AND last_seen >= ?
                    THEN 1 ELSE 0 END
                ) AS active_24h,
                SUM(CASE
                    WHEN is_banned = 0 AND op_completed = 1 AND last_seen >= ?
                    THEN 1 ELSE 0 END
                ) AS active_7d,
                SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS new_24h,
                SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS new_7d,
                SUM(CASE WHEN country_code != '' THEN 1 ELSE 0 END) AS countries_known,
                SUM(CASE WHEN country_code = '' THEN 1 ELSE 0 END) AS countries_missing,
                SUM(CASE
                    WHEN is_banned = 0 AND op_completed = 1
                    THEN balance ELSE 0 END
                ) AS balances,
                SUM(CASE
                    WHEN is_banned = 0 AND op_completed = 1
                    THEN held_balance ELSE 0 END
                ) AS held_balances,
                SUM(CASE
                    WHEN is_banned = 0 AND op_completed = 1
                    THEN total_mined ELSE 0 END
                ) AS total_mined,
                SUM(CASE
                    WHEN is_banned = 0 AND op_completed = 1 AND boost_until > ?
                    THEN 1 ELSE 0 END
                ) AS active_boosts,
                SUM(CASE
                    WHEN is_banned = 0 AND op_completed = 0
                    THEN balance ELSE 0 END
                ) AS blocked_balances,
                SUM(CASE
                    WHEN is_banned = 1
                    THEN balance ELSE 0 END
                ) AS banned_balances
            FROM users
            """,
            (ts - 86400, ts - 7 * 86400, ts - 86400, ts - 7 * 86400, ts),
        )
        wd = await db.execute_fetchone(
            """
            SELECT COUNT(*) AS count, COALESCE(SUM(amount), 0) AS amount
            FROM withdrawals
            WHERE status = 'pending'
            """
        )
    return {
        "users": int(row["users"] or 0),
        "miners": int(row["miners"] or 0),
        "no_op_users": int(row["no_op_users"] or 0),
        "banned_users": int(row["banned_users"] or 0),
        "active_24h": int(row["active_24h"] or 0),
        "active_7d": int(row["active_7d"] or 0),
        "new_24h": int(row["new_24h"] or 0),
        "new_7d": int(row["new_7d"] or 0),
        "countries_known": int(row["countries_known"] or 0),
        "countries_missing": int(row["countries_missing"] or 0),
        "balances": float(row["balances"] or 0),
        "held_balances": float(row["held_balances"] or 0),
        "total_mined": float(row["total_mined"] or 0),
        "active_boosts": int(row["active_boosts"] or 0),
        "blocked_balances": float(row["blocked_balances"] or 0),
        "banned_balances": float(row["banned_balances"] or 0),
        "pending_withdrawals": int(wd["count"] or 0),
        "pending_amount": float(wd["amount"] or 0),
    }


@router.callback_query(F.data == "admin:home")
async def cb_admin_home(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await state.clear()
    await callback.answer()
    await callback.message.edit_text(
        await admin_panel_text(),
        reply_markup=await admin_panel_keyboard(),
    )


async def admin_stats_text(*, force: bool = False) -> str:
    stats = await admin_stats(force=force)
    currency = await SETTINGS.get("currency_name")
    known_total = stats["countries_known"] + stats["countries_missing"]
    country_fill = stats["countries_known"] / known_total * 100 if known_total else 0.0
    return (
        "<b>СТАТИСТИКА</b>\n\n"
        f"Пользователей всего — <b>{stats['users']}</b>\n"
        f"Допущены к майнингу после ОП — <b>{stats['miners']}</b>\n"
        f"Не прошли ОП — <b>{stats['no_op_users']}</b>\n"
        f"Забанены — <b>{stats['banned_users']}</b>\n"
        f"Активны за 24ч — <b>{stats['active_24h']}</b>\n"
        f"Активны за 7д — <b>{stats['active_7d']}</b>\n"
        f"Новых за 24ч — <b>{stats['new_24h']}</b>\n"
        f"Новых за 7д — <b>{stats['new_7d']}</b>\n\n"
        f"Страна указана — <b>{stats['countries_known']}</b> "
        f"из <b>{known_total}</b> (<b>{format_amount(country_fill)}%</b>)\n"
        f"Страна не указана — <b>{stats['countries_missing']}</b>\n\n"
        f"Балансов в экономике — <b>{format_amount(stats['balances'])}</b> {h(currency)}\n"
        f"В заявках — <b>{format_amount(stats['held_balances'])}</b> {h(currency)}\n"
        f"Всего намайнено — <b>{format_amount(stats['total_mined'])}</b> {h(currency)}\n"
        f"Активных ускорений — <b>{stats['active_boosts']}</b>\n"
        f"Ожидает вывода — <b>{stats['pending_withdrawals']}</b> "
        f"на <b>{format_amount(stats['pending_amount'])}</b> {h(currency)}\n\n"
        f"<blockquote>Не учитывается в экономике: без ОП — "
        f"{format_amount(stats['blocked_balances'])} {h(currency)}, "
        f"забаненные — {format_amount(stats['banned_balances'])} {h(currency)}.</blockquote>"
    )


async def admin_stats_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Страны", callback_data="admin:countries"),
                InlineKeyboardButton(text="Экономика", callback_data="admin:economy"),
            ],
            [
                InlineKeyboardButton(
                    text="Обновить", callback_data="admin:stats:refresh"
                )
            ],
            [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")],
        ]
    )


@router.callback_query(F.data.in_({"admin:stats", "admin:stats:refresh"}))
async def cb_admin_stats(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    force = callback.data.endswith(":refresh")
    await callback.answer("Обновлено" if force else None)
    await callback.message.edit_text(
        await admin_stats_text(force=force),
        reply_markup=await admin_stats_keyboard(),
    )


async def countries_text(*, force: bool = False) -> str:
    data = await country_stats(force=force)
    currency = await SETTINGS.get("currency_name")
    totals = data["totals"]
    users_total = max(int(totals["users"]), 1)
    known_percent = data["known"] / users_total * 100 if users_total else 0.0
    allowed_countries = await mining_allowed_countries()
    quality_users = sum(
        item["users"]
        for item in data["items"]
        if item["country_code"] in allowed_countries
    )
    low_quality_users = max(int(totals["users"]) - quality_users, 0)
    low_quality_percent = low_quality_users / users_total * 100 if users_total else 0.0
    lines = [
        "<b>СТАТИСТИКА ПО СТРАНАМ</b>",
        "",
        f"Всего пользователей — <b>{totals['users']}</b>",
        f"Страна указана — <b>{data['known']}</b> (<b>{format_amount(known_percent)}%</b>)",
        f"Не указали страну — <b>{data['missing']}</b>",
        f"Разрешённые страны — <b>{h(quality_country_label_list(allowed_countries))}</b>",
        f"Некачественный/неразмеченный трафик — <b>{low_quality_users}</b> "
        f"(<b>{format_amount(low_quality_percent)}%</b>)",
        f"Майнеров после ОП — <b>{totals['miners']}</b>",
        f"Валидных майнеров сейчас — <b>{totals['valid_miners']}</b>",
        f"Активны за 24ч / 7д — <b>{totals['active_24h']}</b> / <b>{totals['active_7d']}</b>",
        f"Новых за 24ч / 7д — <b>{totals['new_24h']}</b> / <b>{totals['new_7d']}</b>",
        "",
        "<b>Разрез по странам</b>",
    ]
    if not data["items"]:
        lines.append("Пользователей пока нет.")
    else:
        for index, item in enumerate(data["items"][:12], start=1):
            share = item["users"] / users_total * 100
            lines.append(
                f"{index}. <b>{h(item['label'])}</b> — "
                f"{item['users']} users ({format_amount(share)}%), "
                f"ОП: {item['miners']}, active24: {item['active_24h']}, "
                f"баланс: {format_amount(item['balance'])} {h(currency)}, "
                f"вывод: {item['pending_count']} / {format_amount(item['pending_amount'])}"
            )
    lines.append(
        "\n<blockquote>Валидные майнеры учитывают периодическую проверку ОП. "
        "Для защиты рекламных интеграций майнинг начисляется только разрешённым странам. "
        "UNKNOWN означает старых пользователей, которые ещё не проходили выбор страны.</blockquote>"
    )
    return "\n".join(lines)


async def countries_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Обновить", callback_data="admin:countries:refresh"
                ),
                InlineKeyboardButton(text="Статистика", callback_data="admin:stats"),
            ],
            [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")],
        ]
    )


@router.callback_query(F.data.in_({"admin:countries", "admin:countries:refresh"}))
async def cb_admin_countries(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    force = callback.data.endswith(":refresh")
    await callback.answer("Обновлено" if force else None)
    await callback.message.edit_text(
        await countries_text(force=force),
        reply_markup=await countries_keyboard(),
    )


async def _antifraud_summary_uncached(limit: int = 10) -> dict[str, Any]:
    scan_limit = max(
        await SETTINGS.integer("fraud_scan_limit", 120),
        limit * 20,
        20,
    )
    await refresh_fraud_scores(scan_limit)

    async with await DB.connect() as db:
        counts = await db.execute_fetchall(
            """
            SELECT f.risk, COUNT(*) AS count
            FROM fraud_scores f
            JOIN users u ON u.telegram_id = f.user_id
            WHERE u.is_banned = 0
            GROUP BY f.risk
            """
        )
        frozen_row = await db.execute_fetchone(
            """
            SELECT COUNT(*) AS count
            FROM users
            WHERE is_banned = 0 AND withdraw_frozen = 1
            """
        )
        rows = await db.execute_fetchall(
            """
            SELECT u.telegram_id, u.username, u.first_name, u.balance,
                   u.held_balance, u.total_mined, u.is_banned,
                   u.withdraw_frozen, u.op_completed, u.created_at,
                   u.last_seen, u.boost_until, f.score, f.risk,
                   f.reasons_json, f.metrics_json, f.updated_at
            FROM fraud_scores f
            JOIN users u ON u.telegram_id = f.user_id
            WHERE u.is_banned = 0
            ORDER BY f.score DESC, (u.balance + u.held_balance) DESC,
                     f.updated_at DESC
            LIMIT ?
            """,
            (limit,),
        )

    counts_map = {str(row["risk"]): int(row["count"] or 0) for row in counts}
    items: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item["reasons"] = json.loads(item.pop("reasons_json") or "[]")
        except json.JSONDecodeError:
            item["reasons"] = []
        try:
            item["metrics"] = json.loads(item.pop("metrics_json") or "{}")
        except json.JSONDecodeError:
            item["metrics"] = {}
        items.append(item)

    return {
        "high": counts_map.get("high", 0),
        "medium": counts_map.get("medium", 0),
        "frozen": int(frozen_row["count"] or 0) if frozen_row else 0,
        "items": items,
    }


async def antifraud_summary(
    limit: int = 10,
    *,
    force: bool = False,
) -> dict[str, Any]:
    return await cached_admin_value(
        f"antifraud_summary:{limit}",
        lambda: _antifraud_summary_uncached(limit),
        default_ttl=20,
        force=force,
    )


async def antifraud_quick_counts() -> dict[str, int]:
    async def load() -> dict[str, int]:
        async with await DB.connect() as db:
            counts = await db.execute_fetchall(
                """
                SELECT f.risk, COUNT(*) AS count
                FROM fraud_scores f
                JOIN users u ON u.telegram_id = f.user_id
                WHERE u.is_banned = 0
                GROUP BY f.risk
                """
            )
            frozen = await db.execute_fetchone(
                """
                SELECT COUNT(*) AS count
                FROM users
                WHERE is_banned = 0 AND withdraw_frozen = 1
                """
            )
        counts_map = {str(row["risk"]): int(row["count"] or 0) for row in counts}
        return {
            "high": counts_map.get("high", 0),
            "medium": counts_map.get("medium", 0),
            "frozen": int(frozen["count"] or 0) if frozen else 0,
        }

    return await cached_admin_value(
        "antifraud_quick_counts",
        load,
        default_ttl=20,
    )


async def antifraud_text():
    return await af.stats(DB, "home")


def af_button(label, action):
    return InlineKeyboardButton(text=label, callback_data="admin:af:" + action)


async def antifraud_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [af_button("Сводка", "home"), af_button("Журнал", "events")],
            [af_button("Связи", "links"), af_button("Списки", "lists")],
            [af_button(af.LABELS[key], key) for key in af.LEVELS],
            [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")],
        ]
    )


async def af_card(uid):
    async with await DB.connect() as c:
        rule = await c.execute_fetchone("SELECT kind FROM af_list WHERE uid=?", (uid,))
        rows = await c.execute_fetchall(
            "SELECT * FROM af_events WHERE uid=? ORDER BY rowid DESC LIMIT 6", (uid,)
        )
        stop = await af.hard_stop(c, uid, now_ts())
        links = await c.execute_fetchall(
            "SELECT DISTINCT CASE WHEN uid=? THEN peer ELSE uid END peer FROM af_network WHERE uid=? OR peer=? LIMIT 10",
            (uid, uid, uid),
        )
    text = [
        f"<b>Антифрод · {uid}</b>",
        af.LABELS[rule["kind"]] if rule else "Обычные правила",
        "Ограничение · " + (stop or "нет жёсткого запрета"),
        "Связи · " + (", ".join(str(x["peer"]) for x in links) or "нет"),
        "",
    ]
    text.extend(f"{x['event']} · {x['score']} · {h(x['detail'])}" for x in rows)
    text.append(
        "\nСброс снимает локальное ограничение и завершает доступ. Пользователь проходит вход заново. Белый список позволяет пройти локальный порог риска."
    )
    return "\n".join(text), InlineKeyboardMarkup(
        inline_keyboard=[
            [af_button(af.LABELS[x], f"{x}:{uid}") for x in ("allow", "deny")],
            [
                af_button("Убрать из списка", f"clear:{uid}"),
                af_button("Сбросить", f"reset:{uid}"),
            ],
            [af_button("◁ Антифрод", "home")],
        ]
    )


@router.message(Command("af"))
async def af_command(message: Message):
    if not await is_admin(message.from_user.id):
        return
    match = re.fullmatch(r"/af(?:@\w+)?\s+([1-9][0-9]{0,15})", message.text.strip())
    if not match or int(match[1]) >= 2**53:
        return await message.answer("Пример команды /af 123456789")
    text, keyboard = await af_card(int(match[1]))
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("admin:af:"))
async def af_panel(callback: CallbackQuery):
    actor = callback.from_user.id
    if not await is_admin(actor):
        return
    parts = callback.data.split(":")
    action = parts[2]
    if action in af.LEVELS:
        await af.change(DB, actor, action, 0)
        action = "home"
    if action in {"home", "links", "events", "lists"}:
        text, keyboard = await af.stats(DB, action), await antifraud_keyboard()
    elif (
        action in {"card", "allow", "deny", "clear", "reset"}
        and len(parts) == 4
        and parts[3].isdigit()
        and 0 < int(parts[3]) < 2**53
    ):
        uid = int(parts[3])
        if action != "card":
            async with GUARD.locks[uid % 256]:
                await af.change(DB, actor, action, uid)
        text, keyboard = await af_card(uid)
    else:
        return await callback.answer("Неизвестная команда")
    await callback.answer()
    if callback.message.html_text != text or callback.message.reply_markup != keyboard:
        try:
            await callback.message.edit_text(text, reply_markup=keyboard)
        except TelegramAPIError as e:
            if "message is not modified" not in str(e):
                raise


@router.callback_query(F.data == "admin:antifraud")
async def cb_admin_antifraud(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer()
    invalidate_admin_cache("antifraud")
    await callback.message.edit_text(
        await antifraud_text(),
        reply_markup=await antifraud_keyboard(),
    )


async def treasury_text() -> str:
    overview = await treasury_overview()
    currency = await SETTINGS.get("currency_name")
    enabled = await SETTINGS.enabled("treasury_enabled", True)
    require = await SETTINGS.enabled("withdrawals_require_treasury", False)
    auto_deduct = await SETTINGS.enabled("treasury_auto_deduct_on_approve", True)
    lines = [
        "<b>КАЗНА</b>",
        "",
        f"Статус: <b>{'включена' if enabled else 'выключена'}</b>",
        f"Запрещать заявки без резерва: <b>{'да' if require else 'нет'}</b>",
        f"Списывать при одобрении: <b>{'да' if auto_deduct else 'нет'}</b>",
        "",
        f"Баланс казны — <b>{format_amount(overview['balance'])}</b> {h(currency)}",
        f"Минимальный резерв — <b>{format_amount(overview['min_reserve'])}</b> {h(currency)}",
        f"В заявках на вывод — <b>{format_amount(overview['pending'])}</b> {h(currency)}",
        f"Доступно сейчас — <b>{format_amount(overview['available'])}</b> {h(currency)}",
        f"Выплачено за 24ч — <b>{format_amount(overview['paid_today'])}</b> {h(currency)}",
        f"Лимит выплат/сутки — <b>{format_amount(overview['daily_limit']) if overview['daily_limit'] else 'без лимита'}</b>",
        f"Лимит на пользователя/сутки — <b>{format_amount(overview['user_daily_limit']) if overview['user_daily_limit'] else 'без лимита'}</b>",
        "",
        f"Обязательства экономики — <b>{format_amount(overview['liabilities'])}</b> {h(currency)}",
        f"Покрытие казной — <b>{format_amount(overview['coverage'])}%</b>",
        "",
        "<b>Последние операции</b>",
    ]
    if not overview["recent"]:
        lines.append("Операций пока нет.")
    else:
        for row in overview["recent"]:
            sign = "+" if float(row["amount"] or 0) >= 0 else ""
            lines.append(
                f"{time.strftime('%d.%m %H:%M', time.localtime(row['created_at']))} — "
                f"<b>{sign}{format_amount(row['amount'])}</b> {h(currency)} "
                f"<code>{h(row['kind'])}</code>"
            )
    return "\n".join(lines)


async def treasury_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Пополнить", callback_data="admin:treasury:add"
                ),
                InlineKeyboardButton(
                    text="Списать", callback_data="admin:treasury:deduct"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Настройки казны", callback_data="admin:settings:treasury"
                )
            ],
            [InlineKeyboardButton(text="Обновить", callback_data="admin:treasury")],
            [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")],
        ]
    )


@router.callback_query(F.data == "admin:treasury")
async def cb_admin_treasury(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer()
    await callback.message.edit_text(
        await treasury_text(),
        reply_markup=await treasury_keyboard(),
    )


@router.callback_query(F.data.in_({"admin:treasury:add", "admin:treasury:deduct"}))
async def cb_admin_treasury_change(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        return
    action = callback.data.rsplit(":", 1)[-1]
    await state.set_state(
        AdminStates.treasury_add if action == "add" else AdminStates.treasury_deduct
    )
    await callback.answer()
    await callback.message.answer(
        "Отправьте сумму числом.",
        reply_markup=await admin_back_keyboard(),
    )


@router.message(AdminStates.treasury_add)
@router.message(AdminStates.treasury_deduct)
async def admin_treasury_amount(message: Message, state: FSMContext) -> None:
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    amount = safe_float(message.text, -1)
    if amount <= 0:
        await message.answer("Введите сумму больше 0.")
        return
    state_name = await state.get_state()
    delta = amount if state_name == AdminStates.treasury_add.state else -amount
    await adjust_treasury(
        delta,
        admin_id=message.from_user.id,
        kind="manual_add" if delta > 0 else "manual_deduct",
        comment="admin panel",
    )
    await log_action(
        message.from_user.id,
        "treasury_change",
        {"amount": delta},
    )
    await state.clear()
    await message.answer(
        await treasury_text(),
        reply_markup=await treasury_keyboard(),
    )


async def _economy_forecast_uncached() -> dict[str, Any]:
    ts = now_ts()
    active_since = ts - 86400
    ref_since = ts - max(await SETTINGS.integer("ref_active_seconds", 86400), 0)
    policy = await economy_speed_policy()
    base_speed = float(policy["base_speed"])
    ref_bonus = float(policy["ref_bonus"])
    multiplier = float(policy["multiplier"])
    max_ref_bonus_refs = int(policy["max_ref_bonus_refs"])
    max_speed_per_hour = float(policy["max_speed_per_hour"])
    ref_bonus_mode = str(policy["ref_bonus_mode"])
    ref_bonus_soft_cap = float(policy["ref_bonus_soft_cap"])
    ref_bonus_tier_1_refs = int(policy["ref_bonus_tier_1_refs"])
    ref_bonus_tier_2_refs = int(policy["ref_bonus_tier_2_refs"])
    ref_bonus_tier_3_refs = int(policy["ref_bonus_tier_3_refs"])
    ref_bonus_tier_2_factor = float(policy["ref_bonus_tier_2_factor"])
    ref_bonus_tier_3_factor = float(policy["ref_bonus_tier_3_factor"])
    ref_bonus_tier_4_factor = float(policy["ref_bonus_tier_4_factor"])
    op_recheck = await SETTINGS.enabled("op_recheck_enabled", True)
    ttl = await op_validity_ttl_seconds() if op_recheck else 0
    valid_user_clause = ""
    valid_ref_clause = ""
    allowed_ref_countries = sorted(await mining_allowed_countries())
    country_ref_clause = ""
    params: list[Any] = [ref_since]
    if allowed_ref_countries:
        country_ref_clause = (
            " AND r.country_code IN ("
            + ", ".join("?" for _ in allowed_ref_countries)
            + ")"
        )
        params.extend(allowed_ref_countries)
    else:
        country_ref_clause = " AND 1 = 0"
    if ttl > 0:
        valid_ref_clause = " AND (r.op_valid_until = 0 OR r.op_valid_until > ?)"
        valid_user_clause = " AND (u.op_valid_until = 0 OR u.op_valid_until > ?)"
        params.append(ts)
    params.append(ts) if ttl > 0 else None
    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            f"""
            SELECT u.telegram_id, u.last_seen, u.boost_until,
                   COALESCE(COUNT(r.telegram_id), 0) AS active_refs,
                   u.balance, u.held_balance
            FROM users u
            LEFT JOIN users r
                ON r.referrer_id = u.telegram_id
               AND r.is_banned = 0
               AND r.op_completed = 1
               AND r.telegram_id IN (SELECT uid FROM af_valid)
               AND r.last_seen >= ?
               {country_ref_clause}
               {valid_ref_clause}
            WHERE u.is_banned = 0
              AND u.op_completed = 1
              {valid_user_clause}
            GROUP BY u.telegram_id
            """,
            tuple(params),
        )
    total_speed = 0.0
    active_speed = 0.0
    miners = 0
    active_miners = 0
    boosted_miners = 0
    capped_miners = 0
    total_active_refs = 0
    counted_refs = 0
    liabilities = 0.0
    for row in rows:
        miners += 1
        active_refs = int(row["active_refs"] or 0)
        total_active_refs += active_refs
        speed, refs_counted = speed_with_policy(
            active_refs,
            int(row["boost_until"] or 0),
            ts,
            base_speed=base_speed,
            ref_bonus=ref_bonus,
            multiplier=multiplier,
            max_ref_bonus_refs=max_ref_bonus_refs,
            max_speed_per_hour=max_speed_per_hour,
            ref_bonus_mode=ref_bonus_mode,
            ref_bonus_soft_cap=ref_bonus_soft_cap,
            ref_bonus_tier_1_refs=ref_bonus_tier_1_refs,
            ref_bonus_tier_2_refs=ref_bonus_tier_2_refs,
            ref_bonus_tier_3_refs=ref_bonus_tier_3_refs,
            ref_bonus_tier_2_factor=ref_bonus_tier_2_factor,
            ref_bonus_tier_3_factor=ref_bonus_tier_3_factor,
            ref_bonus_tier_4_factor=ref_bonus_tier_4_factor,
        )
        counted_refs += refs_counted
        if max_speed_per_hour > 0 and speed >= max_speed_per_hour - 1e-9:
            capped_miners += 1
        if int(row["boost_until"] or 0) > ts:
            boosted_miners += 1
        total_speed += speed
        if int(row["last_seen"] or 0) >= active_since:
            active_miners += 1
            active_speed += speed
        liabilities += float(row["balance"] or 0) + float(row["held_balance"] or 0)
    treasury = await treasury_overview()
    hourly_all = total_speed
    hourly_active = active_speed
    daily_active = hourly_active * 24
    daily_all = hourly_all * 24
    available = float(treasury["available"] or 0)
    days_to_drain_active = available / daily_active if daily_active > 0 else None
    days_to_drain_all = available / daily_all if daily_all > 0 else None
    return {
        "miners": miners,
        "active_miners": active_miners,
        "boosted_miners": boosted_miners,
        "capped_miners": capped_miners,
        "total_active_refs": total_active_refs,
        "counted_refs": counted_refs,
        "total_speed": total_speed,
        "active_speed": active_speed,
        "liabilities": liabilities,
        "treasury_balance": treasury["balance"],
        "treasury_available": treasury["available"],
        "projected_24h_all": total_speed * 24,
        "projected_7d_all": total_speed * 24 * 7,
        "projected_30d_all": total_speed * 24 * 30,
        "projected_24h_active": active_speed * 24,
        "projected_7d_active": active_speed * 24 * 7,
        "projected_30d_active": active_speed * 24 * 30,
        "days_to_drain_active": days_to_drain_active,
        "days_to_drain_all": days_to_drain_all,
        "max_ref_bonus_refs": max_ref_bonus_refs,
        "max_speed_per_hour": max_speed_per_hour,
        "ref_bonus_mode": ref_bonus_mode,
        "ref_bonus_soft_cap": ref_bonus_soft_cap,
    }


async def forecast_text() -> str:
    data = await economy_forecast()
    currency = await SETTINGS.get("currency_name")
    conservative_24h = data["liabilities"] + data["projected_24h_all"]
    conservative_7d = data["liabilities"] + data["projected_7d_all"]
    conservative_30d = data["liabilities"] + data["projected_30d_all"]
    realistic_24h = data["liabilities"] + data["projected_24h_active"]
    realistic_7d = data["liabilities"] + data["projected_7d_active"]
    realistic_30d = data["liabilities"] + data["projected_30d_active"]
    drain_active = (
        "—"
        if data["days_to_drain_active"] is None
        else format_duration(int(data["days_to_drain_active"] * 86400))
    )
    drain_all = (
        "—"
        if data["days_to_drain_all"] is None
        else format_duration(int(data["days_to_drain_all"] * 86400))
    )
    speed_limits = []
    if data["max_ref_bonus_refs"]:
        speed_limits.append(f"реф. бонусов до {data['max_ref_bonus_refs']}")
    if data["ref_bonus_soft_cap"]:
        speed_limits.append(
            f"реф. бонус до {format_amount(data['ref_bonus_soft_cap'])}/час"
        )
    if data["max_speed_per_hour"]:
        speed_limits.append(
            f"скорость до {format_amount(data['max_speed_per_hour'])}/час"
        )
    speed_limits_text = (
        ", ".join(speed_limits) if speed_limits else "лимиты скорости выключены"
    )
    return (
        "<b>ПРОГНОЗ ЭКОНОМИКИ</b>\n\n"
        f"Майнеров с валидным ОП — <b>{data['miners']}</b>\n"
        f"Активных за 24ч — <b>{data['active_miners']}</b>\n"
        f"Активных бустов — <b>{data['boosted_miners']}</b>\n"
        f"Пользователей на лимите скорости — <b>{data['capped_miners']}</b>\n"
        f"Активных рефералов / засчитано — <b>{data['total_active_refs']}</b> / <b>{data['counted_refs']}</b>\n"
        f"Лимиты экономики — <b>{h(speed_limits_text)}</b>\n\n"
        f"Общая скорость всех — <b>{format_amount(data['total_speed'])}</b> {h(currency)}/час\n"
        f"Скорость активных — <b>{format_amount(data['active_speed'])}</b> {h(currency)}/час\n"
        f"Эмиссия активных / сутки — <b>{format_amount(data['projected_24h_active'])}</b> {h(currency)}\n"
        f"Эмиссия всех / сутки — <b>{format_amount(data['projected_24h_all'])}</b> {h(currency)}\n\n"
        f"Текущие обязательства — <b>{format_amount(data['liabilities'])}</b> {h(currency)}\n"
        f"Казна — <b>{format_amount(data['treasury_balance'])}</b> {h(currency)}\n"
        f"Доступно в казне — <b>{format_amount(data['treasury_available'])}</b> {h(currency)}\n"
        f"Запас казны при активном сценарии — <b>{h(drain_active)}</b>\n"
        f"Запас казны при сценарии всех — <b>{h(drain_all)}</b>\n\n"
        "<b>Реалистичный прогноз по активным</b>\n"
        f"24 часа: <b>{format_amount(realistic_24h)}</b> {h(currency)}\n"
        f"7 дней: <b>{format_amount(realistic_7d)}</b> {h(currency)}\n"
        f"30 дней: <b>{format_amount(realistic_30d)}</b> {h(currency)}\n\n"
        "<b>Консервативный прогноз по всем майнерам</b>\n"
        f"24 часа: <b>{format_amount(conservative_24h)}</b> {h(currency)}\n"
        f"7 дней: <b>{format_amount(conservative_7d)}</b> {h(currency)}\n"
        f"30 дней: <b>{format_amount(conservative_30d)}</b> {h(currency)}\n\n"
        "<blockquote>Прогноз учитывает текущий OP-validity, активных рефералов, "
        "бусты и новые лимиты скорости. Не учитывает будущий приток пользователей.</blockquote>"
    )


@router.callback_query(F.data == "admin:forecast")
async def cb_admin_forecast(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer()
    await callback.message.edit_text(
        await forecast_text(),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Обновить", callback_data="admin:forecast")],
                [
                    InlineKeyboardButton(
                        text="◁ Админ-панель", callback_data="admin:home"
                    )
                ],
            ]
        ),
    )


async def _economy_audit_uncached() -> dict[str, Any]:
    async with await DB.connect() as db:
        suspicious = await db.execute_fetchall(
            """
            SELECT telegram_id, username, first_name, balance, total_mined,
                   op_completed, is_banned, last_balance_update
            FROM users
            WHERE balance > 0 OR total_mined > 0
            ORDER BY balance DESC
            LIMIT 10
            """
        )
        no_op = await db.execute_fetchone(
            """
            SELECT COUNT(*) AS count,
                   COALESCE(SUM(balance), 0) AS balance,
                   COALESCE(SUM(total_mined), 0) AS total_mined
            FROM users
            WHERE op_completed = 0 AND is_banned = 0
            """
        )
        eligible = await db.execute_fetchone(
            """
            SELECT COUNT(*) AS count,
                   COALESCE(SUM(balance), 0) AS balance,
                   COALESCE(AVG(balance), 0) AS avg_balance,
                   COALESCE(MAX(balance), 0) AS max_balance
            FROM users
            WHERE op_completed = 1 AND is_banned = 0
            """
        )
    return {
        "suspicious": [dict(row) for row in suspicious],
        "no_op_count": int(no_op["count"] or 0),
        "no_op_balance": float(no_op["balance"] or 0),
        "no_op_total_mined": float(no_op["total_mined"] or 0),
        "eligible_count": int(eligible["count"] or 0),
        "eligible_balance": float(eligible["balance"] or 0),
        "eligible_avg_balance": float(eligible["avg_balance"] or 0),
        "eligible_max_balance": float(eligible["max_balance"] or 0),
    }


async def economy_repair_no_op_balances() -> dict[str, Any]:
    """Обнулить балансы пользователей, которые ещё не прошли ОП."""
    ts = now_ts()
    async with await DB.connect() as db:
        row = await db.execute_fetchone(
            """
            SELECT COUNT(*) AS count,
                   COALESCE(SUM(balance), 0) AS balance,
                   COALESCE(SUM(total_mined), 0) AS total_mined
            FROM users
            WHERE op_completed = 0
              AND is_banned = 0
              AND (balance > 0 OR total_mined > 0 OR held_balance > 0)
            """
        )
        await db.execute(
            """
            UPDATE users
            SET balance = 0,
                held_balance = 0,
                total_mined = 0,
                boost_until = 0,
                last_balance_update = ?
            WHERE op_completed = 0
              AND is_banned = 0
              AND (balance > 0 OR total_mined > 0 OR held_balance > 0)
            """,
            (ts,),
        )
        await db.execute(
            """
            UPDATE users
            SET last_balance_update = op_completed_at
            WHERE op_completed = 1
              AND op_completed_at > 0
              AND last_balance_update < op_completed_at
            """
        )
        await db.commit()
    invalidate_admin_cache()
    return {
        "count": int(row["count"] or 0),
        "balance": float(row["balance"] or 0),
        "total_mined": float(row["total_mined"] or 0),
    }


async def ref_quality_scan_on_startup(bot: Bot) -> int:
    # Старый автоскан мог банить/морозить реферов за страну. По новой логике
    # страна влияет только на засчитывание бонуса скорости, поэтому startup-scan отключён.
    return 0


async def economy_repair_on_startup() -> None:
    if not await SETTINGS.enabled("economy_auto_repair_on_startup", True):
        return
    if not await SETTINGS.enabled("mining_requires_op", True):
        return
    result = await economy_repair_no_op_balances()
    if result["count"]:
        logger.warning(
            "Economy auto-repair: reset %s users without OP, balance=%s, total=%s",
            result["count"],
            result["balance"],
            result["total_mined"],
        )


async def economy_text() -> str:
    audit = await economy_audit()
    currency = await SETTINGS.get("currency_name")
    policy = await economy_speed_policy()
    max_refs_text = (
        str(policy["max_ref_bonus_refs"])
        if int(policy["max_ref_bonus_refs"]) > 0
        else "без лимита"
    )
    max_speed_text = (
        f"{format_amount(policy['max_speed_per_hour'])} {h(currency)}/час"
        if float(policy["max_speed_per_hour"]) > 0
        else "без лимита"
    )
    soft_cap_text = (
        f"{format_amount(policy['ref_bonus_soft_cap'])} {h(currency)}/час"
        if float(policy["ref_bonus_soft_cap"]) > 0
        else "без лимита"
    )
    lines = [
        "<b>ЭКОНОМИКА</b>",
        "",
        f"Базовая скорость — <b>{format_amount(policy['base_speed'])}</b> {h(currency)}/час",
        f"Модель реферального бонуса — <b>{h(policy['ref_bonus_mode'])}</b>",
        f"Базовый бонус за активного реферала — <b>{format_amount(policy['ref_bonus'])}</b> {h(currency)}/час",
        f"Первые tier-рефералы — <b>{policy['ref_bonus_tier_1_refs']}</b>, далее x{format_amount(policy['ref_bonus_tier_2_factor'])} / x{format_amount(policy['ref_bonus_tier_3_factor'])} / x{format_amount(policy['ref_bonus_tier_4_factor'])}",
        f"Мягкий лимит реф. бонуса — <b>{soft_cap_text}</b>",
        f"Лимит реферальных бонусов — <b>{h(max_refs_text)}</b>",
        f"Максимальная скорость — <b>{max_speed_text}</b>",
        "",
        f"Майнеров после ОП — <b>{audit['eligible_count']}</b>",
        f"Баланс майнеров — <b>{format_amount(audit['eligible_balance'])}</b> {h(currency)}",
        f"Средний баланс — <b>{format_amount(audit['eligible_avg_balance'])}</b> {h(currency)}",
        f"Максимальный баланс — <b>{format_amount(audit['eligible_max_balance'])}</b> {h(currency)}",
        "",
        f"Без ОП — <b>{audit['no_op_count']}</b>",
        f"Баланс без ОП — <b>{format_amount(audit['no_op_balance'])}</b> {h(currency)}",
        f"Намайнено без ОП — <b>{format_amount(audit['no_op_total_mined'])}</b> {h(currency)}",
        "",
        "<b>Топ балансов для проверки</b>",
    ]
    if not audit["suspicious"]:
        lines.append("Нет пользователей с балансом.")
    else:
        for index, row in enumerate(audit["suspicious"], start=1):
            op = "ОП+" if int(row["op_completed"] or 0) else "ОП-"
            ban = ", бан" if int(row["is_banned"] or 0) else ""
            lines.append(
                f"{index}. {public_user_link(row)} — "
                f"<b>{format_amount(row['balance'])}</b> {h(currency)} "
                f"({op}{ban})"
            )
    lines.append(
        "\n<blockquote>В статистике и топах теперь учитываются только "
        "незабаненные пользователи, прошедшие ОП. Балансы без ОП можно "
        "очистить кнопкой ниже.</blockquote>"
    )
    return "\n".join(lines)


async def economy_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Очистить балансы без ОП",
                    callback_data="admin:economy:repair_no_op",
                )
            ],
            [
                InlineKeyboardButton(text="Казна", callback_data="admin:treasury"),
                InlineKeyboardButton(text="Прогноз", callback_data="admin:forecast"),
            ],
            [
                InlineKeyboardButton(
                    text="Настройки экономики", callback_data="admin:settings:economy"
                ),
                InlineKeyboardButton(text="Страны", callback_data="admin:countries"),
            ],
            [
                InlineKeyboardButton(
                    text="Обновить", callback_data="admin:economy:refresh"
                )
            ],
            [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")],
        ]
    )


@router.callback_query(F.data.in_({"admin:economy", "admin:economy:refresh"}))
async def cb_admin_economy(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    if callback.data.endswith(":refresh"):
        invalidate_admin_cache("economy")
    await callback.answer("Обновлено" if callback.data.endswith(":refresh") else None)
    await callback.message.edit_text(
        await economy_text(),
        reply_markup=await economy_keyboard(),
    )


@router.callback_query(F.data == "admin:economy:repair_no_op")
async def cb_admin_economy_repair_no_op(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer("Исправляю...")
    result = await economy_repair_no_op_balances()
    currency = await SETTINGS.get("currency_name")
    await log_action(
        callback.from_user.id,
        "economy_repair_no_op",
        result,
    )
    await callback.message.answer(
        "<b>Очистка выполнена</b>\n\n"
        f"Пользователей очищено: <b>{result['count']}</b>\n"
        f"Списано баланса: <b>{format_amount(result['balance'])}</b> {h(currency)}\n"
        f"Списано total_mined: <b>{format_amount(result['total_mined'])}</b> {h(currency)}",
        reply_markup=await admin_back_keyboard(),
    )


def setting_category_for_key(key: str) -> str | None:
    for slug, meta in SETTING_CATEGORIES.items():
        if key in meta["keys"]:
            return slug
    return None


def all_grouped_setting_keys() -> set[str]:
    grouped: set[str] = set()
    for meta in SETTING_CATEGORIES.values():
        grouped.update(meta["keys"])
    return grouped


async def shown_setting_value(key: str) -> str:
    value = await SETTINGS.get(key)
    if key in OP_KEYS and value:
        source = "из админки" if SETTINGS.cache.get(key, "").strip() else "из bot.env"
        return f"{mask_secret(value)} · {source}"
    if "token" in key:
        return mask_secret(value)
    if key in BOOLEAN_SETTING_KEYS:
        return "включено" if await SETTINGS.enabled(key, False) else "выключено"
    return value or "—"


@router.callback_query(F.data == "admin:settings")
async def cb_admin_settings(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer()
    await callback.message.edit_text(
        await settings_text(),
        reply_markup=await settings_keyboard(),
    )


@router.callback_query(F.data.startswith("admin:settings:"))
async def cb_admin_settings_category(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    category = callback.data.rsplit(":", 1)[-1]
    if category not in SETTING_CATEGORIES:
        await callback.answer("Раздел не найден", show_alert=True)
        return
    await callback.answer()
    await callback.message.edit_text(
        await settings_category_text(category),
        reply_markup=await settings_category_keyboard(category),
    )


async def settings_text() -> str:
    grouped = all_grouped_setting_keys()
    ungrouped = [key for key in EDITABLE_SETTINGS if key not in grouped]
    enabled_flags = 0
    disabled_flags = 0
    for key in BOOLEAN_SETTING_KEYS:
        if key in EDITABLE_SETTINGS:
            if await SETTINGS.enabled(key, False):
                enabled_flags += 1
            else:
                disabled_flags += 1

    lines = [
        "<b>НАСТРОЙКИ</b>",
        "",
        "Настройки сгруппированы по разделам, чтобы не было длинной простыни.",
        "",
        f"Разделов: <b>{len(SETTING_CATEGORIES)}</b>",
        f"Переменных: <b>{len(EDITABLE_SETTINGS)}</b>",
        f"Флаги: <b>{enabled_flags}</b> включено / <b>{disabled_flags}</b> выключено",
    ]
    if ungrouped:
        lines.append(f"Без раздела: <b>{len(ungrouped)}</b>")
    lines.append(
        "\n<blockquote>Токены скрываются автоматически. Для быстрого переключения "
        "флагов 1/0 откройте нужный раздел.</blockquote>"
    )
    return "\n".join(lines)


def trafix_test_button():
    return InlineKeyboardButton(text="Тест Trafix", callback_data="admin:trafix:test")


def trafix_report(data):
    status = data.get("status")
    if denied(data):
        return "Trafix ограничил выдачу для этого аккаунта."
    if data.get("ok", True) is not True or data.get("error"):
        return "Trafix вернул ошибку. Проверьте ключ и настройки площадки."
    if status in ("no_offers", "completed"):
        return f"Ответ <code>{status}</code>. Для вашего аккаунта новых заданий нет."
    if not issued("trafix", data, False):
        return "Нет корректного списка заданий. Проверьте настройки площадки."
    rows = [x for x in data["sponsors"] if not x["completed"]]
    tasks = [x for x in rows if x.get("type") != "register"]
    lines = [f"Ответ <code>pending</code>. Получено заданий — <b>{len(tasks)}</b>."]
    if len(tasks) != len(rows):
        lines.append(
            "Также требуется регистрация в Trafix."
            if tasks
            else "Доступна только регистрация в Trafix."
        )
    for i, x in enumerate(tasks[:10], 1):
        title = str(x.get("title") or x.get("type") or "Задание")[:90]
        lines.append(f"{i}. {h(title)}")
    lines.append(f"Срок сессии — {data['expires_in']} сек.")
    return "\n".join(lines)


@router.callback_query(F.data == "admin:trafix:test")
async def cb_admin_trafix_test(callback: CallbackQuery):
    uid = callback.from_user.id
    if not await is_admin(uid):
        return
    key = await SETTINGS.get("trafix_token")
    if not key:
        return await callback.answer(
            "Сначала укажите ключ в /admin → Trafix.", show_alert=True
        )
    await callback.answer("Запрашиваю задания Trafix…")
    mode = (
        "Песочница · имитация выдачи"
        if key.startswith("tfx_test_")
        else "Рабочий запрос для вашего Telegram ID"
    )
    async with GUARD.locks[uid % 256]:
        try:
            session = await get_latest_op_session(uid, "rotation", "v4_access")
            if session and any(
                p["name"] == "trafix" and "check" not in p and p["until"] > now_ts()
                for p in json.loads(session["response_json"])["parts"]
            ):
                report = "У вас уже есть активные задания Trafix. Завершите их через /start, чтобы тест не заменил текущую сессию."
            elif time.monotonic() < _trafix_retry:
                report = "Ограничение запросов Trafix. Повторите позже."
            else:
                report = trafix_report(
                    await trafix_request(uid, await rotation_limit())
                )
        except TrafixHTTPError as exc:
            if exc.status in (401, 403):
                report = f"HTTP {exc.status}. Доступ отклонён. Проверьте ключ и права площадки."
            else:
                report = f"Trafix вернул HTTP {exc.status}. Повторите позже."
        except TimeoutError:
            report = "Trafix не ответил вовремя. Повторите позже."
        except (
            aiohttp.ClientError,
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ):
            report = (
                "Лимит запросов Trafix (HTTP 429). Повторите позже."
                if time.monotonic() < _trafix_retry
                else "Не удалось получить корректный ответ Trafix. Повторите позже."
            )
    await callback.message.answer(
        f"<b>Тест Trafix</b>\n{mode}\n{await trafix_status()}\n\n{report}\n\nТест не начисляет наград.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[trafix_test_button(), trafix_button()]]
        ),
    )


def trafix_button():
    return InlineKeyboardButton(text="Trafix", callback_data="admin:settings:trafix")


async def trafix_status():
    token = await SETTINGS.get("trafix_token")
    if not token:
        return "ключ не задан"
    source = "из админки" if SETTINGS.cache.get("trafix_token") else "из bot.env"
    if not await SETTINGS.enabled("trafix_enabled", True):
        return "выключен · ключ " + source
    if not await SETTINGS.enabled("op_rotation", True):
        return "автодобор ОП выключен · ключ " + source
    if token.startswith("tfx_test_"):
        return "тестовый ключ " + source + " · без начислений"
    return "включён · ключ " + source


async def settings_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []
    rows.append([trafix_button()])
    for slug, meta in SETTING_CATEGORIES.items():
        if slug == "trafix":
            continue
        current_row.append(
            InlineKeyboardButton(
                text=f"{meta['title']} ({len(meta['keys'])})",
                callback_data=f"admin:settings:{slug}",
            )
        )
        if len(current_row) == 2:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)

    rows.append([InlineKeyboardButton(text="ОП / Views", callback_data="admin:tgrass")])
    rows.append(
        [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def settings_category_text(category: str) -> str:
    meta = SETTING_CATEGORIES[category]
    if category == "trafix":
        return (
            "<b>Trafix · обязательная подписка</b>\n\n"
            f"Состояние — {await trafix_status()}\n"
            f"Ключ — <code>{h(await shown_setting_value('trafix_token'))}</code>\n\n"
            "PiarFlow выдаёт задания первым. Trafix участвует в доборе вместе с Tgrass и BotoHub. "
            "Отключение действует на новые списки заданий.\n\n"
            "Ключ из админки хранится в базе и имеет приоритет над bot.env. "
            "После его удаления снова используется ключ из bot.env."
        )
    lines = [
        f"<b>НАСТРОЙКИ: {h(meta['title']).upper()}</b>",
        "",
        h(meta["description"]),
        "",
    ]
    for key in meta["keys"]:
        if key not in EDITABLE_SETTINGS:
            continue
        shown = await shown_setting_value(key)
        lines.append(f"<b>{h(EDITABLE_SETTINGS[key])}</b>")
        lines.append(f"├ ключ: <code>{h(key)}</code>")
        lines.append(f"└ значение: <code>{h(shown)}</code>")
        lines.append("")
    lines.append(
        "<blockquote>Нажмите на нужную настройку ниже, чтобы изменить значение. "
        "Для параметров 1/0 доступны быстрые кнопки включения и выключения.</blockquote>"
    )
    return "\n".join(lines).strip()


async def settings_category_keyboard(category: str) -> InlineKeyboardMarkup:
    meta = SETTING_CATEGORIES[category]
    rows: list[list[InlineKeyboardButton]] = []
    if category == "op":
        rows.append([op_test_button()])
        rows.append([trafix_button()])
    if category == "trafix":
        rows.append([trafix_test_button()])
        enabled = await SETTINGS.enabled("trafix_enabled", True)
        rows.append(
            [
                InlineKeyboardButton(
                    text=EDITABLE_SETTINGS["trafix_token"],
                    callback_data="admin:set:trafix_token",
                )
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text="Выключить Trafix" if enabled else "Включить Trafix",
                    callback_data=f"admin:toggle:trafix_enabled:{int(not enabled)}",
                )
            ]
        )
        if SETTINGS.cache.get("trafix_token"):
            rows.append(
                [
                    InlineKeyboardButton(
                        text="Удалить ключ из базы",
                        callback_data="admin:setvalue:trafix_token:empty",
                    )
                ]
            )
        rows.append(
            [
                InlineKeyboardButton(
                    text="Автодобор и лимит ОП", callback_data="admin:settings:op"
                )
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text="◁ Настройки", callback_data="admin:settings"
                ),
                InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home"),
            ]
        )
        return InlineKeyboardMarkup(inline_keyboard=rows)
    for key in meta["keys"]:
        if key not in EDITABLE_SETTINGS:
            continue
        rows.append(
            [
                InlineKeyboardButton(
                    text=EDITABLE_SETTINGS[key], callback_data=f"admin:set:{key}"
                )
            ]
        )
        if key in BOOLEAN_SETTING_KEYS:
            rows.append(
                [
                    InlineKeyboardButton(
                        text="Включить", callback_data=f"admin:toggle:{key}:1"
                    ),
                    InlineKeyboardButton(
                        text="Выключить", callback_data=f"admin:toggle:{key}:0"
                    ),
                ]
            )
    rows.append(
        [
            InlineKeyboardButton(
                text="◁ К разделам настроек", callback_data="admin:settings"
            )
        ]
    )
    rows.append(
        [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def setting_edit_keyboard(key: str) -> InlineKeyboardMarkup:
    category = setting_category_for_key(key)
    rows: list[list[InlineKeyboardButton]] = []
    if key in OP_KEYS and SETTINGS.cache.get(key) and server_token(key):
        rows.append(
            [
                InlineKeyboardButton(
                    text="Вернуть ключ из bot.env",
                    callback_data=f"admin:setvalue:{key}:empty",
                )
            ]
        )
    if key in BOOLEAN_SETTING_KEYS:
        rows.append(
            [
                InlineKeyboardButton(
                    text="Включить", callback_data=f"admin:toggle:{key}:1"
                ),
                InlineKeyboardButton(
                    text="Выключить", callback_data=f"admin:toggle:{key}:0"
                ),
            ]
        )
    if key == "op_provider":
        rows.append(
            [
                InlineKeyboardButton(
                    text="Tgrass", callback_data="admin:setvalue:op_provider:tgrass"
                ),
                InlineKeyboardButton(
                    text="PiarFlow", callback_data="admin:setvalue:op_provider:piarflow"
                ),
                InlineKeyboardButton(
                    text="BotoHub", callback_data="admin:setvalue:op_provider:botohub"
                ),
            ]
        )
    if key == "op_fallback_provider":
        rows.append(
            [
                InlineKeyboardButton(
                    text="Выключить fallback",
                    callback_data="admin:setvalue:op_fallback_provider:empty",
                ),
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text="Tgrass",
                    callback_data="admin:setvalue:op_fallback_provider:tgrass",
                ),
                InlineKeyboardButton(
                    text="PiarFlow",
                    callback_data="admin:setvalue:op_fallback_provider:piarflow",
                ),
                InlineKeyboardButton(
                    text="BotoHub",
                    callback_data="admin:setvalue:op_fallback_provider:botohub",
                ),
            ]
        )
    if category:
        rows.append(
            [
                InlineKeyboardButton(
                    text="◁ К разделу", callback_data=f"admin:settings:{category}"
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="◁ К настройкам", callback_data="admin:settings")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("admin:toggle:"))
async def cb_admin_toggle_setting(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    parts = callback.data.split(":")
    if len(parts) != 4:
        await callback.answer("Некорректная команда", show_alert=True)
        return
    key = parts[2]
    value = parts[3]
    if key not in EDITABLE_SETTINGS or key not in BOOLEAN_SETTING_KEYS:
        await callback.answer("Эту настройку нельзя переключить", show_alert=True)
        return
    await SETTINGS.set(key, "1" if value == "1" else "0")
    await log_action(
        callback.from_user.id, "toggle_setting", {"key": key, "value": value}
    )
    await callback.answer("Сохранено")
    category = setting_category_for_key(key)
    if category and callback.message:
        await callback.message.edit_text(
            await settings_category_text(category),
            reply_markup=await settings_category_keyboard(category),
        )


@router.callback_query(F.data.startswith("admin:setvalue:"))
async def cb_admin_setvalue_setting(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    parts = callback.data.split(":", 3)
    if len(parts) != 4:
        await callback.answer("Некорректная команда", show_alert=True)
        return
    key = parts[2]
    raw_value = parts[3]
    if key not in EDITABLE_SETTINGS:
        await callback.answer("Настройка не найдена", show_alert=True)
        return
    if key in OP_KEYS and raw_value != "empty":
        return await callback.answer("Используйте кнопку ввода ключа.", show_alert=True)
    value = "" if raw_value == "empty" else raw_value
    if key in {"op_provider", "op_fallback_provider"}:
        value = (
            ""
            if key == "op_fallback_provider" and not value
            else normalize_op_provider(value)
        )
    await SETTINGS.set(key, value)
    await log_action(callback.from_user.id, "set_setting_quick", {"key": key})
    await callback.answer("Сохранено")
    category = setting_category_for_key(key)
    if category and callback.message:
        await callback.message.edit_text(
            await settings_category_text(category),
            reply_markup=await settings_category_keyboard(category),
        )


@router.callback_query(F.data.startswith("admin:set:"))
async def cb_admin_set(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        return
    key = callback.data.split(":", 2)[2]
    if key not in EDITABLE_SETTINGS:
        await callback.answer("Неизвестная настройка", show_alert=True)
        return
    await callback.answer()
    category = setting_category_for_key(key)
    await state.set_state(AdminStates.set_setting)
    await state.update_data(setting_key=key, settings_category=category)
    current = await SETTINGS.get(key)
    shown = mask_secret(current) if "token" in key else current
    hints: list[str] = []
    if key in OP_KEYS:
        hints.append(
            "Ключ сохранится в базе и заменит ключ из bot.env для запросов. Бот попробует удалить сообщение с ключом сразу после получения."
        )
    if key in BOOLEAN_SETTING_KEYS:
        hints.append("Можно отправить: 1 или 0. Также доступны быстрые кнопки ниже.")
    if key == "op_provider":
        hints.append("Допустимые значения: tgrass, piarflow или botohub.")
    if key == "op_fallback_provider":
        hints.append("Допустимые значения: пусто, tgrass, piarflow или botohub.")
    hint_text = "\n".join(hints)
    await callback.message.answer(
        f"<b>{h(EDITABLE_SETTINGS[key])}</b>\n\n"
        f"Ключ: <code>{h(key)}</code>\n"
        f"Текущее значение: <code>{h(shown or '—')}</code>\n\n"
        f"{h(hint_text) + chr(10) + chr(10) if hint_text else ''}"
        "Отправьте новое значение сообщением или /cancel.",
        reply_markup=await setting_edit_keyboard(key),
    )


@router.message(AdminStates.set_setting)
async def admin_set_setting_value(message: Message, state: FSMContext) -> None:
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    data = await state.get_data()
    key = data.get("setting_key")
    category = data.get("settings_category") or setting_category_for_key(str(key))
    if key not in EDITABLE_SETTINGS:
        await state.clear()
        await message.answer("Настройка не найдена.")
        return
    value = (message.text or "").strip()
    if key in OP_KEYS:
        try:
            await message.delete()
        except TelegramAPIError:
            await message.answer(
                "Не удалось удалить сообщение с ключом. Удалите его вручную."
            )
        value = re.sub(r"(?i)^Bearer\s+", "", value).strip()
        if not re.fullmatch(r"[!-~]{1,1024}", value) or value.lower() == "bearer":
            return await message.answer(
                "Отправьте только API-ключ без пробелов или /cancel."
            )
    if key in {
        "base_speed_per_hour",
        "ref_speed_bonus",
        "min_withdraw",
        "boost_multiplier",
        "boost_duration_seconds",
        "ref_active_seconds",
        "max_accrual_hours",
        "max_ref_speed_bonus_refs",
        "max_speed_per_hour",
        "botohub_views_action_interval",
        "botohub_views_min_interval_seconds",
        "op_rotation_limit",
        "piarflow_max_sponsors",
        "piarflow_session_ttl_seconds",
        "botohub_bind_ttl_seconds",
        "treasury_balance",
        "treasury_min_reserve",
        "daily_payout_limit",
        "user_daily_payout_limit",
        "antifraud_high_risk_score",
        "antifraud_medium_risk_score",
        "antifraud_referrals_day_limit",
        "antifraud_referrals_total_limit",
        "antifraud_withdrawals_day_limit",
        "antifraud_new_account_hours",
        "antifraud_high_balance",
        "antifraud_high_speed",
        "admin_cache_ttl_seconds",
        "fraud_score_ttl_seconds",
        "fraud_scan_limit",
        "log_retention_days",
        "op_session_retention_days",
        "action_log_retention_days",
        "earning_events_retention_days",
    }:
        if safe_float(value, -1) < 0:
            await message.answer("Введите число больше или равное 0.")
            return
    if key == "op_rotation_limit" and value not in {str(n) for n in range(1, 11)}:
        return await message.answer("Введите целое число от 1 до 10.")
    if key in BOOLEAN_SETTING_KEYS:
        low = value.lower()
        if low in {"вкл", "включить", "да", "yes", "true", "on"}:
            value = "1"
        elif low in {"выкл", "выключить", "нет", "no", "false", "off"}:
            value = "0"
        elif value not in {"0", "1"}:
            await message.answer("Для этой настройки отправьте 1 или 0.")
            return
    if key in {"op_provider", "op_fallback_provider"}:
        value = (
            ""
            if key == "op_fallback_provider" and not value
            else normalize_op_provider(value)
        )
    await SETTINGS.set(key, value)
    await log_action(message.from_user.id, "set_setting", {"key": key})
    await state.clear()
    saved_text = f"Настройка <b>{h(EDITABLE_SETTINGS[key])}</b> сохранена."
    if key in OP_KEYS and key != "trafix_token":
        saved_text += f"\nАктивный ключ — <code>{h(await shown_setting_value(key))}</code>. Перезапуск не нужен."
    if category == "trafix":
        saved_text += "\n\n" + await settings_category_text(category)
    if category in SETTING_CATEGORIES:
        await message.answer(
            saved_text,
            reply_markup=await settings_category_keyboard(category),
        )
    else:
        await message.answer(saved_text, reply_markup=await admin_panel_keyboard())


@router.callback_query(F.data == "admin:withdrawals")
async def cb_admin_withdrawals(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer()
    text, keyboard = await withdrawals_list_view()
    await callback.message.edit_text(text, reply_markup=keyboard)


async def withdrawals_list_view() -> tuple[str, InlineKeyboardMarkup]:
    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            """
            SELECT w.*, u.username, u.first_name
            FROM withdrawals w
            LEFT JOIN users u ON u.telegram_id = w.user_id
            WHERE w.status = 'pending'
            ORDER BY w.created_at ASC
            LIMIT 10
            """
        )
    currency = await SETTINGS.get("currency_name")
    if not rows:
        return (
            "<b>ЗАЯВКИ НА ВЫВОД</b>\n\nНет заявок в ожидании.",
            await admin_back_keyboard(),
        )

    lines = ["<b>ЗАЯВКИ НА ВЫВОД</b>", ""]
    keyboard_rows: list[list[InlineKeyboardButton]] = []
    for row in rows:
        mention = user_mention(row["user_id"], row["first_name"], row["username"])
        phone_part = ""
        if row["phone_number"]:
            phone_part = (
                f"\nТелефон: <code>{h(mask_phone_number(row['phone_number']))}</code>"
            )
        lines.append(
            f"<code>#{row['id']}</code> — {mention}\n"
            f"Куда: <b>{h(row['target_username'])}</b>, "
            f"сумма: <b>{format_amount(row['amount'])}</b> {h(currency)}"
            f"{phone_part}"
        )
        keyboard_rows.append(
            [
                InlineKeyboardButton(
                    text=f"Одобрить #{row['id']}",
                    callback_data=f"admin:wd:approve:{row['id']}",
                ),
                InlineKeyboardButton(
                    text=f"Отклонить #{row['id']}",
                    callback_data=f"admin:wd:decline:{row['id']}",
                ),
            ]
        )
    keyboard_rows.append(
        [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")]
    )
    return "\n\n".join(lines), InlineKeyboardMarkup(inline_keyboard=keyboard_rows)


@router.callback_query(F.data.startswith("admin:wd:"))
async def cb_admin_withdrawal_action(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    parts = callback.data.split(":")
    action = parts[2]
    withdrawal_id = int(parts[3])
    approve = action == "approve"
    ok, withdrawal = await process_withdrawal(
        withdrawal_id,
        callback.from_user.id,
        approve,
    )
    if not ok or not withdrawal:
        error_text = "Заявка уже обработана или не найдена"
        if withdrawal and withdrawal.get("error"):
            error_text = str(withdrawal["error"])
        await callback.answer(error_text, show_alert=True)
        return

    await callback.answer("Готово")
    status_text = "одобрена" if approve else "отклонена"
    currency = await SETTINGS.get("currency_name")
    try:
        await callback.bot.send_message(
            int(withdrawal["user_id"]),
            f"Ваша заявка <code>#{withdrawal_id}</code> {status_text}.\n"
            f"Сумма: <b>{format_amount(withdrawal['amount'])}</b> {h(currency)}.",
        )
    except TelegramAPIError:
        pass

    if approve:
        await publish_withdraw_report(callback.bot, withdrawal)
    text, keyboard = await withdrawals_list_view()
    await callback.message.edit_text(text, reply_markup=keyboard)


async def publish_withdraw_report(bot: Bot, withdrawal: dict[str, Any]) -> None:
    channel_id = (await SETTINGS.get("withdraw_channel_id")).strip()
    if not channel_id:
        return
    currency = await SETTINGS.get("currency_name")
    text = (
        "<b>Выплата выполнена</b>\n\n"
        f"Пользователь: <code>{withdrawal['user_id']}</code>\n"
        f"Куда: <b>{h(withdrawal['target_username'])}</b>\n"
        f"Сумма: <b>{format_amount(withdrawal['amount'])}</b> {h(currency)}"
    )
    try:
        await bot.send_message(int(channel_id), text)
    except (ValueError, TelegramAPIError) as exc:
        logger.warning("Не удалось отправить отчёт о выплате: %s", exc)


@router.callback_query(F.data == "admin:user")
async def cb_admin_user(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer()
    await state.set_state(AdminStates.find_user)
    await callback.message.answer(
        "Отправьте Telegram ID или @username пользователя.",
        reply_markup=await admin_back_keyboard(),
    )


@router.message(AdminStates.find_user)
async def admin_find_user(message: Message, state: FSMContext) -> None:
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    query = (message.text or "").strip()
    row = await find_user(query)
    await state.clear()
    if not row:
        await message.answer(
            "Пользователь не найден.", reply_markup=await admin_panel_keyboard()
        )
        return
    await message.answer(
        await admin_user_text(row),
        reply_markup=admin_user_keyboard(
            int(row["telegram_id"]),
            bool(row["is_banned"]),
            bool(row["withdraw_frozen"]),
        ),
    )


async def find_user(query: str) -> aiosqlite.Row | None:
    query = (query or "").strip()
    async with await DB.connect() as db:
        if query.lstrip("-").isdigit():
            return await db.execute_fetchone(
                "SELECT * FROM users WHERE telegram_id = ?",
                (int(query),),
            )
        username = query.strip().lstrip("@").lower()
        row = await db.execute_fetchone(
            "SELECT * FROM users WHERE lower(username) = ?",
            (username,),
        )
        if row:
            return row
        if len(username) >= 3:
            like = f"%{username}%"
            return await db.execute_fetchone(
                """
                SELECT *
                FROM users
                WHERE lower(username) LIKE ? OR lower(first_name) LIKE ?
                ORDER BY last_seen DESC, created_at DESC
                LIMIT 1
                """,
                (like, like),
            )
    return None


async def admin_user_text(row: aiosqlite.Row) -> str:
    user_id = int(row["telegram_id"])
    active_refs = await count_active_referrals(user_id)
    all_refs = await count_all_referrals(user_id)
    speed = await get_speed_per_hour(user_id, int(row["boost_until"] or 0))
    currency = await SETTINGS.get("currency_name")
    boost = "нет"
    if int(row["boost_until"] or 0) > now_ts():
        boost = (
            f"до {time.strftime('%Y-%m-%d %H:%M', time.localtime(row['boost_until']))}"
        )
    created_at = int(row["created_at"] or 0)
    last_seen = int(row["last_seen"] or 0)
    op_completed_at = int(row["op_completed_at"] or 0)
    op_valid_until = int(row["op_valid_until"] or 0)
    country_code = str(row["country_code"] or "").upper()
    country_info = country_label(country_code) if country_code else "не указана"
    report = await calculate_fraud_report(user_id)
    risk = await fraud_risk_label(report)
    metrics = report.get("metrics", {})
    day_ago = now_ts() - 86400
    paid_today = await get_approved_payouts_since(day_ago, user_id)
    async with await DB.connect() as db:
        withdrawals = await db.execute_fetchone(
            """
            SELECT
                COUNT(*) AS total_count,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_count,
                SUM(CASE WHEN status = 'declined' THEN 1 ELSE 0 END) AS declined_count,
                COALESCE(SUM(CASE WHEN status = 'approved' THEN amount ELSE 0 END), 0) AS approved_amount,
                COALESCE(SUM(CASE WHEN status = 'pending' THEN amount ELSE 0 END), 0) AS pending_amount
            FROM withdrawals
            WHERE user_id = ?
            """,
            (user_id,),
        )
        referrer = None
        if row["referrer_id"]:
            referrer = await db.execute_fetchone(
                "SELECT telegram_id, username, first_name FROM users WHERE telegram_id = ?",
                (int(row["referrer_id"]),),
            )
    referrer_line = "—"
    if referrer:
        referrer_line = public_user_link(referrer)
    geo = await referral_geo_report(user_id)
    bad_refs, total_refs = await payout_referrals(user_id)
    geo_parts = []
    for code, count in sorted(
        geo["by_country"].items(), key=lambda item: item[1], reverse=True
    )[:4]:
        geo_parts.append(f"{country_label(code)}: {count}")
    geo_line = ", ".join(geo_parts) if geo_parts else "нет засчитанных рефералов"
    reasons = "\n".join(f"• {h(reason)}" for reason in report.get("reasons", [])[:5])
    op_info = "пройдено" if row["op_completed"] else "нет"
    if op_completed_at:
        op_info += (
            " ("
            + time.strftime("%Y-%m-%d %H:%M", time.localtime(op_completed_at))
            + ")"
        )
    op_valid_info = "без срока"
    if op_valid_until > 0:
        op_valid_info = time.strftime("%Y-%m-%d %H:%M", time.localtime(op_valid_until))
        if op_valid_until <= now_ts():
            op_valid_info += " / истёк"
    phone_info = "не подтверждён"
    if int(row["phone_verified"] or 0):
        phone_info = "подтверждён: " + mask_phone_number(row["phone_number"])
    return (
        "<b>КАРТОЧКА ПОЛЬЗОВАТЕЛЯ</b>\n\n"
        f"ID: <code>{row['telegram_id']}</code>\n"
        f"Username: <b>@{h(row['username'] or '—')}</b>\n"
        f"Имя: <b>{h(row['first_name'] or '—')}</b>\n"
        f"Страна: <b>{h(country_info)}</b>\n"
        f"Телефон для вывода: <b>{h(phone_info)}</b>\n"
        f"Пригласил: {referrer_line}\n"
        f"Создан: <b>{time.strftime('%Y-%m-%d %H:%M', time.localtime(created_at)) if created_at else '—'}</b>\n"
        f"Последняя активность: <b>{time.strftime('%Y-%m-%d %H:%M', time.localtime(last_seen)) if last_seen else '—'}</b>\n\n"
        f"ОП: <b>{h(op_info)}</b>\n"
        f"OP-validity: <b>{h(op_valid_info)}</b>\n"
        f"Бан: <b>{'да' if row['is_banned'] else 'нет'}</b>\n"
        f"Вывод заморожен: <b>{'да' if row['withdraw_frozen'] else 'нет'}</b>\n\n"
        f"Баланс: <b>{format_amount(row['balance'])}</b> {h(currency)}\n"
        f"В заявках: <b>{format_amount(row['held_balance'])}</b> {h(currency)}\n"
        f"Всего намайнено: <b>{format_amount(row['total_mined'])}</b> {h(currency)}\n"
        f"Скорость: <b>{format_amount(speed)}</b> {h(currency)}/час\n"
        f"Ускорение: <b>{h(boost)}</b>\n\n"
        f"Рефералов всего: <b>{all_refs}</b>\n"
        f"Активных рефералов: <b>{active_refs}</b>\n"
        f"Рефералов за сутки: <b>{metrics.get('refs_day', 0)}</b>\n"
        f"Рефералов за неделю: <b>{metrics.get('refs_week', 0)}</b>\n"
        f"Гео рефералов: <b>{h(geo_line)}</b>\n"
        f"Разрешённое гео для вывода: <b>{format_amount(geo['percent'])}%</b> "
        f"({geo['allowed_count']}/{geo['total']})\n"
        f"Антифрод рефералов — <b>{bad_refs} из {total_refs}</b> ({format_amount(100 * bad_refs / max(1, total_refs), 2)}%)\n"
        f"Ограничение вывода при доле свыше 10% — <b>{'действует' if bad_refs * 10 > total_refs else 'нет'}</b>\n\n"
        f"Заявок всего: <b>{withdrawals['total_count'] or 0}</b>\n"
        f"Ожидает: <b>{withdrawals['pending_count'] or 0}</b> "
        f"на <b>{format_amount(withdrawals['pending_amount'] or 0)}</b> {h(currency)}\n"
        f"Одобрено: <b>{withdrawals['approved_count'] or 0}</b> "
        f"на <b>{format_amount(withdrawals['approved_amount'] or 0)}</b> {h(currency)}\n"
        f"Отклонено: <b>{withdrawals['declined_count'] or 0}</b>\n"
        f"Выплачено за 24ч: <b>{format_amount(paid_today)}</b> {h(currency)}\n\n"
        f"Антифрод: <b>{h(risk)}</b>, score <b>{report['score']}/100</b>\n"
        f"{reasons}\n\n"
        f"Заметка админа: <blockquote>{h(row['admin_note'] or '—')}</blockquote>"
    )


def admin_user_keyboard(
    user_id: int, banned: bool, frozen: bool = False
) -> InlineKeyboardMarkup:
    ban_text = "Разбанить" if banned else "Забанить"
    ban_action = "unban" if banned else "ban"
    freeze_text = "Разморозить вывод" if frozen else "Заморозить вывод"
    freeze_action = "unfreeze" if frozen else "freeze"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [af_button("Антифрод", f"card:{user_id}")],
            [
                InlineKeyboardButton(
                    text=ban_text,
                    callback_data=f"admin:user:{ban_action}:{user_id}",
                ),
                InlineKeyboardButton(
                    text=freeze_text,
                    callback_data=f"admin:user:{freeze_action}:{user_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Сбросить буст",
                    callback_data=f"admin:user:reset_boost:{user_id}",
                ),
                InlineKeyboardButton(
                    text="Заметка",
                    callback_data=f"admin:user:note:{user_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Начислить баланс",
                    callback_data=f"admin:user:add:{user_id}",
                ),
                InlineKeyboardButton(
                    text="Списать баланс",
                    callback_data=f"admin:user:deduct:{user_id}",
                ),
            ],
            [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")],
        ]
    )


@router.callback_query(F.data.startswith("admin:user:"))
async def cb_admin_user_action(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        return
    parts = callback.data.split(":")
    action = parts[2]
    user_id = int(parts[3])
    await callback.answer()

    if action in {"ban", "unban"}:
        value = 1 if action == "ban" else 0
        async with await DB.connect() as db:
            await db.execute(
                "UPDATE users SET is_banned = ? WHERE telegram_id = ?",
                (value, user_id),
            )
            await db.commit()
        await log_action(callback.from_user.id, action, {"user_id": user_id})
    elif action in {"freeze", "unfreeze"}:
        value = 1 if action == "freeze" else 0
        async with await DB.connect() as db:
            await db.execute(
                "UPDATE users SET withdraw_frozen = ? WHERE telegram_id = ?",
                (value, user_id),
            )
            await db.commit()
        await log_action(callback.from_user.id, action, {"user_id": user_id})
    elif action == "reset_boost":
        async with await DB.connect() as db:
            await db.execute(
                "UPDATE users SET boost_until = 0 WHERE telegram_id = ?",
                (user_id,),
            )
            await db.commit()
        await log_action(callback.from_user.id, action, {"user_id": user_id})
    elif action == "note":
        await state.set_state(AdminStates.admin_note)
        await state.update_data(target_user_id=user_id)
        await callback.message.answer(
            "Отправьте заметку для пользователя. Чтобы очистить заметку, отправьте -",
            reply_markup=await admin_back_keyboard(),
        )
        return
    elif action in {"add", "deduct"}:
        await state.set_state(
            AdminStates.add_balance if action == "add" else AdminStates.deduct_balance
        )
        await state.update_data(target_user_id=user_id)
        await callback.message.answer(
            "Отправьте сумму числом.",
            reply_markup=await admin_back_keyboard(),
        )
        return

    row = await find_user(str(user_id))
    if row:
        await callback.message.edit_text(
            await admin_user_text(row),
            reply_markup=admin_user_keyboard(
                user_id, bool(row["is_banned"]), bool(row["withdraw_frozen"])
            ),
        )


@router.message(AdminStates.admin_note)
async def admin_save_user_note(message: Message, state: FSMContext) -> None:
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    data = await state.get_data()
    user_id = int(data["target_user_id"])
    note = (message.text or "").strip()
    if note == "-":
        note = ""
    async with await DB.connect() as db:
        await db.execute(
            "UPDATE users SET admin_note = ? WHERE telegram_id = ?",
            (note, user_id),
        )
        await db.commit()
    await log_action(message.from_user.id, "admin_note", {"user_id": user_id})
    await state.clear()
    row = await find_user(str(user_id))
    await message.answer(
        "Заметка сохранена.\n\n" + await admin_user_text(row),
        reply_markup=admin_user_keyboard(
            user_id,
            bool(row["is_banned"]),
            bool(row["withdraw_frozen"]),
        ),
    )


@router.message(AdminStates.add_balance)
@router.message(AdminStates.deduct_balance)
async def admin_change_balance(message: Message, state: FSMContext) -> None:
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    amount = safe_float(message.text, -1)
    if amount <= 0:
        await message.answer("Введите сумму больше 0.")
        return
    state_name = await state.get_state()
    data = await state.get_data()
    user_id = int(data["target_user_id"])
    multiplier = 1 if state_name == AdminStates.add_balance.state else -1
    async with await DB.connect() as db:
        await db.execute(
            "UPDATE users SET balance = MAX(balance + ?, 0) WHERE telegram_id = ?",
            (amount * multiplier, user_id),
        )
        await db.commit()
    await log_action(
        message.from_user.id,
        "change_balance",
        {"user_id": user_id, "amount": amount * multiplier},
    )
    await state.clear()
    row = await find_user(str(user_id))
    await message.answer(
        "Баланс обновлён.\n\n" + await admin_user_text(row),
        reply_markup=admin_user_keyboard(
            user_id, bool(row["is_banned"]), bool(row["withdraw_frozen"])
        ),
    )


@router.callback_query(F.data == "admin:broadcast")
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer()
    await state.set_state(AdminStates.broadcast_message)
    await callback.message.answer(
        "Отправьте сообщение для рассылки. "
        "Бот скопирует его пользователям с сохранением форматирования, "
        "медиа и премиум-эмодзи.",
        reply_markup=await admin_back_keyboard(),
    )


@router.message(AdminStates.broadcast_message)
async def admin_broadcast_message(message: Message, state: FSMContext) -> None:
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    await state.update_data(
        copy_from_chat_id=message.chat.id,
        copy_message_id=message.message_id,
    )
    await state.set_state(AdminStates.broadcast_confirm)
    await message.answer(
        "Предпросмотр сохранён. Запустить рассылку?",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Запустить",
                        callback_data="admin:broadcast:send",
                    ),
                    InlineKeyboardButton(
                        text="Отмена",
                        callback_data="admin:home",
                    ),
                ]
            ]
        ),
    )


@router.callback_query(F.data == "admin:broadcast:send")
async def cb_admin_broadcast_send(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        return
    data = await state.get_data()
    from_chat_id = int(data.get("copy_from_chat_id"))
    message_id = int(data.get("copy_message_id"))
    await state.clear()
    await callback.answer("Рассылка запущена")

    async with await DB.connect() as db:
        rows = await db.execute_fetchall(
            "SELECT telegram_id FROM users WHERE is_banned = 0"
        )
        cursor = await db.execute(
            """
            INSERT INTO broadcasts(admin_id, status, total, created_at)
            VALUES(?, 'running', ?, ?)
            """,
            (callback.from_user.id, len(rows), now_ts()),
        )
        broadcast_id = int(cursor.lastrowid)
        await db.commit()

    sent = 0
    failed = 0
    status_msg = await callback.message.answer(
        f"Рассылка #{broadcast_id} началась. Всего: {len(rows)}"
    )
    for index, row in enumerate(rows, start=1):
        try:
            await callback.bot.copy_message(
                chat_id=int(row["telegram_id"]),
                from_chat_id=from_chat_id,
                message_id=message_id,
            )
            sent += 1
        except TelegramAPIError:
            failed += 1
        if index % 25 == 0:
            try:
                await status_msg.edit_text(
                    f"Рассылка #{broadcast_id}\n"
                    f"Отправлено: {sent}\nОшибок: {failed}\n"
                    f"Прогресс: {index}/{len(rows)}"
                )
            except TelegramAPIError:
                pass
        await asyncio.sleep(0.04)

    async with await DB.connect() as db:
        await db.execute(
            """
            UPDATE broadcasts
            SET status = 'finished', sent = ?, failed = ?, finished_at = ?
            WHERE id = ?
            """,
            (sent, failed, now_ts(), broadcast_id),
        )
        await db.commit()
    await status_msg.edit_text(
        f"Рассылка #{broadcast_id} завершена.\nОтправлено: {sent}\nОшибок: {failed}",
        reply_markup=await admin_back_keyboard(),
    )


@router.callback_query(F.data.in_({"admin:tgrass", "admin:botohub"}))
async def cb_admin_tgrass(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer()
    provider = await selected_op_provider()
    fallback = await SETTINGS.get("op_fallback_provider")
    tgrass_token = await SETTINGS.get("tgrass_token")
    tgrass_url = await SETTINGS.get("tgrass_url")
    tgrass_limit = await SETTINGS.get("tgrass_offers_limit")
    piarflow_token = await SETTINGS.get("piarflow_token")
    piarflow_url = await SETTINGS.get("piarflow_base_url")
    piarflow_limit = await SETTINGS.get("piarflow_max_sponsors")
    botohub_token = await SETTINGS.get("botohub_token")
    botohub_url = await SETTINGS.get("botohub_url")
    botohub_bind_ttl = await SETTINGS.get("botohub_bind_ttl_seconds")
    views_token = await SETTINGS.get("botohub_views_token")
    views_url = await SETTINGS.get("botohub_views_url")
    views_enabled = await SETTINGS.enabled("botohub_views_enabled", False)
    async with await DB.connect() as db:
        logs = await db.execute_fetchall(
            """
            SELECT * FROM botohub_logs
            ORDER BY created_at DESC
            LIMIT 7
            """
        )
    lines = [
        "<b>ОП / VIEWS</b>",
        "",
        f"Автодобор ОП — {'включён' if await SETTINGS.enabled('op_rotation', True) else 'выключен'} · до {await rotation_limit()} заданий",
        f"Trafix — {await trafix_status()}",
        f"Буст и ручной режим — <b>{h(provider.upper())}</b>",
        f"Fallback: <code>{h(fallback or 'выключен')}</code>",
        "",
        "<b>Tgrass ОП / задания</b>",
        f"URL: <code>{h(tgrass_url)}</code>",
        f"Токен: <code>{h(mask_secret(tgrass_token))}</code>",
        f"Лимит офферов: <code>{h(tgrass_limit or 'по настройкам Tgrass')}</code>",
        "",
        "<b>PiarFlow ОП / задания</b>",
        f"URL: <code>{h(piarflow_url)}</code>",
        f"Токен: <code>{h(mask_secret(piarflow_token))}</code>",
        f"Лимит спонсоров: <code>{h(piarflow_limit or '5')}</code>",
        "",
        "<b>BotoHub ОП / задания</b>",
        f"URL: <code>{h(botohub_url)}</code>",
        f"Токен: <code>{h(mask_secret(botohub_token))}</code>",
        f"Время привязки: <code>{h(botohub_bind_ttl or '180')} сек.</code>",
        "",
        "<b>BotoHub Views / показы</b>",
        f"Статус: <b>{'включены' if views_enabled else 'выключены'}</b>",
        f"URL: <code>{h(views_url)}</code>",
        f"Токен: <code>{h(mask_secret(views_token))}</code>",
        "",
        "Последние запросы:",
    ]
    if not logs:
        lines.append("— логов пока нет")
    for row in logs:
        mark = "OK" if row["success"] else "ERR"
        mode = h(row["mode"] or "")
        lines.append(
            f"{mark} {mode} user=<code>{row['user_id']}</code> "
            f"{time.strftime('%H:%M:%S', time.localtime(row['created_at']))}"
        )
        if row["error"]:
            lines.append(f"<code>{h(row['error'][:120])}</code>")
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Режим: Tgrass" + (" ✓" if provider == "tgrass" else ""),
                    callback_data="admin:op_provider:tgrass",
                ),
                InlineKeyboardButton(
                    text="Режим: PiarFlow" + (" ✓" if provider == "piarflow" else ""),
                    callback_data="admin:op_provider:piarflow",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Режим: BotoHub" + (" ✓" if provider == "botohub" else ""),
                    callback_data="admin:op_provider:botohub",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Тест Tgrass",
                    callback_data="admin:tgrass:test",
                ),
                InlineKeyboardButton(
                    text="Тест PiarFlow",
                    callback_data="admin:piarflow:test",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Тест BotoHub ОП",
                    callback_data="admin:botohub:test",
                ),
                trafix_test_button(),
            ],
            [
                InlineKeyboardButton(
                    text="Тест Views",
                    callback_data="admin:tgrass:views_test",
                ),
            ],
            [op_test_button()],
            [trafix_button()],
            [
                InlineKeyboardButton(
                    text="Настройки ОП", callback_data="admin:settings:op"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Настройки Views", callback_data="admin:settings:views"
                )
            ],
            [InlineKeyboardButton(text="◁ Админ-панель", callback_data="admin:home")],
        ]
    )
    await callback.message.edit_text("\n".join(lines), reply_markup=keyboard)


@router.callback_query(F.data.startswith("admin:op_provider:"))
async def cb_admin_op_provider(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    name = callback.data.rsplit(":", 1)[1]
    if name not in NAMES or not (await SETTINGS.get(name + "_token")).strip():
        return await callback.answer(
            "Сначала укажите токен этого провайдера.", show_alert=True
        )
    await SETTINGS.set("op_provider", name)
    await log_action(callback.from_user.id, "set_op_provider", {"provider": name})
    await cb_admin_tgrass(callback)


def op_test_button():
    return InlineKeyboardButton(
        text="Проверить все сервисы ОП", callback_data="admin:op:test"
    )


@router.callback_query(
    F.data.in_(
        {
            "admin:op:test",
            "admin:tgrass:test",
            "admin:botohub:test",
            "admin:piarflow:test",
        }
    )
)
async def cb_admin_op_test(callback: CallbackQuery):
    user = callback.from_user
    if not await is_admin(user.id):
        return
    await callback.answer("Проверяю выдачу заданий…")
    target = callback.data.split(":")[1]
    names = {
        "piarflow": "PiarFlow",
        "trafix": "Trafix",
        "tgrass": "Tgrass",
        "botohub": "BotoHub",
    }
    limit = await rotation_limit()
    auto = await SETTINGS.enabled("op_rotation", True)
    lines = [
        "<b>Проверка сервисов ОП</b>",
        f"Автодобор {'включён' if auto else 'выключен'} · лимит {limit}",
        "Прямой запрос для вашего Telegram ID. Без начислений.",
    ]
    async with GUARD.locks[user.id % 256]:
        async with await DB.connect() as c:
            pending = await c.execute_fetchall(
                "SELECT provider,response_json,created_at FROM op_sessions WHERE user_id=? AND status='pending' AND created_at>=unixepoch()-1800",
                (user.id,),
            )
        busy = set()
        for row in pending:
            if row["provider"] == "rotation":
                busy.update(
                    p["name"]
                    for p in json.loads(row["response_json"])["parts"]
                    if "check" not in p and p["until"] > now_ts()
                )
            elif row["created_at"] + await session_ttl(row["provider"]) > now_ts():
                busy.add(row["provider"])

        async def probe(p):
            key = await SETTINGS.get(p + "_token")
            if not key:
                return "нет ключа"
            if p in busy:
                return "есть активная сессия, повторный запрос пропущен"
            if p == "trafix" and not await SETTINGS.enabled("trafix_enabled", True):
                return "выключен в настройках"
            try:
                async with asyncio.timeout(9):
                    data = await raw_request_tasks(
                        p, user, "admin_test", False, limit=limit
                    )
                if denied(data):
                    return "ограничение партнёра"
                if p == "piarflow" and data.get("status") == "register":
                    return "нужна регистрация"
                if p == "trafix":
                    return (
                        "Песочница. " if key.startswith("tfx_test_") else ""
                    ) + trafix_report(data)
                if p == "piarflow":
                    filtered = await select_piarflow(user.id, data, limit)
                else:
                    filtered = data
                links = issued(p, filtered, False)
                if not links:
                    return empty_reason(p, data)
                if await already_used(user.id, receipt_keys(p, filtered, False)):
                    return "список содержит ранее засчитанные задания"
                return f"новых заданий — {len(links)}"
            except Exception as exc:
                return op_problem(exc)

        selected = [p for p in names if target == "op" or target == p]
        reports = await asyncio.gather(*(probe(p) for p in selected))
        for p, report in zip(selected, reports):
            source = await shown_setting_value(p + "_token")
            lines.append(f"<b>{names[p]}</b> · {h(source)}\n{report}")
    await callback.message.answer(
        "\n\n".join(lines),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [op_test_button()],
                [
                    InlineKeyboardButton(
                        text="Настройки ОП", callback_data="admin:settings:op"
                    ),
                    trafix_button(),
                ],
                [
                    InlineKeyboardButton(
                        text="◁ Админ-панель", callback_data="admin:home"
                    )
                ],
            ]
        ),
    )


@router.callback_query(
    F.data.in_({"admin:tgrass:views_test", "admin:botohub:views_test"})
)
async def cb_admin_views_test(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        return
    await callback.answer("Проверяю показы...")
    try:
        data = await BOTOHUB_VIEWS.send_ad(callback.from_user.id, is_hi=False)
        text = (
            "<b>Тест BotoHub Views выполнен</b>\n\n"
            f"<code>{h(json.dumps(data, ensure_ascii=False, indent=2))}</code>"
        )
    except Exception as exc:
        text = f"<b>Ошибка BotoHub Views</b>\n\n<code>{h(exc)}</code>"
    await callback.message.answer(text, reply_markup=await admin_back_keyboard())


@router.errors()
async def global_error_handler(event: ErrorEvent) -> bool:
    """Log unexpected handler errors and prevent noisy crash loops."""
    logger.exception("Unhandled update error", exc_info=event.exception)
    return True


@router.message()
async def fallback(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    await ensure_user(message)
    if await user_is_banned(message.from_user.id):
        await message.answer("Доступ к боту ограничен.")
        return
    if not await ensure_user_access_message(message, bot):
        return
    await show_menu(message, bot)


async def cleanup_old_data() -> dict[str, int]:
    """Trim large log/event tables to keep SQLite fast."""
    ts = now_ts()
    rules = [
        ("botohub_logs", "created_at", "log_retention_days", 14),
        ("op_sessions", "created_at", "op_session_retention_days", 7),
        ("action_logs", "created_at", "action_log_retention_days", 30),
        ("earning_events", "created_at", "earning_events_retention_days", 90),
    ]
    deleted: dict[str, int] = {}
    async with await DB.connect() as db:
        for table, column, setting_key, default_days in rules:
            days = await SETTINGS.integer(setting_key, default_days)
            if days <= 0:
                continue
            before = ts - days * 86400
            cursor = await db.execute(
                f"DELETE FROM {table} WHERE {column} < ?",
                (before,),
            )
            deleted[table] = int(cursor.rowcount or 0)
        await db.commit()
    return deleted


async def migrate_reviews():
    # Recheck old PiarFlow sessions against the API on the next button press.
    async with await DB.connect() as c:
        await c.execute("BEGIN IMMEDIATE")
        rows = await c.execute_fetchall(
            "SELECT * FROM op_sessions WHERE status='review' AND provider='piarflow'"
        )
        for row in rows:
            wrapper = parse_json(row["response_json"] or "{}")
            offer = wrapper.get("offer", {})
            ok = bool(issued("piarflow", offer, False)) and row[
                "created_at"
            ] >= now_ts() - await session_ttl("piarflow")
            await c.execute(
                "UPDATE op_sessions SET status=?,response_json=? WHERE id=?",
                ("pending" if ok else "expired", json.dumps(offer), row["id"]),
            )
            if ok:
                await c.execute(
                    "DELETE FROM receipts WHERE sid=? AND uid=?",
                    (row["id"], row["user_id"]),
                )
        await c.commit()


async def on_startup(bot: Bot) -> None:
    await DB.init()
    await SETTINGS.load()
    if (
        not CONFIG.admin_ids
        or not (await SETTINGS.get((await selected_op_provider()) + "_token")).strip()
    ):
        raise RuntimeError("Укажите ADMIN_IDS и токен хотя бы одного провайдера.")
    await enforce_fixed_boost_multiplier()
    await GUARD.start()
    await migrate_reviews()

    if await SETTINGS.enabled("delete_webhook_on_startup", True):
        try:
            await bot.delete_webhook(
                drop_pending_updates=await SETTINGS.enabled(
                    "drop_pending_updates_on_startup", False
                )
            )
            logger.info("Telegram webhook deleted before polling")
        except TelegramAPIError as exc:
            logger.warning("Не удалось удалить webhook перед polling: %s", exc)

    ref_quality_enforced = await ref_quality_scan_on_startup(bot)
    deleted = await cleanup_old_data()
    logger.info(
        "Bot started. DB: %s. Cleanup: %s. Ref-quality enforced: %s",
        CONFIG.database_path,
        deleted,
        ref_quality_enforced,
    )
    if CONFIG.admin_ids:
        for admin_id in CONFIG.admin_ids:
            try:
                await bot.send_message(
                    admin_id,
                    f"Бот запущен. Версия <code>{APP_VERSION}</code>",
                )
            except TelegramAPIError:
                pass


async def main() -> None:
    bot = Bot(
        token=CONFIG.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    dp.startup.register(on_startup)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if hasattr(GUARD, "runner"):
            await GUARD.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped")
