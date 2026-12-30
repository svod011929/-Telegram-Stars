import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
import setup_bot as setup


class WizardTest(unittest.TestCase):
    def test_domain(self):
        self.assertEqual(
            setup.domain("https://Verify.Example.org/"), "verify.example.org"
        )
        for value in [
            "127.0.0.1",
            "host",
            "a.org;",
            "host.org/path",
            "$hostname.org",
            "x..com",
            "-x.org",
            "x.org:80",
        ]:
            with self.assertRaises(ValueError):
                setup.domain(value)

    def test_provision(self):
        answers = [
            "verify.example.org",
            "100000001, 100000002",
            "admin@example.org",
            "2",
            "1",
            "1",
            "3",
            "public_key_123",
            "",
        ]
        keys = [
            "123456789:" + "x" * 35,
            "test_tgrass",
            "test_piarflow",
            "test_botohub",
            "test_turnstile",
        ]
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(setup, "CONFIG", Path(d) / "bot.env"),
            patch("builtins.input", side_effect=answers),
            patch("getpass.getpass", side_effect=keys),
            patch(
                "socket.getaddrinfo", return_value=[(0, 0, 0, 0, ("192.0.2.1", 443))]
            ),
            patch.object(
                setup, "telegram", return_value={"username": "DemoBot", "is_bot": True}
            ) as tg,
            redirect_stdout(StringIO()) as out,
        ):
            with patch("sys.argv", ["setup_bot.py", "ask"]):
                setup.main()
                contents = setup.CONFIG.read_text()
                setup.main()
                self.assertEqual(contents, setup.CONFIG.read_text())
                self.assertEqual(os.stat(setup.CONFIG).st_mode & 0o777, 0o600)
            values = dict(line.split("=", 1) for line in contents.splitlines())
            self.assertEqual(values["OP_PROVIDER"], "tgrass")
            self.assertEqual(values["OP_FALLBACK_PROVIDER"], "botohub")
            self.assertEqual(values["ADMIN_IDS"], "100000001,100000002")
            self.assertEqual(len(values["GUARD_KEY"]), 64)
            self.assertEqual(values["BOT_USERNAME"], "DemoBot")
            setup.configure_menu(values)
            self.assertEqual(
                [x.args[1] for x in tg.call_args_list],
                ["getMe", "setChatMenuButton", "setMyCommands"],
            )
            self.assertEqual(
                tg.call_args_list[1].kwargs["menu_button"]["web_app"]["url"],
                "https://verify.example.org/",
            )
            self.assertFalse(any(k in out.getvalue() for k in keys))
