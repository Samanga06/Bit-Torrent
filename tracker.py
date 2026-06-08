import socket
import threading
import time
import json
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
import os
import sys

# Tracker State Registries
torrents = {}  # info_hash (hex) -> torrent_metadata (dict)
swarms = {}    # info_hash (hex) -> { peer_id: peer_info_dict }
lock = threading.Lock()

def get_local_ip():
    """Dynamically detects the current IP address of this computer on the local network."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        if not ip.startswith('127.'):
            return ip
    except Exception:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if not ip.startswith('127.'):
            return ip
    except Exception:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith('127.'):
                return ip
    except Exception:
        pass
    return '127.0.0.1'

TRACKER_IP = get_local_ip()
TRACKER_PORT = 8000

# HTML, CSS, JS Dashboard embedded directly as a string literal
DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>WiFiTorrent Tracker Dashboard</title>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <script src="https://unpkg.com/feather-icons"></script>
    <style>
        :root {
            --bg-color: #080c14;
            --card-bg: rgba(17, 25, 40, 0.65);
            --card-border: rgba(255, 255, 255, 0.08);
            --primary-gradient: linear-gradient(135deg, #6366f1 0%, #a855f7 100%);
            --accent-color: #8b5cf6;
            --accent-hover: #7c3aed;
            --success-color: #10b981;
            --warning-color: #f59e0b;
            --text-primary: #f3f4f6;
            --text-secondary: #9ca3af;
            --text-muted: #6b7280;
            --neon-shadow: 0 0 20px rgba(99, 102, 241, 0.25);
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
                radial-gradient(at 0% 0%, rgba(99, 102, 241, 0.15) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(168, 85, 247, 0.15) 0px, transparent 50%);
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

        @keyframes pulse {
            0% { transform: scale(0.9); opacity: 0.7; }
            50% { transform: scale(1.2); opacity: 1; box-shadow: 0 0 12px var(--success-color); }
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
            padding: 1.5rem;
            backdrop-filter: blur(12px);
            display: flex;
            align-items: center;
            justify-content: space-between;
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        }

        .stat-card:hover {
            transform: translateY(-4px);
            border-color: rgba(99, 102, 241, 0.3);
            box-shadow: 0 10px 20px -10px rgba(99, 102, 241, 0.15);
        }

        .stat-info h3 {
            font-size: 0.875rem;
            color: var(--text-secondary);
            font-weight: 500;
            margin-bottom: 0.5rem;
        }

        .stat-info p {
            font-size: 1.75rem;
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
            grid-template-columns: 2fr 1fr;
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

        /* Torrent List & Tables */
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
        }

        tr:last-child td {
            border-bottom: none;
        }

        tr:hover td {
            background: rgba(255, 255, 255, 0.01);
        }

        .torrent-name {
            font-weight: 600;
            color: var(--text-primary);
            max-width: 250px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }

        .hash-badge {
            font-family: monospace;
            font-size: 0.75rem;
            background: rgba(255, 255, 255, 0.05);
            padding: 0.2rem 0.5rem;
            border-radius: 6px;
            color: var(--text-secondary);
        }

        .badge {
            display: inline-flex;
            align-items: center;
            padding: 0.25rem 0.75rem;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 600;
            gap: 0.25rem;
        }

        .badge-seeder {
            background: rgba(16, 185, 129, 0.1);
            color: var(--success-color);
            border: 1px solid rgba(16, 185, 129, 0.2);
        }

        .badge-leecher {
            background: rgba(245, 158, 11, 0.1);
            color: var(--warning-color);
            border: 1px solid rgba(245, 158, 11, 0.2);
        }

        .empty-state {
            text-align: center;
            padding: 3rem 1rem;
            color: var(--text-muted);
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 0.75rem;
        }

        .empty-state svg {
            width: 48px;
            height: 48px;
            stroke-width: 1.5;
        }

        /* Action Buttons */
        .btn {
            background: var(--primary-gradient);
            color: #fff;
            border: none;
            padding: 0.625rem 1.25rem;
            border-radius: 10px;
            font-size: 0.875rem;
            font-weight: 600;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            gap: 0.5rem;
            transition: all 0.2s ease;
            text-decoration: none;
            box-shadow: 0 4px 12px rgba(99, 102, 241, 0.2);
        }

        .btn:hover {
            opacity: 0.95;
            transform: translateY(-1px);
            box-shadow: 0 6px 16px rgba(99, 102, 241, 0.3);
        }

        .btn-secondary {
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--card-border);
            color: var(--text-primary);
            box-shadow: none;
        }

        .btn-secondary:hover {
            background: rgba(255, 255, 255, 0.08);
            box-shadow: none;
        }

        /* Guide Card Styling */
        .guide-box {
            background: rgba(255, 255, 255, 0.02);
            border: 1px solid var(--card-border);
            border-radius: 12px;
            padding: 1.25rem;
            display: flex;
            flex-direction: column;
            gap: 0.75rem;
        }

        .guide-step {
            display: flex;
            align-items: flex-start;
            gap: 0.75rem;
            font-size: 0.875rem;
        }

        .step-num {
            background: rgba(99, 102, 241, 0.15);
            color: var(--accent-color);
            font-weight: 700;
            border-radius: 50%;
            width: 24px;
            height: 24px;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            font-size: 0.75rem;
        }

        .code-block {
            background: #04060a;
            border: 1px solid rgba(255, 255, 255, 0.05);
            border-radius: 8px;
            padding: 0.75rem 1rem;
            font-family: monospace;
            font-size: 0.8125rem;
            color: var(--accent-color);
            position: relative;
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-top: 0.25rem;
            word-break: break-all;
        }

        .copy-btn {
            background: transparent;
            border: none;
            color: var(--text-secondary);
            cursor: pointer;
            padding: 0.25rem;
            border-radius: 4px;
            transition: all 0.2s ease;
        }

        .copy-btn:hover {
            color: var(--text-primary);
            background: rgba(255, 255, 255, 0.05);
        }

        /* Upload Panel */
        .upload-area {
            border: 2px dashed rgba(255, 255, 255, 0.15);
            border-radius: 12px;
            padding: 2rem 1rem;
            text-align: center;
            cursor: pointer;
            transition: all 0.2s ease;
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 0.5rem;
            background: rgba(255, 255, 255, 0.01);
        }

        .upload-area:hover {
            border-color: var(--accent-color);
            background: rgba(99, 102, 241, 0.02);
        }

        .upload-area svg {
            color: var(--text-muted);
            width: 32px;
            height: 32px;
            margin-bottom: 0.25rem;
        }

        #file-input {
            display: none;
        }

        /* Notification Toast */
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
                    <i data-feather="radio"></i>
                </div>
                <div class="logo-title">
                    <h1>WiFiTorrent</h1>
                    <p>Local Tracker Server</p>
                </div>
            </div>
            <div class="server-badge">
                <span class="pulse-dot"></span>
                <span>Active on <strong id="tracker-address">127.0.0.1:8000</strong></span>
            </div>
        </header>

        <!-- Stats Grid -->
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-info">
                    <h3>Active Torrents</h3>
                    <p id="stat-torrents">0</p>
                </div>
                <div class="stat-icon"><i data-feather="file-text"></i></div>
            </div>
            <div class="stat-card">
                <div class="stat-info">
                    <h3>Online Peers</h3>
                    <p id="stat-peers">0</p>
                </div>
                <div class="stat-icon"><i data-feather="users"></i></div>
            </div>
            <div class="stat-card">
                <div class="stat-info">
                    <h3>Swarm Seeders</h3>
                    <p id="stat-seeders">0</p>
                </div>
                <div class="stat-icon"><i data-feather="arrow-up-circle"></i></div>
            </div>
            <div class="stat-card">
                <div class="stat-info">
                    <h3>Total Network Traffic</h3>
                    <p id="stat-traffic">0 MB</p>
                </div>
                <div class="stat-icon"><i data-feather="activity"></i></div>
            </div>
        </div>

        <!-- Main Workspace -->
        <div class="dashboard-grid">
            <!-- Left Panel: Shared Torrents -->
            <div class="section-card">
                <div class="section-header">
                    <h2><i data-feather="database"></i> Shared Files Registry</h2>
                    <a href="/client.py" class="btn btn-secondary btn-sm"><i data-feather="download"></i> Download client.py</a>
                </div>
                <div class="table-container">
                    <table id="torrents-table">
                        <thead>
                            <tr>
                                <th>File Name</th>
                                <th>File Size</th>
                                <th>Info Hash</th>
                                <th>Peers</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody id="torrents-body">
                            <!-- Injected dynamically -->
                        </tbody>
                    </table>
                </div>
                <div class="empty-state" id="torrents-empty">
                    <i data-feather="folder-plus"></i>
                    <p>No files are currently registered on the tracker.</p>
                    <p style="font-size: 0.8125rem; color: var(--text-muted);">Seed a file using the WiFiTorrent client to register it here!</p>
                </div>
            </div>

            <!-- Right Panel: Connection Info & Upload -->
            <div style="display: flex; flex-direction: column; gap: 2rem;">
                <!-- Connection Instructions -->
                <div class="section-card" style="padding: 1.5rem;">
                    <div class="section-header">
                        <h2><i data-feather="help-circle"></i> Quick Connect Guide</h2>
                    </div>
                    <p style="font-size: 0.875rem; color: var(--text-secondary); line-height: 1.5;">
                        Share files with anyone on the same Wi-Fi. Run the lightweight client on any computer.
                    </p>
                    <div class="guide-box">
                        <div class="guide-step">
                            <span class="step-num">1</span>
                            <div>
                                <p style="font-weight: 500;">Download the Client</p>
                                <p style="font-size: 0.75rem; color: var(--text-muted); margin-bottom: 0.25rem;">Run in terminal on the peer computer:</p>
                                <div class="code-block">
                                    <span id="cmd-download">curl -O http://127.0.0.1:8000/client.py</span>
                                    <button class="copy-btn" onclick="copyText('cmd-download')"><i data-feather="clipboard" style="width: 14px; height: 14px;"></i></button>
                                </div>
                            </div>
                        </div>
                        <div class="guide-step">
                            <span class="step-num">2</span>
                            <div>
                                <p style="font-weight: 500;">Run the Client</p>
                                <p style="font-size: 0.75rem; color: var(--text-muted); margin-bottom: 0.25rem;">Execute Python client script:</p>
                                <div class="code-block">
                                    <span id="cmd-run">python client.py</span>
                                    <button class="copy-btn" onclick="copyText('cmd-run')"><i data-feather="clipboard" style="width: 14px; height: 14px;"></i></button>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Web Metadata Upload -->
                <div class="section-card" style="padding: 1.5rem;">
                    <div class="section-header">
                        <h2><i data-feather="upload-cloud"></i> Register Metainfo</h2>
                    </div>
                    <div class="upload-area" onclick="document.getElementById('file-input').click()">
                        <i data-feather="file-plus"></i>
                        <p style="font-size: 0.875rem; font-weight: 500;">Click to upload a .wtorrent file</p>
                        <p style="font-size: 0.75rem; color: var(--text-muted);">Registers metadata manually on tracker</p>
                    </div>
                    <input type="file" id="file-input" accept=".wtorrent" onchange="handleFileSelect(event)">
                </div>

                <!-- Connected Swarm Peers -->
                <div class="section-card" style="padding: 1.5rem;">
                    <div class="section-header">
                        <h2><i data-feather="users"></i> Active Peer Map</h2>
                    </div>
                    <div class="table-container">
                        <table id="peers-table">
                            <thead>
                                <tr>
                                    <th>IP / Port</th>
                                    <th>File (Torrent)</th>
                                    <th>Status</th>
                                </tr>
                            </thead>
                            <tbody id="peers-body">
                                <!-- Injected dynamically -->
                            </tbody>
                        </table>
                    </div>
                    <div class="empty-state" id="peers-empty" style="padding: 1.5rem 0;">
                        <p style="font-size: 0.8125rem;">No active peers online.</p>
                    </div>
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
        const trackerHost = window.location.host;
        document.getElementById('tracker-address').innerText = trackerHost;
        document.getElementById('cmd-download').innerText = `curl -O http://${trackerHost}/client.py`;

        function formatBytes(bytes, decimals = 2) {
            if (bytes === 0) return '0 Bytes';
            const k = 1024;
            const dm = decimals < 0 ? 0 : decimals;
            const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
        }

        function copyText(elementId) {
            const text = document.getElementById(elementId).innerText;
            navigator.clipboard.writeText(text).then(() => {
                showToast("Command copied to clipboard!");
            });
        }

        function showToast(message) {
            const toast = document.getElementById('toast');
            document.getElementById('toast-message').innerText = message;
            toast.classList.add('show');
            setTimeout(() => {
                toast.classList.remove('show');
            }, 3000);
        }

        // Fetch tracker statistics and update dashboard
        async function fetchStats() {
            try {
                const response = await fetch('/api/stats');
                if (!response.ok) return;
                const data = await response.json();

                // Update cards
                document.getElementById('stat-torrents').innerText = data.torrents_count;
                document.getElementById('stat-peers').innerText = data.peers_count;
                
                let seedersCount = 0;
                let totalTraffic = 0;

                // Build Torrents Table
                const torrentsBody = document.getElementById('torrents-body');
                if (data.torrents.length === 0) {
                    torrentsBody.innerHTML = '';
                    document.getElementById('torrents-empty').style.display = 'flex';
                } else {
                    document.getElementById('torrents-empty').style.display = 'none';
                    torrentsBody.innerHTML = data.torrents.map(t => {
                        seedersCount += t.seeders;
                        return `
                            <tr>
                                <td>
                                    <div class="torrent-name" title="${t.name}">${t.name}</div>
                                </td>
                                <td>${formatBytes(t.length)}</td>
                                <td><span class="hash-badge" title="${t.info_hash}">${t.info_hash.substring(0, 12)}...</span></td>
                                <td>
                                    <span class="badge badge-seeder"><i data-feather="arrow-up" style="width: 10px; height: 10px;"></i> ${t.seeders}</span>
                                    <span class="badge badge-leecher"><i data-feather="arrow-down" style="width: 10px; height: 10px;"></i> ${t.leechers}</span>
                                </td>
                                <td>
                                    <a href="/download_torrent?info_hash=${t.info_hash}" class="btn btn-secondary btn-sm" style="padding: 0.35rem 0.75rem; font-size: 0.75rem;">
                                        <i data-feather="download" style="width: 12px; height: 12px;"></i> Get Metainfo
                                    </a>
                                </td>
                            </tr>
                        `;
                    }).join('');
                }

                document.getElementById('stat-seeders').innerText = seedersCount;

                // Build Peers Table
                const peersBody = document.getElementById('peers-body');
                if (data.peers.length === 0) {
                    peersBody.innerHTML = '';
                    document.getElementById('peers-empty').style.display = 'flex';
                } else {
                    document.getElementById('peers-empty').style.display = 'none';
                    peersBody.innerHTML = data.peers.map(p => {
                        totalTraffic += p.uploaded + p.downloaded;
                        const isSeeder = p.left === 0;
                        return `
                            <tr>
                                <td>
                                    <span style="font-weight: 500;">${p.ip}:${p.port}</span>
                                </td>
                                <td>
                                    <div class="torrent-name" style="max-width: 120px; font-size: 0.75rem;" title="${p.torrent_name}">${p.torrent_name}</div>
                                </td>
                                <td>
                                    <span class="badge ${isSeeder ? 'badge-seeder' : 'badge-leecher'}">
                                        ${isSeeder ? 'Seeding' : 'Leeching'}
                                    </span>
                                </td>
                            </tr>
                        `;
                    }).join('');
                }

                document.getElementById('stat-traffic').innerText = formatBytes(totalTraffic);
                feather.replace();
            } catch (err) {
                console.error("Error fetching statistics:", err);
            }
        }

        // Handle .wtorrent uploading directly via webpage
        function handleFileSelect(evt) {
            const files = evt.target.files;
            if (!files || files.length === 0) return;
            const file = files[0];

            const reader = new FileReader();
            reader.onload = async function(e) {
                try {
                    const torrentData = JSON.parse(e.target.result);
                    const response = await fetch('/upload', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(torrentData)
                    });
                    if (response.ok) {
                        showToast("Metainfo registered successfully!");
                        fetchStats();
                    } else {
                        const errMsg = await response.text();
                        alert("Failed to upload: " + errMsg);
                    }
                } catch (err) {
                    alert("Invalid .wtorrent file format.");
                }
            };
            reader.readAsText(file);
        }

        // Dynamic refresh
        fetchStats();
        setInterval(fetchStats, 3000);
    </script>
</body>
</html>
"""

