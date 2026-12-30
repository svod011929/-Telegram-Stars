"""Local challenges and stored access decisions. Only the server scores attempts."""

import base64
import io
import json
import secrets
from PIL import Image, ImageDraw, ImageFont

SQL = """
CREATE TABLE IF NOT EXISTS af_policy(id INTEGER PRIMARY KEY, level TEXT);
INSERT OR IGNORE INTO af_policy VALUES(1,'normal');
CREATE TABLE IF NOT EXISTS af_list(uid INTEGER PRIMARY KEY, kind TEXT, actor INTEGER, stamp INTEGER);
CREATE TABLE IF NOT EXISTS af_events(uid INTEGER, stamp INTEGER, event TEXT, score INTEGER, detail TEXT);
CREATE INDEX IF NOT EXISTS af_by_time ON af_events(stamp,event);
CREATE INDEX IF NOT EXISTS af_by_user ON af_events(uid,stamp);
CREATE TABLE IF NOT EXISTS af_pending(uid INTEGER PRIMARY KEY, nonce TEXT, binding TEXT, expires INTEGER, answer TEXT, rounds INTEGER, score INTEGER, detail TEXT);
CREATE TABLE IF NOT EXISTS af_network(uid INTEGER,peer INTEGER,reason TEXT,stamp INTEGER,PRIMARY KEY(uid,peer,reason));
CREATE INDEX IF NOT EXISTS af_links_peer ON af_network(peer,stamp);
CREATE INDEX IF NOT EXISTS gate_invites ON gate(referral,first_ts);
CREATE INDEX IF NOT EXISTS af_seen ON signals(uid,kind,seen);
CREATE VIEW IF NOT EXISTS af_valid AS SELECT g.uid FROM gate g WHERE g.paid>unixepoch() AND g.until_ts>unixepoch() AND g.phone IS NOT NULL AND g.reason='ok'
AND NOT EXISTS(SELECT 1 FROM af_list WHERE uid=g.uid AND kind='deny')
AND NOT EXISTS(SELECT 1 FROM provider_flags WHERE uid=g.uid AND expires>unixepoch());
"""
LEVELS = {"soft": (35, 60, 85), "normal": (25, 50, 75), "strict": (15, 35, 65)}
LABELS = {
    "soft": "Мягкий",
    "normal": "Обычный",
    "strict": "Строгий",
    "allow": "Белый список",
    "deny": "Чёрный список",
    "reset": "Снять ограничение",
    "clear": "Убрать из списка",
}


async def log(c, uid, event, detail="", score=0):
    await c.execute(
        "INSERT INTO af_events VALUES(?,unixepoch(),?,?,?)", (uid, event, score, detail)
    )


def puzzle():
    rng = secrets.SystemRandom()
    answer = "".join(rng.choices("23456789", k=5))
    im = Image.new("RGB", (270, 88), "#201c37")
    pen = ImageDraw.Draw(im)
    for _ in range(12):
        pen.line(
            (0, rng.randrange(88), 270, rng.randrange(88)), fill="#51466d", width=2
        )
    for i, n in enumerate(answer):
        tile = Image.new("RGBA", (64, 76))
        draw = ImageDraw.Draw(tile)
        draw.text(
            (32, 36),
            n,
            font=ImageFont.load_default(size=rng.randrange(42, 53)),
            anchor="mm",
            fill=rng.choice(["#eeeaff", "#d5c6ff", "#9df2e8"]),
        )
        tile = tile.rotate(rng.randint(-19, 19), resample=Image.Resampling.BICUBIC)
        im.paste(tile, (1 + 50 * i, rng.randrange(11)), tile)
    for _ in range(400):
        pen.point((rng.randrange(270), rng.randrange(88)), fill="#8378a3")
    out = io.BytesIO()
    im.save(out, format="PNG")
    return answer, "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


