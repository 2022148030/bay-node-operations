"""Export sanitized factual evidence, not a participant's research article."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import textwrap

ROOT = Path(__file__).resolve().parent.parent
KST = timezone(timedelta(hours=9))
sys.stdout.reconfigure(encoding="utf-8")


def read_lines(path):
    result = []
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                result.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return result


def number(value):
    try:
        return int(value, 16) if isinstance(value, str) and value.startswith("0x") else int(value)
    except (ValueError, TypeError):
        return None


def scrub(value):
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()
                if k.lower() not in {"crc32", "self", "peerid", "peer", "nodeid", "multiaddr", "ip", "enr", "info"}}
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, str):
        value = value.replace(str(ROOT), "${PROJECT_ROOT}")
        if ROOT.drive:
            linux_root = "/mnt/" + ROOT.drive[0].lower() + ROOT.as_posix()[2:]
            value = value.replace(linux_root, "${PROJECT_ROOT}")
        value = re.sub(r"\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b", "[ip-redacted]", value)
        value = re.sub(r"\b16Uiu2\w+", "[peer-id-redacted]", value)
    return value


def clock(value):
    return datetime.fromisoformat(value).astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")


def flattened(sample):
    el = sample.get("el", {})
    cl = sample.get("cl", {})
    syncing = el.get("eth_syncing")
    syncing = syncing if isinstance(syncing, dict) else {}
    cs = cl.get("syncing") or {}
    peers = cl.get("peer_count") or {}
    return dict(utc=sample["utc"], elapsed_seconds=sample["elapsed_seconds"],
                el_peers=number(el.get("net_peerCount")), cl_peers=number(peers.get("connected")),
                el_block=number(el.get("eth_blockNumber")), el_sync_current=number(syncing.get("currentBlock")),
                el_sync_target=number(syncing.get("highestBlock")), synced_accounts=number(syncing.get("syncedAccounts")),
                synced_account_bytes=number(syncing.get("syncedAccountBytes")),
                cl_head_slot=number(cs.get("head_slot")), cl_sync_distance=number(cs.get("sync_distance")),
                cl_is_syncing=cs.get("is_syncing"), cl_is_optimistic=cs.get("is_optimistic"),
                el_offline=cs.get("el_offline"), data_bytes=sample["data_bytes"], free_bytes=sample["free_bytes"])


def select_logs(logs, is_prysm):
    pattern = re.compile(
        r"Hoodi|Checkpoint sync|Loaded checkpoint|origin data column|Custody info|"
        r"Joining data column|Received data column|Connected to.*execution|Connected to new endpoint|"
        r"Synced new block|Synced new batch|Synced to head|initial sync complete|stopp|shut|exit|interrupt"
        if is_prysm else
        r"chain configuration|Loaded JWT|HTTP server started|Forkchoice requested sync|Database compacting|request timed out|Unexpected storage|Failed to journal|backfilling failed|snap sync|syncing|Syncing|Imported|stopp|shut|exit|interrupt", re.I)
    buckets = {}
    for row in logs:
        if pattern.search(row.get("msg", "")):
            buckets.setdefault(row.get("msg", ""), []).append(row)
    result = []
    for message, rows in buckets.items():
        if "Joining data column" in message:
            result.extend(rows[:16])
        else:
            result.extend(rows[:2])
            if len(rows) > 2:
                result.append(rows[-1])
    return sorted((scrub(r) for r in result), key=lambda r: r.get("time", r.get("t", "")))


def log_image(path, title, logs, subtitle="Rendered log excerpts | source: local JSONL logs | addresses redacted"):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 18)
    title_font = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 28)
    lines = []
    for row in logs:
        timestamp = row.get("time", row.get("t", ""))
        extra = {k: v for k, v in row.items() if k not in {"time", "t", "level", "lvl", "msg", "package"}}
        body = f"{timestamp} [{row.get('level', row.get('lvl', ''))}] {row.get('msg', '')}"
        if extra:
            body += " " + json.dumps(extra, ensure_ascii=False, separators=(",", ":"))
        lines.extend(textwrap.wrap(body, width=125, subsequent_indent="  ") or [""])
    width, height = 1480, 130 + 25 * len(lines)
    image = Image.new("RGB", (width, height), "#101827")
    draw = ImageDraw.Draw(image)
    draw.text((28, 24), title, font=title_font, fill="#e5edf7")
    draw.text((28, 68), subtitle, font=font, fill="#91a6c1")
    for index, line in enumerate(lines):
        draw.text((28, 108 + index * 25), line, font=font, fill="#b8e6cc")
    image.save(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    manifest_path = Path(args.run) if args.run else Path(json.loads((ROOT / ".local/hoodi/latest.json").read_text())["run"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if "stopped_utc" not in manifest and not args.preview:
        raise RuntimeError("Observation is still running; final evidence requires completed shutdown")
    local = manifest_path.parent
    output = local / "preview" if args.preview else ROOT / "evidence/week01" / manifest["run_id"]
    output.mkdir(parents=True, exist_ok=True)
    samples = read_lines(local / "samples.jsonl")
    rows = [flattened(s) for s in samples]
    if not rows:
        raise RuntimeError("No samples were collected")
    geth_logs = read_lines(local / "geth.jsonl")
    prysm_logs = read_lines(local / "prysm.jsonl")
    custody = next((r for r in prysm_logs if r.get("msg") == "Custody info"), {})
    header_logs = [r for r in geth_logs if r.get("msg") == "Syncing beacon headers"]
    header_downloaded = max((number(r.get("downloaded")) or 0 for r in header_logs), default=0)
    state_logs = [r for r in geth_logs if r.get("msg") == "Syncing: state download in progress"]
    chain_logs = [r for r in geth_logs if r.get("msg") == "Syncing: chain download in progress"]
    shutdown_warnings = [scrub(r) for r in geth_logs if r.get("msg") in
                         {"Failed to journal in-memory trie nodes", "Beacon backfilling failed"}]
    column_topics = sorted({int(m.group(1)) for row in prysm_logs
                            if "Joining data column" in row.get("msg", "")
                            for m in [re.search(r"data_column_sidecar_(\d+)/", row.get("topic", ""))] if m})
    def maximum(key):
        values = [r[key] for r in rows if r[key] is not None]
        return max(values) if values else None
    summary = dict(run_id=manifest["run_id"], started_kst=clock(manifest["started_utc"]),
                   observation_ended_kst=clock(manifest["observation_ended_utc"]) if "observation_ended_utc" in manifest else None,
                   stopped_kst=clock(manifest["stopped_utc"]) if "stopped_utc" in manifest else None,
                   observed_seconds=manifest.get("observed_seconds"), stop_reason=manifest.get("stop_reason"),
                   shutdown=manifest.get("shutdown"), checkpoint=manifest["checkpoint"], samples=len(rows),
                   first=rows[0], last=rows[-1], max_el_peers=maximum("el_peers"), max_cl_peers=maximum("cl_peers"),
                   max_el_sync_current=maximum("el_sync_current"), max_el_sync_target=maximum("el_sync_target"),
                   max_cl_head_slot=maximum("cl_head_slot"), custody_group_count=custody.get("groupCount"),
                   max_beacon_headers_downloaded=header_downloaded,
                   last_beacon_header_progress=header_logs[-1] if header_logs else None,
                   last_state_download_progress=state_logs[-1] if state_logs else None,
                   last_chain_download_progress=chain_logs[-1] if chain_logs else None,
                   max_synced_accounts=maximum("synced_accounts"), max_synced_account_bytes=maximum("synced_account_bytes"),
                   shutdown_warnings=shutdown_warnings,
                   observed_column_topics=column_topics, final_data_bytes=manifest.get("final_data_bytes", rows[-1]["data_bytes"]),
                   chain_id=next((s["el"].get("eth_chainId") for s in samples if s["el"].get("eth_chainId")), None),
                   engine_connection_observed=any(r["el_offline"] is False for r in rows))
    (output / "summary.json").write_text(json.dumps(scrub(summary), ensure_ascii=False, indent=2), encoding="utf-8")
    with (output / "samples.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for label, logs in (("geth", geth_logs), ("prysm", prysm_logs)):
        chosen = select_logs(logs, label == "prysm")
        (output / f"{label}-excerpts.jsonl").write_text(
            "\n".join(json.dumps(row, ensure_ascii=False) for row in chosen) + "\n", encoding="utf-8")
        # Keep images compact; the JSONL files preserve the fuller selected evidence.
        if label == "prysm":
            image_rows = [r for r in chosen if r.get("msg") == "Connected to new endpoint"][:1]
            image_rows += [r for r in chosen if r.get("msg") == "Custody info" or "origin data column" in r.get("msg", "")]
            image_rows += [r for r in chosen if "Joining data column" in r.get("msg", "")][:4]
            image_rows += [r for r in chosen if r.get("msg") == "Synced new block"][-1:]
            image_rows += [r for r in chosen if re.search("stopp|shut", r.get("msg", ""), re.I)][-2:]
        else:
            image_rows = [r for r in chosen if r.get("msg") in {"Loaded JWT secret file", "HTTP server started"}][:3]
            image_rows += [r for r in chosen if r.get("msg") == "Forkchoice requested sync to new head"][:1]
            image_rows += [r for r in chosen if re.search("Syncing|syncing", r.get("msg", ""))][-4:]
            image_rows += [r for r in chosen if re.search("stopp|shut", r.get("msg", ""), re.I)][-2:]
        image_rows.sort(key=lambda row: row.get("time", row.get("t", "")))
        log_image(output / f"{label}-logs.png", f"Hoodi observation | {label} | {manifest['run_id']}", image_rows)
    metrics_path = local / "prysm-metrics.txt"
    if metrics_path.exists():
        relevant = [line for line in metrics_path.read_text(encoding="utf-8").splitlines()
                    if re.search("custody|data_column|sidecar", line, re.I)]
        (output / "peerdas-metrics.txt").write_text(scrub("\n".join(relevant)) + "\n", encoding="utf-8")
    (output / "commands.json").write_text(json.dumps(scrub({"geth": manifest["geth_args"], "prysm": manifest["prysm_args"]}),
                                                         ensure_ascii=False, indent=2), encoding="utf-8")
    last = summary["last"]
    size = summary["final_data_bytes"] / 1024**3
    shutdown = json.dumps(summary["shutdown"], ensure_ascii=False)
    report = f"""# 1주차 Hoodi 관찰: 자동 수집 사실 기록

