import os
import shutil
import hashlib
import time

from create_torrent import create_torrent, bencode

# Simple self-contained bdecode implementation for testing
def parse_int(data, i):
    assert data[i] == ord('i')
    i += 1
    j = data.index(b'e', i)
    val = int(data[i:j].decode())
    return val, j+1

def parse_str(data, i):
    j = data.index(b':', i)
    length = int(data[i:j])
    j += 1
    s = data[j:j+length]
    return s, j+length

def parse_list(data, i):
    assert data[i] == ord('l')
    i += 1
    arr = []
    while i < len(data) and data[i] != ord('e'):
        val, i = parse_any(data, i)
        arr.append(val)
    return arr, i+1

def parse_dict(data, i):
    assert data[i] == ord('d')
    i += 1
    d = {}
    while i < len(data) and data[i] != ord('e'):
        key, i = parse_str(data, i)
        val, i = parse_any(data, i)
        d[key] = val
    return d, i+1

def parse_any(data, i):
    if data[i] == ord('i'):
        return parse_int(data, i)
    elif data[i] == ord('l'):
        return parse_list(data, i)
    elif data[i] == ord('d'):
        return parse_dict(data, i)
    elif chr(data[i]).isdigit():
        return parse_str(data, i)
    else:
        raise ValueError(f"Invalid bencode type at index {i}: {chr(data[i])}")

def bdecode(data):
    result, index = parse_any(data, 0)
    return result

def run_tests():
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Paths for test
    test_file_path = os.path.join(current_dir, "sample_input.txt")
    output_dir = os.path.join(current_dir, "uploads")
    
    print("--- Starting create_torrent tests ---")
    
    # 1. Create a sample text file to generate a torrent from (1.5 MB to test two pieces)
    piece_size = 1024 * 1024
    content = b"A" * piece_size + b"B" * (512 * 1024)
    with open(test_file_path, "wb") as f:
        f.write(content)
    print(f"1. Created sample file at: {test_file_path} (Size: {len(content)} bytes)")
    
    announce_url = "http://127.0.0.1:8000/announce"
    torrent_path = None
    
    try:
        # 2. Call create_torrent
        metadata = create_torrent(
            file_path=test_file_path,
            announce_url=announce_url,
            output_dir=output_dir,
            overwrite=True
        )
        print("2. Called create_torrent successfully.")
        
        # 3. Verify returned metadata
        print("\nReturned Metadata:")
        for key, value in metadata.items():
            print(f"  {key}: {value}")
            
        assert metadata["title"] == "sample_input.txt", "Title mismatch"
        assert metadata["size"] == len(content), "Size mismatch"
        assert metadata["piece_length"] == piece_size, "Piece length mismatch"
        
        torrent_path = metadata["torrent_file_path"]
        assert os.path.exists(torrent_path), f"Torrent file does not exist at {torrent_path}"
        print(f"\n3. Verified returned metadata. Torrent file exists at: {torrent_path}")
        
        # 4. Decode the written torrent file and check keys
        with open(torrent_path, "rb") as f_tor:
            torrent_bytes = f_tor.read()
        
        decoded = bdecode(torrent_bytes)
        print("\nDecoded Torrent Contents:")
        print(f"  Announce URL: {decoded[b'announce'].decode()}")
        print(f"  Created By: {decoded[b'created by'].decode()}")
        print(f"  Creation Date: {decoded[b'creation date']}")
        print(f"  Comment: {decoded[b'comment'].decode()}")
        
        info = decoded[b'info']
        print(f"  Info Name: {info[b'name'].decode()}")
        print(f"  Info Piece Length: {info[b'piece length']}")
        print(f"  Info Length: {info[b'length']}")
        print(f"  Info Pieces Count: {len(info[b'pieces']) // 20} pieces")
        
        # Assertions on decoded content
        assert decoded[b'announce'] == announce_url.encode(), "Announce URL bencode mismatch"
        assert info[b'name'] == b"sample_input.txt", "Info name bencode mismatch"
        assert info[b'piece length'] == piece_size, "Piece length bencode mismatch"
        assert info[b'length'] == len(content), "Length bencode mismatch"
        
        # Verify piece hashes individually
        h1 = hashlib.sha1(b"A" * piece_size).digest()
        h2 = hashlib.sha1(b"B" * (512 * 1024)).digest()
        assert info[b'pieces'] == h1 + h2, "Pieces hash bencode mismatch"
        
        # Verify info_hash
        info_bencoded = bencode(info)
        expected_info_hash = hashlib.sha1(info_bencoded).hexdigest()
        assert metadata["info_hash"] == expected_info_hash, "Info hash hex mismatch"
        print("\n4. Decoded torrent structure checked. All fields, sizes, and SHA-1 hashes match perfectly.")
        
        # 5. Overwrite test
        print("\n5. Running Overwrite Checks:")
        try:
            create_torrent(
                file_path=test_file_path,
                announce_url=announce_url,
                output_dir=output_dir,
                overwrite=False
            )
            raise AssertionError("Expected FileExistsError when overwrite=False and file exists")
        except FileExistsError:
            print("  - Correctly raised FileExistsError when overwrite=False")
            
        create_torrent(
            file_path=test_file_path,
            announce_url=announce_url,
            output_dir=output_dir,
            overwrite=True
        )
        print("  - Successfully overwrote when overwrite=True")
        
        print("\nAll tests completed successfully! create_torrent.py is fully operational.")
        
    finally:
        # Cleanup test files
        if os.path.exists(test_file_path):
            os.remove(test_file_path)
            print(f"Cleaned up sample input file: {test_file_path}")
        if torrent_path and os.path.exists(torrent_path):
            os.remove(torrent_path)
            print(f"Cleaned up generated torrent file: {torrent_path}")

if __name__ == "__main__":
    run_tests()
