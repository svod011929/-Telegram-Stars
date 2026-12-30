"""Refuse competing web servers or an existing explicit virtual host."""

import re
import socket
import sys
import subprocess
from pathlib import Path


def check_config(raw, host, own):
    for part in re.split(r"(?m)^# configuration file ", raw):
        filename, _, body = part.partition(":\n")
        if filename == own and body.startswith("# managed by star-miner\n"):
            continue
        clean = re.sub(r"(?m)#.*$", "", body)
        for group in re.findall(r"\bserver_name\s+([^;]+);", clean, re.I):
            if host in [s.strip("\"'").lower().rstrip(".") for s in group.split()]:
                raise RuntimeError(
                    f"Домен {host} уже настроен в {filename}. Изменения не внесены."
                )
        if re.search(r"zone=star_miner_verify_v5:", clean):
            raise RuntimeError("Уже есть зона ограничений Майнера.")


def check_ports(nginx):
    for family, bind in ((socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")):
        if family == socket.AF_INET6 and not Path("/proc/net/if_inet6").exists():
            continue
        for port in (80, 443):
            with socket.socket(family) as sock:
                if family == socket.AF_INET6:
                    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                try:
                    sock.bind((bind, port))
                except OSError:
                    result = subprocess.check_output(
                        ["ss", "-H", "-ltnp", "sport", "=", f":{port}"], text=True
                    )
                    if (
                        not nginx
                        or not result.strip()
                        or any('"nginx"' not in line for line in result.splitlines())
                    ):
                        raise RuntimeError(
                            f"Порт {port} занят вне системного Nginx. Действующий сервер не изменён."
                        )


if __name__ == "__main__":
    try:
        if sys.argv[1] == "ports":
            check_ports(
                subprocess.run(
                    ["systemctl", "is-active", "--quiet", "nginx"]
                ).returncode
                == 0
            )
        elif sys.argv[1] == "config":
            check_config(sys.stdin.read(), sys.argv[2], sys.argv[3])
    except RuntimeError as err:
        sys.exit(str(err))