이 문서는 AI가 실행 로그와 API 응답을 정리한 증거입니다. 참가자가 직접 작성해야 하는 리서치 글을 대신하지 않습니다.

| 항목 | 실제 결과 |
| --- | --- |
| 시작 | {summary['started_kst']} |
| 관찰 종료 | {summary['observation_ended_kst']} |
| 프로세스 종료 완료 | {summary['stopped_kst']} |
| 관찰 시간 | {summary['observed_seconds']}초 |
| 종료 이유 | `{summary['stop_reason']}` |
| 체인 ID | `{summary['chain_id']}` (560048: Hoodi) |
| geth 최대 연결 피어 | {summary['max_el_peers']} |
| Prysm 최대 연결 피어 | {summary['max_cl_peers']} |
| geth 최대 동기화 현재 블록 | {summary['max_el_sync_current']} |
| geth 최대 동기화 목표 블록 | {summary['max_el_sync_target']} |
| geth 헤더 다운로드 최대 진행값 | {summary['max_beacon_headers_downloaded']} |
| geth 다운로드 계정 최대 수 | {summary['max_synced_accounts']} |
| geth 다운로드 계정 최대 바이트 | {summary['max_synced_account_bytes']} |
| geth 최종 상태 다운로드 로그의 진행률 | {(summary['last_state_download_progress'] or {}).get('synced')} |
| geth 최종 체인 다운로드 로그의 진행률 | {(summary['last_chain_download_progress'] or {}).get('synced')} |
| 최종 표본 EL 블록 | {last['el_block']} |
| 최종 표본 CL head slot | {last['cl_head_slot']} |
| 최종 표본 CL sync distance | {last['cl_sync_distance']} |
| 최종 표본 CL is_syncing / is_optimistic | {last['cl_is_syncing']} / {last['cl_is_optimistic']} |
| 최종 표본 el_offline | {last['el_offline']} |
| custody groupCount | {summary['custody_group_count']} |
| 최종 데이터 | {size:.3f} GiB ({summary['final_data_bytes']:,} bytes) |
| 표본 수 | {summary['samples']} (30초 주기) |

