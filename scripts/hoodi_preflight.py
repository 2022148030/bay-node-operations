"""Read-only local and public checkpoint connectivity checks."""
import concurrent.futures
import ctypes
import json
from pathlib import Path
import shutil
import socket
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
print("DISK", json.dumps(shutil.disk_usage(ROOT)._asdict()), flush=True)
print("CONSOLE", ctypes.windll.kernel32.GetConsoleWindow(), flush=True)
for port in (8545, 8551, 3500, 4000, 18080, 30303, 13000):
    with socket.socket() as sock:
        sock.settimeout(0.2)
        print("PORT", port, "busy" if sock.connect_ex(("127.0.0.1", port)) == 0 else "available", flush=True)


def probe(base):
    url = base + "/eth/v2/debug/beacon/states/finalized"
    try:
        request = urllib.request.Request(url, headers={"Accept": "application/octet-stream"})
        with urllib.request.urlopen(request, timeout=25) as response:
            print(json.dumps({"url": url, "status": response.status,
                              "length": response.headers.get("Content-Length"),
                              "type": response.headers.get("Content-Type")}), flush=True)
    except Exception as exc:
        print(json.dumps({"url": url, "error": str(exc)}), flush=True)


with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(probe, ["https://checkpoint-sync.hoodi.ethpandaops.io",
                         "https://beaconstate-hoodi.chainsafe.io",
                         "https://hoodi.beaconstate.ethstaker.cc",
                         "https://hoodi-checkpoint-sync.attestant.io"]))
