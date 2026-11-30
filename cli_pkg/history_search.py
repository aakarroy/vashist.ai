"""FTS5 search functionality for conversation history."""
from __future__ import annotations

import sqlite3


def _escape_fts5_query(query: str) -> str:
    """Escape FTS5 special characters in a query string.
    
    FTS5 special characters: quotes, -, :, *, AND, OR, NEAR, (, )
    We quote each whitespace-separated term to make it a phrase search.
    """
    # Split on whitespace and quote each term
    terms = query.strip().split()
    if not terms:
        return '""'
    # Quote each term to make it a phrase search, escaping any existing quotes
    escaped_terms = []
    for term in terms:
        # Escape any double quotes in the term
        term = term.replace('"', '""')
        escaped_terms.append(f'"{term}"')
    return " ".join(escaped_terms)


def search_conversations(
    conn: sqlite3.Connection,
    query: str,
    limit: int = 20,
) -> list[sqlite3.Row]:
    """Search conversations using FTS5.
    
    Returns rows with: conversation_id, title, role, snippet
    """
    if not query.strip():
        return []
    
    escaped_query = _escape_fts5_query(query)
    
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT m.conversation_id, c.title, m.role,
               snippet(messages_fts, 0, '[', ']', '...', 12) AS snippet
        FROM messages_fts
        JOIN messages m ON m.id = messages_fts.rowid
        JOIN conversations c ON c.id = m.conversation_id
        WHERE messages_fts MATCH ? AND c.archived = 0
        ORDER BY rank
        LIMIT ?
        """,
        (escaped_query, limit),
    )
    return cursor.fetchall()