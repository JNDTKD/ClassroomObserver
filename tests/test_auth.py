import shutil
import time
import unittest
import uuid
from pathlib import Path

from app.auth import AuthManager, AUTO_LOGIN_SECONDS, SESSION_SECONDS, PAIRING_TTL_SECONDS


class AuthManagerTests(unittest.TestCase):
    def setUp(self):
        # Keep the test database inside the workspace (avoid the restricted
        # TEMP directory used by the DSH sandbox).
        self._dir = Path(__file__).resolve().parent / "_data" / ("auth_" + uuid.uuid4().hex)
        self._dir.mkdir(parents=True, exist_ok=True)
        self.path = self._dir / "auth.db"
        self.auth = AuthManager(self.path)

    def tearDown(self):
        shutil.rmtree(self._dir, ignore_errors=True)

    def test_setup_password_hash_sessions_ip_binding_and_lockout(self):
        self.assertTrue(self.auth.setup_required())
        with self.assertRaises(ValueError):
            self.auth.setup_admin("张老师", "short", True, "192.168.1.9")
        with self.assertRaises(ValueError):
            self.auth.setup_admin("", "Secure-pass-1", True, "192.168.1.9")

        sess = self.auth.setup_admin("张老师", "Secure-pass-1", True, "::ffff:192.168.1.9")
        self.assertEqual(sess["role"], "admin")
        self.assertTrue(sess["auto_login"])
        self.assertTrue(sess["first_login_notice"])
        self.assertGreaterEqual(sess["max_age"], AUTO_LOGIN_SECONDS)
        self.assertEqual(sess["ip"], "192.168.1.9")
        self.assertFalse(self.auth.setup_required())
        # No plaintext password in the on-disk database.
        raw = self.path.read_bytes()
        self.assertNotIn(b"Secure-pass-1", raw)
        self.assertNotIn(sess["token"].encode(), raw)

        with self.assertRaises(RuntimeError):
            self.auth.setup_admin("x", "Secure-pass-1", False, "192.168.1.9")

        # Session usable only from the same IP.
        got = self.auth.get_session(sess["token"], "192.168.1.9")
        self.assertIsNotNone(got)
        self.assertEqual(got["role"], "admin")
        self.assertIsNone(self.auth.get_session(sess["token"], "10.0.0.7"))
        self.assertIsNone(self.auth.get_session("not-a-token", "192.168.1.9"))

        # Acknowledge the first-login reminder.
        self.assertTrue(self.auth.ack_notice(sess["token"], "192.168.1.9"))
        got = self.auth.get_session(sess["token"], "192.168.1.9")
        self.assertFalse(got["first_login_notice"])

        # Non-persistent login: shorter expiry, no Max-Age.
        sess2 = self.auth.login("张老师", "Secure-pass-1", False, "192.168.1.9")
        self.assertFalse(sess2["auto_login"])
        self.assertEqual(sess2["max_age"], 0)
        self.assertLessEqual(sess2["expires_at"] - time.time(), SESSION_SECONDS + 5)
        self.assertFalse(sess2["first_login_notice"])

        # Logout invalidates the session.
        self.auth.logout(sess["token"])
        self.assertIsNone(self.auth.get_session(sess["token"], "192.168.1.9"))
        self.assertIsNotNone(self.auth.get_session(sess2["token"], "192.168.1.9"))

        # Wrong credentials are rejected and repeated failures lock the IP.
        with self.assertRaises(PermissionError):
            self.auth.login("张老师", "wrong-password", False, "192.168.1.9")
        with self.assertRaises(PermissionError):
            self.auth.login("别人", "Secure-pass-1", False, "192.168.1.9")
        for _ in range(3):
            try:
                self.auth.login("张老师", "wrong-password", False, "192.168.1.9")
            except PermissionError:
                pass
        with self.assertRaises(PermissionError) as ctx:
            self.auth.login("张老师", "Secure-pass-1", False, "192.168.1.9")
        self.assertIn("次数过多", str(ctx.exception))

    def test_invite_create_use_revoke_and_teacher_role(self):
        self.auth.setup_admin("管理员", "Secure-pass-1", False, "192.168.1.9")
        with self.assertRaises(ValueError):
            self.auth.create_invite("x" * 41, 7)
        inv = self.auth.create_invite("李老师", 7)
        self.assertRegex(inv["code"], r"^[A-Z2-9]{4}-[A-Z2-9]{4}$")
        self.assertEqual(inv["label"], "李老师")
        self.assertFalse(inv["revoked"])
        self.assertEqual(len(self.auth.list_invites()), 1)

        first = self.auth.invite_login(inv["code"].replace("-", "").lower(), "李老师", True, "192.168.1.20")
        self.assertEqual(first["role"], "teacher")
        self.assertEqual(first["name"], "李老师")
        self.assertTrue(first["first_login_notice"])
        self.assertEqual(first["max_age"], AUTO_LOGIN_SECONDS)
        second = self.auth.invite_login(inv["code"], "", False, "192.168.1.20")
        self.assertEqual(second["name"], "受邀教师")
        self.assertFalse(second["first_login_notice"])
        self.assertEqual(self.auth.list_invites()[0]["used_count"], 2)

        # Acknowledge only clears this teacher session's notice.
        self.assertTrue(self.auth.ack_notice(first["token"], "192.168.1.20"))
        self.assertFalse(self.auth.get_session(first["token"], "192.168.1.20")["first_login_notice"])
        self.assertFalse(self.auth.get_session(second["token"], "192.168.1.20")["first_login_notice"])
        self.assertIsNone(self.auth.get_session(first["token"], "192.168.1.21"))

        with self.assertRaises(PermissionError):
            self.auth.invite_login("XXXX-XXXX", "x", False, "192.168.1.20")
        self.assertTrue(self.auth.revoke_invite(inv["id"]))
        with self.assertRaises(PermissionError):
            self.auth.invite_login(inv["code"], "x", False, "192.168.1.20")
        # Reusing the old code is impossible; expired invites are also rejected.
        inv2 = self.auth.create_invite("过期测试", 1)
        with self.auth._db() as con:  # direct DB tweak for expiry test
            con.execute("UPDATE invites SET expires_at=? WHERE id=?", (time.time() - 5, inv2["id"]))
            con.commit()
        with self.assertRaises(PermissionError):
            self.auth.invite_login(inv2["code"], "x", False, "192.168.1.20")

    def test_pairing_code_once_short_lived_and_teacher_role(self):
        self.auth.setup_admin("管理员", "Secure-pass-1", False, "192.168.1.9")
        with self.assertRaises(ValueError):
            self.auth.create_pair_code("x" * 41)
        pair = self.auth.create_pair_code("手机配对", 30)  # clamped to 60s minimum
        self.assertRegex(pair["code"], r"^[A-Z2-9]{4}-[A-Z2-9]{4}$")
        self.assertEqual(pair["ttl_seconds"], 60)
        self.assertLessEqual(pair["expires_at"] - time.time(), 61)

        session = self.auth.pair_login(pair["code"].replace("-", "").lower(), "安卓教师", True, "192.168.1.20")
        self.assertEqual(session["role"], "teacher")
        self.assertEqual(session["name"], "安卓教师")
        self.assertTrue(session["first_login_notice"])
        self.assertTrue(session["auto_login"])
        self.assertEqual(session["max_age"], AUTO_LOGIN_SECONDS)
        self.assertIsNotNone(self.auth.get_session(session["token"], "192.168.1.20"))
        self.assertIsNone(self.auth.get_session(session["token"], "192.168.1.21"))

        # One-time: a second exchange is rejected, even from the same IP.
        with self.assertRaises(PermissionError):
            self.auth.pair_login(pair["code"], "再试一次", True, "192.168.1.20")
        with self.assertRaises(PermissionError):
            self.auth.pair_login("XXXX-XXXX", "x", True, "192.168.1.20")

        # Generating a new QR invalidates an older unused code.
        old = self.auth.create_pair_code("旧码", 300)
        new = self.auth.create_pair_code("新码", PAIRING_TTL_SECONDS)
        with self.assertRaises(PermissionError):
            self.auth.pair_login(old["code"], "旧手机", True, "192.168.1.20")
        again = self.auth.pair_login(new["code"], "新手机", True, "192.168.1.20")
        self.assertEqual(again["role"], "teacher")

        expired = self.auth.create_pair_code("过期", 60)
        with self.auth._db() as con:
            con.execute("UPDATE pair_codes SET expires_at=? WHERE code=?", (time.time() - 5, expired["code"]))
            con.commit()
        with self.assertRaises(PermissionError):
            self.auth.pair_login(expired["code"], "太晚了", True, "192.168.1.20")
        self.assertIsNotNone(self.auth.login("管理员", "Secure-pass-1", False, "192.168.1.9"))


if __name__ == "__main__":
    unittest.main()
