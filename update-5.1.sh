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
    files=(miner.py providers.py guard.py)
    for f in "${files[@]}"; do
        [[ -f $f && ! -L $f ]] || exit 1
        curl --proto '=https' -fsSL --max-time 45 --retry 2 "https://raw.githubusercontent.com/svod011929/-Telegram-Stars/${1:-main}/$f" -o "$work/$f"
    done
    (cd "$work" && sha256sum -c - <<'HASHES'
6ba4d2ed17fd7ed37131f4863ee939f9c805a80ced0f9d2be7347ba3c4ae3285  miner.py
8b8768411abec7ae8818b0309857ebb7662c98c718f77606f60af857a5e2db3f  providers.py
b0cc7b0eb0fc8a0f5c9893efdc70704450d1486cfabf6efa257eeb9419ae8e12  guard.py
HASHES
    )
    .venv/bin/python -I -m py_compile "$work/miner.py" "$work/providers.py" "$work/guard.py"
    backup=$(mktemp -d /etc/star-miner/backup-5.1.XXXXXXXX)
    cp -p "$conf" "${files[@]}" "$backup/"
    echo "Резервная копия $backup"
    changed=1
    .venv/bin/python -I - "$conf" <<'PY'
import os,re,sys,tempfile
from pathlib import Path
path=Path(sys.argv[1])
raw=path.read_bytes()
lines=raw.splitlines(keepends=True)
for i,line in enumerate(lines):
    if not re.match(rb"^\s*GEO_ALLOW\s*=",line):
        continue
    codes=line.split(b"=",1)[1].strip().strip(b"\"'").upper()
    if not re.fullmatch(rb"[A-Z]{2}(?:\s*,\s*[A-Z]{2})*",codes):
        sys.exit("Проверьте формат GEO_ALLOW в bot.env")
    regions=[v.strip() for v in codes.split(b",")]
    if b"UA" not in regions:
        regions.append(b"UA")
    lines[i]=b"GEO_ALLOW="+b",".join(regions)+b"\n"
updated=b"".join(lines)
if updated!=raw:
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
        out.write(updated)
    os.replace(out.name,path)
PY
    for f in "${files[@]}"; do
        chmod 644 "$work/$f"
        mv -fT "$work/$f" "$app/$f"
    done
    systemctl restart star-miner.service
    sleep 6
    systemctl is-active --quiet star-miner.service
    changed=0
    echo 'Star Miner 5.1.5 запущен. Украина добавлена в разрешённые регионы.'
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
