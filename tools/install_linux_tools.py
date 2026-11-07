"""Install pinned official Linux binaries into this project for WSL2."""
import base64
import concurrent.futures
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "tools/linux/bin"
CACHE = ROOT / "tools/downloads/linux"
BIN.mkdir(parents=True, exist_ok=True)
CACHE.mkdir(parents=True, exist_ok=True)


def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "BAY-node-lab"}), timeout=180)


def github(repo, tag, name, output):
    with fetch(f"https://api.github.com/repos/{repo}/releases/tags/{tag}") as response:
        release = json.load(response)
    asset = next(a for a in release["assets"] if a["name"] == name)
    digest = asset.get("digest", "")
    if not digest.startswith("sha256:"):
        raise RuntimeError("Missing upstream SHA256: " + name)
    return dict(name=output, version=tag, filename=name, url=asset["browser_download_url"],
                algorithm="sha256", expected=digest.split(":")[1])


specs = [github("kubernetes-sigs/kind", "v0.33.0", "kind-linux-amd64", "kind"),
         github("kurtosis-tech/kurtosis-cli-release-artifacts", "1.22.2", "kurtosis-cli_1.22.2_linux_amd64.tar.gz", "kurtosis"),
         github("OffchainLabs/prysm", "v7.3.1", "beacon-chain-v7.3.1-linux-amd64", "beacon-chain")]
kubectl_url = "https://dl.k8s.io/release/v1.37.2/bin/linux/amd64/kubectl"
with fetch(kubectl_url + ".sha256") as response:
    digest = response.read().decode().strip()
specs.append(dict(name="kubectl", version="v1.37.2", filename="kubectl-v1.37.2-linux-amd64",
                  url=kubectl_url, algorithm="sha256", expected=digest))
geth_name = "geth-linux-amd64-1.17.10-1df30b18.tar.gz"
geth_url = "https://gethstore.blob.core.windows.net/builds/" + geth_name
with fetch(geth_url) as response:
    md5 = response.headers["Content-MD5"]
specs.append(dict(name="geth", version="v1.17.10", filename=geth_name, url=geth_url,
                  algorithm="md5", expected=base64.b64decode(md5).hex()))


def install(spec):
    path = CACHE / spec["filename"]
    print("Downloading " + spec["name"], flush=True)
    if not path.exists():
        partial = path.with_name(path.name + ".partial")
        with fetch(spec["url"]) as response, partial.open("wb") as output:
            shutil.copyfileobj(response, output)
        partial.replace(path)
    if hashlib.new(spec["algorithm"], path.read_bytes()).hexdigest() != spec["expected"]:
        raise RuntimeError("Checksum mismatch: " + path.name)
    target = BIN / spec["name"]
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path) as archive:
            member = next(m for m in archive if m.isfile() and Path(m.name).name == spec["name"])
            with archive.extractfile(member) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
    else:
        shutil.copyfile(path, target)
    print("Verified " + spec["name"], flush=True)
    return dict(spec, installed=str(target.relative_to(ROOT)), sha256=hashlib.sha256(target.read_bytes()).hexdigest())


with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    installed = list(pool.map(install, specs))
(ROOT / "tools/installed-linux-tools.json").write_text(json.dumps(installed, indent=2), encoding="utf-8")
