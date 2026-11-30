-- documents (range 0200-0299): what did NOT get into the archive (documents.notfiled).
-- Neither table is an index table: 'reindex' leaves both alone, and neither has a FK to document
-- (reindex clears document).

-- what was paid for a file that is not in the archive: any failure after an API call that carried
-- usage (refused, cut off at the output limit, unreadable answer, pages missing, a budget stop
-- between calls, a stop between calls because the run was aborted, a store failure after a good answer). The intake does not send that content again
-- unless asked (--nochmal); a cut-off file is tried again once [dokumente] max_output_tokens is above
-- max_tokens. Rows are money already spent: never deleted automatically (ArchiveCost adds them).
CREATE TABLE document_paid_failure (
    sha256        TEXT PRIMARY KEY CHECK (length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    reason        TEXT NOT NULL CHECK (reason IN ('abgeschnitten', 'abgelehnt', 'antwort_unlesbar',
                                                  'unvollstaendig', 'ablage', 'budget', 'abbruch',
                                                  'sonstiges')),
    reason_text   TEXT NOT NULL,
    max_tokens    INTEGER NOT NULL CHECK (typeof(max_tokens) = 'integer' AND max_tokens > 0),
    calls         INTEGER NOT NULL CHECK (typeof(calls) = 'integer' AND calls >= 1),
    cost_usd      TEXT,                                      -- decimal text, sum; NULL = nothing priced
    first_failed  TEXT NOT NULL CHECK (date(first_failed) IS first_failed),
    last_failed   TEXT NOT NULL CHECK (date(last_failed) IS last_failed)
);

-- the remembered cut-off calls of 0201 become paid failures of reason 'abgeschnitten'
INSERT INTO document_paid_failure (sha256, reason, reason_text, max_tokens, calls, cost_usd, first_failed,
                                   last_failed)
SELECT sha256, 'abgeschnitten',
       'Antwort an der Grenze von ' || max_tokens || ' Ausgabe-Tokens abgeschnitten (' || output_tokens
       || ' Ausgabe-Tokens)',
       max_tokens, 1, cost_usd, failed_at, failed_at
FROM document_truncated_call;

DROP TABLE document_truncated_call;

-- one row per source place a run looked at and did not archive (a file, a mail attachment, a
-- left-out folder): kind 'gescheitert' or 'ausgelassen', reason a code of NotFiledReason. Provenance
-- columns as in document_origin. tries: real runs that saw it unarchived (previews do not count).
CREATE TABLE document_not_filed (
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
    origin_kind  TEXT NOT NULL CHECK (origin_kind IN ('mail', 'datei', 'eingang')),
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
CREATE INDEX ix_document_not_filed_sha ON document_not_filed (sha256) WHERE sha256 <> '';
CREATE INDEX ix_document_not_filed_reason ON document_not_filed (kind, reason);

-- the measured cost of a document's transcription (sidecar [transkription] kosten_usd: every API call
-- of it - several for a long PDF in page ranges - at its model and cache price), decimal text in USD.
-- NULL: local, no price known, or a sidecar written before the field existed - ArchiveCost then
-- estimates from input_tokens/output_tokens. An index column like the others (reindex refills it).
ALTER TABLE document ADD COLUMN transcription_cost_usd TEXT
    CHECK (transcription_cost_usd IS NULL OR transcription_cost_usd GLOB '[0-9]*');
