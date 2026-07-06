import os
import time
import hashlib

def bencode(data):
    """
    Encode python data structures into standard BitTorrent bencoding format.
    Supports integers, bytes, strings (encoded to utf-8), lists, and dictionaries.
    """
    if isinstance(data, int):
        return b'i' + str(data).encode('ascii') + b'e'
    elif isinstance(data, bytes):
        return str(len(data)).encode('ascii') + b':' + data
    elif isinstance(data, str):
        data_bytes = data.encode('utf-8')
        return str(len(data_bytes)).encode('ascii') + b':' + data_bytes
    elif isinstance(data, list):
        result = [b'l']
        for item in data:
            result.append(bencode(item))
        result.append(b'e')
        return b''.join(result)
    elif isinstance(data, dict):
        result = [b'd']
        # Convert all keys to bytes first to sort them correctly
        encoded_dict = {}
        for k, v in data.items():
            k_bytes = k if isinstance(k, bytes) else str(k).encode('utf-8')
            encoded_dict[k_bytes] = v
        # Sort by keys (bytes comparison is standard and consistent)
        for key in sorted(encoded_dict.keys()):
            result.append(bencode(key))
            result.append(bencode(encoded_dict[key]))
        result.append(b'e')
        return b''.join(result)
    else:
        raise ValueError(f"Unsupported type for bencoding: {type(data)}")

def create_torrent(
    file_path: str,
    announce_url: str,
    output_dir: str,
    comment: str = "Private BitTorrent sharing for IIT Hyderabad",
    created_by: str = "Antigravity/1.0",
    overwrite: bool = False
) -> dict:
    """
    Generate a valid .torrent file from a normal file and return its metadata.
    
    Args:
        file_path (str): Absolute path of the original file.
        announce_url (str): Tracker announce URL.
        output_dir (str): Output directory where the generated .torrent file should be stored.
        comment (str): Description or comment for the torrent.
        created_by (str): Name/version of the client that created the torrent.
        overwrite (bool): If True, overwrite the output .torrent file if it already exists.
        
    Returns:
        dict: A dictionary containing metadata of the created torrent.
    """
    # Step 1 & 2: Accept Input, Read File Metadata, validate
    if not os.path.isabs(file_path):
        raise ValueError("file_path must be an absolute path")
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Original file not found: {file_path}")
    if os.path.isdir(file_path):
        raise ValueError("file_path must point to a file, not a directory")
        
    file_name = os.path.basename(file_path)
    file_size = os.path.getsize(file_path)
    
    # Step 3: Decide Piece Length (1 MB fixed size)
    piece_length = 1024 * 1024  # 1 MB
    
    # Step 4 & 5: Split File into Pieces & Generate Piece Hashes
    pieces_hashes = []
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(piece_length)
            if not chunk:
                break
            # Compute SHA-1 hash for each piece and store raw digest
            pieces_hashes.append(hashlib.sha1(chunk).digest())
            
    # If the file is 0 bytes, we should still have a single empty hash in pieces for BitTorrent
    if not pieces_hashes:
        pieces_hashes.append(hashlib.sha1(b"").digest())
            
    # Concatenate raw 20-byte digests
    pieces_field = b"".join(pieces_hashes)
    
    # Step 6: Build the Info Dictionary
    info_dict = {
        "name": file_name,
        "piece length": piece_length,
        "pieces": pieces_field,
        "length": file_size
    }
    
    # Step 7: Calculate the Info Hash
    # Bencode only the info dictionary
    info_bencoded = bencode(info_dict)
    # Compute SHA-1 of the bencoded bytes
    info_hash_bytes = hashlib.sha1(info_bencoded).digest()
    info_hash_hex = info_hash_bytes.hex()
    
    # Step 8: Build the Root Torrent Dictionary
    root_dict = {
        "announce": announce_url,
        "creation date": int(time.time()),
        "created by": created_by,
        "comment": comment,
        "info": info_dict
    }
    
    # Step 9: Bencode the Torrent
    torrent_bencoded = bencode(root_dict)
    
    # Step 10: Write the Torrent File
    # Output file name: replace original file's extension with .torrent
    name_without_ext, _ = os.path.splitext(file_name)
    torrent_filename = name_without_ext + ".torrent"
    
    # Ensure output directory exists
    os.makedirs(output_dir, exist_ok=True)
    
    torrent_file_path = os.path.join(output_dir, torrent_filename)
    
    if os.path.exists(torrent_file_path) and not overwrite:
        raise FileExistsError(f"Torrent file already exists and overwrite is set to False: {torrent_file_path}")
        
    with open(torrent_file_path, "wb") as f_out:
        f_out.write(torrent_bencoded)
        
    # Step 11: Return Metadata
    # We return both snake_case and Title Case keys for maximum compatibility.
    metadata = {
        "title": file_name,
        "info_hash": info_hash_hex,
        "size": file_size,
        "piece_length": piece_length,
        "torrent_file_path": os.path.abspath(torrent_file_path),
        # Title case keys for compatibility
        "Title": file_name,
        "Info Hash": info_hash_hex,
        "File Size": file_size,
        "Piece Length": piece_length,
        "Torrent File Path": os.path.abspath(torrent_file_path),
    }
    
    return metadata
