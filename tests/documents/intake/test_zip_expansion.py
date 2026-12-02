"""ZipExpansion: ZIP archives among the sources become member sources in the run's staging - with what
is dangerous (path traversal, zip bombs, passwords, broken archives, nesting) and what could lose a
document (two members of one name, list keys, the provenance in the sidecar). Invented data only."""
import datetime as dt
import io
import os
import struct
import zipfile
from pathlib import Path
from unittest import mock

from documents.archive.archive_case import header_for
from papierkram.core.data_dir import DataDir
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.archive.sidecar import Sidecar
from papierkram.documents.intake.bank_statement_guard import BankStatementGuard
from papierkram.documents.intake.boilerplate_names import BoilerplateNames
from papierkram.documents.intake.intake_source import IntakeSource
from papierkram.documents.intake.source_rules import SourceRules
from papierkram.documents.intake.zip_expansion import ZipExpansion
from papierkram.documents.intake.zip_limits import ZipLimits
from papierkram.documents.intake.zip_staging import ZipStaging
from papierkram.documents.notfiled.not_filed_key import NotFiledKey
from support.scratch_dirs import TempDirTestCase

PDF = b"%PDF-1.4 erfundene Rechnung\n"
MAIL = Provenance.mail(datum=dt.date(2026, 11, 3), absender="Beispiel Shop <shop@beispiel.example>",
                       betreff="Ihre Unterlagen", anhang="Unterlagen.zip", message_id="abc@beispiel.example")


