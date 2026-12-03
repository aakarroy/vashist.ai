"""Schema migrations for conversation history database."""
from __future__ import annotations

import sqlite3


MIGRATION_1_SQL = """
CREATE TABLE conversations (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    archived    INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1))
);

CREATE TABLE messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content         TEXT NOT NULL,
    persona         TEXT,
    pii_masked      INTEGER NOT NULL DEFAULT 0 CHECK (pii_masked IN (0, 1)),
    from_cache      INTEGER NOT NULL DEFAULT 0 CHECK (from_cache IN (0, 1)),
    model           TEXT,
    latency_ms      INTEGER,
    created_at      TEXT NOT NULL
);

CREATE TABLE message_references (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('text', 'image')),
    location    TEXT NOT NULL,
    page        INTEGER
);

CREATE INDEX idx_conversations_updated ON conversations(archived, updated_at DESC);
CREATE INDEX idx_messages_conversation ON messages(conversation_id, id);
CREATE INDEX idx_refs_message ON message_references(message_id);

CREATE VIRTUAL TABLE messages_fts USING fts5(
    content, content='messages', content_rowid='id'
);

CREATE TRIGGER messages_ai AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
END;

CREATE TRIGGER messages_ad AFTER DELETE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, content)
    VALUES ('delete', old.id, old.content);
END;

CREATE TRIGGER messages_au AFTER UPDATE OF content ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, content)
    VALUES ('delete', old.id, old.content);
    INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
END;

PRAGMA user_version = 1;
"""

MIGRATION_2_SQL = """
CREATE TABLE conversation_sources (
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    source          TEXT NOT NULL,
    added_at        TEXT NOT NULL,
    PRIMARY KEY (conversation_id, source)
);

CREATE INDEX idx_conv_sources_source ON conversation_sources(source);

PRAGMA user_version = 2;
"""

MIGRATIONS = [
    MIGRATION_1_SQL,
    MIGRATION_2_SQL,
]


def migrate(conn: sqlite3.Connection) -> int:
    """Apply pending migrations and return the previous schema version."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA user_version")
    previous_version = int(cursor.fetchone()[0])
    target_version = len(MIGRATIONS)

    if previous_version >= target_version:
        return previous_version

    for version in range(previous_version + 1, target_version + 1):
        cursor.executescript(MIGRATIONS[version - 1])
        conn.commit()
    return previous_version
