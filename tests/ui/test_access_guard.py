"""AccessGuard without a server: Host, token, method - in that order."""
import unittest

from finanzanalyse.ui.access_guard import AccessGuard

TOKEN = "erfundenes-token-0123456789"


class AccessGuardTest(unittest.TestCase):
    def setUp(self):
        self.guard = AccessGuard(TOKEN, "127.0.0.1", 8123, frozenset({"GET"}))

    def check(self, method="GET", hosts=("127.0.0.1:8123",), tokens=(TOKEN,)):
        return self.guard.check(method, list(hosts), list(tokens))

    def test_passes(self):
        self.assertIsNone(self.check())
        self.assertIsNone(self.check(tokens=(TOKEN, TOKEN)))

    def test_host(self):
        for hosts in ([], ["localhost:8123"], ["127.0.0.1"], ["127.0.0.1:8124"], ["127.0.0.1:8123"] * 2,
                      ["127.0.0.1:8123 "]):
            self.assertEqual(self.check(hosts=hosts).status, 403, hosts)

    def test_token(self):
        for tokens in ([], [""], ["falsch"], [TOKEN, "falsch"], [TOKEN + "ä"], ["\udcff"]):
            refusal = self.check(tokens=tokens)
            self.assertEqual(refusal.status, 403, tokens)
            self.assertEqual(refusal.kind, "text")

    def test_method_after_host_and_token(self):
        refusal = self.check(method="POST")
        self.assertEqual(refusal.status, 405)
        self.assertEqual(refusal.headers, (("Allow", "GET"),))
        self.assertEqual(self.check(method="POST", tokens=()).status, 403)
        self.assertEqual(self.check(method="get").status, 405)

    def test_methods_come_from_the_router(self):
        guard = AccessGuard(TOKEN, "127.0.0.1", 8123, frozenset({"GET", "POST"}))
        self.assertIsNone(guard.check("POST", ["127.0.0.1:8123"], [TOKEN]))
        self.assertEqual(guard.check("PUT", ["127.0.0.1:8123"], [TOKEN]).headers, (("Allow", "GET, POST"),))

    def test_empty_token_is_a_bug(self):
        with self.assertRaises(ValueError):
            AccessGuard("", "127.0.0.1", 1, frozenset({"GET"}))


if __name__ == "__main__":
    unittest.main()