def zip_bytes(members, method=zipfile.ZIP_STORED) -> bytes:
    """members: (name, data) pairs; names are written into the archive as given (also '\\' and '..')"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", method) as archive:
        for name, data in members:
            info = zipfile.ZipInfo("x")
            info.filename = name                       # ZipInfo() would turn '\\' into '/' on Windows
            info.compress_type = method
            archive.writestr(info, data)
    return buffer.getvalue()


def encrypted(data: bytes, name: str) -> bytes:
    """the archive with the encryption flag set on one member (zipfile writes no encrypted archives):
    in its local header (flags at +6) and its central directory record (flags at +8)"""
    data = bytearray(data)
    for signature, name_length, name_at, flags in ((b"PK", 26, 30, 6), (b"PK", 28, 46, 8)):
        at = data.find(signature)
        while at >= 0:
            length = struct.unpack_from("<H", data, at + name_length)[0]
            if data[at + name_at:at + name_at + length] == name.encode():
                struct.pack_into("<H", data, at + flags, struct.unpack_from("<H", data, at + flags)[0] | 0x1)
            at = data.find(signature, at + 4)
    return bytes(data)


class ZipCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.data = DataDir(self.tmp / "daten")
        self.data.root.mkdir()
        self.folder = self.tmp / "quelle"
        self.folder.mkdir()
        self.staging = ZipStaging(self.data)
        self.staging.__enter__()
        self.addCleanup(self.staging.__exit__, None, None, None)
        self.rules = SourceRules(excluded_folders=("privat",), bank_folders=("bankunterlagen",))

    def file_source(self, name: str, data: bytes, **kw) -> IntakeSource:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return IntakeSource(path, IntakeSource.FILE, provenance=Provenance.file(path), **kw)

    def zone_source(self, name: str, data: bytes) -> IntakeSource:
        zone = self.data.documents_inbox
        zone.mkdir(parents=True, exist_ok=True)
        path = zone / name
        path.write_bytes(data)
        return IntakeSource(path, IntakeSource.DROP_ZONE, remove_after=True, provenance=Provenance.inbox(path))

    def expand(self, *sources, boilerplate=None, staging=None):
        expansion = ZipExpansion(staging or self.staging, self.rules, path_check=BankStatementGuard(self.rules))
        return expansion.expand(list(sources), boilerplate)

    def staged_files(self) -> set[Path]:
        return {p for p in self.staging.path.rglob("*") if p.is_file()}

    def all_files(self) -> set[Path]:
        return {p for p in self.tmp.rglob("*") if p.is_file()}


class NormalArchiveTest(ZipCase):
    def test_members_become_sources_and_entries(self):
        inner = zip_bytes([("innen.pdf", PDF + b"innen")])
        data = zip_bytes([("Rechnungen/", b""), ("Rechnungen/r1.pdf", PDF), ("brief.docx", b"PK erfunden"),
                          ("tool.py", b"print(1)"), ("alt.zip", inner), ("__MACOSX/._r1.pdf", b"x"),
                          (".DS_Store", b"x")], zipfile.ZIP_DEFLATED)
        before = self.file_source("vorher.pdf", PDF)
        archive = self.file_source("Paket.zip", data, hints=mock.sentinel.hints)
        result = self.expand(before, archive)

        names = [s.original_name for s in result.sources]
        self.assertEqual(names, ["vorher.pdf", "r1.pdf", "brief.docx", "innen.pdf"])
        r1, docx, nested = result.sources[1:]
        for member in (r1, docx, nested):
            self.assertIn(self.staging.path, member.path.parents)
            self.assertFalse(member.remove_after)
            self.assertIsNone(member.mail_item)
            self.assertIs(member.hints, mock.sentinel.hints)
            self.assertEqual(member.provenance.art, Provenance.FILE)
            self.assertEqual(member.provenance.geaendert, archive.provenance.geaendert)
        self.assertEqual(r1.path.read_bytes(), PDF)
        self.assertEqual(r1.provenance.pfad, f"{archive.provenance.pfad}!/Rechnungen/r1.pdf")
        self.assertEqual(r1.container, "Paket.zip")
        self.assertEqual(nested.container, "Paket.zip!/alt.zip")
        self.assertEqual(nested.provenance.pfad, f"{archive.provenance.pfad}!/alt.zip!/innen.pdf")

        [container] = result.containers
        [entry] = result.not_filed
        self.assertEqual((entry.name, entry.reason.code, entry.file_type), ("tool.py", "keine_unterlage", ".py"))
        self.assertEqual(entry.provenance.pfad, f"{archive.provenance.pfad}!/tool.py")
        self.assertFalse(container.releasable(lambda s: True), "the .py member keeps the archive")
        self.assertEqual(container.unsettled(lambda s: s is not docx), 2)

    def test_drop_zone_and_mail_provenance(self):
        zone = self.zone_source("Scan.zip", zip_bytes([("a/b.pdf", PDF)]))
        mail_path = self.folder / "Unterlagen.zip"
        mail_path.write_bytes(zip_bytes([("b.pdf", PDF)]))
        mail = IntakeSource(mail_path, IntakeSource.MAIL, remove_after=True, provenance=MAIL,
                            mail_item=mock.sentinel.item)
        result = self.expand(zone, mail)
        from_zone, from_mail = result.sources
        self.assertEqual((from_zone.provenance.art, from_zone.provenance.pfad), ("eingang", "Scan.zip!/a/b.pdf"))
        self.assertEqual(from_zone.origin, IntakeSource.DROP_ZONE)
        self.assertEqual(from_mail.provenance.anhang, "Unterlagen.zip!/b.pdf")
        self.assertEqual(from_mail.provenance.message_id, MAIL.message_id)
        self.assertIsNone(from_mail.mail_item)
        self.assertFalse(from_zone.remove_after or from_mail.remove_after)

    def test_boilerplate_only_where_the_source_applies_it(self):
        data = zip_bytes([("AGB.pdf", PDF), ("privat/x.pdf", PDF), ("r.pdf", PDF)])
        names = BoilerplateNames(words=("agb",))
        with_names = self.expand(self.file_source("a.zip", data, boilerplate_applies=True), boilerplate=names)
        self.assertEqual([s.original_name for s in with_names.sources], ["r.pdf"])
        self.assertEqual(sorted(e.reason.code for e in with_names.not_filed), ["beipack", "ordnermuster"])
        self.assertEqual(with_names.containers[0].unsettled(lambda s: True), 1, "Beipack does not keep it, a pattern does")
        without = self.expand(self.file_source("b.zip", data), boilerplate=names)     # a file given by name
        self.assertEqual([s.original_name for s in without.sources], ["AGB.pdf", "r.pdf"])

    def test_archive_below_a_bank_folder_is_refused_unless_local(self):
        data = zip_bytes([("auszug.pdf", PDF)])
        api = self.expand(self.file_source("bankunterlagen/k.zip", data))
        self.assertEqual(api.sources, [])
        self.assertEqual([e.reason.code for e in api.not_filed], ["bankunterlage"])
        self.assertFalse(api.containers[0].releasable(lambda s: True))
        local = self.expand(self.file_source("bankunterlagen/l.zip", data, local=True))
        self.assertTrue(local.sources[0].local)


class BankFolderInsideTest(ZipCase):
    def test_member_below_a_bank_folder_is_an_entry_never_a_source(self):
        data = zip_bytes([("Konten/bankunterlagen/2026-01.pdf", PDF + b"1"), ("rechnung.pdf", PDF + b"2"),
                          ("bankunterlagen/innen.zip", zip_bytes([("x.pdf", PDF + b"3")]))])
        result = self.expand(self.file_source("Unterlagen.zip", data))
        self.assertEqual([s.original_name for s in result.sources], ["rechnung.pdf"])
        self.assertEqual([(e.name, e.reason.code) for e in result.not_filed],
                         [("2026-01.pdf", "bankunterlage"), ("innen.zip", "bankunterlage")])
        self.assertFalse(result.containers[0].releasable(lambda s: True))
        local = self.expand(self.file_source("Lokal.zip", data, local=True))
        self.assertEqual(sorted(s.original_name for s in local.sources), ["2026-01.pdf", "rechnung.pdf", "x.pdf"])

    def test_only_known_junk_is_skipped_silently(self):
        data = zip_bytes([(".Rechnung.pdf", PDF + b"1"), ("__MACOSX/Vertrag.pdf", PDF + b"2"),
                          ("__MACOSX/._Vertrag.pdf", b"fork"), (".DS_Store", b"x"), ("Thumbs.db", b"x")])
        result = self.expand(self.file_source("scan.zip", data))
        self.assertEqual([s.original_name for s in result.sources], [".Rechnung.pdf", "Vertrag.pdf"])
        self.assertEqual(result.not_filed, [])


class HostileNamesTest(ZipCase):
    def test_traversal_names_never_leave_the_staging(self):
        data = zip_bytes([("../../x.pdf", PDF + b"1"), ("C:\\x.pdf", PDF + b"2"), ("/abs/x.pdf", PDF + b"3"),
                          ("a\\..\\..\\y.pdf", PDF + b"4"), ("CON.pdf", PDF + b"5"), ("../..", b"6"),
                          ("b/\x01ctl.pdf", PDF + b"7")])
        archive = self.file_source("boese.zip", data)
        before = self.all_files()
        result = self.expand(archive)
        self.assertEqual(self.all_files() - before, self.staged_files())
        self.assertEqual(len(self.staged_files()), 6)
        self.assertEqual([s.provenance.pfad.split("!/", 1)[1] for s in result.sources],
                         ["x.pdf", "C:/x.pdf", "abs/x.pdf", "a/y.pdf", "CON.pdf", "b/ctl.pdf"])
        self.assertEqual(sorted(s.path.name for s in result.sources),
                         ["_CON.pdf", "ctl.pdf", "x.pdf", "x.pdf", "x.pdf", "y.pdf"])
        self.assertEqual(len({s.not_filed(mock.Mock(), "").source_key for s in result.sources}), 6)
        [unusable] = result.not_filed
        self.assertEqual(unusable.reason.code, "nicht_lesbar")

    def test_executables_are_listed_never_extracted(self):
        """what Windows runs on a double click, also behind a document extension or with trailing dots
        and spaces: 'keine Unterlage (ausführbare Datei)', not a failure, never written to the staging"""
        names = ("Rechnung.pdf.exe", "Mahnung.PDF.scr", "info.js", "hilfe.vbs", "x.hta", "y.wsf", "z.pif",
                 "start.bat", "run.cmd", "p.ps1", "a.lnk", "b.jar", "c.msi", "d.com", "e.vbe", "Zahlung.exe. .")
        data = zip_bytes([(name, b"MZ erfunden") for name in names] + [("rechnung.pdf", PDF)], zipfile.ZIP_DEFLATED)
        result = self.expand(self.file_source("Inkasso.zip", data))
        self.assertEqual([s.original_name for s in result.sources], ["rechnung.pdf"])
        self.assertEqual({p.name for p in self.staged_files()}, {"rechnung.pdf"}, "no executable ever on disk")
        self.assertEqual(len(result.not_filed), len(names))
        for entry in result.not_filed:
            self.assertEqual((entry.reason.code, entry.failed), ("keine_unterlage", False), entry.name)
            self.assertIn("keine Unterlage (ausführbare Datei)", entry.reason_text)

    def test_a_zip_of_executables_only_is_no_paperwork(self):
        data = zip_bytes([("Rechnung.pdf.exe", b"MZ erfunden"), ("Rechnung.js", b"erfunden")])
        result = self.expand(self.file_source("Rechnung.zip", data))
        [container] = result.containers
        self.assertIsNone(container.refusal)
        self.assertEqual(result.sources, [])
        self.assertEqual(self.staged_files(), set())
        self.assertFalse(any(e.failed for e in result.not_filed))


class RefusedArchiveTest(ZipCase):
    def assert_refused(self, result, code: str) -> None:
        self.assertEqual(result.sources, [])
        [container] = result.containers
        self.assertEqual([e.reason.code for e in container.entries], [code])
        self.assertEqual(container.refusal.name, container.source.path.name)
        self.assertEqual(self.staged_files(), set())
        self.assertFalse(container.releasable(lambda s: True))

    def test_too_many_members(self):
        with mock.patch.object(ZipLimits, "MAX_MEMBERS", 3):
            result = self.expand(self.file_source("viele.zip", zip_bytes([(f"{i}.pdf", PDF) for i in range(4)])))
        self.assert_refused(result, "zu_gross")
        self.assertIn("mehr als 3 Einträgen", result.not_filed[0].reason_text)

    def test_member_count_holds_for_the_whole_tree(self):
        inner = zip_bytes([("a.pdf", PDF), ("b.pdf", PDF + b"b")])
        data = zip_bytes([("eins.zip", inner), ("zwei.zip", inner)])
        with mock.patch.object(ZipLimits, "MAX_MEMBERS", 4):
            result = self.expand(self.file_source("baum.zip", data))
        self.assert_refused(result, "zu_gross")

    def test_member_over_the_limit_is_found_while_streaming(self):
        data = zip_bytes([("klein.pdf", PDF), ("gross.pdf", PDF + b"0" * 5000)], zipfile.ZIP_DEFLATED)
        with mock.patch.object(ZipLimits, "MAX_MEMBER_BYTES", 1000):
            result = self.expand(self.file_source("gross.zip", data))
        self.assert_refused(result, "zu_gross")        # klein.pdf was written first and is gone again

    def test_header_that_claims_a_small_size_is_not_trusted(self):
        data = bytearray(zip_bytes([("luege.pdf", PDF + b"0" * 5000)], zipfile.ZIP_DEFLATED))
        for signature, offset in ((b"PK\x03\x04", 22), (b"PK\x01\x02", 24)):     # uncompressed size fields
            at = data.find(signature) + offset
            data[at:at + 4] = struct.pack("<I", 10)
        result = self.expand(self.file_source("luege.zip", bytes(data)))
        self.assert_refused(result, "nicht_lesbar")    # zipfile stops at 10 bytes, the CRC fails

    def test_sum_over_the_limit(self):
        members = [(f"{i}.pdf", PDF + os.urandom(1500)) for i in range(3)]
        with mock.patch.object(ZipLimits, "MAX_TOTAL_BYTES", 3000):
            result = self.expand(self.file_source("summe.zip", zip_bytes(members)))
        self.assert_refused(result, "zu_gross")

    def test_compression_ratio(self):
        data = zip_bytes([("bombe.pdf", b"\0" * 200_000)], zipfile.ZIP_DEFLATED)
        with mock.patch.object(ZipLimits, "RATIO_FLOOR", 1000), mock.patch.object(ZipLimits, "CHUNK", 4096):
            result = self.expand(self.file_source("bombe.zip", data))
        self.assert_refused(result, "zu_gross")

    def test_limit_in_a_nested_archive_refuses_the_outer_one(self):
        inner = zip_bytes([("gross.pdf", PDF + b"0" * 5000)])
        data = zip_bytes([("a.pdf", PDF), ("innen.zip", inner)])
        with mock.patch.object(ZipLimits, "MAX_MEMBER_BYTES", 2000):
            result = self.expand(self.file_source("aussen.zip", data))
        self.assert_refused(result, "zu_gross")

    def test_encrypted_member(self):
        data = encrypted(zip_bytes([("offen.pdf", PDF), ("geheim.pdf", PDF)]), "geheim.pdf")
        result = self.expand(self.file_source("geheim.zip", data))
        self.assert_refused(result, "passwort")
        self.assertIn("passwortgeschützt", result.not_filed[0].reason_text)

    def test_broken_archive(self):
        result = self.expand(self.file_source("kaputt.zip", b"PK\x03\x04 kein Archiv"))
        self.assert_refused(result, "nicht_lesbar")


class NestingTest(ZipCase):
    def test_depth_two_is_unpacked_depth_three_is_listed(self):
        third = zip_bytes([("tief.pdf", PDF)])
        second = zip_bytes([("zwei.pdf", PDF), ("drei.zip", third)])
        result = self.expand(self.file_source("eins.zip", zip_bytes([("zwei.zip", second)])))
        self.assertEqual([s.original_name for s in result.sources], ["zwei.pdf"])
        [entry] = result.not_filed
        self.assertEqual((entry.name, entry.reason.code), ("drei.zip", "dateityp"))
        self.assertIn("zu tief verschachtelt", entry.reason_text)
        self.assertTrue(entry.provenance.pfad.endswith("eins.zip!/zwei.zip!/drei.zip"))
        self.assertFalse(result.containers[0].releasable(lambda s: True))

    def test_broken_inner_archive_is_listed_the_rest_is_taken(self):
        result = self.expand(self.file_source("eins.zip", zip_bytes([("kaputt.zip", b"nix"), ("a.pdf", PDF)])))
        self.assertEqual([s.original_name for s in result.sources], ["a.pdf"])
        self.assertEqual([(e.name, e.reason.code) for e in result.not_filed], [("kaputt.zip", "nicht_lesbar")])


class KeysAndProvenanceTest(ZipCase):
    def test_same_base_name_in_two_folders(self):
        data = zip_bytes([("2023/Rechnung.pdf", PDF + b"23"), ("2024/Rechnung.pdf", PDF + b"24")])
        for source in (self.file_source("r.zip", data), self.zone_source("r.zip", data)):
            result = self.expand(source)
            first, second = result.sources
            self.assertNotEqual(first.path, second.path)
            self.assertEqual({first.path.read_bytes(), second.path.read_bytes()}, {PDF + b"23", PDF + b"24"})
            keys = {s.not_filed(mock.Mock(), "").source_key for s in result.sources}
            self.assertEqual(len(keys), 2)
            self.assertNotIn(source.not_filed(mock.Mock(), "").source_key, keys)

    def test_keys_are_the_same_in_a_second_run(self):
        data = zip_bytes([("a/r.pdf", PDF), ("x.py", b"1")])
        mail_path = self.folder / "Unterlagen.zip"
        mail_path.write_bytes(data)
        sources = [self.file_source("r.zip", data), self.zone_source("r.zip", data),
                   IntakeSource(mail_path, IntakeSource.MAIL, provenance=MAIL)]

        def keys(staging):
            result = self.expand(*sources, staging=staging)
            return ([s.not_filed(mock.Mock(), "").source_key for s in result.sources]
                    + [e.source_key for e in result.not_filed])

        first = keys(self.staging)
        with ZipStaging(self.data) as other:
            self.assertNotEqual(other.path, self.staging.path)
            second = keys(other)
        self.assertEqual(first, second)
        self.assertEqual(len(set(first)), 6)
        for key in first:
            self.assertNotIn(str(self.staging.path).casefold(), key.casefold())
        self.assertTrue(first[2].startswith("mail:abc@beispiel.example:Unterlagen.zip!/a/r.pdf"))

    def test_provenance_survives_the_sidecar(self):
        data = zip_bytes([("Ordner/Ä b.pdf", PDF)])
        mail_path = self.folder / "Unterlagen.zip"
        mail_path.write_bytes(data)
        result = self.expand(self.file_source("r.zip", data), self.zone_source("r.zip", data),
                             IntakeSource(mail_path, IntakeSource.MAIL, provenance=MAIL))
        origins = tuple(s.provenance for s in result.sources)
        header = header_for(PDF, herkunft=origins)
        again = Sidecar.parse(Sidecar(header, "Text\n").render())
        self.assertEqual(again.header.herkunft, origins)
        for p in origins:
            self.assertTrue(p.same_place(p))
            self.assertIn("!/Ordner/Ä b.pdf", p.line())
        self.assertFalse(origins[0].same_place(Provenance(Provenance.FILE, pfad=str(self.folder / "r.zip"))))
        self.assertEqual(NotFiledKey.of(origins[0]), NotFiledKey.of(again.header.herkunft[0]))
