-- 0201 (documents): where an archived file was found, the fingerprint of its local text layer and
-- the version link (docs/data_model.md, "Dokumentenarchiv"). Index tables like those of 0200: the
-- sidecars ([[herkunft]], textabdruck, fassung_von, nicht_fassung_von) are the truth, these rows are
-- cleared and filled again by 'finanz dokumente reindex'.

ALTER TABLE document ADD COLUMN text_fingerprint TEXT NOT NULL DEFAULT ''     -- textabdruck, '' = none
    CHECK (text_fingerprint = '' OR (length(text_fingerprint) = 64 AND text_fingerprint NOT GLOB '*[^0-9a-f]*'));
ALTER TABLE document ADD COLUMN version_of TEXT NOT NULL DEFAULT ''           -- fassung_von as the sidecar says
    CHECK (version_of = '' OR (length(version_of) = 64 AND version_of NOT GLOB '*[^0-9a-f]*'));
CREATE INDEX ix_document_text_fingerprint ON document (text_fingerprint) WHERE text_fingerprint <> '';
CREATE INDEX ix_document_version_of ON document (version_of) WHERE version_of <> '';

-- one row per [[herkunft]] entry, in sidecar order; the columns of the other kinds stay '' / NULL
CREATE TABLE document_origin (
    sha256       TEXT NOT NULL REFERENCES document (sha256) ON DELETE CASCADE,
    position     INTEGER NOT NULL CHECK (position >= 1),
    kind         TEXT NOT NULL CHECK (kind IN ('mail', 'datei', 'eingang')),
    mail_date    TEXT CHECK (mail_date IS NULL OR date(mail_date) IS mail_date),
    sender       TEXT NOT NULL DEFAULT '',
    subject      TEXT NOT NULL DEFAULT '',
    attachment   TEXT NOT NULL DEFAULT '',
    message_key  TEXT NOT NULL DEFAULT '',                   -- Message-ID without <> = mail index message_key
    mail_id      INTEGER CHECK (mail_id IS NULL OR (typeof(mail_id) = 'integer' AND mail_id >= 0)),
    path         TEXT NOT NULL DEFAULT '',                   -- datei: path as given; eingang: name in the inbox
    modified_at  TEXT CHECK (modified_at IS NULL OR strftime('%Y-%m-%dT%H:%M:%S', modified_at) IS modified_at),
    PRIMARY KEY (sha256, position)
);
CREATE INDEX ix_document_origin_message ON document_origin (message_key) WHERE message_key <> '';

-- nicht_fassung_von: Gunnar decided these two are not the same paper (no FK on other_sha256: that
-- document may be gone)
CREATE TABLE document_distinct (
    sha256        TEXT NOT NULL REFERENCES document (sha256) ON DELETE CASCADE,
    other_sha256  TEXT NOT NULL CHECK (length(other_sha256) = 64 AND other_sha256 NOT GLOB '*[^0-9a-f]*'
                                       AND other_sha256 <> sha256),
    PRIMARY KEY (sha256, other_sha256)
);

-- a paid API call whose answer hit the output limit (stop_reason max_tokens) and was thrown away: the
-- intake does not send the same content again while [dokumente] max_output_tokens is not higher than
-- max_tokens here (documents.intake.TruncatedCalls). Not an index table: 'reindex' leaves it alone.
CREATE TABLE document_truncated_call (
    sha256         TEXT PRIMARY KEY CHECK (length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    max_tokens     INTEGER NOT NULL CHECK (max_tokens > 0),
    output_tokens  INTEGER NOT NULL CHECK (output_tokens >= 0),
    cost_usd       TEXT,                                     -- decimal text, NULL = model without price
    failed_at      TEXT NOT NULL CHECK (date(failed_at) IS failed_at)
);
