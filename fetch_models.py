"""Fetch pinned weights directly to this application. Existing files are verified."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def download(item):
    target = ROOT / "models" / Path(item["path"]).name
    target.parent.mkdir(exist_ok=True)
    if not target.exists():
        target = target.with_suffix(target.suffix + ".part")
    if not target.exists() or target.stat().st_size < item["size"]:
        url = "https://huggingface.co/{repo}/resolve/{revision}/{path}".format(**item)
        subprocess.run(["curl.exe", "-fL", "--retry", "5", "--retry-all-errors", "-C", "-", "-o", str(target), url], check=True)
    print("Checking", target.name, flush=True)
    with target.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != item["sha256"]:
        raise RuntimeError(f"Checksum mismatch in {target}. Preserve or rename the file before retrying.")
    if target.suffix == ".part":
        target.rename(target.with_suffix(""))


if __name__ == "__main__":
    for file in json.loads((ROOT / "models.json").read_text()):
        download(file)
