import sqlite3
import struct
import time
import asyncio
from fastapi import FastAPI, Request, Response, Query

app = FastAPI()
DB_FILE = "tracker.db"

# ---------------------------------------------------------
# PERSISTENT OFFLINE STORAGE SCHEMA
# ---------------------------------------------------------
def init_database():
    """Initializes the offline SQLite database scheme exactly to your specifications."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS peers (
            info_hash BLOB,
            ip TEXT,
            port INTEGER,
            last_seen INTEGER,
            PRIMARY KEY (info_hash, ip, port)
        )
    """)
    conn.commit()
    conn.close()

init_database()

# ---------------------------------------------------------
# AUTOMATIC PEER LIFE-CYCLE PURGE TASK
# ---------------------------------------------------------
async def periodic_stale_peer_purger():
    """Removes inactive peers that haven't phoned home within 35 minutes."""
    while True:
        await asyncio.sleep(30) # Run evaluation check every 30 seconds
        expiration_horizon = int(time.time()) - 2100 # 35 minutes age limit
        try:
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM peers WHERE last_seen < ?", (expiration_horizon,))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Error executing peer purge cleanup: {e}")

@app.on_event("startup")
async def on_startup_tasks():
    # Spawns the worker thread directly into the loop background
    asyncio.create_task(periodic_stale_peer_purger())

# ---------------------------------------------------------
# PROTOCOL TARGET ANNOUNCE ROUTE
# ---------------------------------------------------------
@app.get("/announce")
async def announce(
    request: Request,
    info_hash: bytes = Query(...),
    port: int = Query(...),
    compact: int = Query(0),
    event: str = Query(None)
):
    """
    Processes incoming standard P2P announcements.
    Stores peer context, removes stopped items, and sends back current swarm pools.
    """
    client_ip = request.client.host
    client_port = port
    timestamp_now = int(time.time())
    
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Life-cycle State Tracking
    if event == "stopped":
        cursor.execute(
            "DELETE FROM peers WHERE info_hash = ? AND ip = ? AND port = ?",
            (info_hash, client_ip, client_port)
        )
    else:
        # UPSERT execution patterns mapping info_hash, ip, port indices
        cursor.execute("""
            INSERT INTO peers (info_hash, ip, port, last_seen)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(info_hash, ip, port) DO UPDATE SET last_seen = excluded.last_seen
        """, (info_hash, client_ip, client_port, timestamp_now))
        
    conn.commit()
    
    # Query Swarm Address Allocations (Filter out the calling peer context)
    cursor.execute(
        "SELECT ip, port FROM peers WHERE info_hash = ? AND NOT (ip = ? AND port = ?) LIMIT 50",
        (info_hash, client_ip, client_port)
    )
    swarm_records = cursor.fetchall()
    conn.close()
    
    # ---------------------------------------------------------
    # BITTONRENT-COMPLIANT BINARY BENCODER OUTPUT PIPELINE
    # ---------------------------------------------------------
    # This block manually builds the bencoded payload as raw bytes.
    # It ensures `get_peers.py` parses it without character encoding faults.
    if compact == 1:
        byte_stream = b""
        for ip, prt in swarm_records:
            try:
                ip_octets = bytes(map(int, ip.split('.')))
                port_short = struct.pack(">H", prt)
                byte_stream += ip_octets + port_short
            except Exception:
                continue
        # Bencode pattern matching: d8:intervali1800e5:peers[length]:[bytes]e
        encoded_payload = b"d8:intervali1800e5:peers" + str(len(byte_stream)).encode() + b":" + byte_stream + b"e"
    else:
        # Dictionary pattern matching tracking lists: d8:intervali1800e5:peersld2:ip...eee
        items_compiled = []
        for ip, prt in swarm_records:
            ip_bytes = ip.encode('utf-8')
            items_compiled.append(b"d2:ip" + str(len(ip_bytes)).encode() + b":" + ip_bytes + b"4:porti" + str(prt).encode() + b"e")
        encoded_payload = b"d8:intervali1800e5:peersl" + b"".join(items_compiled) + b"ee"
        
    return Response(content=encoded_payload, media_type="application/x-bencode")