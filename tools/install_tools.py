"""Install project-local Windows tools from official HTTPS release endpoints."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile
import urllib.request
import zipfile

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "tools" / "bin"
DOWNLOADS = ROOT / "tools" / "downloads"
for directory in (BIN, DOWNLOADS):
    directory.mkdir(parents=True, exist_ok=True)


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "BAY-node-tools-setup"})
    return urllib.request.urlopen(request, timeout=180)


def read_json(url):
    with fetch(url) as response:
        return json.load(response)


def github(repo, pattern, target):
    release = read_json(f"https://api.github.com/repos/{repo}/releases/latest")
    asset = next(a for a in release["assets"] if re.fullmatch(pattern, a["name"]))
    digest = asset.get("digest", "")
    if not digest.startswith("sha256:"):
        raise RuntimeError(f"No upstream SHA256 digest: {asset['name']}")
    return dict(name=target, version=release["tag_name"], url=asset["browser_download_url"],
                filename=asset["name"], algorithm="sha256", expected=digest.split(":")[1])


specs = [
    github("kubernetes-sigs/kind", r"kind-windows-amd64", "kind.exe"),
    github("kurtosis-tech/kurtosis-cli-release-artifacts", r"kurtosis-cli_.*_windows_amd64.tar.gz", "kurtosis.exe"),
    github("OffchainLabs/prysm", r"beacon-chain-.*-windows-amd64.exe", "beacon-chain.exe"),
    github("cli/cli", r"gh_.*_windows_amd64.zip", "gh.exe"),
]
with fetch("https://dl.k8s.io/release/stable.txt") as response:
    k8s_version = response.read().decode().strip()
k8s_url = f"https://dl.k8s.io/release/{k8s_version}/bin/windows/amd64/kubectl.exe"
with fetch(k8s_url + ".sha256") as response:
    k8s_hash = response.read().decode().strip().split()[0]
specs.append(dict(name="kubectl.exe", version=k8s_version, url=k8s_url,
                  filename=f"kubectl-{k8s_version}.exe", algorithm="sha256", expected=k8s_hash))

# Geth publishes archive checksums in Azure Blob Storage metadata.
geth_release = read_json("https://api.github.com/repos/ethereum/go-ethereum/releases/latest")
geth_tag = geth_release["tag_name"]
ref = read_json(f"https://api.github.com/repos/ethereum/go-ethereum/git/ref/tags/{geth_tag}")
obj = ref["object"]
while obj["type"] == "tag":
    obj = read_json(obj["url"])["object"]
geth_filename = f"geth-windows-amd64-{geth_tag.lstrip('v')}-{obj['sha'][:8]}.zip"
geth_url = f"https://gethstore.blob.core.windows.net/builds/{geth_filename}"
import base64
with fetch(geth_url) as response:
    md5 = response.headers.get("Content-MD5")
if not md5:
    raise RuntimeError("Geth archive has no upstream Content-MD5")
specs.append(dict(name="geth.exe", version=geth_tag, url=geth_url, filename=geth_filename,
                  algorithm="md5", expected=base64.b64decode(md5).hex()))

go_release = next(r for r in read_json("https://go.dev/dl/?mode=json") if r["stable"])
go_file = next(f for f in go_release["files"] if f["os"] == "windows" and f["arch"] == "amd64" and f["kind"] == "archive")
specs.append(dict(name="go", version=go_release["version"], url="https://go.dev/dl/" + go_file["filename"],
                  filename=go_file["filename"], algorithm="sha256", expected=go_file["sha256"]))


def install(spec):
    path = DOWNLOADS / spec["filename"]
    print(f"Downloading {spec['name']} {spec['version']}", flush=True)
    if not path.exists():
        partial = path.with_name(path.name + ".partial")
        with fetch(spec["url"]) as response, partial.open("wb") as output:
            shutil.copyfileobj(response, output)
        partial.replace(path)
    data_hash = hashlib.new(spec["algorithm"], path.read_bytes()).hexdigest()
    if data_hash.lower() != spec["expected"].lower():
        raise RuntimeError(f"Checksum mismatch: {path.name}")
    if spec["name"] == "go":
        destination = ROOT / "tools" / "go"
        if not (destination / "bin" / "go.exe").exists():
            with zipfile.ZipFile(path) as archive:
                base = (ROOT / "tools").resolve()
                for entry in archive.infolist():
                    resolved = (base / entry.filename).resolve()
                    if not resolved.is_relative_to(base):
                        raise RuntimeError("Unsafe ZIP entry")
                archive.extractall(base)
        installed = destination / "bin" / "go.exe"
    elif path.name.endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            member = next(n for n in archive.namelist() if Path(n).name == spec["name"])
            with archive.open(member) as source, (BIN / spec["name"]).open("wb") as output:
                shutil.copyfileobj(source, output)
        installed = BIN / spec["name"]
    elif path.name.endswith(".tar.gz"):
        with tarfile.open(path) as archive:
            member = next(m for m in archive.getmembers() if Path(m.name).name in (spec["name"], "kurtosis"))
            with archive.extractfile(member) as source, (BIN / spec["name"]).open("wb") as output:
                shutil.copyfileobj(source, output)
        installed = BIN / spec["name"]
    else:
        installed = BIN / spec["name"]
        shutil.copyfile(path, installed)
    record = dict(spec, installed=str(installed.relative_to(ROOT)),
                  sha256=hashlib.sha256(installed.read_bytes()).hexdigest(), verified=True)
    print(f"Verified and installed {spec['name']} {spec['version']}", flush=True)
    return record


results = []
errors = []
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    jobs = {pool.submit(install, spec): spec for spec in specs}
    for job in concurrent.futures.as_completed(jobs):
        try:
            results.append(job.result())
        except Exception as exc:
            errors.append(f"{jobs[job]['name']}: {exc}")
(ROOT / "tools" / "installed-tools.json").write_text(
    json.dumps({"tools": results, "errors": errors}, indent=2), encoding="utf-8")
if errors:
    raise RuntimeError("; ".join(errors))
print("All project-local tools installed.", flush=True)
