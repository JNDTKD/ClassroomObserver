import unittest

from app.pairing import build_pairing_payload, qr_svg


class PairingQrTests(unittest.TestCase):
    def test_payload_is_compact_uri(self):
        payload = build_pairing_payload("192.168.1.20", 8765, "ABCD-EFGH")
        self.assertEqual(
            payload,
            "classroom-observer://pair?host=192.168.1.20&port=8765&code=ABCD-EFGH&v=1",
        )
        self.assertNotIn("admin", payload.lower())
        self.assertNotIn("password", payload.lower())

    def test_svg_contains_qr_modules_white_quiet_zone(self):
        svg = qr_svg("classroom-observer://pair?host=192.168.1.20&port=8765&code=ABCD-EFGH&v=1")
        self.assertTrue(svg.startswith("<svg "), svg[:30])
        self.assertIn('viewBox="0 0 45 45"', svg)
        self.assertIn('<rect width="45" height="45" fill="#ffffff"/>', svg)
        self.assertIn('<path d="', svg)
        self.assertIn('aria-label="手机配对二维码"', svg)
        self.assertNotIn("<script", svg)
        self.assertEqual(svg.count("<svg"), 1)


if __name__ == "__main__":
    unittest.main()
