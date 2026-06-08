import socket
import threading
import time
import json
import hashlib
import urllib.parse
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
import os
import sys
import webbrowser

# Dynamic ID Generation for the Client
MY_PEER_ID = f"WFT-{int(time.time()) % 1000000:06d}"

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        if not ip.startswith('127.'):
            return ip
    except Exception:
        pass
    return '127.0.0.1'

# Global Config
TRACKER_URL = os.environ.get("TRACKER_URL", f"http://{get_local_ip()}:8000")
CLIENT_PORT = 8081
SEEDER_PORT = 6881

# Client Engine State
local_downloads = {}   # info_hash (hex) -> torrent_state (dict)
pieces_in_progress = set() # shared set of pieces currently being downloaded
lock = threading.Lock()

# Initialize Directories
os.makedirs('./downloads', exist_ok=True)
os.makedirs('./torrents', exist_ok=True)

# Embedded Dashboard HTML, CSS, JS
DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>WiFiTorrent Peer Dashboard</title>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <script src="https://unpkg.com/feather-icons"></script>
    <style>
        :root {
            --bg-color: #080c14;
            --card-bg: rgba(17, 25, 40, 0.65);
            --card-border: rgba(255, 255, 255, 0.08);
            --primary-gradient: linear-gradient(135deg, #10b981 0%, #06b6d4 100%);
            --accent-color: #10b981;
            --accent-hover: #059669;
            --success-color: #10b981;
            --info-color: #06b6d4;
            --warning-color: #f59e0b;
            --text-primary: #f3f4f6;
            --text-secondary: #9ca3af;
            --text-muted: #6b7280;
            --neon-shadow: 0 0 20px rgba(16, 185, 129, 0.25);
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
            font-family: 'Plus Jakarta Sans', sans-serif;
        }

        body {
            background-color: var(--bg-color);
            color: var(--text-primary);
            min-height: 100vh;
            background-image: 
                radial-gradient(at 0% 0%, rgba(16, 185, 129, 0.12) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(6, 182, 212, 0.12) 0px, transparent 50%);
            background-attachment: fixed;
            padding: 2.5rem 1.5rem;
            overflow-x: hidden;
        }

        .container {
            max-width: 1200px;
            margin: 0 auto;
        }

        /* Header Style */
        header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 2.5rem;
        }

        .logo-section {
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }

        .logo-icon {
            background: var(--primary-gradient);
            padding: 0.75rem;
            border-radius: 12px;
            display: flex;
            align-items: center;
            justify-content: center;
            box-shadow: var(--neon-shadow);
        }

        .logo-icon svg {
            stroke: #fff;
            width: 24px;
            height: 24px;
        }

        .logo-title h1 {
            font-size: 1.5rem;
            font-weight: 700;
            letter-spacing: -0.025em;
            background: var(--primary-gradient);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .logo-title p {
            font-size: 0.75rem;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.05em;
            font-weight: 600;
        }

        .status-badges {
            display: flex;
            gap: 0.75rem;
        }

        .server-badge {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            padding: 0.5rem 1rem;
            border-radius: 9999px;
            display: flex;
            align-items: center;
            gap: 0.5rem;
            font-size: 0.875rem;
            font-weight: 500;
            backdrop-filter: blur(12px);
        }

        .pulse-dot {
            width: 8px;
            height: 8px;
            background-color: var(--success-color);
            border-radius: 50%;
            display: inline-block;
            box-shadow: 0 0 8px var(--success-color);
            animation: pulse 2s infinite;
        }

        .pulse-dot.offline {
            background-color: #ef4444;
            box-shadow: 0 0 8px #ef4444;
        }

        @keyframes pulse {
            0% { transform: scale(0.9); opacity: 0.7; }
            50% { transform: scale(1.2); opacity: 1; }
            100% { transform: scale(0.9); opacity: 0.7; }
        }

        /* Stats Grid */
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2.5rem;
        }

        .stat-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 16px;
            padding: 1.25rem 1.5rem;
            backdrop-filter: blur(12px);
            display: flex;
            align-items: center;
            justify-content: space-between;
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        }

        .stat-card:hover {
            transform: translateY(-4px);
            border-color: rgba(16, 185, 129, 0.3);
            box-shadow: 0 10px 20px -10px rgba(16, 185, 129, 0.15);
        }

        .stat-info h3 {
            font-size: 0.875rem;
            color: var(--text-secondary);
            font-weight: 500;
            margin-bottom: 0.5rem;
        }

        .stat-info p {
            font-size: 1.5rem;
            font-weight: 700;
            color: var(--text-primary);
        }

        .stat-icon {
            padding: 0.75rem;
            border-radius: 12px;
            background: rgba(255, 255, 255, 0.03);
            color: var(--accent-color);
        }

        /* Main Workspace */
        .dashboard-grid {
            display: grid;
            grid-template-columns: 1.8fr 1.2fr;
            gap: 2rem;
            margin-bottom: 2.5rem;
        }

        @media (max-width: 900px) {
            .dashboard-grid {
                grid-template-columns: 1fr;
            }
        }

        .section-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 20px;
            padding: 2rem;
            backdrop-filter: blur(12px);
            display: flex;
            flex-direction: column;
            gap: 1.5rem;
        }

        .section-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid var(--card-border);
            padding-bottom: 1rem;
        }

        .section-header h2 {
            font-size: 1.25rem;
            font-weight: 600;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }

        .section-header svg {
            color: var(--accent-color);
            width: 20px;
            height: 20px;
        }

        /* Form Inputs */
        .form-group {
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
            width: 100%;
        }

        label {
            font-size: 0.875rem;
            font-weight: 600;
            color: var(--text-secondary);
        }

        .input-row {
            display: flex;
            gap: 0.75rem;
        }

        input[type="text"], input[type="number"], select {
            flex: 1;
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid var(--card-border);
            border-radius: 10px;
            padding: 0.75rem 1rem;
            color: var(--text-primary);
            font-size: 0.875rem;
            transition: all 0.2s ease;
        }

        input[type="text"]:focus, input[type="number"]:focus, select:focus {
            outline: none;
            border-color: var(--accent-color);
            background: rgba(255, 255, 255, 0.06);
            box-shadow: 0 0 10px rgba(16, 185, 129, 0.15);
        }

        /* Buttons */
        .btn {
            background: var(--primary-gradient);
            color: #fff;
            border: none;
            padding: 0.75rem 1.5rem;
            border-radius: 10px;
            font-size: 0.875rem;
            font-weight: 600;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            gap: 0.5rem;
            transition: all 0.2s ease;
            box-shadow: var(--neon-shadow);
        }

        .btn:hover {
            opacity: 0.95;
            transform: translateY(-1px);
        }

        .btn-secondary {
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--card-border);
            color: var(--text-primary);
            box-shadow: none;
        }

        .btn-secondary:hover {
            background: rgba(255, 255, 255, 0.08);
        }

        .btn-danger {
            background: linear-gradient(135deg, #ef4444 0%, #f43f5e 100%);
            box-shadow: 0 4px 12px rgba(239, 68, 68, 0.2);
        }

        .btn-danger:hover {
            box-shadow: 0 6px 16px rgba(239, 68, 68, 0.3);
        }

        /* Tables & Lists */
        .table-container {
            overflow-x: auto;
            width: 100%;
        }

        table {
            width: 100%;
            border-collapse: collapse;
            text-align: left;
        }

        th {
            color: var(--text-muted);
            font-weight: 600;
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            padding: 0.75rem 1rem;
            border-bottom: 1px solid var(--card-border);
        }

        td {
            padding: 1rem;
            border-bottom: 1px solid rgba(255, 255, 255, 0.03);
            font-size: 0.875rem;
            color: var(--text-primary);
            vertical-align: middle;
        }

        .empty-state {
            text-align: center;
            padding: 3.5rem 1rem;
            color: var(--text-muted);
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 0.75rem;
        }

        .empty-state svg {
            width: 44px;
            height: 44px;
            stroke-width: 1.5;
        }

        /* Active Transfers Card Styling */
        .transfer-card {
            background: rgba(255, 255, 255, 0.02);
            border: 1px solid var(--card-border);
            border-radius: 14px;
            padding: 1.25rem;
            display: flex;
            flex-direction: column;
            gap: 0.75rem;
        }

        .transfer-card-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
        }

        .transfer-name {
            font-weight: 600;
            font-size: 0.9375rem;
            color: var(--text-primary);
            max-width: 80%;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }

        .transfer-stats {
            display: flex;
            justify-content: space-between;
            font-size: 0.75rem;
            color: var(--text-secondary);
        }

        .progress-bar-container {
            background: rgba(255, 255, 255, 0.05);
            border-radius: 9999px;
            height: 8px;
            width: 100%;
            overflow: hidden;
        }

        .progress-bar {
            background: var(--primary-gradient);
            height: 100%;
            width: 0%;
            border-radius: 9999px;
            transition: width 0.3s ease;
            box-shadow: 0 0 8px rgba(16, 185, 129, 0.5);
        }

        .badge {
            display: inline-flex;
            align-items: center;
            padding: 0.25rem 0.625rem;
            border-radius: 9999px;
            font-size: 0.6875rem;
            font-weight: 600;
            gap: 0.25rem;
        }

        .badge-seeding {
            background: rgba(16, 185, 129, 0.1);
            color: var(--success-color);
            border: 1px solid rgba(16, 185, 129, 0.2);
        }

        .badge-downloading {
            background: rgba(6, 182, 212, 0.1);
            color: var(--info-color);
            border: 1px solid rgba(6, 182, 212, 0.2);
        }

        /* Toast message */
        .toast {
            position: fixed;
            bottom: 2rem;
            right: 2rem;
            background: rgba(17, 25, 40, 0.9);
            border: 1px solid rgba(16, 185, 129, 0.2);
            color: var(--text-primary);
            padding: 1rem 1.5rem;
            border-radius: 12px;
            box-shadow: 0 10px 25px rgba(0, 0, 0, 0.5);
            display: flex;
            align-items: center;
            gap: 0.75rem;
            backdrop-filter: blur(20px);
            z-index: 1000;
            transform: translateY(150%);
            transition: transform 0.3s cubic-bezier(0.175, 0.885, 0.32, 1.275);
        }

        .toast.show {
            transform: translateY(0);
        }

        .toast svg {
            color: var(--success-color);
        }
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <header>
            <div class="logo-section">
                <div class="logo-icon">
                    <i data-feather="download-cloud"></i>
                </div>
                <div class="logo-title">
                    <h1>WiFiTorrent Client</h1>
                    <p id="peer-display-id">ID: WFT-000000</p>
                </div>
            </div>
            <div class="status-badges">
                <div class="server-badge">
                    <i data-feather="settings" style="width: 14px; height: 14px; color: var(--text-muted);"></i>
                    <span>Seeding on Port: <strong id="seeder-port">6881</strong></span>
                </div>
                <div class="server-badge">
                    <span id="tracker-status-dot" class="pulse-dot"></span>
                    <span id="tracker-display-url">Connecting Tracker...</span>
                </div>
            </div>
        </header>

        <!-- Stats Grid -->
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-info">
                    <h3>Active Downloads</h3>
                    <p id="stat-active-downloads">0</p>
                </div>
                <div class="stat-icon"><i data-feather="arrow-down-circle"></i></div>
            </div>
            <div class="stat-card">
                <div class="stat-info">
                    <h3>Total Seeding Files</h3>
                    <p id="stat-active-seeds">0</p>
                </div>
                <div class="stat-icon"><i data-feather="arrow-up-circle"></i></div>
            </div>
            <div class="stat-card">
                <div class="stat-info">
                    <h3>Download Speed</h3>
                    <p id="stat-speed-down">0.0 KB/s</p>
                </div>
                <div class="stat-icon"><i data-feather="trending-down"></i></div>
            </div>
            <div class="stat-card">
                <div class="stat-info">
                    <h3>Upload Speed</h3>
                    <p id="stat-speed-up">0.0 KB/s</p>
                </div>
                <div class="stat-icon"><i data-feather="trending-up"></i></div>
            </div>
        </div>

        <!-- Main Workspace -->
        <div class="dashboard-grid">
            <!-- Left Panel: My Transfers -->
            <div class="section-card">
                <div class="section-header">
                    <h2><i data-feather="refresh-cw"></i> My Transfers</h2>
                </div>
                
                <div id="transfers-container" style="display: flex; flex-direction: column; gap: 1.25rem;">
                    <!-- Transfer cards go here dynamically -->
                </div>

                <div class="empty-state" id="transfers-empty">
                    <i data-feather="download"></i>
                    <p>No active transfers found.</p>
                    <p style="font-size: 0.8125rem; color: var(--text-muted);">Select a file from the Wi-Fi list or share a new one!</p>
                </div>
            </div>

            <!-- Right Panel: Share File & Available Torrents -->
            <div style="display: flex; flex-direction: column; gap: 2rem;">
                
                <!-- Share File In Place -->
                <div class="section-card" style="padding: 1.5rem;">
                    <div class="section-header">
                        <h2><i data-feather="share-2"></i> Share Local File</h2>
                    </div>
                    <form onsubmit="handleShareFile(event)" style="display: flex; flex-direction: column; gap: 1rem; width: 100%;">
                        <div class="form-group">
                            <label for="filepath">Absolute File Path</label>
                            <input type="text" id="filepath" placeholder="e.g. C:\Users\Samanga\Desktop\movie.mp4" required>
                        </div>
                        <div class="form-group">
                            <label for="piece-size">Piece Size</label>
                            <select id="piece-size">
                                <option value="262144">256 KB (Recommended for < 20MB)</option>
                                <option value="524288" selected>512 KB (Recommended for 20MB - 100MB)</option>
                                <option value="1048576">1 MB (Recommended for > 100MB)</option>
                            </select>
                        </div>
                        <button type="submit" class="btn" style="width: 100%; justify-content: center;">
                            <i data-feather="plus-circle"></i> Create & Seed File
                        </button>
                    </form>
                </div>

                <!-- Available Files on Tracker -->
                <div class="section-card" style="padding: 1.5rem;">
                    <div class="section-header">
                        <h2><i data-feather="globe"></i> Available on Wi-Fi</h2>
                    </div>
                    <div class="table-container">
                        <table>
                            <thead>
                                <tr>
                                    <th>File Name</th>
                                    <th>Size</th>
                                    <th>Action</th>
                                </tr>
                            </thead>
                            <tbody id="tracker-files-body">
                                <!-- Injected dynamically -->
                            </tbody>
                        </table>
                    </div>
                    <div class="empty-state" id="tracker-files-empty" style="padding: 1.5rem 0;">
                        <p style="font-size: 0.8125rem;">No files available on the tracker.</p>
                    </div>
                </div>

                <!-- Tracker Connection -->
                <div class="section-card" style="padding: 1.5rem;">
                    <div class="section-header">
                        <h2><i data-feather="link-2"></i> Tracker Settings</h2>
                    </div>
                    <form onsubmit="handleTrackerChange(event)" style="display: flex; flex-direction: column; gap: 0.75rem; width: 100%;">
                        <div class="form-group">
                            <label for="tracker-input">Tracker IP Address</label>
                            <div class="input-row">
                                <input type="text" id="tracker-input" placeholder="http://192.168.29.162:8000" required>
                                <button type="submit" class="btn btn-secondary" style="padding: 0.5rem 1rem;">Update</button>
                            </div>
                        </div>
                    </form>
                </div>
            </div>
        </div>
    </div>

    <!-- Toast message -->
    <div id="toast" class="toast">
        <i data-feather="check-circle"></i>
        <span id="toast-message">Success!</span>
    </div>

    <script>
        feather.replace();

        function formatBytes(bytes, decimals = 2) {
            if (bytes === 0) return '0 Bytes';
            const k = 1024;
            const dm = decimals < 0 ? 0 : decimals;
            const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
        }

        function showToast(message) {
            const toast = document.getElementById('toast');
            document.getElementById('toast-message').innerText = message;
            toast.classList.add('show');
            setTimeout(() => {
                toast.classList.remove('show');
            }, 3000);
        }

        // Fetch client daemon state
        async function fetchClientStatus() {
            try {
                const response = await fetch('/api/status');
                if (!response.ok) return;
                const status = await response.json();

                // Headers
                document.getElementById('peer-display-id').innerText = `ID: ${status.peer_id}`;
                document.getElementById('seeder-port').innerText = status.seeder_port;
                document.getElementById('tracker-display-url').innerText = `Tracker: ${status.tracker_url}`;

                // Set tracker status dot
                const dot = document.getElementById('tracker-status-dot');
                if (status.tracker_online) {
                    dot.classList.remove('offline');
                } else {
                    dot.classList.add('offline');
                }

                // Stats
                let activeDlCount = 0;
                let activeSeedCount = 0;
                let speedDown = 0;
                let speedUp = 0;

                // Build Transfers
                const transfersContainer = document.getElementById('transfers-container');
                const transfers = status.downloads;

                if (transfers.length === 0) {
                    transfersContainer.innerHTML = '';
                    document.getElementById('transfers-empty').style.display = 'flex';
                } else {
                    document.getElementById('transfers-empty').style.display = 'none';
                    
                    // Render transfer list
                    transfersContainer.innerHTML = transfers.map(t => {
                        const isSeeding = t.status === 'seeding';
                        
                        if (isSeeding) {
                            activeSeedCount++;
                        } else {
                            activeDlCount++;
                        }
                        
                        speedDown += t.speed_down;
                        speedUp += t.speed_up;

                        return `
                            <div class="transfer-card">
                                <div class="transfer-card-header">
                                    <div class="transfer-name" title="${t.name}">${t.name}</div>
                                    <span class="badge ${isSeeding ? 'badge-seeding' : 'badge-downloading'}">
                                        <i data-feather="${isSeeding ? 'arrow-up' : 'arrow-down'}" style="width: 10px; height: 10px;"></i>
                                        ${t.status.toUpperCase()}
                                    </span>
                                </div>
                                <div class="progress-bar-container">
                                    <div class="progress-bar" style="width: ${t.progress}%"></div>
                                </div>
                                <div class="transfer-stats">
                                    <span>${formatBytes(t.downloaded)} of ${formatBytes(t.length)} (${t.progress.toFixed(1)}%)</span>
                                    <span>
                                        ${!isSeeding ? `<i data-feather="arrow-down" style="width: 10px; height: 10px; vertical-align: middle;"></i> ${formatBytes(t.speed_down)}/s | ` : ''}
                                        <i data-feather="arrow-up" style="width: 10px; height: 10px; vertical-align: middle;"></i> ${formatBytes(t.speed_up)}/s
                                    </span>
                                </div>
                                <div class="transfer-stats" style="color: var(--text-muted);">
                                    <span>Swarm: ${t.peers_connected} connected / ${t.peers_available} available peers</span>
                                    <span>Hash: ${t.info_hash.substring(0, 10)}...</span>
                                </div>
                            </div>
                        `;
                    }).join('');
                }

                document.getElementById('stat-active-downloads').innerText = activeDlCount;
                document.getElementById('stat-active-seeds').innerText = activeSeedCount;
                document.getElementById('stat-speed-down').innerText = `${formatBytes(speedDown)}/s`;
                document.getElementById('stat-speed-up').innerText = `${formatBytes(speedUp)}/s`;

                feather.replace();
            } catch (err) {
                console.error("Error fetching client status:", err);
            }
        }

        // Fetch shared torrent list from Tracker via local Client API proxy
        async function fetchTrackerTorrents() {
            try {
                const response = await fetch('/api/tracker_torrents');
                if (!response.ok) return;
                const torrents = await response.json();

                const body = document.getElementById('tracker-files-body');
                if (torrents.length === 0) {
                    body.innerHTML = '';
                    document.getElementById('tracker-files-empty').style.display = 'flex';
                } else {
                    document.getElementById('tracker-files-empty').style.display = 'none';
                    body.innerHTML = torrents.map(t => {
                        return `
                            <tr>
                                <td style="max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                                    <span style="font-weight: 500;" title="${t.name}">${t.name}</span>
                                </td>
                                <td>${formatBytes(t.length)}</td>
                                <td style="text-align: right;">
                                    <button class="btn btn-secondary" style="padding: 0.35rem 0.75rem; font-size: 0.75rem;" onclick="startDownload('${t.info_hash}')">
                                        <i data-feather="download" style="width: 12px; height: 12px;"></i> Get File
                                    </button>
                                </td>
                            </tr>
                        `;
                    }).join('');
                }
                feather.replace();
            } catch (err) {
                console.error("Error fetching tracker files:", err);
            }
        }

        // Action: Start Download
        async function startDownload(infoHash) {
            try {
                const response = await fetch(`/api/download_from_tracker?info_hash=${infoHash}`, {
                    method: 'POST'
                });
                if (response.ok) {
                    showToast("Download started in background!");
                    fetchClientStatus();
                } else {
                    const err = await response.text();
                    alert("Download failed: " + err);
                }
            } catch (err) {
                alert("Network error.");
            }
        }

        // Action: Share local file (seeding in place)
        async function handleShareFile(e) {
            e.preventDefault();
            const filepath = document.getElementById('filepath').value;
            const pieceSize = parseInt(document.getElementById('piece-size').value);

            try {
                const response = await fetch('/api/create_torrent', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ filepath, piece_size: pieceSize })
                });

                if (response.ok) {
                    showToast("File hashing started and seeding!");
                    document.getElementById('filepath').value = '';
                    fetchClientStatus();
                    fetchTrackerTorrents();
                } else {
                    const err = await response.text();
                    alert("Sharing failed: " + err);
                }
            } catch (err) {
                alert("Network error.");
            }
        }

        // Action: Change tracker
        async function handleTrackerChange(e) {
            e.preventDefault();
            const url = document.getElementById('tracker-input').value;

            try {
                const response = await fetch('/api/change_tracker', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ tracker_url: url })
                });

                if (response.ok) {
                    showToast("Tracker updated successfully!");
                    fetchClientStatus();
                    fetchTrackerTorrents();
                } else {
                    alert("Failed to update tracker.");
                }
            } catch (err) {
                alert("Network error.");
            }
        }

        // Initialize and schedule
        fetchClientStatus();
        fetchTrackerTorrents();
        setInterval(fetchClientStatus, 2000);
        setInterval(fetchTrackerTorrents, 5000);
    </script>
