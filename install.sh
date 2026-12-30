#!/usr/bin/env bash
# The last line switches input from a download pipe to the controlling terminal.
set -Eeuo pipefail

fail() { printf '\nОшибка: %s\n' "$*" >&2; exit 1; }
step() { printf '\n\033[1;36m◆  %s\033[0m\n' "$*"; }

cleanup() {
    local rc=$?
    set +e
    if [[ ${started:-0} == 1 && $rc != 0 ]]; then
        systemctl disable --now star-miner.service star-miner-geo.timer
    fi
    if [[ ${restore_nginx:-0} == 1 ]]; then
        if [[ -f $work/previous ]]; then
            cp "$work/previous" "$nginx_file"
        else
            rm -f "$nginx_file"
        fi
        nginx -t && systemctl reload nginx
    fi
    if [[ -n ${work:-} ]]; then rm -rf -- "$work"; fi
    if (( rc )); then
        printf '\nУстановка остановлена. Устраните ошибку и повторите команду. Если ответы уже сохранены, они останутся в /etc/star-miner/bot.env. Не публикуйте этот файл.\n' >&2
    fi
    return "$rc"
}

apply_nginx() {
    local template
    : > "$work/rendered"
    for template in "$@"; do
        sed "s/mine\.bnbb\.tech/$host/g;s/127\.0\.0\.1:18091/127.0.0.1:$port/g" "$app/deploy/$template.conf" >> "$work/rendered"
    done
    if [[ ! -e /proc/net/if_inet6 ]]; then sed -i '/listen \[::\]/d' "$work/rendered"; fi
    restore_nginx=1
    install -m 0644 "$work/rendered" "$nginx_file"
    nginx -T > "$work/active" 2>"$work/diagnostics" || { cat "$work/diagnostics" >&2; fail "Ошибка конфигурации Nginx"; }
    grep -Fq "# configuration file $nginx_file:" "$work/active" || fail "Nginx не включает /etc/nginx/conf.d/*.conf"
    if grep -F "conflicting server name" "$work/diagnostics" | grep -F "$host" >/dev/null; then fail "Домен уже используется"; fi
    systemctl reload nginx
}