class TrackerRequestHandler(BaseHTTPRequestHandler):
    
    def log_message(self, format, *args):
        # Override to prevent clogging CLI log outputs
        pass

    def send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.end_headers()

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        # 1. Tracker Dashboard
        if path == '/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(DASHBOARD_HTML.encode('utf-8'))

        # 2. Serves client.py script for others on the network
        elif path == '/client.py':
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'client.py')
            if os.path.exists(filepath):
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.send_header('Content-Disposition', 'attachment; filename="client.py"')
                self.end_headers()
                with open(filepath, 'rb') as f:
                    self.wfile.write(f.read())
            else:
                self.send_response(404)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(b"client.py not found on tracker server. Ensure it is created.")

        # 3. GET /announce
        elif path == '/announce':
            info_hash = query.get('info_hash', [None])[0]
            peer_id = query.get('peer_id', [None])[0]
            port = query.get('port', [None])[0]
            downloaded = int(query.get('downloaded', ['0'])[0])
            uploaded = int(query.get('uploaded', ['0'])[0])
            left = int(query.get('left', ['0'])[0])
            event = query.get('event', [None])[0]

            if not info_hash or not peer_id or not port:
                self.send_response(400)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(b"Missing parameters: info_hash, peer_id, or port")
                return

            client_ip = self.client_address[0]
            if client_ip == '127.0.0.1' or client_ip == '::1':
                # Force local IP if peer is running on same machine as tracker
                client_ip = TRACKER_IP

            with lock:
                if info_hash not in swarms:
                    swarms[info_hash] = {}
                
                if event == 'stopped':
                    if peer_id in swarms[info_hash]:
                        del swarms[info_hash][peer_id]
                        print(f"[Tracker] Peer '{peer_id}' unregistered from swarm.")
                else:
                    swarms[info_hash][peer_id] = {
                        'ip': client_ip,
                        'port': int(port),
                        'downloaded': downloaded,
                        'uploaded': uploaded,
                        'left': left,
                        'last_seen': time.time()
                    }

                # Construct list of other peers in the swarm
                peers_list = []
                for pid, pinfo in swarms[info_hash].items():
                    if pid != peer_id:
                        peers_list.append({
                            'peer_id': pid,
                            'ip': pinfo['ip'],
                            'port': pinfo['port'],
                            'left': pinfo['left']
                        })

            response = {
                'interval': 15,
                'peers': peers_list
            }

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(json.dumps(response).encode('utf-8'))

        # 4. GET /torrents
        elif path == '/torrents':
            with lock:
                torrent_list = []
                for ih, t in torrents.items():
                    seeders = sum(1 for p in swarms.get(ih, {}).values() if p['left'] == 0)
                    leechers = sum(1 for p in swarms.get(ih, {}).values() if p['left'] > 0)
                    torrent_list.append({
                        'info_hash': ih,
                        'name': t['info']['name'],
                        'length': t['info']['length'],
                        'piece_length': t['info']['piece_length'],
                        'seeders': seeders,
                        'leechers': leechers
                    })

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(json.dumps(torrent_list).encode('utf-8'))

        # 5. GET /download_torrent?info_hash=...
        elif path == '/download_torrent':
            info_hash = query.get('info_hash', [None])[0]
            if not info_hash or info_hash not in torrents:
                self.send_response(404)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(b"Torrent metainfo not found")
                return

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Disposition', f'attachment; filename="{torrents[info_hash]["info"]["name"]}.wtorrent"')
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(json.dumps(torrents[info_hash]).encode('utf-8'))

        # 6. GET /api/stats (Used by Tracker Dashboard)
        elif path == '/api/stats':
            with lock:
                stats = {
                    'torrents_count': len(torrents),
                    'peers_count': sum(len(swarm) for swarm in swarms.values()),
                    'torrents': [
                        {
                            'info_hash': ih,
                            'name': t['info']['name'],
                            'length': t['info']['length'],
                            'seeders': sum(1 for p in swarms.get(ih, {}).values() if p['left'] == 0),
                            'leechers': sum(1 for p in swarms.get(ih, {}).values() if p['left'] > 0),
                            'peers': len(swarms.get(ih, {}))
                        }
                        for ih, t in torrents.items()
                    ],
                    'peers': [
                        {
                            'peer_id': pid,
                            'ip': pinfo['ip'],
                            'port': pinfo['port'],
                            'downloaded': pinfo['downloaded'],
                            'uploaded': pinfo['uploaded'],
                            'left': pinfo['left'],
                            'last_seen_ago': int(time.time() - pinfo['last_seen']),
                            'torrent_name': torrents.get(ih, {}).get('info', {}).get('name', 'Unknown')
                        }
                        for ih, swarm in swarms.items()
                        for pid, pinfo in swarm.items()
                    ]
                }
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(json.dumps(stats).encode('utf-8'))

        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path

        if path == '/upload':
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length)
            
            try:
                torrent_data = json.loads(post_data.decode('utf-8'))
                
                # Validation check
                info_hash = torrent_data.get('info_hash')
                info = torrent_data.get('info')
                if not info_hash or not info or 'name' not in info or 'length' not in info or 'piece_length' not in info or 'pieces' not in info:
                    raise ValueError("Malformed torrent structure")
                
                with lock:
                    torrents[info_hash] = torrent_data
                    if info_hash not in swarms:
                        swarms[info_hash] = {}
                
                print(f"[Tracker] Successfully registered new torrent: {info['name']} ({info_hash[:12]}...)")
                
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.send_cors_headers()
                self.end_headers()
                self.wfile.write(b"Success")
            except Exception as e:
                self.send_response(400)
                self.send_header('Content-Type', 'text/plain')
                self.send_cors_headers()
                self.end_headers()
                self.wfile.write(f"Invalid metainfo file: {str(e)}".encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True

def peer_cleanup_loop():
    """Background loop that removes peers that have timed out (no announce for > 45 seconds)."""
    while True:
        time.sleep(10)
        now = time.time()
        with lock:
            for info_hash in list(swarms.keys()):
                for peer_id in list(swarms[info_hash].keys()):
                    if now - swarms[info_hash][peer_id]['last_seen'] > 45:
                        print(f"[Tracker] Peer '{peer_id}' timed out and was removed from '{info_hash[:12]}...'.")
                        del swarms[info_hash][peer_id]

def main():
    print("=" * 60)
    print("                 WiFiTorrent Local Tracker")
    print("=" * 60)
    print(f" Detected Local Wi-Fi IP: {TRACKER_IP}")
    print(f" Starting Server at: http://{TRACKER_IP}:{TRACKER_PORT}")
    print("-" * 60)

    # Start cleanup thread
    cleanup_thread = threading.Thread(target=peer_cleanup_loop, daemon=True)
    cleanup_thread.start()

    # Start HTTP server
    server = ThreadingHTTPServer(('0.0.0.0', TRACKER_PORT), TrackerRequestHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Tracker] Shutting down tracker server. Goodbye!")
        sys.exit(0)

if __name__ == '__main__':
    main()