async def hard_stop(c, uid, t):
    if await c.execute_fetchone(
        "SELECT 1 FROM af_list WHERE uid=? AND kind='deny'", (uid,)
    ):
        return "список"
    if await c.execute_fetchone(
        "SELECT 1 FROM users WHERE telegram_id=? AND is_banned=1", (uid,)
    ):
        return "бан"
    if await c.execute_fetchone(
        "SELECT 1 FROM provider_flags WHERE uid=? AND expires>?", (uid, t)
    ):
        return "партнёр"
    f = await c.execute_fetchone(
        "SELECT metrics_json FROM fraud_scores WHERE user_id=? AND updated_at>?",
        (uid, t - 86400),
    )
    if f and json.loads(f["metrics_json"]).get("is_fake") is True:
        return "партнёр"
    return ""


async def assess(c, row, t, signals, behavior):
    uid = row["uid"]
    ref = row["referral"]
    score = 0
    factors = []
    peers = set()
    for kind, tag in signals:
        window = {"ip": 3600, "fp": 86400, "device": 2592000, "pair": 86400}[kind]
        matches = await c.execute_fetchall(
            """SELECT s.uid,g.referral FROM signals s JOIN gate g ON s.uid=g.uid
          WHERE kind=? AND tag=? AND s.uid<>? AND seen>? ORDER BY seen DESC LIMIT 25""",
            (kind, tag, uid, t - window),
        )
        if not matches:
            continue
        if kind == "device":
            factors.append(("метка устройства", 90))
        if kind == "pair":
            factors.append(("сеть и отпечаток", 55))
        if kind == "ip" and len(matches) >= 3:
            factors.append(("частые входы из сети", 45 if len(matches) >= 5 else 25))
        if kind == "fp" and len(matches) >= 4:
            factors.append(("серия одинаковых устройств", 20))
        for m in matches:
            family = ref and (ref == m["uid"] or ref == m["referral"])
            if kind in ("pair", "device") or (family and kind in ("ip", "fp")):
                peers.add((m["uid"], kind))
                if family:
                    factors.append(("связанные рефералы", 30))
    if ref:
        count = await c.execute_fetchone(
            "SELECT count(*) n FROM gate WHERE referral=? AND uid<>? AND first_ts>?",
            (ref, uid, t - 600),
        )
        if count["n"] >= 8:
            factors.append(("всплеск приглашений", 25))
        if ref == uid:
            factors.append(("самоприглашение", 90))
    n = await c.execute_fetchone(
        "SELECT count(*) n FROM af_events WHERE uid=? AND stamp>? AND event IN ('wrong','challenge')",
        (uid, t - 600),
    )
    if n["n"] >= 3:
        factors.append(("повторы", min(60, n["n"] * 8)))
    if behavior.get("auto") is True:
        factors.append(("автоматизация", 55))
    if (
        behavior.get("touch") is not True
        or not isinstance(behavior.get("elapsed"), int)
        or behavior.get("elapsed", 0) < 250
    ):
        factors.append(("нет обычного взаимодействия", 25))
    for peer, reason in peers:
        await c.execute(
            "INSERT OR REPLACE INTO af_network VALUES(?,?,?,?)", (uid, peer, reason, t)
        )
    factors = dict(factors)
    score = min(100, sum(factors.values()))
    level = (await c.execute_fetchone("SELECT level FROM af_policy WHERE id=1"))[
        "level"
    ]
    low, mid, high = LEVELS[level]
    rounds = 3 if score >= high else 2 if score >= mid else 1 if score >= low else 0
    if await c.execute_fetchone(
        "SELECT 1 FROM af_list WHERE uid=? AND kind='allow'", (uid,)
    ):
        rounds = 0
        factors["исключение"] = 0
    return score, rounds, ", ".join(factors) or "обычный вход"


