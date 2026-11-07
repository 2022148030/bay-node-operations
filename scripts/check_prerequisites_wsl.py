"""Run and record the exact Docker/kind/Kurtosis prerequisite checks."""
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evidence/week01/prerequisites-wsl"
OUT.mkdir(parents=True, exist_ok=True)
os.environ["PATH"] = str(ROOT / "tools/linux/bin") + ":" + os.environ["PATH"]
kubeconfig = ROOT / ".local/kube/kind-bay-config"
kubeconfig.parent.mkdir(parents=True, exist_ok=True)
records = []


def run(command, timeout=300, check=True):
    print("RUN " + " ".join(command), flush=True)
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    print(result.stdout + result.stderr, flush=True)
    records.append({"command": [v.replace(str(ROOT), "${PROJECT_ROOT}") for v in command], "returncode": result.returncode,
                    "stdout": result.stdout.replace(str(ROOT), "${PROJECT_ROOT}"),
                    "stderr": result.stderr.replace(str(ROOT), "${PROJECT_ROOT}")})
    (OUT / "tools-check.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    if check and result.returncode:
        raise RuntimeError("Failed: " + " ".join(command))
    return result


existing = run(["kind", "get", "clusters"])
if "bay" in existing.stdout.splitlines():
    raise RuntimeError("Existing bay cluster is not owned by this run")
run(["docker", "run", "--rm", "hello-world"])
run(["kurtosis", "version"])
try:
    run(["kind", "create", "cluster", "--name", "bay", "--kubeconfig", str(kubeconfig), "--wait", "120s"], timeout=480)
    run(["kubectl", "--kubeconfig", str(kubeconfig), "wait", "--for=condition=Ready", "node", "--all", "--timeout=120s"], timeout=150)
    run(["kubectl", "--kubeconfig", str(kubeconfig), "get", "nodes", "-o", "wide"])
finally:
    run(["kind", "delete", "cluster", "--name", "bay"], check=False)
    run(["kind", "get", "clusters"])
