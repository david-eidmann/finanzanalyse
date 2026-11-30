"""Page: the nonce goes into the one script and the one style tag; a page that cannot satisfy the CSP is refused.
The checks on the real page.html run once it exists (it is written separately)."""
import re
import unittest
from importlib import resources

from finanzanalyse.ui.page import Page
from finanzanalyse.ui.ui_error import UiError
from ui.ui_case import STAND_IN_PAGE

NONCE = "AbCdEfGhIjKlMnOpQrStUv"


def real_page() -> str | None:
    path = resources.files("finanzanalyse.ui").joinpath(Page.FILE_NAME)
    return path.read_text(encoding="utf-8") if path.is_file() else None


class PageTest(unittest.TestCase):
    def test_nonce_in_script_and_style(self):
        html = Page(STAND_IN_PAGE).render(NONCE).decode("utf-8")
        self.assertIn(f'<script nonce="{NONCE}">', html)
        self.assertIn(f'<style nonce="{NONCE}">', html)
        self.assertNotIn("<script nonce>", html)

    def test_an_existing_nonce_value_is_replaced(self):
        page = Page('<style nonce="alt">a{}</style><script nonce="__NONCE__">1</script>')
        html = page.render(NONCE).decode("utf-8")
        self.assertEqual(html, f'<style nonce="{NONCE}">a{{}}</style><script nonce="{NONCE}">1</script>')

    def test_page_must_have_exactly_one_of_each(self):
        for html in ("<html></html>", "<script nonce>1</script>", "<style nonce></style>",
                     "<style nonce></style><script nonce>1</script><script nonce>2</script>",
                     "<style></style><script>1</script>"):
            with self.assertRaises(UiError, msg=html):
                Page(html)

    def test_bad_nonce_is_a_bug(self):
        with self.assertRaises(ValueError):
            Page(STAND_IN_PAGE).render('x" onload="alert(1)')

    def test_load_without_the_file_names_it(self):
        if real_page() is not None:
            self.assertIsInstance(Page.load(), Page)
            return
        with self.assertRaisesRegex(UiError, "page.html"):
            Page.load()

    @unittest.skipIf(real_page() is None, "page.html gibt es noch nicht")
    def test_real_page_never_builds_html_from_data(self):
        html = real_page()
        Page(html)
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(",
                          "new Function"):
            self.assertNotIn(forbidden, html)
        self.assertIsNone(re.search(r"<[a-z][^>]*\s(style|on[a-z]+)\s*=", html, re.IGNORECASE),
                          "no inline style= or on...= attributes")
        self.assertIsNone(re.search(r"(src|href)\s*=\s*[\"']?(https?:)?//", html, re.IGNORECASE),
                          "no external resources")

    @unittest.skipIf(real_page() is None, "page.html gibt es noch nicht")
    def test_real_page_offers_other_types_as_download_only(self):
        html = real_page()
        self.assertIn("Das Original wird nicht im Browser angezeigt. Die Abschrift zeigt den Inhalt.", html)
        self.assertIn("Original herunterladen", html)
        original = html[html.index("    original(d, src) {"):]
        original = original[:original.index("\n    },")]
        self.assertLess(original.index("d.anzeigbar === false"), original.index("'iframe'"))
        self.assertLess(original.index("d.anzeigbar === false"), original.index("'img'"))
        self.assertEqual(original.count("'iframe'"), 2, "only pdf and txt are framed")
        for marker in ("Blatt", "Folie"):
            self.assertIn(marker, html)


if __name__ == "__main__":
    unittest.main()
