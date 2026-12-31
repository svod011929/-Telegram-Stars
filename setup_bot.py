"""Interactive provisioning. No credentials in command-line parameters."""

import getpass
import json
import os
import re
import secrets
import socket
import sys
import tempfile
import urllib.request
from pathlib import Path

CONFIG = Path("/etc/star-miner/bot.env")
SERVICES = {"1": "piarflow", "2": "tgrass", "3": "botohub"}
REGIONS = {"RU", "BY", "KZ", "AM", "AZ", "KG", "TJ", "UZ", "TM", "MD", "UA"}


def ask(label, pattern=None, *, secret=False, default=""):
    while True:
        prompt = f"  {label}" + (f" [{default}]" if default else "") + " › "
        answer = (
            getpass.getpass(prompt) if secret else input(prompt)
        ).strip() or default
        if re.fullmatch(pattern or r"[A-Za-z0-9._~+/=:@-]{1,512}", answer):
            return answer
        print("  Проверьте формат и повторите ввод.")


def telegram(token, method, **payload):
    request = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/" + method,
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.load(response)
        if result.get("ok") is True:
            return result["result"]
    except Exception:
        pass
    raise RuntimeError(
        f"Telegram не подтвердил {method}. Проверьте токен, сеть и доступность API."
    )


def domain(raw):
    name = (
        raw.lower()
        .removeprefix("https://")
        .removeprefix("http://")
        .rstrip("/")
        .rstrip(".")
    )
    if len(name) > 253 or not re.fullmatch(
        r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", name
    ):
        raise ValueError
    return name


def available_port():
    for port in range(18091, 18191):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("Не найден свободный порт 18091–18190")


def collect():
    print("\n  1/5   Telegram · токен из @BotFather, ввод скрыт")
    while True:
        token = ask("Токен бота", r"[0-9]{5,16}:[\w-]{25,100}", secret=True)
        try:
            me = telegram(token, "getMe")
            if me.get("is_bot") and re.fullmatch("[a-zA-Z0-9_]+", me["username"]):
                break
        except RuntimeError as err:
            print(" ", err)
    print("  Бот для Майнера · @" + me["username"])
    if telegram(token, "getWebhookInfo").get("url"):
        raise RuntimeError(
            "У бота есть действующий webhook. Используйте отдельного бота. Webhook не изменён."
        )
    if (
        ask("Подтвердите, что это отдельный токен для Майнера (1 да, 0 выход)", "[01]")
        != "1"
    ):
        raise RuntimeError("Остановлено до изменения Telegram.")
    print("\n  2/5   Адрес Mini App · отдельное доменное имя, DNS без CDN")
    while True:
        try:
            host = domain(
                input("  Домен [mine.bnbb.tech] › ").strip() or "mine.bnbb.tech"
            )
            if host in ("bnbb.tech", "www.bnbb.tech"):
                print("  Основной сайт защищён. Используйте отдельный поддомен.")
                continue
            ips = sorted(
                {
                    x[4][0]
                    for x in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
                }
            )
            print("  DNS → " + ", ".join(ips))
            break
        except (ValueError, OSError):
            print("  Укажите действующий домен без пути. Проверьте записи A и AAAA.")
    print("\n  3/5   Администратор и сертификат")
    admins = (
        ask(
            "Числовой Telegram ID, несколько через запятую",
            r"[1-9][0-9]{0,15}(?:,\s*[1-9][0-9]{0,15})*",
        )
        .replace(" ", "")
        .replace("\t", "")
    )
    email = ask(
        "Почта для Let's Encrypt",
        r"[A-Za-z0-9][A-Za-z0-9._+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}",
    )
    print(
        "\n  4/5   ОП · сначала PiarFlow, затем автоматический добор. Буст · 1 PiarFlow   2 Tgrass   3 BotoHub   4 только Trafix (без буста)"
    )
    choice = ask("Сервис для буста", "[1234]", default="1")
    primary = SERVICES.get(choice, "")
    providers = {primary: ask("API-токен " + primary, secret=True)} if primary else {}
    trafix = ask("Ключ бота Trafix", secret=True) if not primary else ""
    others = {k: v for k, v in SERVICES.items() if v != primary}
    for key, value in others.items():
        if ask("Подключить " + value + "? 1 да, 0 нет", "[01]", default="0") == "1":
            providers[value] = ask("API-токен " + value, secret=True)
    if (
        not trafix
        and ask("Подключить Trafix для ОП? 1 да, 0 нет", "[01]", default="0") == "1"
    ):
        trafix = ask("Ключ бота Trafix", secret=True)
    backup = ""
    if len(providers) > 1:
        choices = {k: v for k, v in others.items() if v in providers}
        print(
            "  Резервный сервис · 0 выключен, "
            + ", ".join(k + " " + v for k, v in choices.items())
        )
        backup = choices.get(
            ask("Резерв", "[0" + "".join(choices) + "]", default=next(iter(choices))),
            "",
        )
    print("\n  5/5   Встроенная проверка · внешние ключи не требуются")
    while True:
        codes = ask(
            "Страны через запятую",
            r"[a-zA-Z]{2}(?:,[a-zA-Z]{2})*",
            default="RU,BY,KZ,AM,AZ,KG,TJ,UZ,UA",
        ).upper()
        if set(codes.split(",")) <= REGIONS:
            break
        print("  Допустимо: " + ", ".join(sorted(REGIONS)))
    return dict(
        BOT_TOKEN=token,
        BOT_USERNAME=me["username"],
        ADMIN_IDS=admins,
        ACME_EMAIL=email,
        GUARD_URL="https://" + host,
        GUARD_KEY=secrets.token_hex(32),
        GUARD_PORT=str(available_port()),
        GEO_DB="/var/lib/star-miner-geo/country.mmdb",
        GEO_ALLOW=codes,
        DATABASE_PATH="/var/lib/star-miner/star_miner.sqlite3",
        USE_TURNSTILE="0",
        DELETE_WEBHOOK_ON_STARTUP="0",
        PAYOUT_CHANNEL_REQUIRED="0",
        TRAFIX_BOT_KEY=trafix,
        OP_PROVIDER=primary or "piarflow",
        OP_FALLBACK_PROVIDER=backup,
        **{p.upper() + "_TOKEN": providers.get(p, "") for p in SERVICES.values()},
    )


