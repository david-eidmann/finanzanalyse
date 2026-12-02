-- 0203 (documents): the chunk label of a document and the provenance of a scan stack (docs/data_model.md,
-- "Dokumentenarchiv"). Index columns like those of 0200/0201: the sidecar keys bereich, bereich_text,
-- bereich_offen and scan_hinweis are the truth, 'papierkram dokumente reindex' refills them. A document
-- indexed before this migration cannot carry these keys (the codec refused them as unknown, such a
-- sidecar was not indexed and is read by the next refresh), so the defaults are its true values.

ALTER TABLE document ADD COLUMN chunk TEXT NOT NULL DEFAULT '';          -- bereich as written, '' = none
ALTER TABLE document ADD COLUMN chunk_text TEXT NOT NULL DEFAULT '';     -- bereich_text
ALTER TABLE document ADD COLUMN chunk_open INTEGER NOT NULL DEFAULT 0    -- bereich_offen
    CHECK (chunk_open IN (0, 1) AND NOT (chunk_open = 1 AND chunk <> ''));
ALTER TABLE document ADD COLUMN scan_note TEXT NOT NULL DEFAULT '';      -- scan_hinweis
CREATE INDEX ix_document_chunk ON document (chunk) WHERE chunk <> '';

-- the provenance kind 'scan' (pages cut out of a raw scanner feed): path = the feed's name in
-- daten/scan/roh/, attachment = its pages in this document ('3-5,7' - the part of the source, as an
-- attachment is the part of a mail), modified_at = when it was scanned. The kind CHECK of both tables
-- holding Provenance.COLUMNS cannot be altered in SQLite: both are rebuilt with every row kept.

CREATE TABLE document_origin_new (
    sha256       TEXT NOT NULL REFERENCES document (sha256) ON DELETE CASCADE,
    position     INTEGER NOT NULL CHECK (position >= 1),
    kind         TEXT NOT NULL CHECK (kind IN ('mail', 'datei', 'eingang', 'scan')),
    mail_date    TEXT CHECK (mail_date IS NULL OR date(mail_date) IS mail_date),
    sender       TEXT NOT NULL DEFAULT '',
    subject      TEXT NOT NULL DEFAULT '',
    attachment   TEXT NOT NULL DEFAULT '',                   -- mail: attachment name; scan: its pages '3-5,7'
    message_key  TEXT NOT NULL DEFAULT '',                   -- Message-ID without <> = mail index message_key
    mail_id      INTEGER CHECK (mail_id IS NULL OR (typeof(mail_id) = 'integer' AND mail_id >= 0)),
    path         TEXT NOT NULL DEFAULT '',                   -- datei: path as given; eingang: name in the inbox;
                                                             -- scan: name of the raw feed
    modified_at  TEXT CHECK (modified_at IS NULL OR strftime('%Y-%m-%dT%H:%M:%S', modified_at) IS modified_at),
    PRIMARY KEY (sha256, position)
);
INSERT INTO document_origin_new (sha256, position, kind, mail_date, sender, subject, attachment, message_key,
                                 mail_id, path, modified_at)
SELECT sha256, position, kind, mail_date, sender, subject, attachment, message_key, mail_id, path, modified_at
FROM document_origin;
DROP TABLE document_origin;
ALTER TABLE document_origin_new RENAME TO document_origin;
CREATE INDEX ix_document_origin_message ON document_origin (message_key) WHERE message_key <> '';

CREATE TABLE document_not_filed_new (
    id           INTEGER PRIMARY KEY,
    source_key   TEXT NOT NULL UNIQUE CHECK (source_key <> ''),
    sha256       TEXT NOT NULL DEFAULT '' CHECK (sha256 = '' OR (length(sha256) = 64
                                                                 AND sha256 NOT GLOB '*[^0-9a-f]*')),
    name         TEXT NOT NULL,
    size_bytes   INTEGER CHECK (size_bytes IS NULL OR (typeof(size_bytes) = 'integer' AND size_bytes >= 0)),
    file_type    TEXT NOT NULL,                              -- '.xlsx', ...; 'ordner' for a left-out folder
    kind         TEXT NOT NULL CHECK (kind IN ('gescheitert', 'ausgelassen')),
    reason       TEXT NOT NULL CHECK (reason <> ''),
    reason_text  TEXT NOT NULL,
    origin_kind  TEXT NOT NULL CHECK (origin_kind IN ('mail', 'datei', 'eingang', 'scan')),
    mail_date    TEXT CHECK (mail_date IS NULL OR date(mail_date) IS mail_date),
    sender       TEXT NOT NULL DEFAULT '',
    subject      TEXT NOT NULL DEFAULT '',
    attachment   TEXT NOT NULL DEFAULT '',
    message_key  TEXT NOT NULL DEFAULT '',
    mail_id      INTEGER CHECK (mail_id IS NULL OR (typeof(mail_id) = 'integer' AND mail_id >= 0)),
    path         TEXT NOT NULL DEFAULT '',
    modified_at  TEXT CHECK (modified_at IS NULL OR strftime('%Y-%m-%dT%H:%M:%S', modified_at) IS modified_at),
    first_seen   TEXT NOT NULL CHECK (date(first_seen) IS first_seen),
    last_seen    TEXT NOT NULL CHECK (date(last_seen) IS last_seen),
    tries        INTEGER NOT NULL DEFAULT 0 CHECK (typeof(tries) = 'integer' AND tries >= 0)
);
INSERT INTO document_not_filed_new (id, source_key, sha256, name, size_bytes, file_type, kind, reason, reason_text,
                                    origin_kind, mail_date, sender, subject, attachment, message_key, mail_id, path,
                                    modified_at, first_seen, last_seen, tries)
SELECT id, source_key, sha256, name, size_bytes, file_type, kind, reason, reason_text, origin_kind, mail_date,
       sender, subject, attachment, message_key, mail_id, path, modified_at, first_seen, last_seen, tries
FROM document_not_filed;
DROP TABLE document_not_filed;
ALTER TABLE document_not_filed_new RENAME TO document_not_filed;
CREATE INDEX ix_document_not_filed_sha ON document_not_filed (sha256) WHERE sha256 <> '';
CREATE INDEX ix_document_not_filed_reason ON document_not_filed (kind, reason);
