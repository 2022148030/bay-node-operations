"""Run a bounded geth/Prysm Hoodi observation and retain local evidence."""
import argparse
import concurrent.futures
import ctypes
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")


def now():
    return datetime.now(timezone.utc).isoformat()


def tree_bytes(path):
    total = 0
    for base, _, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                pass
    return total


def request_json(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=3) as response:
        return json.load(response)


def el_status():
    methods = ["web3_clientVersion", "net_version", "eth_chainId", "net_peerCount", "eth_syncing", "eth_blockNumber"]
    batch = [dict(jsonrpc="2.0", id=i, method=m, params=[]) for i, m in enumerate(methods)]
    try:
        responses = request_json("http://127.0.0.1:8545", batch)
        return {methods[item["id"]]: item.get("result", item.get("error")) for item in responses}
    except Exception as exc:
        return {"error": str(exc)}


def cl_status():
    result = {}
    for label, endpoint in (("syncing", "/eth/v1/node/syncing"), ("peer_count", "/eth/v1/node/peer_count")):
        try:
            result[label] = request_json("http://127.0.0.1:3500" + endpoint).get("data")
        except Exception as exc:
            result[label] = {"error": str(exc)}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=float, default=20)
    parser.add_argument("--checkpoint", default="https://beaconstate-hoodi.chainsafe.io")
    parser.add_argument("--max-data-gib", type=float, default=20)
    args = parser.parse_args()
    if not 0 < args.minutes <= 20:
        raise ValueError("Observation must be at most 20 minutes")
    if os.name != "nt":
        raise RuntimeError("This runner uses Windows binaries and console signals")
    for port in (8545, 8551, 3500, 4000, 18080, 30303, 13000):
        with socket.socket() as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError(f"Port {port} is already occupied")
    # A hidden console lets Go clients receive a real Ctrl+Break and flush databases.
    kernel = ctypes.windll.kernel32
    # Piped tool sessions can have a console codepage without a window handle.
    console_owned = not kernel.GetConsoleCP()
    if console_owned:
        if not kernel.AllocConsole():
            raise ctypes.WinError()
        ctypes.windll.user32.ShowWindow(kernel.GetConsoleWindow(), 0)
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    local = ROOT / ".local" / "hoodi" / run_id
    local.mkdir(parents=True)
    data = ROOT / "data" / "hoodi" / run_id
    data.mkdir(parents=True)
    jwt = local / "jwt.hex"
    jwt.write_text(secrets.token_hex(32), encoding="ascii")
    geth_args = [str(ROOT / "tools/bin/geth.exe"), "--hoodi", "--datadir", str(data / "geth"),
                 "--syncmode", "snap", "--cache", "512", "--maxpeers", "25",
                 "--datadir.minfreedisk", "15360", "--http", "--http.addr", "127.0.0.1",
                 "--http.port", "8545", "--http.api", "eth,net,web3",
                 "--authrpc.addr", "127.0.0.1", "--authrpc.port", "8551",
                 "--authrpc.vhosts", "localhost,127.0.0.1", "--authrpc.jwtsecret", str(jwt),
                 "--ipcdisable", "--log.format", "json", "--verbosity", "3"]
    prysm_args = [str(ROOT / "tools/bin/beacon-chain.exe"), "--hoodi", "--datadir", str(data / "prysm"),
                  "--execution-endpoint", "http://127.0.0.1:8551", "--jwt-secret", str(jwt),
                  "--checkpoint-sync-url", args.checkpoint, "--p2p-max-peers", "40",
                  "--http-host", "127.0.0.1", "--http-port", "3500", "--rpc-host", "127.0.0.1",
                  "--monitoring-host", "127.0.0.1", "--monitoring-port", "18080",
                  "--log-format", "json", "--verbosity", "debug", "--accept-terms-of-use"]
    processes = {}
    files = []
    manifest = dict(run_id=run_id, started_utc=now(), planned_seconds=args.minutes * 60,
                    checkpoint=args.checkpoint, geth_args=geth_args, prysm_args=prysm_args,
                    data_directory=str(data), log_directory=str(local), pids={},
                    max_data_gib=args.max_data_gib, min_free_gib=15)
    manifest_path = local / "run.json"
    latest_path = ROOT / ".local/hoodi/latest.json"
    latest_path.write_text(json.dumps({"run": str(manifest_path)}), encoding="utf-8")
    start = time.monotonic()
    reason = "time_limit"
    try:
        for name, command in (("geth", geth_args), ("prysm", prysm_args)):
            log = (local / f"{name}.jsonl").open("wb")
            files.append(log)
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 0
            process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                                       startupinfo=startup)
            processes[name] = process
            manifest["pids"][name] = process.pid
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(json.dumps({"event": "started", "run_id": run_id, "pids": manifest["pids"],
                          "utc": manifest["started_utc"], "planned_seconds": args.minutes * 60}), flush=True)
        next_sample = 0
        samples_path = local / "samples.jsonl"
        while time.monotonic() - start < args.minutes * 60:
            elapsed = time.monotonic() - start
            if (local / "STOP").exists():
                reason = "requested_stop"
                break
            dead = {name: p.returncode for name, p in processes.items() if p.poll() is not None}
            if dead:
                reason = "client_exited"
                print(json.dumps({"event": reason, "clients": dead}), flush=True)
                break
            if elapsed >= next_sample:
                with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                    el_future = pool.submit(el_status)
                    cl_future = pool.submit(cl_status)
                    disk_future = pool.submit(tree_bytes, data)
                    sample = dict(utc=now(), elapsed_seconds=round(elapsed, 1),
                                  el=el_future.result(), cl=cl_future.result(),
                                  data_bytes=disk_future.result(), free_bytes=shutil.disk_usage(ROOT).free)
                with samples_path.open("a", encoding="utf-8") as output:
                    output.write(json.dumps(sample) + "\n")
                print(json.dumps({"event": "sample", **sample}), flush=True)
                if sample["data_bytes"] > args.max_data_gib * 1024**3:
                    reason = "data_size_limit"
                    break
                if sample["free_bytes"] < 15 * 1024**3:
                    reason = "disk_free_limit"
                    break
                next_sample += 30
            time.sleep(1)
        # Preserve PeerDAS/custody counters before stopping the metrics server.
        try:
            with urllib.request.urlopen("http://127.0.0.1:18080/metrics", timeout=3) as response:
                metrics = response.read().decode()
            (local / "prysm-metrics.txt").write_text(metrics, encoding="utf-8")
        except Exception as exc:
            manifest["metrics_error"] = str(exc)
    except BaseException as exc:
        reason = "runner_error"
        manifest["error"] = repr(exc)
        raise
    finally:
        manifest["observation_ended_utc"] = now()
        manifest["observed_seconds"] = round(time.monotonic() - start, 1)
        manifest["stop_reason"] = reason
        manifest["shutdown"] = {}
        # Signal both before waiting so neither client keeps synchronizing alone.
        for name in ("prysm", "geth"):
            process = processes.get(name)
            if process is not None and process.poll() is None:
                try:
                    process.send_signal(signal.CTRL_BREAK_EVENT)
                    manifest["shutdown"][name] = {"signal": "CTRL_BREAK_EVENT"}
                except OSError as exc:
                    manifest["shutdown"][name] = {"signal_error": str(exc)}
        for name, process in processes.items():
            try:
                process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=15)
                manifest["shutdown"].setdefault(name, {})["forced"] = True
            manifest["shutdown"].setdefault(name, {})["returncode"] = process.returncode
        for stream in files:
            stream.close()
        manifest["stopped_utc"] = now()
        manifest["final_data_bytes"] = tree_bytes(data)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(json.dumps({"event": "stopped", "reason": reason, "observed_seconds": manifest["observed_seconds"],
                          "data_bytes": manifest["final_data_bytes"], "shutdown": manifest["shutdown"]}), flush=True)
        if console_owned:
            kernel.FreeConsole()


if __name__ == "__main__":
    main()