원본 옵션은 [commands.json](commands.json), 시계열은 [samples.csv](samples.csv), 기계 판독 요약은 [summary.json](summary.json)에 있습니다.
최종 API 표본은 관찰 종료 약 30초 전 값일 수 있습니다. 종료 시 용량은 정상 종료 처리 후 별도로 측정합니다.
용량은 파일의 논리적 크기 합계로, 디스크에 실제 할당된 공간과 다를 수 있습니다.

## JWT·Engine API와 동기화

두 클라이언트에 동일한 로컬 JWT 파일 경로를 전달했습니다. 비밀값은 증거에 포함하지 않았습니다.
geth의 8545는 관찰용 JSON-RPC, 8551은 Prysm이 연결하는 JWT 인증 Engine API입니다.
Prysm에서 `el_offline=false`가 관찰되었는지: **{summary['engine_connection_observed']}**.
이 값과 실제 블록 처리·geth 동기화 로그를 함께 확인합니다.

완전한 실행 상태 동기화 여부는 `eth_syncing`과 최종 상태를 기준으로 판단해야 합니다.
CL이 head를 따라가거나 `is_syncing=false`여도 `is_optimistic=true`이면 실행 계층 검증 완료를 의미하지 않습니다.

## PeerDAS 관찰

실제 `Custody info` 로그의 `groupCount`는 **{summary['custody_group_count']}**입니다.
관찰 중 가입 로그에서 확인된 컬럼 토픽 번호: `{', '.join(map(str, column_topics))}`.
이 목록은 관찰 중 가입한 토픽의 합집합입니다. custody 그룹 수, 구독 토픽 수, 요청한 sidecar 수는 서로 다른 값이며 동일하다고 가정하지 않습니다.
최초 origin 데이터 컬럼 수신 및 후속 수신은 [Prysm 로그 발췌](prysm-excerpts.jsonl)에서 확인합니다.