async def change(db, actor, action, uid):
    async with await db.connect() as c:
        await c.execute("BEGIN IMMEDIATE")
        if action in LEVELS:
            await c.execute("UPDATE af_policy SET level=? WHERE id=1", (action,))
            uid = 0
        elif action in ("deny", "allow", "reset", "clear") and 0 < uid < 2**53:
            await c.execute("DELETE FROM af_list WHERE uid=?", (uid,))
            if action in ("allow", "deny"):
                await c.execute(
                    "INSERT INTO af_list VALUES(?,?,?,unixepoch())",
                    (uid, action, actor),
                )
            if action in ("reset", "deny"):
                await c.execute("DELETE FROM af_pending WHERE uid=?", (uid,))
                await c.execute(
                    "UPDATE gate SET paid=0,until_ts=0,reason=? WHERE uid=?",
                    ("deny" if action == "deny" else "new", uid),
                )
                await c.execute(
                    "UPDATE op_sessions SET status='expired' WHERE user_id=? AND status='pending'",
                    (uid,),
                )
            if action == "reset":
                await c.execute(
                    "DELETE FROM af_events WHERE uid=? AND event IN ('wrong','challenge') AND stamp>unixepoch()-600",
                    (uid,),
                )
        else:
            raise ValueError
        await log(c, uid, "admin", f"{actor} · {LABELS[action]}")
        await c.commit()


async def stats(db, tab):
    async with await db.connect() as c:
        level = (await c.execute_fetchone("SELECT level FROM af_policy WHERE id=1"))[
            "level"
        ]
        if tab == "links":
            rows = await c.execute_fetchall("""SELECT uid,peer,group_concat(reason) reasons FROM af_network
                WHERE stamp>unixepoch()-2592000 GROUP BY uid,peer ORDER BY max(stamp) DESC LIMIT 16""")
            lines = [
                "<b>Связанные аккаунты · 30 дней</b>",
                "device — метка, pair — сеть и отпечаток, ip/fp — общий источник рефералов.",
            ]
            lines += [f"{r['uid']} ↔ {r['peer']} · {r['reasons']}" for r in rows]
        elif tab == "events":
            rows = await c.execute_fetchall(
                "SELECT *,strftime('%d.%m %H:%M',stamp,'unixepoch') dt FROM af_events ORDER BY rowid DESC LIMIT 18"
            )
            lines = ["<b>Последние события · UTC</b>"]
            lines += [
                f"{r['dt']} · {r['uid']} · {r['event']} · {r['score']} · {r['detail']}"
                for r in rows
            ]
        elif tab == "lists":
            rows = await c.execute_fetchall(
                "SELECT * FROM af_list ORDER BY stamp DESC LIMIT 25"
            )
            lines = [
                "<b>Исключения и блокировки</b>",
                "/af ID — открыть карточку по числовому Telegram ID. Белый список снимает только локальный порог риска. Сброс требует нового входа и сохраняет внешние отказы.",
            ]
            lines += [f"{r['uid']} · {LABELS[r['kind']]}" for r in rows]
        else:
            r = await c.execute_fetchone("""SELECT count(*) n,coalesce(sum(event!='pass'),0) bad,
                count(distinct case when detail like '%метка устройства%' then uid end) clones,
                count(distinct case when score>=25 then uid end) suspect
                FROM af_events WHERE stamp>unixepoch()-86400 AND event IN ('pass','deny','wrong')""")
            devices = await c.execute_fetchone(
                "SELECT count(distinct peer) n FROM af_network WHERE reason='device' AND stamp>unixepoch()-86400"
            )
            lines = [
                "<b>Антифрод 5.0 · за сутки</b>",
                f"Режим · {LABELS[level]} · пороги {' / '.join(map(str, LEVELS[level]))}",
                f"Завершено проверок · {r['n']}",
                f"Отказы · {r['bad']} ({100 * r['bad'] / max(1, r['n']):.1f}%)",
                f"Аккаунты с риском от 25 · {r['suspect']}",
                f"Возможные твинки · {r['clones']}",
                f"Владельцы повторных меток · {devices['n']}",
                "",
                "<b>Отказы и ошибки API</b>",
            ]
            rows = await c.execute_fetchall(
                "SELECT detail,count(*) n FROM af_events WHERE event='api' AND stamp>unixepoch()-86400 GROUP BY detail ORDER BY n DESC LIMIT 12"
            )
            lines += [f"{x['detail']} · {x['n']}" for x in rows]
        if not rows:
            lines.append("Нет записей.")
        return "\n".join(lines) + "\n\n/af ID — управление аккаунтом"
