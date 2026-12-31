import antifraud as af
import secrets
import asyncio
import hmac
import ipaddress
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import aiohttp
from aiohttp import web
import geoip2.database
from geoip2.errors import AddressNotFoundError
import phonenumbers

REGIONS = {"RU", "BY", "KZ", "AM", "AZ", "KG", "TJ", "UZ", "TM", "MD", "UA"}
ALLOWED = REGIONS.intersection(
    os.getenv("GEO_ALLOW", "RU,BY,KZ,AM,AZ,KG,TJ,UZ,UA").upper().split(",")
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS gate(
 uid INTEGER PRIMARY KEY, region TEXT, until_ts INTEGER DEFAULT 0,
 phone TEXT UNIQUE, paid INTEGER DEFAULT 0, first_ts INTEGER, hits INTEGER DEFAULT 0,
 last_ts INTEGER DEFAULT 0, referral INTEGER, reason TEXT DEFAULT 'new');
CREATE TABLE IF NOT EXISTS signals(
 kind TEXT, tag TEXT, uid INTEGER, seen INTEGER, PRIMARY KEY(kind,tag,uid));
CREATE INDEX IF NOT EXISTS signals_age ON signals(seen);
CREATE TABLE IF NOT EXISTS provider_flags(uid INTEGER PRIMARY KEY, expires INTEGER);
CREATE TABLE IF NOT EXISTS api_cooldown(uid INTEGER PRIMARY KEY, ts INTEGER);
CREATE TABLE IF NOT EXISTS launches(sig TEXT PRIMARY KEY, ts INTEGER);
CREATE TABLE IF NOT EXISTS receipts(uid INTEGER, link TEXT, sid INTEGER, PRIMARY KEY(uid,link));
CREATE TABLE IF NOT EXISTS payments(ref TEXT PRIMARY KEY, sid INTEGER UNIQUE, ts INTEGER, actor INTEGER);
CREATE INDEX IF NOT EXISTS gate_paid ON gate(paid,until_ts);
"""


def now():
    return int(time.time())


def identify(raw, token):
    pairs = parse_qsl(raw, strict_parsing=True, max_num_fields=40)
    fields = dict(pairs)
    if len(fields) != len(pairs) or any("\n" in k + v for k, v in pairs):
        raise ValueError
    signature = fields.pop("hash")
    check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    key = hmac.digest(b"WebAppData", token.encode(), "sha256")
    if not hmac.compare_digest(
        signature, hmac.new(key, check.encode(), "sha256").hexdigest()
    ):
        raise ValueError
    user = json.loads(fields["user"])
    if (
        not -15 <= now() - int(fields["auth_date"]) <= 300
        or user.get("is_bot")
        or type(user["id"]) is not int
        or not 0 < user["id"] < 2**53
    ):
        raise ValueError
    return user["id"], signature


class Guard:
    def __init__(self, db, token):
        self.db, self.token = db, token
        self.key = os.getenv("GUARD_KEY", "").encode()
        self.url = os.getenv("GUARD_URL", "").rstrip("/")
        self.locks = [asyncio.Lock() for _ in range(256)]

    def tag(self, kind, value):
        return hmac.new(self.key, (kind + "|" + value).encode(), "sha256").hexdigest()

    async def init(self):
        if not ALLOWED or len(self.key) < 32:
            raise RuntimeError("Проверьте GEO_ALLOW и GUARD_KEY")
        async with await self.db.connect() as c:
            await c.executescript(SCHEMA + af.SQL)
            await c.execute("DELETE FROM signals WHERE seen<?", (now() - 2592000,))
            await c.execute("DELETE FROM launches WHERE ts<?", (now() - 3600,))
            codes = ",".join("?" for _ in ALLOWED)
            await c.execute(
                f"UPDATE gate SET until_ts=0,paid=0 WHERE region NOT IN ({codes})",
                tuple(ALLOWED),
            )
            await c.commit()

    async def state(self, uid, c=None):
        if c is None:
            async with await self.db.connect() as conn:
                return await self.state(uid, conn)
        return await c.execute_fetchone("SELECT * FROM gate WHERE uid=?", (uid,))

    async def eligible(self, uid, c=None, paid=True):
        if c is None:
            async with await self.db.connect() as conn:
                return await self.eligible(uid, conn, paid)
        row = await c.execute_fetchone(
            """SELECT g.*,u.is_banned FROM gate g JOIN users u
          ON u.telegram_id=g.uid WHERE g.uid=?""",
            (uid,),
        )
        return bool(
            row
            and row["reason"] == "ok"
            and not await af.hard_stop(c, uid, now())
            and not row["is_banned"]
            and row["phone"]
            and row["region"] in ALLOWED
            and row["until_ts"] > now()
            and (not paid or row["paid"] > now())
        )

    async def remember(self, uid, ref):
        async with await self.db.connect() as c:
            await c.execute(
                "INSERT OR IGNORE INTO gate(uid,referral,first_ts) VALUES(?,?,?)",
                (uid, ref, now()),
            )
            await c.commit()

    async def record(self, uid, sig, region, marks, ip, fp, *, request=None):
        t = now()
        signals = [
            ("ip", self.tag("ip", ip)),
            ("pair", self.tag("pair", ip + ":" + fp)),
            ("fp", self.tag("fp", fp)),
        ]
        signals.extend(("device", self.tag("device", v)) for v in sorted(set(marks)))
        binding = self.tag(
            "binding",
            json.dumps(
                [uid, sig, region, signals, bool(getattr(self, "secret", None))]
            ),
        )
        async with await self.db.connect() as c:
            await c.execute("BEGIN IMMEDIATE")
            row = await self.state(uid, c)
            if not row or row["until_ts"] > t:
                return "Откройте /start в боте."
            if await c.execute_fetchone("SELECT 1 FROM launches WHERE sig=?", (sig,)):
                return "Откройте проверку заново."
            if secrets.randbelow(32) == 0:
                for table, column, ttl in [
                    ("signals", "seen", 2592000),
                    ("launches", "ts", 600),
                    ("af_pending", "expires", 0),
                    ("af_events", "stamp", 2592000),
                    ("af_network", "stamp", 2592000),
                ]:
                    await c.execute(f"DELETE FROM {table} WHERE {column}<?", (t - ttl,))
            stop = await af.hard_stop(c, uid, t)
            if region not in ALLOWED:
                stop = "регион"
            behavior = (request or {}).get(
                "behavior", {"touch": True, "elapsed": 1000} if request is None else {}
            )
            score, rounds, detail = await af.assess(c, row, t, signals, behavior)
            if request is not None and request.get("nonce"):
                nonce = request["nonce"]
                pending = await c.execute_fetchone(
                    "SELECT * FROM af_pending WHERE uid=? AND nonce=? AND binding=? AND expires>?",
                    (uid, nonce, binding, t),
                )
                if not pending:
                    return "Сессия истекла. Откройте проверку заново."
                await c.execute("DELETE FROM af_pending WHERE uid=?", (uid,))
                if pending["answer"] and not hmac.compare_digest(
                    self.tag("answer", nonce + str(request.get("answer", ""))),
                    pending["answer"],
                ):
                    await af.log(c, uid, "wrong", "неверный код", pending["score"])
                    await c.execute("INSERT INTO launches VALUES(?,?)", (sig, t))
                    await c.commit()
                    return "Неверный код. Откройте проверку заново."
                if rounds < 3:
                    rounds = max(pending["rounds"] - 1, 0)
                    score, detail = pending["score"], pending["detail"]
            elif request is not None:
                count = await c.execute_fetchone(
                    "SELECT count(*) n FROM af_events WHERE uid=? AND event='challenge' AND stamp>?",
                    (uid, t - 600),
                )
                if count["n"] >= 6:
                    stop = "лимит попыток"
                if not stop and rounds < 3:
                    await af.log(c, uid, "challenge", detail, score)
                    return await self.issue(c, uid, binding, rounds, score, detail, t)
            if not stop and 0 < rounds < 3 and request is not None:
                return await self.issue(c, uid, binding, rounds, score, detail, t)
            await c.execute("INSERT INTO launches VALUES(?,?)", (sig, t))
            reason = "geo" if stop == "регион" else "review" if stop or rounds else "ok"
            if reason == "ok":
                await c.executemany(
                    "INSERT OR REPLACE INTO signals VALUES(?,?,?,?)",
                    [(k, v, uid, t) for k, v in signals],
                )
            await af.log(
                c, uid, "pass" if reason == "ok" else "deny", stop or detail, score
            )
            await c.execute(
                """UPDATE gate SET region=?,until_ts=?,last_ts=?,hits=hits+1,
                reason=?,paid=0,phone=NULL WHERE uid=?""",
                (region, t + 86400 if reason == "ok" else 0, t, reason, uid),
            )
            await c.execute(
                "UPDATE op_sessions SET status='expired' WHERE user_id=? AND status='pending'",
                (uid,),
            )
            await c.commit()
            if stop == "лимит попыток":
                return "Слишком много попыток. Попробуйте через 10 минут."
            return {
                "ok": "Готово. Вернитесь в бот и нажмите «Продолжить».",
                "geo": "В этом регионе задания недоступны. Проверьте подключение.",
                "review": "Проверка не пройдена. Обратитесь к администратору.",
            }[reason]

    async def issue(self, c, uid, binding, rounds, score, detail, t):
        nonce = secrets.token_urlsafe(24)
        answer, image = af.puzzle() if rounds else ("", "")
        await c.execute(
            "INSERT OR REPLACE INTO af_pending VALUES(?,?,?,?,?,?,?,?)",
            (
                uid,
                nonce,
                binding,
                t + 120,
                self.tag("answer", nonce + answer) if answer else "",
                rounds,
                score,
                detail,
            ),
        )
        await c.commit()
        return dict(nonce=nonce, image=image, rounds=rounds)

    async def contact(self, uid, contact):
        if not contact or contact.user_id != uid:
            return False
        try:
            number = phonenumbers.parse("+" + contact.phone_number.lstrip("+"), None)
        except phonenumbers.NumberParseException:
            return False
        if not phonenumbers.is_valid_number(number):
            return False
        region = phonenumbers.region_code_for_number(number)
        tag = self.tag(
            "phone",
            phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164),
        )
        async with await self.db.connect() as c:
            await c.execute("BEGIN IMMEDIATE")
            row = await self.state(uid, c)
            if (
                not row
                or row["until_ts"] <= now()
                or region not in ALLOWED
                or row["region"] != region
                or await af.hard_stop(c, uid, now())
            ):
                await af.log(c, uid, "contact", "регион или ограничение")
                await c.commit()
                return False
            if await c.execute_fetchone(
                "SELECT 1 FROM signals WHERE kind='phone' AND tag=? AND uid<>? AND seen>?",
                (tag, uid, now() - 2592000),
            ):
                await af.log(c, uid, "contact", "повтор номера", 100)
                await c.commit()
                return False
            await c.execute(
                "INSERT OR REPLACE INTO signals VALUES('phone',?,?,?)",
                (tag, uid, now()),
            )
            cur = await c.execute(
                "UPDATE OR IGNORE gate SET phone=? WHERE uid=? AND phone IS NULL",
                (tag, uid),
            )
            if not cur.rowcount:
                return False
            await c.execute(
                """UPDATE users SET country_code=?,country_set_at=?,captcha_passed=1,
                  captcha_passed_at=?,last_balance_update=?,boost_until=0 WHERE telegram_id=?""",
                (region, now(), now(), now(), uid),
            )
            await c.commit()
            return True

    async def page(self, request):
        return web.Response(
            text=self.html,
            content_type="text/html",
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": self.csp,
            },
        )

    async def verify(self, request):
        try:
            if (
                request.headers.get("Origin") != self.url
                or request.content_type != "application/json"
            ):
                raise ValueError
            ip = ipaddress.ip_address(request.headers["X-Real-IP"])
            if not ip.is_global:
                raise ValueError
            data = await request.json()
            uid, sig = identify(data["auth"], self.token)
            marks, fp = data["marks"], data["fp"]
            if (
                not isinstance(marks, list)
                or not 1 <= len(marks) <= 3
                or not all(re.fullmatch("[a-f0-9]{32}", x) for x in marks)
                or not re.fullmatch("[a-f0-9]{64}", fp)
            ):
                raise ValueError
            if (
                not isinstance(data.get("behavior", {}), dict)
                or not isinstance(data.get("nonce", ""), str)
                or not isinstance(data.get("answer", ""), str)
            ):
                raise ValueError
            if self.secret and not data.get("nonce"):
                async with self.http.post(
                    "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                    data={
                        "secret": self.secret,
                        "response": data["proof"],
                        "remoteip": str(ip),
                    },
                ) as r:
                    check = await r.json()
                    if (
                        r.status != 200
                        or check.get("success") is not True
                        or check.get("hostname") != urlsplit(self.url).hostname
                        or check.get("action") != "miner"
                    ):
                        raise ValueError
            region = self.geo.country(str(ip)).country.iso_code
            network = (
                str(ip)
                if ip.version == 4
                else str(ipaddress.ip_network(f"{ip}/64", strict=False))
            )
            result = await self.record(
                uid, sig, region, marks, network, fp, request=data
            )
            return web.json_response(
                result if isinstance(result, dict) else {"message": result},
                headers={"Cache-Control": "no-store"},
            )
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            AddressNotFoundError,
            aiohttp.ClientError,
            TimeoutError,
            RecursionError,
        ):
            return web.Response(
                status=403, text="Не удалось проверить вход. Откройте Mini App заново."
            )

    async def start(self):
        await self.init()
        site = os.getenv("TURNSTILE_SITE_KEY", "")
        self.secret = (
            os.getenv("TURNSTILE_SECRET", "")
            if os.getenv("USE_TURNSTILE", "0") == "1"
            else ""
        )
        if os.getenv("USE_TURNSTILE", "0") == "1" and (
            not self.secret or not re.fullmatch(r"[\w-]+", site)
        ):
            raise RuntimeError("Укажите оба ключа Turnstile")
        if not re.fullmatch(r"https://[a-z0-9.-]+", self.url):
            raise RuntimeError("GUARD_URL")
        cf = " https://challenges.cloudflare.com" if self.secret else ""
        self.csp = f"default-src 'none'; script-src 'self' https://telegram.org{cf}; img-src data:; frame-src 'self'{cf}; style-src 'unsafe-inline'; connect-src 'self'{cf}; base-uri 'none'"
        self.geo = geoip2.database.Reader(os.environ["GEO_DB"])
        self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
        root = Path(__file__).parent
        self.html = (root / "index.html").read_text()
        if self.secret:
            self.html = self.html.replace(
                "<!--captcha-->",
                f'<div class="cf-turnstile" data-sitekey="{site}" data-action="miner" data-callback="readyProof" data-expired-callback="expiredProof"></div>',
            ).replace(
                "</html>",
                '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script></html>',
            )
        app = web.Application(client_max_size=16384)

        async def script(req):
            return web.FileResponse(root / "app.js")

        app.add_routes(
            [
                web.get("/", self.page),
                web.get("/app.js", script),
                web.post("/verify", self.verify),
            ]
        )
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        await web.TCPSite(
            self.runner, "127.0.0.1", int(os.getenv("GUARD_PORT", "8091"))
        ).start()

    async def stop(self):
        await self.runner.cleanup()
        await self.http.close()
        self.geo.close()
