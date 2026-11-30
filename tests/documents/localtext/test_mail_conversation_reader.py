"""Mail conversations (.mailtext): a file written by ConversationFile.render reads to its reading text
through the registry; anything else with that extension is unreadable with the file name in front; a
real mail file (.eml) stays unsupported. Invented mails."""
from documents.mailtext.conversation_samples import CONVERSATIONS
from finanzanalyse.documents.filetypes.file_category import FileCategory
from finanzanalyse.documents.filetypes.file_types import FileTypes
from finanzanalyse.documents.localtext.local_text_readers import LocalTextReaders
from finanzanalyse.documents.localtext.mail_conversation_reader import MailConversationReader
from finanzanalyse.documents.mailtext.conversation_file import ConversationFile
from finanzanalyse.documents.mailtext.conversation_text import ConversationText
from finanzanalyse.documents.transcription.errors import UnreadableDocumentError, UnsupportedDocumentError
from support.scratch_dirs import TempDirTestCase


class MailConversationReaderTest(TempDirTestCase):
    def test_rendered_file_reads_to_the_reading_text(self):
        mails = CONVERSATIONS["top_posted"]()
        path = self.tmp / "Schriftwechsel Angebot.mailtext"
        path.write_bytes(ConversationFile.render(mails))
        self.assertTrue(LocalTextReaders.reads(path))
        self.assertIsInstance(LocalTextReaders.reader_for(path), MailConversationReader)
        result = LocalTextReaders.read(path)
        self.assertEqual(result, ConversationText(mails).extracted())
        self.assertTrue(result.text.startswith("## Mail 1 von 4 - 03.11.2025 09:30\n"))
        self.assertEqual((result.table_heads, result.parts), ((), None))

    def test_garbage_is_unreadable_with_the_file_name(self):
        for data in (b"\x00\x01PK garbage", "Mail-Schriftwechsel, Format 1\nMails: 1\n".encode(), b""):
            with self.subTest(data=data[:10]):
                path = self.tmp / "kaputt.mailtext"
                path.write_bytes(data)
                with self.assertRaises(UnreadableDocumentError) as cm:
                    LocalTextReaders.read(path)
                self.assertTrue(str(cm.exception).startswith("kaputt.mailtext: "), str(cm.exception))

    def test_file_type_row_and_eml_stays_unsupported(self):
        row = FileTypes.of("x.MAILTEXT")
        self.assertEqual((row.category, row.label, row.reader), (FileCategory.LOCAL_TEXT, "Mail-Schriftwechsel", "mailtext"))
        self.assertEqual(FileTypes.of("brief.eml").category, FileCategory.UNSUPPORTED)
        path = self.tmp / "brief.eml"
        path.write_bytes(ConversationFile.render(CONVERSATIONS["single"]()))
        with self.assertRaises(UnsupportedDocumentError):
            LocalTextReaders.read(path)
