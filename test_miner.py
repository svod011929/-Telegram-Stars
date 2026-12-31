import os, tempfile, asyncio, json, hmac, unittest
from urllib.parse import urlencode, parse_qs, urlsplit
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace

os.environ.update(
    BOT_TOKEN="123:test",
    BOT_USERNAME="StarMinerTestBot",
    GUARD_KEY="z" * 40,
    ADMIN_IDS="100",
    GEO_ALLOW="RU,BY,UA",
    PIARFLOW_TOKEN="test",
    OP_PROVIDER="piarflow",
    OP_FALLBACK_PROVIDER="",
    GUARD_URL="https://test.example",
)
import miner as m
from guard import identify, now
from aiogram.types import Message, User, Chat, Contact, CallbackQuery


def message(uid):
    return Message(
        message_id=5,
        date=now(),
        chat=Chat(id=uid, type="private"),
        from_user=User(id=uid, is_bot=False, first_name="Test", language_code="ar"),
        text="/start 123",
    )


def signed(ts):
    d = dict(auth_date=str(ts), user=json.dumps({"id": 11}))
    signature = hmac.digest(
        hmac.digest(b"WebAppData", b"123:test", "sha256"),
        f"auth_date={ts}\nuser={d['user']}".encode(),
        "sha256",
    ).hex()
    return urlencode(dict(d, hash=signature))


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        m.DB.path = self.tmp.name + "/test.db"
        await m.DB.init()
        await m.SETTINGS.load()
        m.SETTINGS.cache.update(
            op_rotation="0",
            op_provider="piarflow",
            op_fallback_provider="",
            payout_channel_required="0",
            tgrass_token="test",
            botohub_token="test",
        )
        await m.GUARD.init()
        self.u = message(11).from_user
        self.chat = SimpleNamespace(answer=AsyncMock(), bot=AsyncMock())
        self.offer = dict(
            status="ok",
            sponsors=[dict(link="https://t.me/one", price=5, status="unsubscribed")],
        )
        self.result = dict(
            status="ok", sponsors=[dict(link="https://t.me/one", status="subscribed")]
        )

    async def elapse(self):
        async with await m.DB.connect() as c:
            await c.execute("UPDATE api_cooldown SET ts=ts-5")
            await c.commit()

    async def enter(self):
        await m.GUARD.remember(11, None)
        self.assertIn(
            "Готово", await m.GUARD.record(11, "sig", "RU", ["mark"], "ip", "fp")
        )
        await m.ensure_user(message(11))
        contact = Contact(user_id=11, first_name="Test", phone_number="+79123456789")
        self.assertFalse(
            await m.GUARD.contact(11, contact.model_copy(update={"user_id": 12}))
        )
        self.assertTrue(await m.GUARD.contact(11, contact))
        self.assertTrue(await m.GUARD.eligible(11, paid=False))
        self.assertFalse(await m.GUARD.eligible(11))

    async def prepare(self):
        await self.enter()
        with patch.object(
            m.PIARFLOW, "get_sponsors", AsyncMock(return_value=self.offer)
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
        return await m.get_latest_op_session(11, "piarflow", "v4_access")

    async def test_rotation_empty_referral(self):
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1")
        await m.ensure_user(message(12))
        async with await m.DB.connect() as c:
            await c.execute("UPDATE users SET referrer_id=12 WHERE telegram_id=11")
            await c.commit()
        with patch.object(
            m, "request_tasks", AsyncMock(return_value=dict(status="no_offers"))
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
        self.assertIn("Главное меню", self.chat.answer.call_args.args[0])
        self.assertEqual(await m.count_active_referrals(12), 0)
        self.assertFalse(await m.GUARD.eligible(11))
        async with await m.DB.connect() as c:
            self.assertFalse(await c.execute_fetchone("SELECT 1 FROM payments"))
            self.assertEqual(
                (
                    await c.execute_fetchone(
                        "SELECT balance FROM users WHERE telegram_id=12"
                    )
                )["balance"],
                0,
            )

    async def test_trafix_admin_navigation(self):
        admin = SimpleNamespace(
            from_user=message(100).from_user,
            answer=AsyncMock(),
            message=AsyncMock(),
            data="admin:settings:trafix",
        )
        await m.cb_admin_tgrass(admin)
        for kb in (
            await m.admin_panel_keyboard(),
            await m.settings_keyboard(),
            await m.settings_category_keyboard("op"),
            admin.message.edit_text.call_args.kwargs["reply_markup"],
        ):
            self.assertTrue(
                any(
                    b.text == "Trafix" and b.callback_data == admin.data
                    for row in kb.inline_keyboard
                    for b in row
                )
            )
        await m.cb_admin_settings_category(admin)
        kb = admin.message.edit_text.call_args.kwargs["reply_markup"]
        self.assertIn(
            "admin:set:trafix_token",
            [b.callback_data for row in kb.inline_keyboard for b in row],
        )
        admin.from_user = self.u
        admin.message.reset_mock()
        await m.cb_admin_settings_category(admin)
        admin.message.edit_text.assert_not_awaited()

    async def test_trafix_admin_key(self):
        state = AsyncMock()
        state.get_data.return_value = {"setting_key": "trafix_token"}
        secret = "demo_new_secret_1234"
        msg = SimpleNamespace(
            from_user=message(100).from_user,
            text=secret,
            delete=AsyncMock(),
            answer=AsyncMock(),
        )
        with patch.dict(os.environ, TRAFIX_BOT_KEY="demo_old_secret_4567"):
            self.assertIn("bot.env", await m.trafix_status())
            await m.admin_set_setting_value(msg, state)
            msg.delete.assert_awaited_once()
            self.assertNotIn(secret, str(msg.answer.call_args))
            await m.SETTINGS.load()
            self.assertIn("из админки", await m.trafix_status())
            self.assertNotIn(secret, await m.settings_category_text("trafix"))
            async with await m.DB.connect() as c:
                rows = await c.execute_fetchall("SELECT payload FROM action_logs")
                self.assertNotIn(secret, str([r["payload"] for r in rows]))
            with patch.object(m.aiohttp.ClientSession, "post") as post:
                resp = post.return_value.__aenter__.return_value
                resp.status = 200
                resp.json = AsyncMock(return_value=self.trafix_offer())
                await m.trafix_request(11, 2)
                self.assertEqual(
                    post.call_args.kwargs["headers"]["Authorization"],
                    "Bearer " + secret,
                )
            cb = SimpleNamespace(
                from_user=msg.from_user,
                data="admin:setvalue:trafix_token:empty",
                answer=AsyncMock(),
                message=AsyncMock(),
            )
            await m.cb_admin_setvalue_setting(cb)
            self.assertEqual(
                await m.SETTINGS.get("trafix_token"), "demo_old_secret_4567"
            )

    async def test_trafix_disabled(self):
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1", trafix_token="dummy")
        cb = SimpleNamespace(
            from_user=message(100).from_user,
            data="admin:toggle:trafix_enabled:0",
            answer=AsyncMock(),
            message=AsyncMock(),
        )
        await m.cb_admin_toggle_setting(cb)
        self.assertIn("выключен", await m.trafix_status())
        with patch.object(
            m, "request_tasks", AsyncMock(return_value=dict(status="no_offers"))
        ) as req:
            await m.sponsor_flow(self.chat, self.u, False, False)
            self.assertNotIn("trafix", [args.args[0] for args in req.await_args_list])
            cb.data = "admin:toggle:trafix_enabled:1"
            await m.cb_admin_toggle_setting(cb)
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, False)
            self.assertIn("trafix", [args.args[0] for args in req.await_args_list])

    async def test_op_key_override_restart_http_reset(self):
        state = AsyncMock()
        key = "piarflow_token"
        state.get_data.return_value = {"setting_key": key}
        new = "new_demo_token_123"
        msg = SimpleNamespace(
            from_user=message(100).from_user,
            text="Bearer " + new,
            delete=AsyncMock(),
            answer=AsyncMock(),
        )
        with patch.dict(os.environ, PIARFLOW_TOKEN="old_demo_token"):
            await m.admin_set_setting_value(msg, state)
            msg.delete.assert_awaited_once()
            self.assertNotIn(new, str(msg.answer.call_args))
            await m.SETTINGS.load()
            self.assertEqual(await m.SETTINGS.get(key), new)
            self.assertIn("из админки", await m.shown_setting_value(key))
            with patch.object(m.aiohttp.ClientSession, "post") as post:
                resp = post.return_value.__aenter__.return_value
                resp.status = 200
                resp.text = AsyncMock(return_value=json.dumps(self.offer))
                await m.PIARFLOW.get_sponsors(self.u, 11, mode="v4_access")
                self.assertEqual(
                    post.call_args.kwargs["headers"]["Authorization"], "Bearer " + new
                )
            msg.text = "invalid key"
            await m.admin_set_setting_value(msg, state)
            self.assertEqual(await m.SETTINGS.get(key), new)
            cb = SimpleNamespace(
                from_user=msg.from_user,
                data="admin:setvalue:piarflow_token:empty",
                answer=AsyncMock(),
                message=AsyncMock(),
            )
            await m.cb_admin_setvalue_setting(cb)
            self.assertEqual(await m.SETTINGS.get(key), "old_demo_token")
            for name in ["tgrass_token", "botohub_token"]:
                with patch.dict(os.environ, {name.upper(): "old"}):
                    await m.SETTINGS.set(name, new)
                    self.assertEqual(await m.SETTINGS.get(name), new)

    async def test_trafix_admin_test(self):
        cb = SimpleNamespace(
            from_user=message(100).from_user, answer=AsyncMock(), message=AsyncMock()
        )
        await m.cb_admin_tgrass(cb)
        for kb in (
            await m.settings_category_keyboard("trafix"),
            cb.message.edit_text.call_args.kwargs["reply_markup"],
        ):
            self.assertIn(
                "admin:trafix:test",
                [b.callback_data for row in kb.inline_keyboard for b in row],
            )
        m.SETTINGS.cache.update(trafix_token="live_dummy_token")
        offer = self.trafix_offer()
        offer["sponsors"][0]["title"] = "A <B>"
        with patch.object(m.aiohttp.ClientSession, "post") as post:
            resp = post.return_value.__aenter__.return_value
            resp.status = 200
            resp.json = AsyncMock(return_value=offer)
            await m.cb_admin_trafix_test(cb)
            self.assertEqual(post.call_args.kwargs["json"]["user"]["id"], 100)
            text = cb.message.answer.call_args.args[0]
            self.assertIn("A &lt;B&gt;", text)
            self.assertIn("pending", text)
            self.assertNotIn("live_dummy_token", text)
            self.assertNotIn("sidt1", text)
            self.assertNotIn(chr(92) + "n", text)
            resp.status = 401
            await m.cb_admin_trafix_test(cb)
            self.assertIn("401", cb.message.answer.call_args.args[0])
            cb.from_user = self.u
            await m.cb_admin_trafix_test(cb)
            self.assertEqual(post.call_count, 2)
        async with await m.DB.connect() as c:
            for table in ("op_sessions", "receipts", "payments"):
                self.assertFalse(await c.execute_fetchone("SELECT 1 FROM " + table))

    async def test_trafix_test_states(self):
        self.assertIn(
            "только регистрация", m.trafix_report(self.trafix_offer(kind="register"))
        )
        for status in ("no_offers", "completed"):
            self.assertIn("новых заданий нет", m.trafix_report(dict(status=status)))
        cb = SimpleNamespace(
            from_user=message(100).from_user, answer=AsyncMock(), message=AsyncMock()
        )
        with (
            patch.dict(os.environ, TRAFIX_BOT_KEY=""),
            patch.object(
                m, "trafix_request", AsyncMock(return_value=self.trafix_offer())
            ) as req,
        ):
            await m.cb_admin_trafix_test(cb)
            req.assert_not_called()
            m.SETTINGS.cache["trafix_token"] = "tfx_test_dummy"
            await m.cb_admin_trafix_test(cb)
            self.assertIn("Песочница", cb.message.answer.call_args.args[0])
            await m.save_op_session(
                100,
                "rotation",
                "v4_access",
                [],
                dict(parts=[dict(name="trafix", until=m.now_ts() + 300)]),
            )
            await m.cb_admin_trafix_test(cb)
            self.assertIn("активные задания", cb.message.answer.call_args.args[0])
            req.assert_awaited_once()

    async def test_unpaid_play_through_gate(self):
        await self.enter()

        async def route(event, data):
            return await data["fn"](event, self.chat.bot)

        with (
            patch.object(Message, "edit_text", AsyncMock()) as edit,
            patch.object(Message, "answer", AsyncMock()),
            patch.object(CallbackQuery, "answer", AsyncMock()),
            patch.object(m, "queue_bh_views_ad"),
            patch.object(m, "sponsor_flow", AsyncMock()) as op,
        ):
            for action, fn in [
                ("game:sectors", m.cb_game_sectors),
                ("game:sector:" + next(iter(m.STAR_SECTORS)), m.cb_game_sector_start),
                ("game:station", m.cb_game_station),
                ("game:artifacts", m.cb_game_artifacts),
                ("game:anomaly", m.cb_game_anomaly),
            ]:
                cb = CallbackQuery(
                    id="1",
                    from_user=self.u,
                    message=message(11),
                    chat_instance="11",
                    data=action,
                )
                await m.gate_update(route, cb, {"fn": fn})
                self.assertTrue(edit.await_count, action)
                edit.reset_mock()
            op.assert_not_called()
            profile = await m.load_star_mining_profile(11)
            self.assertGreater(m.expedition_remaining(profile), 0)
            for action in ["boost:start", "withdraw:start", "game:upgrade:test"]:
                handler = AsyncMock()
                await m.gate_update(handler, cb.model_copy(update={"data": action}), {})
                handler.assert_not_called()
            await m.accrue_balance(11)
            self.assertFalse(await m.GUARD.eligible(11))
            async with await m.DB.connect() as c:
                self.assertEqual(
                    (
                        await c.execute_fetchone(
                            "SELECT balance FROM users WHERE telegram_id=11"
                        )
                    )["balance"],
                    0,
                )

    async def test_piarflow_repeat_partial_then_menu(self):
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1", op_rotation_limit="2")
        links = [
            "https://t.me/old",
            "https://t.me/free",
            "https://t.me/paid",
            "https://t.me/expired",
        ]
        offers = [
            dict(link=link, status="unsubscribed", price=0 if i == 1 else 2)
            for i, link in enumerate(links)
        ]
        async with await m.DB.connect() as c:
            await c.execute("INSERT INTO receipts VALUES(11,?,123)", (links[0],))
            await c.commit()
        with (
            patch.object(
                m.PIARFLOW,
                "get_sponsors",
                AsyncMock(return_value=dict(status="ok", sponsors=offers)),
            ),
            patch.object(
                m.PIARFLOW,
                "check_sponsors",
                AsyncMock(
                    return_value=dict(
                        status="ok",
                        sponsors=[
                            dict(link=links[2], status="subscribed"),
                            dict(link=links[3], status="not_counted"),
                        ],
                    )
                ),
            ),
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
            session = await m.get_latest_op_session(11, "rotation", "v4_access")
            self.assertEqual(session["links"], links[2:])
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
            self.assertTrue(await m.GUARD.eligible(11))
            self.assertIn("МАЙНИНГ АКТИВЕН", self.chat.answer.call_args.args[0])
            async with await m.DB.connect() as c:
                self.assertFalse(
                    await c.execute_fetchone(
                        "SELECT 1 FROM receipts WHERE link=?", (links[3],)
                    )
                )

    async def test_op_limits_and_errors(self):
        with patch.object(m.aiohttp.ClientSession, "post") as post:
            resp = post.return_value.__aenter__.return_value
            resp.status = 200
            resp.text = AsyncMock(return_value='{"skip":true,"tasks":[]}')
            await m.raw_request_tasks("botohub", self.u, "v4_access", False, limit=2)
            payload = post.call_args.kwargs["json"]
            self.assertEqual(payload["max_op"], 2)
            self.assertTrue(payload["only_has_check"])
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1")
        with patch.object(
            m, "request_tasks", AsyncMock(side_effect=RuntimeError("PiarFlow HTTP 401"))
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
            reply = self.chat.answer.call_args.args[0]
            self.assertIn("Не удалось загрузить", reply)
            self.assertNotIn("401", reply)
            with patch.object(m, "is_admin", AsyncMock(return_value=True)):
                await self.elapse()
                await m.sponsor_flow(self.chat, self.u, False, False)
                self.assertEqual(reply, self.chat.answer.call_args.args[0])

    async def test_task_prompt_has_no_diagnostics(self):
        await self.enter()
        m.SETTINGS.cache.update(
            op_rotation="1", op_rotation_limit="1", tgrass_token="", botohub_token=""
        )
        with (
            patch.object(m, "is_admin", AsyncMock(return_value=True)),
            patch.object(m, "request_tasks", AsyncMock(return_value=self.offer)),
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
            self.assertEqual(
                self.chat.answer.call_args.args[0],
                "Для запуска майнинга выполните задания и нажмите «Проверить».",
            )
            kb = self.chat.answer.call_args.kwargs["reply_markup"]
            self.assertEqual(kb.inline_keyboard[0][0].url, "https://t.me/one")
            self.assertIn(
                "op:check", [b.callback_data for row in kb.inline_keyboard for b in row]
            )

    async def test_op_dashboard(self):
        cb = SimpleNamespace(
            data="admin:op:test",
            from_user=message(100).from_user,
            answer=AsyncMock(),
            message=AsyncMock(),
        )
        kb = await m.admin_panel_keyboard()
        self.assertIn(
            cb.data, [b.callback_data for row in kb.inline_keyboard for b in row]
        )
        m.SETTINGS.cache.update(trafix_token="tfx_test_dummy")

        async def sample(p, *args, **kwargs):
            if p == "piarflow":
                raise RuntimeError("PiarFlow HTTP 401: secret")
            if p == "trafix":
                return self.trafix_offer()
            if p == "tgrass":
                return {"status": "no_offers"}
            return dict(
                completed=False,
                skip=False,
                tasks=[
                    dict(completed=False, resource_id="42", url="https://t.me/demo")
                ],
            )

        with patch.object(m, "raw_request_tasks", side_effect=sample) as api:
            await m.cb_admin_op_test(cb)
            result = cb.message.answer.call_args.args[0]
            self.assertEqual(api.await_count, 4)
            for value in (
                "HTTP 401",
                "Песочница",
                "нет новых заданий",
                "новых заданий — 1",
            ):
                self.assertIn(value, result)
            self.assertNotIn("secret", result)
            cb.from_user = self.u
            await m.cb_admin_op_test(cb)
            self.assertEqual(api.await_count, 4)
            self.assertIsNone(
                await m.get_latest_op_session(100, "rotation", "v4_access")
            )

    def trafix_offer(self, key="t1", kind="channel"):
        return dict(
            status="pending",
            session_id="sid" + key,
            expires_in=500,
            sponsors=[
                dict(
                    type=kind,
                    offer_id=key,
                    link="https://t.me/" + key,
                    completed=False,
                    payout="1.00" if kind != "register" else None,
                )
            ],
        )

    def trafix_result(self, key="t1", status="paid"):
        return dict(
            status="completed",
            all_completed=True,
            results=[dict(offer_id=key, completed=True, credit_status=status)],
        )

    async def test_rotation_all(self):
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1", op_provider="tgrass")
        tg = dict(link="https://t.me/tg", subscribed=False, offer_id=42, price=2)
        bh = dict(url="https://t.me/bh", completed=False, resource_id="123")
        with (
            patch.dict(os.environ, TRAFIX_BOT_KEY="tfx_test_dummy"),
            patch.object(
                m.PIARFLOW, "get_sponsors", AsyncMock(return_value=self.offer)
            ) as pf,
            patch.object(
                m.PIARFLOW, "check_sponsors", AsyncMock(return_value=self.result)
            ) as check,
            patch.object(
                m.TGRASS,
                "get_offers",
                AsyncMock(
                    side_effect=[
                        dict(status="not_ok", offers=[tg]),
                        dict(status="ok", offers=[dict(tg, subscribed=True)]),
                    ]
                ),
            ),
            patch.object(
                m.BOTOHUB_OP,
                "get_tasks",
                AsyncMock(
                    side_effect=[
                        dict(completed=False, skip=False, tasks=[bh]),
                        dict(
                            completed=True, skip=False, tasks=[dict(bh, completed=True)]
                        ),
                    ]
                ),
            ),
            patch.object(
                m,
                "trafix_request",
                AsyncMock(
                    side_effect=[
                        self.trafix_offer(),
                        self.trafix_result(status="hold"),
                        self.trafix_result(),
                    ]
                ),
            ) as tf,
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
            self.assertEqual(pf.call_args.kwargs["max_sponsors"], 5)
            s = await m.get_latest_op_session(11, "rotation", "v4_access")
            self.assertEqual(s["links"][0], "https://t.me/one")
            self.assertEqual(len(s["links"]), 4)
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
            self.assertFalse(await m.GUARD.eligible(11))
            self.assertEqual(tf.call_args.args[2], "sidt1")
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
            self.assertTrue(await m.GUARD.eligible(11))
            check.assert_awaited_once()
            self.assertFalse(await m.grant(s, []))
            async with await m.DB.connect() as c:
                self.assertEqual(
                    len(await c.execute_fetchall("SELECT * FROM payments")), 1
                )

    async def test_rotation_registration(self):
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1", tgrass_token="", botohub_token="")
        done = self.trafix_result("reg", "not_payable")
        done["next_session"] = self.trafix_offer()
        with (
            patch.dict(os.environ, TRAFIX_BOT_KEY="tfx_test_x"),
            patch.object(
                m.PIARFLOW,
                "get_sponsors",
                AsyncMock(return_value=dict(status="ok", sponsors=[])),
            ),
            patch.object(
                m,
                "trafix_request",
                AsyncMock(
                    side_effect=[
                        self.trafix_offer("reg", "register"),
                        done,
                        self.trafix_result(status="already_paid"),
                    ]
                ),
            ) as tf,
        ):
            for checking in [False, True, True]:
                await self.elapse()
                await m.sponsor_flow(self.chat, self.u, False, checking)
                self.assertFalse(await m.GUARD.eligible(11))
            self.assertEqual(tf.call_args.args[2], "sidt1")

    async def test_rotation_fake(self):
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1")
        with patch.object(
            m, "request_tasks", AsyncMock(side_effect=[self.offer, dict(fake=True)])
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
        self.assertFalse(await m.GUARD.eligible(11, paid=False))
        self.assertIsNone(await m.get_latest_op_session(11, "rotation", "v4_access"))

    async def test_rotation_duplicate_and_timeout(self):
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1")
        duplicate = dict(
            completed=False,
            skip=False,
            tasks=[dict(url="https://t.me/one", resource_id="x", completed=False)],
        )
        with patch.object(
            m,
            "request_tasks",
            AsyncMock(side_effect=[self.offer, duplicate, TimeoutError()]),
        ) as req:
            await m.sponsor_flow(self.chat, self.u, False, False)
            self.assertEqual(req.await_count, 3)
            self.assertEqual(req.await_args_list[0].args[0], "piarflow")
        s = await m.get_latest_op_session(11, "rotation", "v4_access")
        self.assertEqual(s["links"], ["https://t.me/one"])
        self.assertFalse(await m.GUARD.eligible(11))

    async def test_trafix_http(self):
        with (
            patch.dict(os.environ, TRAFIX_BOT_KEY="tfx_test_dummy"),
            patch.object(m.aiohttp.ClientSession, "post") as post,
        ):
            response = post.return_value.__aenter__.return_value
            response.status = 200
            response.json = AsyncMock(return_value=self.trafix_offer())
            await m.trafix_request(11, 3)
            self.assertTrue(post.call_args.args[0].endswith("/mandatory/sponsors"))
            self.assertEqual(
                post.call_args.kwargs["json"],
                dict(
                    user=dict(id=11, chat_id=11),
                    max_sponsors=3,
                    excluded_resource_ids=[],
                ),
            )
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            response.json = AsyncMock(return_value=self.trafix_result())
            await m.trafix_request(11, session_id="abc")
            self.assertTrue(post.call_args.args[0].endswith("/mandatory/check"))
            self.assertEqual(
                post.call_args.kwargs["json"], dict(user_id=11, session_id="abc")
            )
            with patch.object(m, "_trafix_retry", 0):
                response.status = 429
                response.headers = {"Retry-After": "10"}
                response.json = AsyncMock(return_value=dict(retry_after_ms=5000))
                for _ in range(2):
                    with self.assertRaises(RuntimeError):
                        await m.trafix_request(11, session_id="abc")
                self.assertEqual(post.call_count, 3)

    async def test_trafix_validation(self):
        offer = self.trafix_offer()
        for result in [
            self.trafix_result("other"),
            self.trafix_result(status="revoked"),
            self.trafix_result(status="antifraud_rejected"),
            dict(self.trafix_result(), all_completed=False),
        ]:
            self.assertFalse(
                m.confirmed("trafix", False, offer, ["https://t.me/t1"], result)
            )

    async def test_rotation_limit(self):
        await self.enter()
        m.SETTINGS.cache.update(op_rotation="1", op_rotation_limit="1")
        with patch.object(
            m, "request_tasks", AsyncMock(return_value=self.offer)
        ) as req:
            await m.sponsor_flow(self.chat, self.u, False, False)
            req.assert_awaited_once()
            self.assertEqual(req.call_args.args[0], "piarflow")
            self.assertEqual(req.call_args.kwargs["limit"], 1)

    async def test_invite_from_both_menus(self):
        await self.enter()
        m.SETTINGS.cache.update(
            bot_name="Майнер & Co",
            currency_name="звёзд",
            base_speed_per_hour="1.25",
            ref_speed_bonus="0.35",
            min_withdraw="75",
            boost_duration_seconds="5400",
        )

        def read(kb):
            button = next(
                b
                for row in kb.inline_keyboard
                for b in row
                if b.text == "Пригласить друга"
            )
            return parse_qs(urlsplit(button.url).query)

        invite = read(await m.main_menu_keyboard(self.chat.bot, 11))
        await m.show_idle_menu(self.chat, 11)
        self.assertEqual(
            invite, read(self.chat.answer.call_args.kwargs["reply_markup"])
        )
        self.assertEqual(invite["url"], ["https://t.me/StarMinerTestBot?start=11"])
        for phrase in (
            "Майнер & Co",
            "1,25 ⭐ в час",
            "+0,35 ⭐ в час",
            "Вывод от 75 ⭐",
            "×2 на 1 ч. 30 мин.",
            "выполни задания",
        ):
            self.assertIn(phrase, invite["text"][0])
        self.assertLess(len((await m.invitation_button(invite["url"][0])).url), 2048)
        await m.SETTINGS.set("ref_bonus_soft_cap", "0.1")
        updated = read(await m.main_menu_keyboard(self.chat.bot, 12))
        self.assertIn("+0,1 ⭐", updated["text"][0])
        self.assertTrue(updated["url"][0].endswith("start=12"))
        m.SETTINGS.cache.update(max_speed_per_hour="1", min_withdraw="0")
        capped = read(await m.main_menu_keyboard(self.chat.bot, 11))["text"][0]
        self.assertNotIn("активного друга", capped)
        self.assertNotIn("Вывод от", capped)
        self.assertIn("1 ⭐ в час", capped)

    async def test_signature(self):
        self.assertEqual(identify(signed(now()), "123:test")[0], 11)
        for value in [
            signed(now() - 500),
            signed(now()) + "&user=x",
            signed(now()) + "1",
        ]:
            with self.assertRaises(ValueError):
                identify(value, "123:test")

    async def test_first(self):
        handler = AsyncMock()
        msg = message(11)
        with (
            patch.object(Message, "answer", AsyncMock()) as send,
            patch.object(CallbackQuery, "answer", AsyncMock()),
        ):
            await m.gate_update(handler, msg, {})
            await m.gate_update(
                handler,
                CallbackQuery(
                    id="1",
                    chat_instance="1",
                    from_user=self.u,
                    message=msg,
                    data="boost:check",
                ),
                {},
            )
            self.assertTrue(
                send.call_args.kwargs["reply_markup"].inline_keyboard[0][0].web_app
            )
        handler.assert_not_called()
        self.assertEqual((await m.GUARD.state(11))["referral"], 123)

    async def test_clone(self):
        await self.enter()
        for uid, region, mark, ip, fp in [
            (12, "RU", "mark", "other", "other"),
            (13, "RU", "other", "ip", "fp"),
            (14, "EG", "new", "new", "new"),
        ]:
            await m.GUARD.remember(uid, None)
            await m.GUARD.record(uid, str(uid), region, [mark], ip, fp)
            self.assertEqual((await m.GUARD.state(uid))["until_ts"], 0)
        await m.GUARD.remember(15, None)
        self.assertIn(
            "Готово",
            await m.GUARD.record(15, "15", "RU", ["unique"], "ip", "different"),
        )

    async def test_concurrent(self):
        session = await self.prepare()
        results = await asyncio.gather(
            m.grant(session, self.result), m.grant(session, self.result)
        )
        self.assertEqual(sum(bool(x) for x in results), 1)
        self.assertTrue(await m.GUARD.eligible(11))
        async with await m.DB.connect() as c:
            await c.execute(
                "UPDATE users SET last_balance_update=unixepoch()-100,op_completed_at=unixepoch()-100,referrer_id=45"
            )
            await c.commit()
        self.assertEqual(await m.count_active_referrals(45), 1)
        await m.accrue_balance(11)
        async with await m.DB.connect() as c:
            user = await c.execute_fetchone("SELECT * FROM users")
            self.assertGreater(user["balance"], 0)
            await c.execute("UPDATE gate SET until_ts=0")
            await c.commit()
        self.assertEqual(await m.count_active_referrals(45), 0)
        self.assertFalse(await m.GUARD.eligible(11))

    async def test_unpaid(self):
        await self.enter()
        self.result["sponsors"][0]["status"] = "not_counted"
        with (
            patch.object(
                m.PIARFLOW, "get_sponsors", AsyncMock(return_value=self.offer)
            ),
            patch.object(
                m.PIARFLOW, "check_sponsors", AsyncMock(return_value=self.result)
            ),
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
        self.assertFalse(await m.GUARD.eligible(11))

    async def test_incomplete(self):
        for links in [
            [],
            ["other"],
            ["https://t.me/one", "two"],
            ["https://t.me/one"] * 2,
        ]:
            self.assertFalse(m.valid_result(self.result, links))
        self.assertEqual(m.safe_float("nan"), 0)
        for x in [0, -5, float("nan"), float("inf")]:
            with self.assertRaises(RuntimeError):
                await m.create_withdrawal(11, "test", x)

    async def test_auto(self):
        await self.enter()
        with (
            patch.object(
                m.PIARFLOW, "get_sponsors", AsyncMock(return_value=self.offer)
            ),
            patch.object(
                m.PIARFLOW, "check_sponsors", AsyncMock(return_value=self.result)
            ),
            patch.object(
                m, "ensure_payout_channel_message_for_id", AsyncMock(return_value=True)
            ),
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
            self.assertTrue(await m.GUARD.eligible(11))
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, True, False)
            self.assertIn("Новых", self.chat.answer.call_args.args[0])
        self.assertTrue(await m.main_menu_text(AsyncMock(), 11))
        self.assertTrue(await m.antifraud_text())
        self.assertTrue(await m.admin_panel_text())

    async def test_ua_contact(self):
        await m.GUARD.remember(11, None)
        self.assertIn(
            "Готово", await m.GUARD.record(11, "ukraine", "UA", ["ua"], "ip", "fp")
        )
        await m.ensure_user(message(11))
        contact = Contact(user_id=11, first_name="Demo", phone_number="+380501234567")
        self.assertTrue(await m.GUARD.contact(11, contact))
        self.assertTrue(await m.GUARD.eligible(11, paid=False))
        self.assertFalse(await m.GUARD.eligible(11))

    async def test_payout_referral_threshold(self):
        self.assertTrue(await m.grant(await self.prepare(), self.result))
        await m.SETTINGS.set("withdrawals_require_treasury", "0")
        await m.SETTINGS.set("treasury_enabled", "0")
        async with await m.DB.connect() as c:
            await c.execute(
                "UPDATE users SET balance=100,phone_verified=1 WHERE telegram_id=11"
            )
            await c.executemany(
                "INSERT INTO users(telegram_id,referrer_id) VALUES(?,11)",
                [(i,) for i in range(21, 31)],
            )
            await c.execute("UPDATE users SET is_banned=1 WHERE telegram_id=21")
            await c.execute("INSERT INTO provider_flags VALUES(21,unixepoch()+500)")
            await c.commit()
        self.assertEqual(await m.payout_referrals(11), (1, 10))
        self.assertFalse(await m.referral_payout_error(11))
        wid = await m.create_withdrawal(11, "@testname", 20)
        async with await m.DB.connect() as c:
            await c.execute("INSERT INTO af_list VALUES(22,'deny',100,unixepoch())")
            await c.commit()
        self.assertTrue(await m.GUARD.eligible(11))
        self.assertGreater(await m.get_speed_per_hour(11), 0)
        ok, record = await m.process_withdrawal(wid, 100, True)
        self.assertFalse(ok)
        self.assertIn("2 из 10", record["error"])
        self.assertTrue((await m.process_withdrawal(wid, 100, False))[0])
        with self.assertRaisesRegex(RuntimeError, "2 из 10"):
            await m.create_withdrawal(11, "@testname", 20)
        async with await m.DB.connect() as c:
            await c.execute("DELETE FROM af_list WHERE uid=22")
            await c.execute("DELETE FROM users WHERE telegram_id=30")
            await c.commit()
        self.assertIn("1 из 9", await m.referral_payout_error(11))
        async with await m.DB.connect() as c:
            await c.execute("DELETE FROM provider_flags")
            await c.execute("UPDATE users SET is_banned=0")
            await c.commit()
        self.assertFalse(await m.referral_payout_error(11))
        self.assertTrue(await m.create_withdrawal(11, "@testname", 20))

    async def test_referral_device_and_phone(self):
        await self.enter()
        self.assertEqual(await m.payout_referrals(11), (0, 0))
        await m.GUARD.remember(12, 11)
        await m.GUARD.record(12, "device", "RU", ["mark"], "other", "other")
        await m.GUARD.remember(13, 11)
        await m.GUARD.remember(14, 11)
        await m.GUARD.record(14, "geo", "EG", ["unique14"], "new", "new")
        self.assertEqual(await m.payout_referrals(11), (1, 1))
        async with await m.DB.connect() as c:
            await c.execute("INSERT INTO af_list VALUES(12,'allow',100,unixepoch())")
            await c.execute("INSERT INTO users(telegram_id,referrer_id) VALUES(15,11)")
            await m.af.log(c, 15, "contact", "повтор номера", 100)
            await c.commit()
        self.assertEqual(await m.payout_referrals(11), (1, 1))

    async def test_money(self):
        self.assertTrue(await m.grant(await self.prepare(), self.result))
        async with await m.DB.connect() as c:
            await c.execute("UPDATE users SET balance=100,phone_verified=1")
            await c.commit()
        await m.SETTINGS.set("withdrawals_require_treasury", "0")
        await m.SETTINGS.set("treasury_enabled", "0")
        results = await asyncio.gather(
            *(m.create_withdrawal(11, "@testname", 20) for _ in range(2)),
            return_exceptions=True,
        )
        self.assertEqual(sum(type(x) is int for x in results), 1, results)
        async with await m.DB.connect() as c:
            await c.execute("UPDATE users SET withdraw_frozen=1")
            await c.commit()
        self.assertFalse((await m.process_withdrawal(1, 100, True))[0])
        self.assertTrue((await m.process_withdrawal(1, 100, False))[0])
        self.assertFalse((await m.process_withdrawal(1, 100, False))[0])
        async with await m.DB.connect() as c:
            self.assertEqual(
                (await c.execute_fetchone("SELECT balance FROM users"))["balance"], 100
            )

    async def test_empty_menu_then_paid_task(self):
        await self.enter()
        async with await m.DB.connect() as c:
            await c.execute(
                "UPDATE users SET balance=17, held_balance=2 WHERE telegram_id=11"
            )
            await c.commit()
        handler = AsyncMock()
        with (
            patch.object(Message, "answer", AsyncMock()) as answer,
            patch.object(
                m,
                "request_tasks",
                AsyncMock(
                    side_effect=[
                        dict(status="ok", sponsors=[]),
                        self.offer,
                        self.result,
                    ]
                ),
            ) as request,
        ):
            for _ in range(2):
                await m.gate_update(handler, message(11), {})
                text = answer.call_args.args[0]
                self.assertIn("Главное меню", text)
                self.assertIn("на паузе", text)
                self.assertIn("<b>17", text)
                kb = answer.call_args.kwargs["reply_markup"]
                self.assertEqual(kb.inline_keyboard[0][0].callback_data, "op:check")
            request.assert_awaited_once()
            handler.assert_not_called()
            self.assertFalse(await m.GUARD.eligible(11))
            async with await m.DB.connect() as c:
                row = await c.execute_fetchone(
                    "SELECT balance,held_balance,op_completed,boost_until FROM users WHERE telegram_id=11"
                )
                self.assertEqual(tuple(row), (17, 2, 0, 0))
                self.assertFalse(await c.execute_fetchone("SELECT 1 FROM receipts"))
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
            self.assertIsNotNone(
                await m.get_latest_op_session(11, "piarflow", "v4_access")
            )
            self.assertFalse(await m.GUARD.eligible(11))
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
            self.assertTrue(await m.GUARD.eligible(11))

    async def test_empty_other_providers(self):
        await self.enter()
        for provider, result in [
            ("tgrass", dict(status="no_offers", offers=[])),
            ("botohub", dict(completed=True, skip=True, tasks=[])),
        ]:
            await self.elapse()
            m.SETTINGS.cache["op_provider"] = provider
            with patch.object(
                m, "request_tasks", AsyncMock(return_value=result)
            ) as req:
                await m.sponsor_flow(self.chat, self.u, False, False)
                self.assertEqual(req.call_args.args[0], provider)
                self.assertIn("Главное меню", self.chat.answer.call_args.args[0])
                self.assertFalse(await m.GUARD.eligible(11))
                self.assertIsNone(
                    await m.get_latest_op_session(11, provider, "v4_access")
                )

    async def test_zero(self):
        await self.enter()
        for result in [
            dict(status="ok", sponsors=[]),
            dict(status="error"),
            dict(
                status="ok",
                sponsors=[
                    dict(link="https://t.me/one", price=0, status="unsubscribed")
                ],
            ),
            dict(
                status="ok",
                sponsors=[dict(link="https://t.me/one", price=5, status="subscribed")],
            ),
        ]:
            with patch.object(
                m.PIARFLOW, "get_sponsors", AsyncMock(return_value=result)
            ):
                await m.sponsor_flow(self.chat, self.u, False, False)
            self.assertIsNone(
                await m.get_latest_op_session(11, "piarflow", "v4_access")
            )
            self.assertFalse(await m.GUARD.eligible(11))

    async def test_server(self):
        import aiohttp
        from unittest.mock import MagicMock

        await m.GUARD.remember(11, None)
        with (
            patch.dict(
                os.environ,
                USE_TURNSTILE="0",
                TURNSTILE_SITE_KEY="test",
                TURNSTILE_SECRET="test",
                GEO_DB="test",
                GUARD_PORT="0",
            ),
            patch("guard.geoip2.database.Reader") as reader,
        ):
            reader.return_value.country.return_value.country.iso_code = "RU"
            await m.GUARD.start()
            try:
                port = m.GUARD.runner.addresses[0][1]
                url = f"http://127.0.0.1:{port}"
                response = MagicMock(status=200)
                response.json = AsyncMock(
                    return_value=dict(
                        success=True, hostname="test.example", action="miner"
                    )
                )
                with patch.object(m.GUARD.http, "post") as post:
                    post.return_value.__aenter__.return_value = response
                    async with aiohttp.ClientSession() as client:
                        self.assertEqual((await client.get(url)).status, 200)
                        data = dict(
                            marks=["a" * 32],
                            fp="b" * 64,
                            auth=signed(now()),
                            behavior={"touch": True, "elapsed": 500},
                        )
                        self.assertEqual(
                            (await client.post(url + "/verify", json=data)).status, 403
                        )
                        r = await client.post(
                            url + "/verify",
                            json=data,
                            headers={"Origin": m.GUARD.url, "X-Real-IP": "8.8.8.8"},
                        )
                        challenge = await r.json()
                        self.assertFalse(challenge["image"])
                        data["nonce"] = challenge["nonce"]
                        headers = {"Origin": m.GUARD.url, "X-Real-IP": "8.8.8.8"}
                        response = await client.post(
                            url + "/verify", json=data, headers=headers
                        )
                        self.assertIn("Готово", (await response.json())["message"])
                        post.assert_not_called()
                        self.assertNotIn(
                            "cloudflare", (await (await client.get(url)).text()).lower()
                        )
                        response = await client.post(
                            url + "/verify", json=data, headers=headers
                        )
                        self.assertNotIn("Готово", (await response.json())["message"])
            finally:
                await m.GUARD.stop()

    async def test_tgrass_and_provider_change(self):
        await self.enter()
        m.SETTINGS.cache["op_provider"] = "tgrass"
        item = dict(link="https://t.me/one", offer_id=78, price=2, subscribed=False)
        initial = dict(status="not_ok", offers=[item])
        wrong = dict(status="ok", offers=[dict(item, offer_id=79, subscribed=True)])
        final = dict(status="ok", offers=[dict(item, subscribed=True)])
        with patch.object(
            m.TGRASS, "get_offers", AsyncMock(side_effect=[initial, wrong, final])
        ) as tg:
            await m.sponsor_flow(self.chat, self.u, False, False)
            m.SETTINGS.cache["op_provider"] = "piarflow"
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
            self.assertFalse(await m.GUARD.eligible(11))
            await self.elapse()
            await m.sponsor_flow(self.chat, self.u, False, True)
            self.assertTrue(await m.GUARD.eligible(11))
            self.assertEqual(tg.await_count, 3)

    async def test_botohub(self):
        await self.enter()
        m.SETTINGS.cache["op_provider"] = "botohub"
        item = dict(url="https://t.me/one", resource_id="-1001", completed=False)
        initial = dict(completed=False, skip=False, tasks=[item])
        partial = dict(completed=True, skip=False, tasks=[item])
        final = dict(completed=True, skip=False, tasks=[dict(item, completed=True)])
        task = dict(
            completed=False,
            skip=False,
            prev_outdated=True,
            prev_success=False,
            tasks=["https://t.me/two"],
        )
        done = dict(
            completed=False,
            skip=False,
            prev_success=True,
            prev_outdated=False,
            tasks=["https://t.me/three"],
        )
        with patch.object(
            m.BOTOHUB_OP,
            "get_tasks",
            AsyncMock(side_effect=[initial, partial, final, task, done]),
        ) as bh:
            for n in range(5):
                await self.elapse()
                await m.sponsor_flow(self.chat, self.u, n >= 3, n not in (0, 3))
                self.assertEqual(await m.GUARD.eligible(11), n >= 2)
                self.assertEqual(bh.call_args.kwargs["extended"], n < 3)
                self.assertEqual((await m.get_boost_remaining(11)) > 0, n == 4)

    async def test_fallback_fake(self):
        await self.enter()
        m.SETTINGS.cache.update(op_provider="botohub", op_fallback_provider="piarflow")
        with (
            patch.object(
                m.BOTOHUB_OP,
                "get_tasks",
                AsyncMock(return_value={"fake": True, "tasks": []}),
            ),
            patch.object(m.PIARFLOW, "get_sponsors", AsyncMock()) as pf,
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
            pf.assert_not_called()
            self.assertFalse(await m.GUARD.eligible(11, paid=False))
            await m.GUARD.record(11, "other", "RU", ["mark"], "ip", "fp")
            self.assertEqual((await m.GUARD.state(11))["until_ts"], 0)

    async def test_fallback_empty(self):
        await self.enter()
        m.SETTINGS.cache.update(op_provider="tgrass", op_fallback_provider="piarflow")
        with (
            patch.object(
                m.TGRASS, "get_offers", AsyncMock(return_value={"status": "no_offers"})
            ),
            patch.object(
                m.PIARFLOW, "get_sponsors", AsyncMock(return_value=self.offer)
            ),
        ):
            await m.sponsor_flow(self.chat, self.u, False, False)
            self.assertIsNotNone(
                await m.get_latest_op_session(11, "piarflow", "v4_access")
            )
            self.assertFalse(await m.GUARD.eligible(11))

    async def test_no_bypass(self):
        for p in ("botohub", "tgrass", "piarflow"):
            m.SETTINGS.cache["op_provider"] = p
            with patch.object(m, "request_tasks", AsyncMock()) as req:
                await m.sponsor_flow(self.chat, self.u, False, False)
                await m.sponsor_flow(self.chat, self.u, True, False)
                req.assert_not_called()

    async def test_expired_and_denied(self):
        session = await self.prepare()
        for d in [
            dict(self.result, fake=True),
            dict(self.result, paid=False),
            dict(self.result, skip=True),
            dict(self.result, blocked=True),
        ]:
            self.assertFalse(await m.grant(session, d))
        async with await m.DB.connect() as c:
            await c.execute("UPDATE op_sessions SET created_at=created_at-2000")
            await c.commit()
        self.assertFalse(await m.grant(session, self.result))

    async def test_migration(self):
        session = await self.prepare()
        async with await m.DB.connect() as c:
            await c.execute(
                "UPDATE op_sessions SET status='review',response_json=?",
                (json.dumps(dict(offer=self.offer, check=self.result)),),
            )
            await c.execute(
                "INSERT INTO receipts VALUES(?,?,?)",
                (11, session["links"][0], session["id"]),
            )
            await c.commit()
        await m.migrate_reviews()
        self.assertFalse(await m.GUARD.eligible(11))
        self.assertTrue(await m.grant(session, self.result))

    async def test_puzzle(self):
        await m.GUARD.remember(11, None)
        params = (11, "signed", "RU", ["device"], "ip", "fingerprint")
        with patch.object(m.af, "puzzle", return_value=("12345", "image")):
            step = await m.GUARD.record(
                *params,
                request={"behavior": {"auto": True, "touch": True, "elapsed": 499}},
            )
            self.assertEqual(step["rounds"], 2)
            nonce = step["nonce"]
            answer = dict(nonce=nonce, answer="12345")
            self.assertIn(
                "истекла", await m.GUARD.record(*params[:-1], "changed", request=answer)
            )
            second = await m.GUARD.record(*params, request=answer)
            self.assertEqual(second["rounds"], 1)
            self.assertIn("истекла", await m.GUARD.record(*params, request=answer))
            self.assertIn(
                "Готово",
                await m.GUARD.record(
                    *params, request=dict(nonce=second["nonce"], answer="12345")
                ),
            )

    async def test_wrong_code(self):
        await m.GUARD.remember(11, None)
        params = (11, "signed", "RU", ["device"], "ip", "fp")
        step = await m.GUARD.record(*params, request={})
        self.assertTrue(step["image"].startswith("data:image/png"))
        self.assertEqual(step["rounds"], 1)
        self.assertIn(
            "Неверный",
            await m.GUARD.record(
                *params, request=dict(nonce=step["nonce"], answer="11111")
            ),
        )
        self.assertIn("заново", await m.GUARD.record(*params, request={}))
        self.assertEqual((await m.GUARD.state(11))["until_ts"], 0)

    async def test_lists(self):
        self.assertTrue(await m.grant(await self.prepare(), self.result))
        await m.af.change(m.DB, 100, "deny", 11)
        self.assertFalse(await m.GUARD.eligible(11, paid=False))
        self.assertFalse((await m.withdrawal_geo_policy_check(11))[0])
        self.assertIn("Чёрный", await m.af.stats(m.DB, "lists"))
        await m.af.change(m.DB, 100, "reset", 11)
        self.assertFalse(await m.GUARD.eligible(11))
        await m.af.change(m.DB, 100, "allow", 11)
        self.assertIn(
            "регион", await m.GUARD.record(11, "other", "EG", ["dev"], "ip", "fp")
        )
        await m.block_flag(11)
        self.assertIn(
            "не пройдена", await m.GUARD.record(11, "new", "RU", ["dev"], "ip", "fp")
        )
        self.assertIn("партнёр", (await m.af_card(11))[0])

    async def test_linked(self):
        await self.enter()
        await m.GUARD.remember(12, 11)
        await m.GUARD.record(12, "sig2", "RU", ["mark"], "ip", "fp", request={})
        self.assertIn("12 ↔ 11", await m.af.stats(m.DB, "links"))
        self.assertIn("метка устройства", await m.af.stats(m.DB, "events"))
        await m.af.change(m.DB, 100, "strict", 0)
        self.assertIn("Строгий", await m.antifraud_text())