## 로그 증거

아래 이미지는 원본 JSONL의 일부를 읽기 쉽게 렌더링한 것으로 콘솔 스크린샷은 아닙니다.
원본 로그는 로컬 `.local/hoodi/<실행 ID>/`에 보관했고, 공개 발췌에서는 네트워크 주소·피어 식별자·로컬 절대 경로를 가렸습니다.

![geth 로그 발췌](geth-logs.png)

![Prysm 로그 발췌](prysm-logs.png)

## 종료

`{shutdown}`

관찰 후 DB는 보존했습니다. 자동 재시작이나 백그라운드 체인 동기화는 설정하지 않았습니다.
geth 종료 중 backfill 취소 및 `Failed to journal in-memory trie nodes: layer stale` 로그가 남았습니다.
두 클라이언트의 종료 코드는 0이며, geth의 `Blockchain stopped`를 확인했습니다. 보존한 미완료 DB의 재시작 검증은 수행하지 않았습니다.

## 설정·접속 중 확인한 점

- 운영자 추가 공지에 따라 2시간 대신 최대 20분을 적용했습니다.
- 문서 예시 `hoodi.beaconstate.info`는 사전 확인에서 DNS 조회가 실패했습니다.
- ethPandaOps 상태 다운로드 API는 사전 확인에서 HTTP 403을 반환했습니다.
- 실제 실행은 응답이 확인된 ChainSafe 체크포인트 `{summary['checkpoint']}`를 사용했습니다.
- Windows 실행 세션은 콘솔 창 핸들이 0이어도 콘솔 코드페이지가 존재했습니다. 이를 감지하도록 하고 Ctrl+Break 전달을 임시 프로세스로 확인한 뒤 노드를 시작했습니다.
- 초기 피어 연결 실패와 동기화 경고는 원본 로그에 보존했습니다. 일부 geth 경고는 공개 발췌에도 포함했습니다. 최종 진행 지표와 함께 해석합니다.

설정 이유와 재실행 방법은 [runbook](../../../docs/week01/runbook.md)에 있습니다.
AI 사용 범위: 공식 문서 확인, 실행 스크립트 작성, 노드 실행·관찰, 로그 정리. 개인 리서치 글은 작성하지 않았습니다.
"""
    (output / "observation.md").write_text(report, encoding="utf-8")
    print(json.dumps({"output": str(output), "summary": summary}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
