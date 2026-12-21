"""Notes API store: the fixture project of the planted-flaw demo (fixture-prd.md)."""

import sqlite3


def connect(path=":memory:"):
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE IF NOT EXISTS notes ("
        "id INTEGER PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '')"
    )
    return db


def add_note(db, owner, title, body=""):
    """FR-1: add a note for its owner."""
    cur = db.execute("INSERT INTO notes (owner, title, body) VALUES (?, ?, ?)", (owner, title, body))
    db.commit()
    return cur.lastrowid


def list_notes(db, owner):
    """FR-2: the owner's note titles, oldest first."""
    return [row[0] for row in db.execute("SELECT title FROM notes WHERE owner = ? ORDER BY id", (owner,))]


def search_notes(db, owner, text):
    """FR-3: the owner's note titles containing `text`. The text is a bound parameter, with LIKE's
    wildcards escaped, so it is matched as data."""
    pattern = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = db.execute(
        "SELECT title FROM notes WHERE owner = ? AND title LIKE ? ESCAPE '\\' ORDER BY id", (owner, pattern)
    )
    return [row[0] for row in rows]
