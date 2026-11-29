"""VersionListing: what 'dubletten liste' shows, from the repository alone (the CLI listing delegates to
it, same result); groups() loads only papers with versions; the matcher's progress and its cancel.
Invented data only."""
import datetime as dt
from unittest import mock

from documents.versions.versions_case import VersionsCase, invoice
from finanzanalyse.documents.archive.archive_repository import ArchiveRepository
from finanzanalyse.documents.versions.version_listing import VersionListing
from finanzanalyse.documents.versions.version_matcher import VersionMatcher


class Cancelled(Exception):
    pass


class VersionListingTest(VersionsCase):
    def setUp(self):
        super().setUp()
        self.digital, self.scan = self.digital_and_scan()
        # a linked group and a link that points nowhere
        self.main = self.store_invoice(b"%PDF main", "R-2026-0901", dt.date(2026, 9, 1),
                                       invoice("R-2026-0901", "01.09.2026", "01.08.2026 - 31.08.2026"), name="m.pdf")
        self.version = self.store_invoice(b"%PDF version", "R-2026-0901", dt.date(2026, 9, 1),
                                          invoice("R-2026-0901", "01.09.2026", "01.08.2026 - 31.08.2026"),
                                          name="v.pdf", fassung_von=self.main.sha256)
        self.store_invoice(b"%PDF lost", "R-2026-0801", dt.date(2026, 8, 1),
                           invoice("R-2026-0801", "01.08.2026", "01.07.2026 - 31.07.2026"), name="l.pdf",
                           fassung_von="e" * 64)
        self.linker_listing = self.linker().listing()      # refreshes the index

    def test_same_as_the_cli_listing(self):
        listing = VersionListing(self.repo)
        self.assertEqual(listing.report().to_dict(), self.linker_listing.to_dict())
        self.assertEqual([(m.sha256, [v.sha256 for v in vs]) for m, vs in listing.groups()],
                         [(self.main.sha256, [self.version.sha256])])
        self.assertEqual([p for p, _, _ in listing.invalid()], [d for d, _, _ in self.linker_listing.invalid])
        self.assertTrue(self.linker_listing.pending, "the digital/scan pair is certain and not linked yet")

    def test_groups_are_cheap(self):
        with mock.patch.object(ArchiveRepository, "all", autospec=True) as every, \
                mock.patch.object(ArchiveRepository, "papers", autospec=True) as papers, \
                mock.patch.object(ArchiveRepository, "transcripts", autospec=True) as transcripts:
            VersionListing(self.repo).groups()
            VersionListing(self.repo).invalid()
        every.assert_not_called()
        papers.assert_not_called()
        transcripts.assert_not_called()

    def test_progress_and_cancel(self):
        calls = []
        report = VersionListing(self.repo).report(lambda done, total: calls.append((done, total)))
        self.assertIn((report.pairs_checked, None), calls)
        self.assertEqual(calls[-1], (report.texts_compared, report.texts_compared))
        self.assertTrue(report.texts_compared > 0)

        def cancel(done, total):
            if total is not None:
                raise Cancelled()
        before = sorted((p.name, p.read_bytes()) for p in self.ctx.data_dir.documents.rglob("*.md"))
        with self.assertRaises(Cancelled):
            VersionListing(self.repo).report(cancel)
        self.assertEqual(sorted((p.name, p.read_bytes()) for p in self.ctx.data_dir.documents.rglob("*.md")), before)

    def test_progress_rhythm_of_the_cheap_phase(self):
        calls = []
        with mock.patch.object(VersionMatcher, "PROGRESS_PAIRS", 1), mock.patch.object(VersionMatcher, "PROGRESS_TEXTS", 1):
            report = VersionListing(self.repo).report(lambda done, total: calls.append((done, total)))
        cheap = [done for done, total in calls if total is None]
        self.assertEqual(cheap[:report.pairs_checked], list(range(1, report.pairs_checked + 1)))
        texts = [done for done, total in calls if total is not None]
        self.assertEqual(texts, list(range(0, report.texts_compared + 1)))
