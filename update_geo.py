"""Fetch the current DB-IP Lite country database with previous month fallback."""

import datetime
import gzip
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import requests
import geoip2.database


def refresh(path):
    month = datetime.date.today().replace(day=1)
    for date in (month, month - datetime.timedelta(days=1)):
        url = f"https://download.db-ip.com/free/dbip-country-lite-{date:%Y-%m}.mmdb.gz"
        try:
            with requests.get(url, stream=True, timeout=(10, 60)) as response:
                response.raise_for_status()
                with gzip.GzipFile(fileobj=response.raw) as stream:
                    data = stream.read(48 * 1024 * 1024)
                    if len(data) >= 48 * 1024 * 1024:
                        raise ValueError("Размер базы")
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                tmp.write(data)
            temp = Path(tmp.name)
            try:
                with geoip2.database.Reader(str(temp)) as db:
                    if not db.country("8.8.8.8").country.iso_code:
                        raise ValueError("Нет страны")
                    stamp = db.metadata().build_epoch
                if path.exists():
                    try:
                        with geoip2.database.Reader(str(path)) as current:
                            if current.metadata().build_epoch >= stamp:
                                return False
                    except Exception:
                        pass
                temp.chmod(0o644)
                os.replace(temp, path)
                print("DB-IP Lite", date.strftime("%Y-%m"))
                return True
            finally:
                temp.unlink(missing_ok=True)
        except Exception as error:
            print(
                "DB-IP", date.strftime("%Y-%m"), type(error).__name__, file=sys.stderr
            )
    raise RuntimeError("DB-IP недоступна, прежний файл не изменён.")


if __name__ == "__main__":
    if refresh(Path("/var/lib/star-miner-geo/country.mmdb")) and "--timer" in sys.argv:
        subprocess.run(["systemctl", "try-restart", "star-miner.service"], check=True)
