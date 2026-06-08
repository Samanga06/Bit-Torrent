import os
import time
import json
import hashlib
import urllib.request
import subprocess
import sys

def main():
    print("=" * 60)
    print("              WiFiTorrent Automated P2P Tester")
    print("=" * 60)
    
    tracker_proc = None
    client1_proc = None
    client2_proc = None
    
    # 1. Create a 5MB test file with dummy data
    file_path = os.path.abspath("test_large_file.dat")
    print(f"[*] Creating 5MB dummy test file at: {file_path}")
    with open(file_path, "wb") as f:
        # write 5MB of byte data
        f.write(os.urandom(5 * 1024 * 1024))
    
    # Calculate original hash
    with open(file_path, "rb") as f:
        orig_hash = hashlib.sha256(f.read()).hexdigest()
    print(f"[*] Original File SHA-256: {orig_hash}")
    
    info_hash = None
    
    # Set up headless execution environment
    env = os.environ.copy()
    env["SKIP_BROWSER"] = "1"
    
    try:
        # 1a. Start Tracker in background
        print("[*] Starting Tracker in background...")
        tracker_proc = subprocess.Popen(
            [sys.executable, "tracker.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            cwd=os.getcwd()
        )
        time.sleep(2) # Wait for Tracker to bind to 8000
        
        # 1b. Start Client 1 in background (will bind to port 8081)
        print("[*] Starting Client 1 in background...")
        client1_proc = subprocess.Popen(
            [sys.executable, "client.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            cwd=os.getcwd()
        )
        time.sleep(3) # Wait for Client 1 to spin up and bind to 8081

        # 2. Command Client 1 (port 8081) to share this file
        print("[*] Contacting Client 1 (on port 8081) to seed the file...")
        share_payload = {
            "filepath": file_path,
            "piece_size": 262144 # 256KB pieces
        }
        
        req = urllib.request.Request(
            "http://localhost:8081/api/create_torrent",
            data=json.dumps(share_payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            res = json.loads(r.read().decode('utf-8'))
            info_hash = res.get("info_hash")
            
        print(f"[+] Client 1 is now seeding. Info Hash: {info_hash}")
        
    except Exception as e:
        print(f"[-] Failed to command Client 1: {e}")
        # Clean up
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # Terminate any started processes
        for name, proc in [("Client 1", client1_proc), ("Tracker", tracker_proc)]:
            if proc is not None:
                proc.terminate()
        sys.exit(1)
        
    # 3. Start Client 2 in the background. It will auto-bind to CLIENT_PORT=8082
    print("[*] Starting Client 2 in background...")
    client2_proc = subprocess.Popen(
        [sys.executable, "client.py"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=os.getcwd()
    )
    
    time.sleep(3) # Wait for Client 2 to spin up and bind to 8082
    
    # Check if Client 2 is alive
    try:
        req = urllib.request.urlopen("http://localhost:8082/api/status", timeout=2)
        status = json.loads(req.read().decode('utf-8'))
        print(f"[+] Client 2 started successfully. Peer ID: {status['peer_id']}, Port: {status['seeder_port']}")
    except Exception as e:
        print(f"[-] Client 2 failed to start or bind to port 8082: {e}")
        client2_proc.terminate()
        if os.path.exists(file_path):
            os.remove(file_path)
        sys.exit(1)
        
    try:
        # 4. Command Client 2 to download the file using the info_hash
        print(f"[*] Triggering Client 2 to download info_hash: {info_hash}...")
        req = urllib.request.Request(
            f"http://localhost:8082/api/download_from_tracker?info_hash={info_hash}",
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            print(f"[+] Download initiated: {r.read().decode('utf-8')}")
            
        # 5. Monitor download progress
        start_time = time.time()
        completed = False
        
        print("[*] Monitoring download progress...")
        while time.time() - start_time < 30: # 30 seconds timeout
            time.sleep(1)
            try:
                status_req = urllib.request.urlopen("http://localhost:8082/api/status")
                status = json.loads(status_req.read().decode('utf-8'))
                
                downloads = status.get("downloads", [])
                if downloads:
                    dl = downloads[0]
                    progress = dl.get("progress", 0)
                    speed = dl.get("speed_down", 0) / 1024 # KB/s
                    peers = dl.get("peers_connected", 0)
                    print(f"    Progress: {progress:.1f}% | Speed: {speed:.1f} KB/s | Connected Peers: {peers}")
                    
                    if progress >= 100.0:
                        completed = True
                        break
            except Exception as e:
                print(f"    Error reading status: {e}")
                
        if completed:
            print("[+] Client 2 reported 100% download progress!")
            
            # 6. Verify file integrity
            downloaded_file = os.path.join(".", "downloads", "test_large_file.dat")
            time.sleep(1) # wait for final file closing
            if os.path.exists(downloaded_file):
                with open(downloaded_file, "rb") as f:
                    downloaded_hash = hashlib.sha256(f.read()).hexdigest()
                
                print(f"[*] Downloaded File SHA-256: {downloaded_hash}")
                if downloaded_hash == orig_hash:
                    print("=" * 60)
                    print("         SUCCESS: FILE INTEGRITY VERIFIED AND PASSES!")
                    print("=" * 60)
                else:
                    print("=" * 60)
                    print("         FAILURE: HASH MISMATCH DETECTED!")
                    print("=" * 60)
            else:
                print("[-] Error: Downloaded file not found on disk!")
        else:
            print("[-] Timeout: Download did not complete within 30 seconds.")
            
    finally:
        # 7. Clean up processes and files
        print("[*] Cleaning up background processes...")
        for name, proc in [("Client 2", client2_proc), ("Client 1", client1_proc), ("Tracker", tracker_proc)]:
            if proc is not None:
                print(f"[*] Terminating {name}...")
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
            
        print("[*] Deleting test files...")
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass
        
        # Downloaded file cleanup
        downloaded_file = os.path.join(".", "downloads", "test_large_file.dat")
        if os.path.exists(downloaded_file):
            try:
                os.remove(downloaded_file)
            except Exception:
                pass
                
        # Clean metadata files created in torrents folder
        t1 = os.path.join(".", "torrents", "test_large_file.dat.wtorrent")
        if os.path.exists(t1):
            try:
                os.remove(t1)
            except Exception:
                pass

if __name__ == "__main__":
    main()
