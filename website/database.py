import os
import sqlite3


DB_DIR = os.path.dirname(os.path.abspath(__file__))

DB_PATH = os.path.join(DB_DIR, "torrent.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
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
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM torrents ORDER BY created_at DESC")
    torrents = cursor.fetchall()
    conn.close()
    return torrents

def add_torrent(title: str, description: str, info_hash: str, torrent_file_path: str, size: int):
  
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
    
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM torrents WHERE id = ?", (torrent_id,))
        return cursor.fetchone()
    finally:
        conn.close()