def save(values, path):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        for key, value in values.items():
            if not re.fullmatch("[A-Za-z0-9_./~+:=@,-]*", value):
                raise ValueError(key)
            f.write(f"{key}={value}\n")
    os.replace(f.name, path)


def configure_menu(values):
    token = values["BOT_TOKEN"]
    telegram(
        token,
        "setChatMenuButton",
        menu_button={
            "type": "web_app",
            "text": "Проверка",
            "web_app": {"url": values["GUARD_URL"] + "/"},
        },
    )
    telegram(
        token,
        "setMyCommands",
        commands=[
            {"command": key, "description": desc}
            for key, desc in [
                ("start", "Начать и пройти проверку"),
                ("menu", "Майнинг и баланс"),
                ("help", "Помощь"),
                ("cancel", "Отменить действие"),
            ]
        ],
    )


def main():
    if sys.argv[1] == "ask":
        if CONFIG.exists():
            print(
                "  Сохранены предыдущие ответы. Продолжаю с тем же конфигом и ключом."
            )
            return
        save(collect(), CONFIG)
        return
    values = dict(
        line.split("=", 1)
        for line in CONFIG.read_text().splitlines()
        if line and not line.startswith("#")
    )
    if sys.argv[1] == "menu":
        configure_menu(values)
    elif sys.argv[1] == "host":
        print(domain(values["GUARD_URL"]))
    elif sys.argv[1] == "port":
        port = int(values["GUARD_PORT"])
        if not 18091 <= port <= 18190:
            raise RuntimeError("Недопустимый порт")
        print(port)
    elif sys.argv[1] == "check":
        if domain(values["GUARD_URL"]) in ("bnbb.tech", "www.bnbb.tech"):
            raise RuntimeError("Основной сайт защищён")
        if telegram(values["BOT_TOKEN"], "getMe")["username"] != values[
            "BOT_USERNAME"
        ] or telegram(values["BOT_TOKEN"], "getWebhookInfo").get("url"):
            raise RuntimeError("Проверьте токен и webhook")
    elif sys.argv[1] == "email":
        print(values["ACME_EMAIL"])
    elif sys.argv[1] == "username":
        print(values["BOT_USERNAME"])


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, KeyboardInterrupt, EOFError) as err:
        sys.exit(str(err) or "Установка прервана.")
