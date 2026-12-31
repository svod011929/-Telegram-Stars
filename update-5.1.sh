#!/usr/bin/env bash
set -Eeuo pipefail

apply_update() {
    [[ $EUID == 0 ]] || { echo 'Запустите от root.'; exit 1; }
    umask 077
    app=/opt/star-miner
    conf=/etc/star-miner/bot.env
    cd "$app"
    [[ -f $conf && ! -L $conf && -x .venv/bin/python && -f guard.py && -f antifraud.py ]] || { echo 'Нужна установленная версия 5.0 или 5.1.'; exit 1; }
    systemctl is-active --quiet star-miner.service || { echo 'Служба star-miner не запущена.'; exit 1; }
    exec 9>/run/star-miner-install.lock
    flock -n 9 || exit 1
    work=$(mktemp -d "$app/.update.XXXXXXXX")
    changed=0
    trap cleanup EXIT
    files=(miner.py providers.py)
    for f in "${files[@]}"; do
        [[ -f $f && ! -L $f ]] || exit 1
        curl --proto '=https' -fsSL --max-time 45 --retry 2 "https://raw.githubusercontent.com/svod011929/-Telegram-Stars/${1:-main}/$f" -o "$work/$f"
    done
    (cd "$work" && sha256sum -c - <<'HASHES'
f0adabc11b4e7bc81c6025aa23f47faf07739524f9b432135a79a3d157015231  miner.py
8b8768411abec7ae8818b0309857ebb7662c98c718f77606f60af857a5e2db3f  providers.py
HASHES
    )
    .venv/bin/python -I -m py_compile "$work/miner.py" "$work/providers.py"
    backup=$(mktemp -d /etc/star-miner/backup-5.1.XXXXXXXX)
    cp -p "$conf" "${files[@]}" "$backup/"
    echo "Резервная копия $backup"
    changed=1
    for f in "${files[@]}"; do
        chmod 644 "$work/$f"
        mv -fT "$work/$f" "$app/$f"
    done
    systemctl restart star-miner.service
    sleep 6
    systemctl is-active --quiet star-miner.service
    changed=0
    echo 'Star Miner 5.1.4 запущен. Откройте /admin → Проверить все сервисы ОП.'
}

cleanup() {
    rc=$?
    set +e
    if [[ $changed == 1 ]]; then
        echo 'Ошибка запуска. Возвращаю предыдущую версию.'
        cp -p "$backup/bot.env" "$conf"
        for f in "${files[@]}"; do cp -p "$backup/$f" "$app/$f"; done
        systemctl restart star-miner.service
    fi
    rm -rf -- "$work"
    exit "$rc"
}

apply_update "$@"
