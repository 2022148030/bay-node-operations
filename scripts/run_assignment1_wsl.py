"""Run assignment 1 in WSL: EL-only, EL+CL, Beacon APIs and JWT checks."""
import concurrent.futures
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import subprocess
import sys
import time

from observe_hoodi import ROOT, el_status, cl_status, tree_bytes, now
from hoodi_http import http, jwt_token, clean


def main():
    if os.name != "posix":
        raise RuntimeError("Run this script with WSL Ubuntu python3")
    for port in (8545, 8551, 3500, 4000, 8080, 30303, 13000):
        with socket.socket() as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError(f"Port {port} is already in use")
    run_id = "assignment1-wsl-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    local = ROOT / ".local/hoodi" / run_id
    output = ROOT / "evidence/week01" / run_id
    data = ROOT / "data/hoodi" / run_id
    for path in (local, output, data):
        path.mkdir(parents=True)
    (ROOT / ".local/hoodi/assignment1-latest.json").write_text(json.dumps({"run": str(local), "output": str(output), "data": str(data)}))
    jwt = local / "jwt.hex"
    jwt.write_text(secrets.token_hex(32), encoding="ascii")
    jwt.chmod(0o600)
    manifest = {"run_id": run_id, "started_utc": now(), "planned_seconds": 1200,
                "solo_seconds": 90, "environment": "WSL2 Ubuntu", "pids": {}, "shutdown": {}}
    samples = []
    processes = {}
    streams = []
    stop_reason = "time_limit"

    def save(name, value, publish=True):
        (local / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        if publish:
            (output / name).write_text(json.dumps(clean(value), ensure_ascii=False, indent=2), encoding="utf-8")

    # Check the exact provider in the PDF, then documented Hoodi alternatives.
    providers = ["https://hoodi.checkpoint.sigp.io", "https://beaconstate-hoodi.chainsafe.io", "https://hoodi.beaconstate.ethstaker.cc"]
    probes = []
    checkpoint = None
    import urllib.request
    for provider in providers:
        try:
            request = urllib.request.Request(provider + "/eth/v2/debug/beacon/states/finalized",
                                             headers={"Accept": "application/octet-stream"})
            with urllib.request.urlopen(request, timeout=15) as response:
                probes.append({"provider": provider, "http_status": response.status})
                if response.status == 200:
                    checkpoint = provider
                    break
        except Exception as exc:
            probes.append({"provider": provider, "error": str(exc)})
    save("checkpoint-probes.json", probes)
    if checkpoint is None:
        raise RuntimeError("No responding Hoodi checkpoint provider")
    manifest["checkpoint"] = checkpoint
    geth = [str(ROOT / "tools/linux/bin/geth"), "--hoodi", "--datadir", str(data / "geth"),
            "--syncmode", "snap", "--cache", "512", "--maxpeers", "25", "--nat", "none",
            "--datadir.minfreedisk", "15360", "--http", "--http.addr", "127.0.0.1", "--http.port", "8545",
            "--http.api", "eth,net,web3", "--authrpc.addr", "127.0.0.1", "--authrpc.port", "8551",
            "--authrpc.vhosts", "localhost,127.0.0.1", "--authrpc.jwtsecret", str(jwt),
            "--ipcdisable", "--log.format", "json", "--verbosity", "4"]
    prysm = [str(ROOT / "tools/linux/bin/beacon-chain"), "--hoodi", "--datadir", str(data / "prysm"),
             "--execution-endpoint", "http://127.0.0.1:8551", "--jwt-secret", str(jwt),
             "--checkpoint-sync-url", checkpoint, "--genesis-beacon-api-url", checkpoint,
             "--http-host", "127.0.0.1", "--http-port", "3500", "--rpc-host", "127.0.0.1",
             "--monitoring-host", "127.0.0.1", "--p2p-max-peers", "40", "--log-format", "json",
             "--verbosity", "debug", "--accept-terms-of-use"]
    save("commands.json", {"geth": geth, "prysm": prysm})

    def launch(name, command):
        stream = (local / (name + ".jsonl")).open("wb")
        streams.append(stream)
        process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT, cwd=ROOT, start_new_session=True)
        processes[name] = process
        manifest["pids"][name] = process.pid

    def external_compare(header):
        msg = header["data"]["header"]["message"]
        slot, expected = msg["slot"], msg["state_root"].removeprefix("0x").lower()
        records = []
        for suffix in (f"/api/v1/slot/{slot}", f"/api/v1/block/{slot}", f"/slot/{slot}"):
            url = "https://hoodi.beaconcha.in" + suffix
            remote = http(url, timeout=12)
            save("explorer-response-" + str(len(records)) + ".json", remote, False)
            record = {"url": url, "http_status": remote.get("http_status"), "error": remote.get("error")}
            def roots(obj):
                found = []
                if isinstance(obj, dict):
                    for k,v in obj.items():
                        if k.lower().replace("_", "") == "stateroot" and isinstance(v, str):
                            found.append(v)
                        found.extend(roots(v))
                elif isinstance(obj, list):
                    for value in obj:
                        found.extend(roots(value))
                return found
            record["state_roots"] = roots(remote.get("json"))
            record["match"] = any(v.removeprefix("0x").lower() == expected for v in record["state_roots"])
            if remote.get("http_status") == 200 and expected in remote.get("body", "").lower():
                record["root_present_in_page"] = True
            records.append(record)
            if record["match"]:
                break
        result = {"slot": slot, "local_state_root": msg["state_root"], "sources": records,
                  "verified": any(r["match"] for r in records)}
        save("checkpoint-comparison.json", result)
        print(json.dumps({"event": "checkpoint_comparison", **result}), flush=True)

    started = time.monotonic()
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    comparison = None
    identity_done = False
    auth_done = False
    ports_done = False
    try:
        launch("geth", geth)
        print(json.dumps({"event": "el_only_started", "run_id": run_id, "checkpoint": checkpoint, "utc": now()}), flush=True)
        next_sample = 0
        while time.monotonic() - started < 1200:
            elapsed = time.monotonic() - started
            if (local / "STOP").exists():
                stop_reason = "requested_stop"
                break
            if elapsed >= 90 and "prysm" not in processes:
                manifest["prysm_started_utc"] = now()
                manifest["prysm_start_elapsed_seconds"] = round(elapsed, 1)
                launch("prysm", prysm)
                print(json.dumps({"event": "prysm_started", "elapsed_seconds": elapsed}), flush=True)
            dead = {name: p.poll() for name,p in processes.items() if p.poll() is not None}
            if dead:
                raise RuntimeError("Client exited: " + str(dead))
            if elapsed >= next_sample:
                sample = {"utc": now(), "elapsed_seconds": round(elapsed, 1),
                          "phase": "el_cl" if "prysm" in processes else "el_only", "el": el_status(),
                          "cl": cl_status() if "prysm" in processes else None, "data_bytes": tree_bytes(data)}
                samples.append(sample)
                with (local / "samples.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(sample) + "\n")
                if "prysm" in processes:
                    if not identity_done:
                        response = http("http://127.0.0.1:3500/eth/v1/node/identity", timeout=3)
                        if response.get("http_status") == 200:
                            save("identity.json", response["json"])
                            identity_done = True
                            print(json.dumps({"event": "identity", "metadata": response["json"].get("data",{}).get("metadata")}), flush=True)
                    if comparison is None:
                        response = http("http://127.0.0.1:3500/eth/v1/beacon/headers/finalized", timeout=3)
                        if response.get("http_status") == 200:
                            save("finalized-header.json", response["json"])
                            comparison = executor.submit(external_compare, response["json"])
                            print(json.dumps({"event": "finalized_header", "header": response["json"]}), flush=True)
                    if not auth_done:
                        key = bytes.fromhex(jwt.read_text().strip())
                        payload = {"jsonrpc":"2.0","id":1,"method":"engine_exchangeCapabilities","params":[[]]}
                        results = {}
                        for label, token in (("missing",None),("wrong_secret",jwt_token(secrets.token_bytes(32))),("correct_secret",jwt_token(key))):
                            response = http("http://127.0.0.1:8551",payload,token,timeout=3)
                            results[label] = {"http_status":response.get("http_status"),"response":response.get("json",response.get("body",response.get("error")))}
                        save("jwt-hmac-test.json",results)
                        auth_done = True
                    if identity_done and not ports_done:
                        port_output = subprocess.run(["ss","-tulpn"],capture_output=True,text=True,timeout=5)
                        lines = [line for line in port_output.stdout.splitlines() if any(f"pid={p.pid}," in line for p in processes.values())]
                        (output / "listening-ports.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
                        ports_done = True
                print(json.dumps({"event":"sample","elapsed_seconds":sample["elapsed_seconds"],"phase":sample["phase"],"el_peers":sample["el"].get("net_peerCount"),"cl":sample["cl"],"data_gib":round(sample["data_bytes"]/1024**3,3)}),flush=True)
                if sample["data_bytes"] > 20 * 1024**3:
                    stop_reason = "20GiB_data_limit"
                    break
                next_sample += 30
            time.sleep(1)
    finally:
        manifest["observed_seconds"] = round(time.monotonic()-started,1)
        manifest["observation_ended_utc"] = now()
        manifest["stop_reason"] = stop_reason
        for name,process in processes.items():
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                manifest["shutdown"][name] = {"signal":"SIGINT"}
        for name,process in processes.items():
            try:
                process.wait(timeout=90)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                manifest["shutdown"].setdefault(name,{})["forced"] = True
            manifest["shutdown"].setdefault(name,{})["returncode"] = process.returncode
        executor.shutdown(wait=True)
        for stream in streams:
            stream.close()
        manifest["stopped_utc"] = now()
        manifest["data_bytes"] = {name:tree_bytes(data/name) for name in ("geth","prysm")}
        manifest["du"] = subprocess.run(["du","-sh",str(data/"geth"),str(data/"prysm")],capture_output=True,text=True).stdout
        save("run.json",manifest)
        save("samples.json",samples)
        print(json.dumps({"event":"stopped","manifest":manifest}),flush=True)


if __name__ == "__main__":
    main()