install_star_miner() {
    [[ $EUID -eq 0 ]] || fail 'Запустите установщик с sudo.'
    [[ -t 0 ]] || fail 'Нужен интерактивный терминал SSH.'
    # shellcheck disable=SC1091
    source /etc/os-release
    [[ $ID == ubuntu && $VERSION_ID == 26.04 && -d /run/systemd/system ]] || fail 'Нужна Ubuntu 26.04 с systemd.'
    exec 9>/run/star-miner-install.lock
    flock -n 9 || fail 'Установка уже запущена.'
    app=/opt/star-miner
    conf=/etc/star-miner
    nginx_file=/etc/nginx/conf.d/star-miner.conf
    if [[ -f $conf/installed ]]; then
        printf 'Star Miner уже установлен. Проверка: systemctl status star-miner\n'
        return 0
    fi
    if [[ ! -f $conf/bootstrap ]]; then
        for path in "$app" "$conf" "$nginx_file" /var/lib/star-miner /var/lib/star-miner-geo /etc/systemd/system/star-miner.service /etc/systemd/system/star-miner-geo.{service,timer} /etc/letsencrypt/renewal-hooks/deploy/50-star-miner; do
            [[ ! -e $path && ! -L $path ]] || fail "Уже существует $path. Путь занят. Существующие файлы не изменены."
        done
        if id star-miner >/dev/null 2>&1; then fail 'Пользователь star-miner уже существует.'; fi
        install -d -m 0700 "$conf"
        touch "$conf/bootstrap"
    fi
    work=$(mktemp -d)
    trap cleanup EXIT
    trap 'exit 130' INT TERM
    export DEBIAN_FRONTEND=noninteractive
    umask 022
    step 'Star Miner 5.0   /   Подготовка Ubuntu'
    apt-get update -qq
    export NEEDRESTART_MODE=l
    apt-get install --no-upgrade -y -qq ca-certificates git curl iproute2 python3-venv sqlite3
    if [[ ! -d $app ]]; then
        git clone --quiet --depth 1 --branch main https://github.com/svod011929/-Telegram-Stars.git "$work/source"
        mv "$work/source" "$app"
    fi
    cd "$app"
    [[ -f preflight.py && -f antifraud.py ]] || fail "В $app осталась старая установка. Не перезаписываю её."
    python3 preflight.py ports
    python3 setup_bot.py ask
    python3 setup_bot.py check
    port=$(python3 setup_bot.py port)
    host=$(python3 setup_bot.py host)
    email=$(python3 setup_bot.py email)
    username=$(python3 setup_bot.py username)
    local packages=()
    if ! command -v nginx >/dev/null; then packages+=(nginx); fi
    if ! command -v certbot >/dev/null; then packages+=(certbot); fi
    if (( ${#packages[@]} )); then apt-get install --no-upgrade -y -qq "${packages[@]}"; fi
    if [[ -L $nginx_file ]]; then fail "Чужая ссылка конфигурации Nginx"; fi
    if [[ -e $nginx_file ]]; then
        grep -qx '# managed by star-miner' "$nginx_file" || fail 'Обнаружен сторонний конфиг Nginx.'
        cp "$nginx_file" "$work/previous"
    fi
    nginx -T | python3 preflight.py config "$host" "$nginx_file"
    if [[ -e /etc/letsencrypt/live/$host && ! -f $conf/cert-requested ]]; then fail "Для $host уже есть отдельный сертификат. Проверьте конфигурацию."; fi
    step 'Python   /   Отдельное окружение и проверка зависимостей'
    if ! id star-miner >/dev/null 2>&1; then
        useradd --system --user-group --home-dir /var/lib/star-miner --no-create-home --shell /usr/sbin/nologin star-miner
    fi
    python3 -m venv .venv
    .venv/bin/python -m pip install --disable-pip-version-check --only-binary=:all: -q -r requirements.txt
    .venv/bin/python -m pip check
    install -d -m 0755 /var/lib/star-miner-geo /var/www/star-miner-acme/.well-known/acme-challenge
    step 'GeoIP   /   База стран DB-IP Lite'
    .venv/bin/python -I -B update_geo.py
    step 'Nginx   /   Проверка домена и выпуск сертификата'
    if ! systemctl is-active --quiet nginx; then systemctl enable --now nginx; fi
    apply_nginx http
    nonce=$(python3 -c 'import secrets; print(secrets.token_hex(18))')
    probe=/var/www/star-miner-acme/.well-known/acme-challenge/$nonce
    printf '%s' "$nonce" > "$probe"
    result=$(curl --noproxy '*' -fsS --max-time 12 "http://$host/.well-known/acme-challenge/$nonce" || true)
    rm -f "$probe"
    [[ $result == "$nonce" ]] || fail "Домен $host не ведёт на этот Nginx. Проверьте DNS, порты 80/443 и отсутствие прокси."
    touch "$conf/cert-requested"
    certbot certonly --non-interactive --agree-tos --email "$email" --webroot -w /var/www/star-miner-acme --cert-name "$host" -d "$host" --keep-until-expiring
    apply_nginx http https
    hook=/etc/letsencrypt/renewal-hooks/deploy/50-star-miner
    install -d -m 0755 "$(dirname "$hook")"
    # shellcheck disable=SC2016
    printf '%s\n' '#!/bin/sh' 'case "$RENEWED_LINEAGE" in' "  */$host) nginx -t && systemctl reload nginx ;;" 'esac' > "$hook"
    chmod 0755 "$hook"
    step 'Запуск бота, проверка HTTPS и настройка кнопки Telegram'
    install -m 0644 deploy/star-miner.service deploy/star-miner-geo.{timer,service} /etc/systemd/system/
    systemctl daemon-reload
    if systemctl cat certbot.timer >/dev/null 2>&1; then systemctl enable --now certbot.timer; fi
    systemctl enable --now star-miner-geo.timer
    started=1
    systemctl enable star-miner.service
    systemctl restart star-miner.service
    local ready=0
    for _ in {1..45}; do
        if curl -fs --max-time 3 --resolve "$host:443:127.0.0.1" "https://$host/" > "$work/page" && grep -q 'id="challenge"' "$work/page" && systemctl is-active --quiet star-miner; then
            ready=1
            break
        fi
        sleep 2
    done
    [[ $ready == 1 ]] || fail 'Mini App не отвечает. Проверьте journalctl -u star-miner -n 60 и локальный порт.'
    curl -fsS --max-time 15 "https://$host/app.js" | cmp - app.js
    python3 setup_bot.py menu
    touch "$conf/installed"
    restore_nginx=0
    step 'Установка завершена'
    printf 'Бот      https://t.me/%s\nMini App https://%s/\nАдминка  /admin\nЖурнал   journalctl -u star-miner -f\n' "$username" "$host"
}

install_star_miner </dev/tty
