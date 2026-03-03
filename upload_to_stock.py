import os
import sys
import argparse
import time
from pathlib import Path
from ftplib import FTP_TLS
from iptcinfo3 import IPTCInfo
import logging

# Silence metadata logs
logging.getLogger('iptcinfo').setLevel(logging.ERROR)

STOCKS = {
    "shutterstock": {"host": "ftps.shutterstock.com", "cred_file": "shutterstock_credentials.txt"},
    "adobe": {"host": "ftp.adobestock.com", "cred_file": "adobe_credentials.txt"}
}


def has_tags(file_path):
    """Returns True if the file has keywords in its metadata."""
    try:
        info = IPTCInfo(file_path, force=True)
        return len(info['keywords']) > 0
    except:
        return False


def load_creds(script_dir, platform):
    cf = script_dir / STOCKS[platform]["cred_file"]
    if not cf.exists(): return None
    lines = cf.read_text().splitlines()
    return lines[0].strip(), lines[1].strip()


def upload_file(platform, user, password, file_path, force_upload):
    # Check for tags unless --force is used
    if not force_upload and not has_tags(file_path):
        print(f"    [-] Skipping {file_path.name}: No tags found. Use --force to upload anyway.")
        return False

    host = STOCKS[platform]["host"]
    print(f"--- Uploading to {platform.upper()} ---")
    try:
        ftps = FTP_TLS()
        ftps.connect(host, 21, timeout=60)
        ftps.login(user, password)
        ftps.prot_p()

        with open(file_path, "rb") as f:
            ftps.storbinary(f"STOR {file_path.name}", f)

        print(f"    [+] Success: {file_path.name}")
        ftps.quit()
        return True
    except Exception as e:
        print(f"    [!] Failed {platform}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True, help="Path to JPEG or folder")
    parser.add_argument("--to", default="both", help="shutterstock, adobe, or both")
    parser.add_argument("--force", action="store_true", help="Upload even if photos have no tags")
    args = parser.parse_args()

    script_dir = Path(__file__).parent
    input_path = Path(args.path)
    targets = ["shutterstock", "adobe"] if args.to == "both" else [args.to]
    files = [input_path] if input_path.is_file() else list(input_path.glob("*.jpg")) + list(input_path.glob("*.jpeg"))

    print(f"Found {len(files)} files. Force mode: {args.force}")

    for platform in targets:
        creds = load_creds(script_dir, platform)
        if not creds: continue
        user, pw = creds
        for f in files:
            upload_file(platform, user, pw, f, args.force)


if __name__ == "__main__":
    main()
