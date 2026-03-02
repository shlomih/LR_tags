import os
import sys
from pathlib import Path
from ftplib import FTP_TLS
import argparse

# --- Configuration ---
STOCKS = {
  "shutterstock": {
    "host": "ftps.shutterstock.com",
    "cred_file": "shutterstock_credentials.txt"
  },
  "adobe": {
    "host": "ftp.adobestock.com",
    "cred_file": "adobe_credentials.txt"
  }
}


def load_creds(script_dir, platform):
  cf = script_dir / STOCKS[platform]["cred_file"]
  if not cf.exists():
    return None
  lines = cf.read_text().splitlines()
  return lines[0].strip(), lines[1].strip()


def upload_file(platform, user, password, file_path):
  host = STOCKS[platform]["host"]
  print(f"--- Uploading to {platform.upper()} ({host}) ---")
  try:
    ftps = FTP_TLS()
    ftps.connect(host, 21, timeout=60)
    ftps.login(user, password)
    ftps.prot_p()  # Secure the data connection

    with open(file_path, "rb") as f:
      ftps.storbinary(f"STOR {file_path.name}", f)

    print(f"  [+] Success: {file_path.name}")
    ftps.quit()
    return True
  except Exception as e:
    print(f"  [!] Failed {platform}: {e}")
    return False


def main():
  parser = argparse.ArgumentParser()
  parser.add_argument("--path", required=True, help="Path to JPEG or folder")
  parser.add_argument("--to", default="both", help="shutterstock, adobe, or both")
  args = parser.parse_args()

  script_dir = Path(__file__).parent
  input_path = Path(args.path)

  # Determine target platforms
  targets = ["shutterstock", "adobe"] if args.to == "both" else [args.to]

  # Collect files
  files = [input_path] if input_path.is_file() else list(input_path.glob("*.jpg")) + list(input_path.glob("*.jpeg"))

  print(f"Found {len(files)} files. Starting upload to: {args.to}")

  for platform in targets:
    creds = load_creds(script_dir, platform)
    if not creds:
      print(f"Skipping {platform}: Credentials file missing.")
      continue

    user, pw = creds
    for f in files:
      upload_file(platform, user, pw, f)


if __name__ == "__main__":
  main()
