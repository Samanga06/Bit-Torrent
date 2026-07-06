import os
import sqlite3

# Determine the absolute directory where database.py is located
DB_DIR = os.path.dirname(os.path.abspath(__file__))
# Define the path for the SQLite database
DB_PATH = os.path.join(DB_DIR, "torrent.db")

def get_db_connection():
    """
    Establishes and returns a connection to the SQLite database.
    Enables sqlite3.Row row factory to allow column access by name.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """
    Initializes the database by creating the 'torrents' table if it does not exist.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS torrents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            info_hash TEXT NOT NULL UNIQUE,
            torrent_file_path TEXT NOT NULL,
            size INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def get_all_torrents():
    """
    Retrieves all torrents from the database, sorted by creation time descending.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM torrents ORDER BY created_at DESC")
    torrents = cursor.fetchall()
    conn.close()
    return torrents

def add_torrent(title: str, description: str, info_hash: str, torrent_file_path: str, size: int):
    """
    Inserts a new torrent entry into the database. Helpful for testing and future upload implementation.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO torrents (title, description, info_hash, torrent_file_path, size)
            VALUES (?, ?, ?, ?, ?)
        """, (title, description, info_hash, torrent_file_path, size))
        conn.commit()
    finally:
        conn.close()

def get_torrent_by_id(torrent_id: int):
    """
    Retrieves a single torrent row from the database by its ID.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM torrents WHERE id = ?", (torrent_id,))
        return cursor.fetchone()
    finally:
        conn.close()

