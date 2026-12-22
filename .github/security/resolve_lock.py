"""Resolve wheel metadata only, deny unwanted packages, and record exact SHA-256 pins."""
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

manifest, output = map(Path, sys.argv[1:])
output.parent.mkdir(parents=True, exist_ok=True)
report = output.with_suffix(".json")
subprocess.run(
    [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed",
     "--only-binary=:all:", "--index-url", "https://pypi.org/simple",
     "--uploaded-prior-to=P7D", "--report", str(report), "-r", str(manifest)],
    check=True,
)
pins = []
for entry in json.loads(report.read_text())["install"]:
    name = entry["metadata"]["name"]
    version = entry["metadata"]["version"]
    if entry.get("is_yanked"):
        raise SystemExit(f"Yanked dependency: {name}")
    if "milvus" in re.sub(r"[-_.]+", "-", name).lower():
        raise SystemExit(f"Blocked dependency: {name}")
    info = entry["download_info"]
    url = urlparse(info["url"])
    digest = info.get("archive_info", {}).get("hashes", {}).get("sha256", "")
    if url.scheme != "https" or url.hostname != "files.pythonhosted.org" or not url.path.endswith(".whl"):
        raise SystemExit(f"Unexpected package source or artifact for {name}")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise SystemExit(f"No usable SHA-256 hash for {name}")
    extras = entry.get("requested_extras", [])
    extra_spec = "[" + ",".join(sorted(extras)) + "]" if extras else ""
    pins.append(f"{name}{extra_spec}=={version} --hash=sha256:{digest}")
if not pins:
    raise SystemExit(f"No dependencies resolved from {manifest}")
output.write_text("\n".join(sorted(pins, key=str.lower)) + "\n")
print(f"Resolved {len(pins)} wheel pins from {manifest}")
