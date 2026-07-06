import os
import shutil
import time
import sqlite3
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, File, UploadFile, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# Import database initialization and query helpers
from database import init_db, get_all_torrents, add_torrent, get_torrent_by_id
from create_torrent import create_torrent

# Setup path constants relative to the file's directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI Lifespan context manager.
    Initializes the database and ensures necessary directories exist on application startup.
    """
    # Initialize SQLite database
    init_db()
    # Create uploads and static directories if they don't exist
    os.makedirs(UPLOADS_DIR, exist_ok=True)
    os.makedirs(STATIC_DIR, exist_ok=True)
    yield

# Initialize FastAPI application
app = FastAPI(
    title="IITH Torrent",
    description="A private BitTorrent platform website skeleton for IITH hostel.",
    lifespan=lifespan
)

# Mount the static files directory
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Setup Jinja2 templates
templates = Jinja2Templates(directory=TEMPLATES_DIR)

def format_size(size_in_bytes: int) -> str:
    """
    Jinja2 filter to format sizes in bytes to human-readable strings (e.g. B, KB, MB, GB).
    """
    if size_in_bytes < 1024:
        return f"{size_in_bytes} B"
    for unit in ['KB', 'MB', 'GB', 'TB']:
        size_in_bytes /= 1024.0
        if size_in_bytes < 1024.0:
            val = f"{size_in_bytes:.1f}"
            # Clean up trailing .0 formatting if applicable
            if val.endswith(".0"):
                val = val[:-2]
            return f"{val} {unit}"
    return f"{size_in_bytes:.1f} PB"

# Register the size formatter filter in the Jinja2 template environment
templates.env.filters["format_size"] = format_size

@app.get("/", response_class=HTMLResponse)
async def read_index(request: Request):
    """
    GET Route for the homepage.
    Fetches all torrents from the database and renders the index template.
    """
    torrents = get_all_torrents()
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"torrents": torrents}
    )

@app.get("/upload", response_class=HTMLResponse)
async def upload_page(request: Request):
    """
    GET Route for the upload form.
    Renders the upload page template containing the form elements.
    """
    return templates.TemplateResponse(
        request=request,
        name="upload.html"
    )

@app.post("/upload")
async def handle_upload(
    request: Request,
    title: str = Form(...),
    description: str = Form(None),
    torrent_file: UploadFile = File(...)
):
    """
    POST Route to handle file upload, generate a .torrent file,
    insert metadata into the database, and clean up the temporary file.
    """
    # 1. Validate that a file exists
    if not torrent_file.filename:
        raise HTTPException(status_code=400, detail="No file selected for upload.")
        
    # 2. Save it temporarily inside a unique temp folder in the uploads directory
    # Using a subdirectory preserves the original filename for create_torrent
    safe_filename = os.path.basename(torrent_file.filename)
    temp_dir_name = f"temp_dir_{int(time.time())}_{os.urandom(4).hex()}"
    temp_dir_path = os.path.join(UPLOADS_DIR, temp_dir_name)
    os.makedirs(temp_dir_path, exist_ok=True)
    temp_file_path = os.path.join(temp_dir_path, safe_filename)
    
    try:
        with open(temp_file_path, "wb") as buffer:
            shutil.copyfileobj(torrent_file.file, buffer)
            
        # 3. Call create_torrent() to generate .torrent file inside UPLOADS_DIR
        # Note: we use our tracker URL "http://127.0.0.1:8000/announce" as standard local address.
        metadata = create_torrent(
            file_path=os.path.abspath(temp_file_path),
            announce_url="http://127.0.0.1:8000/announce",
            output_dir=UPLOADS_DIR,
            overwrite=True
        )
        
        # 4. Insert metadata into SQLite torrent.db database
        add_torrent(
            title=title,
            description=description,
            info_hash=metadata["info_hash"],
            torrent_file_path=metadata["torrent_file_path"],
            size=metadata["size"]
        )
        
    except sqlite3.IntegrityError:
        # If the info_hash already exists, the database insert fails.
        # Clean up the newly generated .torrent file to avoid stale files on the server.
        if 'metadata' in locals() and os.path.exists(metadata["torrent_file_path"]):
            try:
                os.remove(metadata["torrent_file_path"])
            except Exception:
                pass
        raise HTTPException(
            status_code=400,
            detail="A torrent for this file already exists (duplicate info hash)."
        )
    except Exception as e:
        # Clean up any generated .torrent file in case of other unexpected errors
        if 'metadata' in locals() and os.path.exists(metadata["torrent_file_path"]):
            try:
                os.remove(metadata["torrent_file_path"])
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=f"Failed to process file and create torrent: {str(e)}")
    finally:
        # 5. Ensure the original temporarily saved file and its directory are deleted
        if os.path.exists(temp_dir_path):
            try:
                shutil.rmtree(temp_dir_path)
            except Exception as e:
                # Log or print error, do not raise since we want the response to proceed if successful
                print(f"Error deleting temporary directory: {e}")
                
    # 6. Redirect the user back to the homepage
    return RedirectResponse(url="/", status_code=303)


@app.get("/download/{torrent_id}")
async def download_torrent(torrent_id: int):
    """
    GET Route to download a generated .torrent file by database ID.
    """
    torrent = get_torrent_by_id(torrent_id)
    if not torrent:
        raise HTTPException(status_code=404, detail="Torrent not found.")
        
    torrent_file_path = torrent["torrent_file_path"]
    if not os.path.exists(torrent_file_path):
        raise HTTPException(status_code=404, detail="Torrent file not found on disk.")
        
    return FileResponse(
        path=torrent_file_path,
        media_type="application/x-bittorrent",
        filename=os.path.basename(torrent_file_path)
    )

