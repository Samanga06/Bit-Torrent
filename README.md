# WiFiTorrent

WiFiTorrent is a lightweight, zero-dependency peer-to-peer (P2P) local network file-sharing application written in Python. It mimics the core mechanics of BitTorrent (file hashing, chunk-based downloading, swarming, and tracker announcements) to allow high-speed, decentralized file transfers between devices on the same Wi-Fi network.

---

## Architecture: Client vs. Tracker

### 1. The Tracker (`tracker.py`)
The **Tracker** is the central coordinator of the P2P network.
* **Registry & Coordination**: It keeps track of which files are currently being shared (via `.wtorrent` metadata files) and which peers are currently seeding or downloading those files (the "swarms").
* **Peer Exchange**: When a client wants to download or seed a file, it "announces" itself to the tracker. The tracker responds with a list of other active peers in the swarm for that file.
* **No File Hosting**: The tracker **never** downloads, uploads, or stores the actual shared files. It only handles metadata and connection mapping.
* **Dashboard**: The tracker serves a beautiful network-wide dashboard showcasing active torrents, online peers, and network traffic.

### 2. The Client (`client.py`)
The **Client** is the peer node that actually performs the file transfers.
* **File Hashing & Chunking**: When you share a file, the client splits it into equal-sized chunks (pieces) and hashes each piece using SHA-256. This creates a `.wtorrent` metainfo file registered with the tracker.
* **P2P Transfers**: Clients connect directly to one another via TCP sockets. They exchange "bitfields" (maps of which pieces they have) and request missing chunks in parallel from multiple peers.
* **Local Dashboard**: Each client runs a local web controller dashboard (`http://localhost:8081` etc.) where you can monitor downloads/uploads, seed new files, or fetch files from the Wi-Fi registry.

---

## Key Improvements & Design Changes

1. **Dynamic IP Resolution**:
   - Replaced a hardcoded IP in `client.py` with dynamic network IP auto-detection.
   - The client now automatically locates the tracker on the local Wi-Fi interface (or falls back to localhost if offline) without manual configuration.
2. **Headless Dashboard Mode**:
   - Added support for the `SKIP_BROWSER` environment variable so clients can spin up without launching standard browser tabs (ideal for headless servers or test automation).
3. **Automated Integration Testing**:
   - Transformed `test_p2p.py` into a fully automated, self-contained harness.
   - Running the test now programmatically handles the lifecycles of the Tracker, Client 1 (Seeder), and Client 2 (Downloader), including a safe shutdown cleanup of all background processes.

---

## How to Build & Run WiFiTorrent

Since WiFiTorrent is built using standard Python libraries, there are **no external package dependencies** (no `pip install` required).

### Prerequisites
- Python 3.9+ installed on your system.

---

### Step 1: Start the Tracker
Run the tracker in your terminal:
```bash
python3 tracker.py
```
This will start the coordination server. It will detect your local network IP (e.g., `192.168.29.52`) and print the URL:
* **Tracker Dashboard**: `http://localhost:8000` (or `http://<YOUR_IP>:8000` for other devices)

---

### Step 2: Start the Seed Client (Client 1)
Run your first client:
```bash
python3 client.py
```
* The client dashboard will launch automatically in your browser at `http://localhost:8081`.
* Enter an absolute path of a local file to share it. The client will hash the file, upload the metadata to the tracker, and begin seeding.

---

### Step 3: Start a Downloader Client (Client 2)

#### Option A: On the same machine (Multi-port)
Open another terminal tab and run:
```bash
python3 client.py
```
The client will detect that port `8081` is occupied and bind to `8082`.
- Open `http://localhost:8082` in your browser.
- Under **"Available on Wi-Fi"**, you will see the files registered on the tracker.
- Click **"Get File"** to begin downloading.

#### Option B: On another computer (Same Wi-Fi network)
1. On the second device, download the client script from the tracker:
   ```bash
   curl -O http://<TRACKER_IP>:8000/client.py
   ```
2. Start the client:
   ```bash
   python3 client.py
   ```
3. Open `http://localhost:8081` on the second device, view the available file registry, and click **"Get File"**.

---

## Running Automated P2P Tests

You can run the fully automated integration test suite to verify the client, tracker, and multi-peer downloading mechanics in a headless sandbox:

```bash
python3 test_p2p.py
```
This script will:
1. Create a dummy 5MB test file.
2. Spin up the tracker and Client 1 (Seeder) in the background.
3. Command Client 1 to seed the file.
4. Spin up Client 2 (Downloader).
5. Download the file, check SHA-256 integrity, and cleanly terminate all background services.
