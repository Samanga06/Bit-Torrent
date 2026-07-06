import os
import shutil
import sqlite3
import time
import subprocess
import urllib.request
import urllib.parse
import urllib.error

# Setup constants
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "torrent.db")
DB_BACKUP_PATH = os.path.join(BASE_DIR, "torrent.db.testbackup")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")
PORT = 8089
SERVER_URL = f"http://127.0.0.1:{PORT}"

print("--- Backup database and set up clean test environment ---")
if os.path.exists(DB_PATH):
    shutil.copy2(DB_PATH, DB_BACKUP_PATH)
    print("Database backed up.")

# Helper to clear database
def reset_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DROP TABLE IF EXISTS torrents")
    cursor.execute("""
        CREATE TABLE torrents (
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

reset_db()
print("Clean database initialized.")

# Helper to encode multipart/form-data
def encode_multipart_formdata(fields, files):
    boundary = b'----WebKitFormBoundaryTest'
    CRLF = b'\r\n'
    L = []
    for key, value in fields.items():
        L.append(b'--' + boundary)
        L.append(f'Content-Disposition: form-data; name="{key}"'.encode('utf-8'))
        L.append(b'')
        L.append(str(value).encode('utf-8'))
    for key, filename, value in files:
        L.append(b'--' + boundary)
        L.append(f'Content-Disposition: form-data; name="{key}"; filename="{filename}"'.encode('utf-8'))
        L.append(b'Content-Type: application/octet-stream')
        L.append(b'')
        L.append(value)
    L.append(b'--' + boundary + b'--')
    L.append(b'')
    body = CRLF.join(L)
    content_type = f'multipart/form-data; boundary={boundary.decode("utf-8")}'
    return content_type, body

# Start FastAPI server in a separate process
print(f"Starting server on port {PORT}...")
server_process = subprocess.Popen(
    ["python", "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(PORT)],
    cwd=BASE_DIR,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True
)

# Wait for server to boot up
time.sleep(3.0)

# Check if process is still running
poll = server_process.poll()
if poll is not None:
    print(f"Server process terminated early with code {poll}!")
    stdout, stderr = server_process.communicate()
    print("--- Server STDOUT ---")
    print(stdout)
    print("--- Server STDERR ---")
    print(stderr)
    exit(1)

created_files = []

try:
    print("\n--- Running Test Cases ---")

    # 1. Test home page loading
    print("Test Case 1: GET / (Homepage)")
    req = urllib.request.Request(f"{SERVER_URL}/")
    with urllib.request.urlopen(req) as response:
        html = response.read().decode('utf-8')
        assert response.status == 200, f"Expected 200, got {response.status}"
        assert "No torrents uploaded yet" in html, "Expected 'No torrents uploaded yet' message"
    print("  -> Passed!")

    # 2. Test GET /upload page loading
    print("Test Case 2: GET /upload")
    req = urllib.request.Request(f"{SERVER_URL}/upload")
    with urllib.request.urlopen(req) as response:
        html = response.read().decode('utf-8')
        assert response.status == 200, f"Expected 200, got {response.status}"
        assert "Select File:" in html or "Torrent File:" in html, "Expected upload form contents"
    print("  -> Passed!")

    # 3. Test POST /upload with a valid file
    print("Test Case 3: POST /upload (Valid upload)")
    dummy_content = b"IITH Torrent client integration test file content. " * 10
    dummy_filename = "test_document.txt"
    
    fields = {"title": "Test Title", "description": "This is a test upload description"}
    files = [("torrent_file", dummy_filename, dummy_content)]
    
    content_type, body = encode_multipart_formdata(fields, files)
    
    req = urllib.request.Request(
        f"{SERVER_URL}/upload",
        data=body,
        headers={"Content-Type": content_type}
    )
    
    # Custom redirect handler to assert 303 Redirect
    class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            self.redirect_code = code
            self.redirect_url = newurl
            return None # Stop redirect

    opener = urllib.request.build_opener(NoRedirectHandler)
    try:
        response = opener.open(req)
        status_code = response.status
    except urllib.error.HTTPError as e:
        status_code = e.code
        response = e

    assert status_code in (302, 303), f"Expected 303 Redirect, got {status_code}"
    print(f"  Received redirect status code: {status_code}")
    
    # Verify metadata in DB
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM torrents")
    rows = cursor.fetchall()
    conn.close()
    
    assert len(rows) == 1, f"Expected 1 database row, got {len(rows)}"
    row = rows[0]
    assert row["title"] == "Test Title", f"Expected Title 'Test Title', got {row['title']}"
    assert row["description"] == "This is a test upload description"
    assert row["size"] == len(dummy_content)
    assert row["info_hash"] is not None
    assert row["torrent_file_path"].endswith("test_document.torrent")
    
    created_files.append(row["torrent_file_path"])
    
    # Verify temporary file was deleted (look for temp_* in uploads)
    uploads_contents = os.listdir(UPLOADS_DIR)
    for filename in uploads_contents:
        assert not filename.startswith("temp_"), f"Stale temp file found: {filename}"
        
    # Verify the generated torrent file actually exists
    assert os.path.exists(row["torrent_file_path"]), f"Generated torrent file missing: {row['torrent_file_path']}"
    print("  -> Passed!")

    # 4. Test GET / (Homepage) displays the new torrent
    print("Test Case 4: GET / (Check updated homepage)")
    req = urllib.request.Request(f"{SERVER_URL}/")
    with urllib.request.urlopen(req) as response:
        html = response.read().decode('utf-8')
        assert response.status == 200
        assert "Test Title" in html, "Expected torrent title in index"
        assert "This is a test upload description" in html, "Expected description in index"
        assert f"/download/{row['id']}" in html, "Expected download link"
    print("  -> Passed!")

    # 5. Test GET /download/{id} with correct ID
    print("Test Case 5: GET /download/{torrent_id} (Valid ID)")
    req = urllib.request.Request(f"{SERVER_URL}/download/{row['id']}")
    with urllib.request.urlopen(req) as response:
        assert response.status == 200
        assert response.headers.get("content-type") == "application/x-bittorrent"
        assert "attachment" in response.headers.get("content-disposition", "")
        content = response.read()
        assert content.startswith(b"d8:announce"), "Expected bencoded dict starting with announce"
    print("  -> Passed!")

    # 6. Test POST /upload duplicate file (same info_hash)
    print("Test Case 6: POST /upload (Duplicate file)")
    fields_dup = {"title": "Duplicate Title", "description": "Duplicate description"}
    files_dup = [("torrent_file", "test_document.txt", dummy_content)]
    content_type_dup, body_dup = encode_multipart_formdata(fields_dup, files_dup)
    
    req_dup = urllib.request.Request(
        f"{SERVER_URL}/upload",
        data=body_dup,
        headers={"Content-Type": content_type_dup}
    )
    
    try:
        urllib.request.urlopen(req_dup)
        assert False, "Expected HTTP 400 Bad Request but response succeeded"
    except urllib.error.HTTPError as e:
        assert e.code == 400, f"Expected 400 Bad Request, got {e.code}"
        err_msg = e.read().decode('utf-8')
        assert "already exists" in err_msg, f"Expected duplicate error message, got: {err_msg}"
    
    # Ensure database row count is still 1
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM torrents")
    count = cursor.fetchone()[0]
    conn.close()
    assert count == 1, f"Expected db row count to remain 1, got {count}"
    
    # Verify no new .torrent files were left behind in uploads (except the original one)
    uploads_contents_after = os.listdir(UPLOADS_DIR)
    # Filter for .torrent files
    torrents_files = [f for f in uploads_contents_after if f.endswith(".torrent")]
    assert len(torrents_files) == 1, f"Expected exactly 1 torrent file in uploads, got {len(torrents_files)}: {torrents_files}"
    print("  -> Passed!")

    # 7. Test GET /download/{invalid_id}
    print("Test Case 7: GET /download/{invalid_id}")
    req_invalid = urllib.request.Request(f"{SERVER_URL}/download/99999")
    try:
        urllib.request.urlopen(req_invalid)
        assert False, "Expected HTTP 404 Not Found but response succeeded"
    except urllib.error.HTTPError as e:
        assert e.code == 404, f"Expected 404, got {e.code}"
    print("  -> Passed!")

    print("\nAll integration test cases passed successfully!")

except Exception as e:
    print("Test execution failed!")
    # Get server process stdout/stderr
    try:
        stdout, stderr = server_process.communicate(timeout=1.0)
        print("--- Server STDOUT ---")
        print(stdout)
        print("--- Server STDERR ---")
        print(stderr)
    except Exception:
        pass
    raise e

finally:
    # Kill background server
    print("Terminating test server process...")
    server_process.terminate()
    server_process.wait()
    print("Server stopped.")

    print("\n--- Cleaning up and restoring database ---")
    # Clean up test files created
    for path in created_files:
        if os.path.exists(path):
            os.remove(path)
            print(f"Cleaned up test torrent file: {path}")
            
    # Restore db
    if os.path.exists(DB_BACKUP_PATH):
        if os.path.exists(DB_PATH):
            os.remove(DB_PATH)
        shutil.move(DB_BACKUP_PATH, DB_PATH)
        print("Database restored to backup.")
    else:
        if os.path.exists(DB_PATH):
            os.remove(DB_PATH)
            print("Temporary database deleted.")