</body>
</html>
"""

# Helper: Send custom JSON frame
def send_msg(sock, event_dict, payload_bytes=None):
    header = json.dumps(event_dict).encode('utf-8') + b'\n'
    sock.sendall(header)
    if payload_bytes:
        sock.sendall(payload_bytes)

# Helper: Receive custom JSON frame
def recv_msg(sock):
    header_bytes = b''
    while True:
        try:
            chunk = sock.recv(1)
        except Exception:
            return None, None
        if not chunk:
            return None, None
        if chunk == b'\n':
            break
        header_bytes += chunk
    
    try:
        event = json.loads(header_bytes.decode('utf-8'))
    except Exception:
        return None, None
    
    payload = None
    if event.get('event') == 'piece':
        length = event.get('length')
        payload = b''
        while len(payload) < length:
            try:
                chunk = sock.recv(min(length - len(payload), 65536))
            except Exception:
                return None, None
            if not chunk:
                return None, None
            payload += chunk
            
    return event, payload

# HTTP Announce to Tracker
def announce_to_tracker(torrent, event=None):
    with torrent['lock']:
        # Calculate remaining bytes
        left = 0
        for idx, has in enumerate(torrent['bitfield']):
            if not has:
                if idx == len(torrent['bitfield']) - 1:
                    left += torrent['length'] - (idx * torrent['piece_length'])
                else:
                    left += torrent['piece_length']

        params = {
            'info_hash': torrent['info_hash'],
            'peer_id': MY_PEER_ID,
            'port': SEEDER_PORT,
            'downloaded': torrent['downloaded'],
            'uploaded': torrent['uploaded'],
            'left': left
        }
        if event:
            params['event'] = event

    url = f"{TRACKER_URL}/announce?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=3) as response:
        return json.loads(response.read().decode('utf-8'))

# HTTP Announcer loop for all seeding / active files
def announcer_loop():
    while True:
        with lock:
            active_torrents = list(local_downloads.values())
        
        for torrent in active_torrents:
            try:
                announce_to_tracker(torrent)
            except Exception:
                pass
        
        time.sleep(15)

# Calculate download and upload speeds dynamically
def speed_calculator_loop():
    while True:
        time.sleep(1.0)
        with lock:
            for torrent in local_downloads.values():
                with torrent['lock']:
                    torrent['speed_down'] = torrent['downloaded_delta']
                    torrent['speed_up'] = torrent['uploaded_delta']
                    torrent['downloaded_delta'] = 0
                    torrent['uploaded_delta'] = 0

# P2P Seeder Socket Connection Handler
def handle_incoming_peer(conn, addr):
    conn.settimeout(10)
    try:
        # 1. Read Handshake
        event, _ = recv_msg(conn)
        if not event or event.get('event') != 'handshake':
            return
        
        info_hash = event.get('info_hash')
        with lock:
            if info_hash not in local_downloads:
                return
            torrent = local_downloads[info_hash]
            
        # 2. Reply with Handshake
        send_msg(conn, {"event": "handshake", "info_hash": info_hash, "peer_id": MY_PEER_ID})
        
        # 3. Exchange Bitfield
        with torrent['lock']:
            my_bitfield = [1 if b else 0 for b in torrent['bitfield']]
        send_msg(conn, {"event": "bitfield", "pieces": my_bitfield})
        
        # 4. Message loop
        while True:
            event, payload = recv_msg(conn)
            if not event:
                break
            
            ev_type = event.get('event')
            if ev_type == 'request':
                idx = event.get('index')
                
                with torrent['lock']:
                    if idx >= len(torrent['bitfield']) or not torrent['bitfield'][idx]:
                        continue
                    
                    filepath = torrent['download_path']
                    piece_length = torrent['piece_length']
                    file_size = torrent['length']
                    
                    seek_pos = idx * piece_length
                    read_len = min(piece_length, file_size - seek_pos)
                    
                    with open(filepath, 'rb') as f:
                        f.seek(seek_pos)
                        data = f.read(read_len)
                        
                # Send back the binary piece
                send_msg(conn, {"event": "piece", "index": idx, "length": len(data)}, payload_bytes=data)
                
                with torrent['lock']:
                    torrent['uploaded'] += len(data)
                    torrent['uploaded_delta'] += len(data)
                    
            elif ev_type == 'interested':
                send_msg(conn, {"event": "unchoke"})
                
    except Exception:
        pass
    finally:
        conn.close()

# P2P Seeder Listener Daemon
def seeder_listener_daemon():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    global SEEDER_PORT
    port = 6881
    while port < 6900:
        try:
            s.bind(('0.0.0.0', port))
            break
        except Exception:
            port += 1
    SEEDER_PORT = port
    s.listen(10)
    
    while True:
        try:
            conn, addr = s.accept()
            threading.Thread(target=handle_incoming_peer, args=(conn, addr), daemon=True).start()
        except Exception:
            pass

# P2P Worker: Downloads pieces in parallel from a specific peer
def peer_downloader_worker(torrent, peer):
    peer_ip = peer['ip']
    peer_port = peer['port']
    info_hash = torrent['info_hash']
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(5)
    try:
        s.connect((peer_ip, peer_port))
        
        # 1. Send Handshake
        send_msg(s, {"event": "handshake", "info_hash": info_hash, "peer_id": MY_PEER_ID})
        
        # 2. Get Handshake
        event, _ = recv_msg(s)
        if not event or event.get('event') != 'handshake' or event.get('info_hash') != info_hash:
            return
            
        # 3. Get Peer Bitfield
        event, _ = recv_msg(s)
        if not event or event.get('event') != 'bitfield':
            return
        peer_bitfield = event.get('pieces')
        
        # 4. Send our Bitfield
        with torrent['lock']:
            my_bitfield = [1 if b else 0 for b in torrent['bitfield']]
        send_msg(s, {"event": "bitfield", "pieces": my_bitfield})
        
        # 5. Send Interested and read unchoke
        send_msg(s, {"event": "interested"})
        recv_msg(s) # Skip reading unchoke validation for simplicity
        
        # 6. Request loops
        while True:
            # Check if fully finished
            with torrent['lock']:
                if all(torrent['bitfield']):
                    break
            
            # Find a piece this peer has, we need, and not downloading
            piece_idx = -1
            with torrent['lock']:
                for idx in range(len(torrent['bitfield'])):
                    if not torrent['bitfield'][idx] and idx < len(peer_bitfield) and peer_bitfield[idx]:
                        if idx not in pieces_in_progress:
                            piece_idx = idx
                            pieces_in_progress.add(piece_idx)
                            break
            
            if piece_idx == -1:
                # No pieces to get from this peer
                time.sleep(1)
                continue
            
            try:
                # Request piece
                send_msg(s, {"event": "request", "index": piece_idx})
                
                # Receive piece
                event, payload = recv_msg(s)
                if not event or event.get('event') != 'piece' or event.get('index') != piece_idx:
                    raise Exception("Corrupt peer chunk data")
                
                # Validate SHA-256 Hash
                expected_hash = torrent['pieces'][piece_idx]
                actual_hash = hashlib.sha256(payload).hexdigest()
                
                if actual_hash == expected_hash:
                    # Write piece block to correct byte index offset
                    seek_pos = piece_idx * torrent['piece_length']
                    with torrent['lock']:
                        with open(torrent['download_path'], 'r+b') as f:
                            f.seek(seek_pos)
                            f.write(payload)
                        torrent['bitfield'][piece_idx] = True
                        torrent['downloaded'] += len(payload)
                        torrent['downloaded_delta'] += len(payload)
                else:
                    raise Exception("Hash verification mismatch")
                    
            except Exception:
                # Re-queue piece
                raise
            finally:
                with torrent['lock']:
                    if piece_idx in pieces_in_progress:
                        pieces_in_progress.remove(piece_idx)
                        
            time.sleep(0.01) # Cooperate with network
            
    except Exception:
        pass
    finally:
        s.close()

# P2P Download Coordination Thread
def download_coordinator_thread(info_hash):
    active_workers = {}  # peer_id -> Thread
    
    while True:
        with lock:
            if info_hash not in local_downloads:
                break
            torrent = local_downloads[info_hash]
            
            # Stop if download complete
            with torrent['lock']:
                is_complete = all(torrent['bitfield'])
                if is_complete:
                    torrent['status'] = 'seeding'
                    print(f"[Client] Download of '{torrent['name']}' finished!")
                    try:
                        announce_to_tracker(torrent, event='completed')
                    except Exception:
                        pass
                    break
        
        # Query tracker for peers
        peers_list = []
        try:
            tracker_response = announce_to_tracker(torrent)
            peers_list = tracker_response.get('peers', [])
        except Exception:
            pass
        
        # Connect to newly discovered peers
        for peer in peers_list:
            pid = peer['peer_id']
            if pid not in active_workers:
                t = threading.Thread(target=peer_downloader_worker, args=(torrent, peer), daemon=True)
                active_workers[pid] = t
                t.start()
                
        # Clean finished worker threads
        for pid in list(active_workers.keys()):
            if not active_workers[pid].is_alive():
                del active_workers[pid]
                
        with torrent['lock']:
            torrent['peers_available'] = len(peers_list)
            torrent['peers_connected'] = len(active_workers)
            
        time.sleep(5)

# Client Local UI Server Request Handlers
class ClientRequestHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass

    def send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        # Serve Client UI Dashboard
        if path == '/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(DASHBOARD_HTML.encode('utf-8'))

        # GET /api/status - Get status of downloads and client info
        elif path == '/api/status':
            # Check if tracker is online
            tracker_online = False
            try:
                with urllib.request.urlopen(f"{TRACKER_URL}/torrents", timeout=2) as r:
                    if r.status == 200:
                        tracker_online = True
            except Exception:
                pass

            with lock:
                downloads_list = []
                for ih, t in local_downloads.items():
                    with t['lock']:
                        completed = sum(1 for has in t['bitfield'] if has)
                        total = len(t['bitfield'])
                        progress = (completed / total) * 100 if total > 0 else 0
                        downloads_list.append({
                            'info_hash': ih,
                            'name': t['name'],
                            'length': t['length'],
                            'downloaded': t['downloaded'],
                            'uploaded': t['uploaded'],
                            'speed_down': t['speed_down'],
                            'speed_up': t['speed_up'],
                            'progress': progress,
                            'status': t['status'],
                            'peers_connected': t['peers_connected'],
                            'peers_available': t['peers_available']
                        })

            status = {
                'peer_id': MY_PEER_ID,
                'seeder_port': SEEDER_PORT,
                'tracker_url': TRACKER_URL,
                'tracker_online': tracker_online,
                'downloads': downloads_list
            }

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(status).encode('utf-8'))

        # GET /api/tracker_torrents - Proxy to retrieve torrents list from Wi-Fi tracker
        elif path == '/api/tracker_torrents':
            try:
                req = urllib.request.Request(f"{TRACKER_URL}/torrents")
                with urllib.request.urlopen(req, timeout=3) as r:
                    torrents_data = r.read()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(torrents_data)
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(f"Tracker offline: {str(e)}".encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        # POST /api/change_tracker - Alter tracker address
        if path == '/api/change_tracker':
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length)
            try:
                data = json.loads(post_data.decode('utf-8'))
                new_url = data.get('tracker_url')
                if not new_url.startswith('http'):
                    new_url = "http://" + new_url
                global TRACKER_URL
                TRACKER_URL = new_url
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"Success")
            except Exception:
                self.send_response(400)
                self.end_headers()

        # POST /api/create_torrent - Hashing and sharing local file in place
        elif path == '/api/create_torrent':
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length)
            
            try:
                data = json.loads(post_data.decode('utf-8'))
                filepath = data.get('filepath')
                piece_size = int(data.get('piece_size', 524288))
                
                # Check path
                if not os.path.exists(filepath):
                    self.send_response(400)
                    self.send_header('Content-Type', 'text/plain')
                    self.end_headers()
                    self.wfile.write(b"File not found on system path")
                    return
                
                file_size = os.path.getsize(filepath)
                filename = os.path.basename(filepath)
                
                print(f"[Client] Hashing file: {filename} ({file_size} bytes)...")
                pieces = []
                with open(filepath, 'rb') as f:
                    while True:
                        chunk = f.read(piece_size)
                        if not chunk:
                            break
                        pieces.append(hashlib.sha256(chunk).hexdigest())
                
                info_dict = {
                    'name': filename,
                    'length': file_size,
                    'piece_length': piece_size,
                    'pieces': pieces
                }
                
                info_bytes = json.dumps(info_dict, sort_keys=True).encode('utf-8')
                info_hash = hashlib.sha256(info_bytes).hexdigest()
                
                wtorrent = {
                    'info_hash': info_hash,
                    'info': info_dict,
                    'tracker_url': TRACKER_URL
                }
                
                # Save .wtorrent metadata file
                metadata_path = f"./torrents/{filename}.wtorrent"
                with open(metadata_path, 'w') as f:
                    json.dump(wtorrent, f, indent=2)
                
                # Send metadata to the tracker
                req = urllib.request.Request(
                    f"{TRACKER_URL}/upload",
                    data=json.dumps(wtorrent).encode('utf-8'),
                    headers={'Content-Type': 'application/json'}
                )
                with urllib.request.urlopen(req, timeout=4) as response:
                    if response.status != 200:
                        raise Exception("Tracker refused metainfo registration")
                
                # Start seeding
                with lock:
                    local_downloads[info_hash] = {
                        'info_hash': info_hash,
                        'name': filename,
                        'length': file_size,
                        'piece_length': piece_size,
                        'pieces': pieces,
                        'bitfield': [True] * len(pieces),
                        'download_path': filepath,
                        'status': 'seeding',
                        'downloaded': file_size,
                        'uploaded': 0,
                        'downloaded_delta': 0,
                        'uploaded_delta': 0,
                        'speed_down': 0.0,
                        'speed_up': 0.0,
                        'peers_connected': 0,
                        'peers_available': 0,
                        'lock': threading.Lock()
                    }
                
                print(f"[Client] Instantly seeding shared file: {filename}")
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"info_hash": info_hash}).encode('utf-8'))
                
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(f"Failed to share: {str(e)}".encode('utf-8'))

        # POST /api/download_from_tracker?info_hash=...
        elif path == '/api/download_from_tracker':
            info_hash = query.get('info_hash', [None])[0]
            if not info_hash:
                self.send_response(400)
                self.end_headers()
                return
            
            with lock:
                if info_hash in local_downloads:
                    self.send_response(400)
                    self.send_header('Content-Type', 'text/plain')
                    self.end_headers()
                    self.wfile.write(b"Download already exists")
                    return
            
            try:
                # 1. Download metainfo from tracker
                req = urllib.request.Request(f"{TRACKER_URL}/download_torrent?info_hash={info_hash}")
                with urllib.request.urlopen(req, timeout=4) as response:
                    torrent_data = json.loads(response.read().decode('utf-8'))
                
                info = torrent_data['info']
                filename = info['name']
                file_size = info['length']
                piece_length = info['piece_length']
                pieces = info['pieces']
                
                download_path = f"./downloads/{filename}"
                
                # 2. Write metadata locally
                with open(f"./torrents/{filename}.wtorrent", 'w') as f:
                    json.dump(torrent_data, f, indent=2)
                
                # 3. Preallocate file
                with open(download_path, 'wb') as f:
                    f.truncate(file_size)
                    
                # 4. Initialize Local Torrent Status
                with lock:
                    local_downloads[info_hash] = {
                        'info_hash': info_hash,
                        'name': filename,
                        'length': file_size,
                        'piece_length': piece_length,
                        'pieces': pieces,
                        'bitfield': [False] * len(pieces),
                        'download_path': download_path,
                        'status': 'downloading',
                        'downloaded': 0,
                        'uploaded': 0,
                        'downloaded_delta': 0,
                        'uploaded_delta': 0,
                        'speed_down': 0.0,
                        'speed_up': 0.0,
                        'peers_connected': 0,
                        'peers_available': 0,
                        'lock': threading.Lock()
                    }
                
                # 5. Launch Download Coordinator Thread
                threading.Thread(target=download_coordinator_thread, args=(info_hash,), daemon=True).start()
                
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(b"Download started")
                
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(f"Failed to load metadata: {str(e)}".encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True

def main():
    print("=" * 60)
    print(f"                 WiFiTorrent Peer Client ({MY_PEER_ID})")
    print("=" * 60)
    print(f" Connecting to Local Tracker: {TRACKER_URL}")
    
    # 1. Start Seeder Listener Daemon (Incoming TCP peer transfers)
    seeder_thread = threading.Thread(target=seeder_listener_daemon, daemon=True)
    seeder_thread.start()
    
    # 2. Start Tracker Periodic Announcer Loop
    announcer_thread = threading.Thread(target=announcer_loop, daemon=True)
    announcer_thread.start()

    # 3. Start Transfer Speed Calculator Loop
    speed_thread = threading.Thread(target=speed_calculator_loop, daemon=True)
    speed_thread.start()

    # 4. Bind and Run Client local Web Controller Server
    global CLIENT_PORT
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    while CLIENT_PORT < 8150:
        try:
            s.bind(('0.0.0.0', CLIENT_PORT))
            s.close()
            break
        except Exception:
            CLIENT_PORT += 1

    server_thread = threading.Thread(
        target=lambda: ThreadingHTTPServer(('0.0.0.0', CLIENT_PORT), ClientRequestHandler).serve_forever(),
        daemon=True
    )
    server_thread.start()
    
    time.sleep(1) # Allow port bindings to register
    print(f" Client Dashboard Interface: http://localhost:{CLIENT_PORT}")
    print("-" * 60)
    
    # Automatically launch client UI in standard web browser
    if not os.environ.get("SKIP_BROWSER"):
        try:
            webbrowser.open(f"http://localhost:{CLIENT_PORT}")
        except Exception:
            pass
        
    try:
        # Keep client main thread alive
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[Client] Shutting down peer client. Goodbye!")
        sys.exit(0)

if __name__ == '__main__':
    main()
