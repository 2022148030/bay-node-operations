"""Build an evidence-backed checklist for the actual two-page assignment."""
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import sys

from summarize_hoodi import flattened, log_image, read_lines, clock
from hoodi_http import clean

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    latest = json.loads((ROOT / ".local/hoodi/assignment1-latest.json").read_text(encoding="utf-8"))
    # The runner writes Linux paths, while this exporter may run on Windows.
    run_id = latest["run"].split("/")[-1]
    local = ROOT / ".local/hoodi" / run_id
    output = local / "preview" if args.preview else ROOT / "evidence/week01" / run_id
    output.mkdir(parents=True, exist_ok=True)
    manifest_file = local / "run.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {"run_id":run_id}
    if not args.preview and "stopped_utc" not in manifest:
        raise RuntimeError("Final report requires completed client shutdown")
    source_output = ROOT / "evidence/week01" / run_id
    def get(name, default=None):
        path = source_output / name
        return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default
    geth = read_lines(local / "geth.jsonl")
    prysm = read_lines(local / "prysm.jsonl")
    samples = read_lines(local / "samples.jsonl")
    rows = [flattened({**s,"cl":s.get("cl") or {},"free_bytes":None}) | {"phase":s["phase"]} for s in samples]
    solo = [s for s in samples if s["phase"] == "el_only"]
    warning = [r for r in geth if "no consensus updates" in r.get("msg", "") or "no beacon client" in r.get("msg", "")]
    solo_end = next((s["utc"] for s in samples if s["phase"]=="el_cl"), None)
    solo_warning = [r for r in warning if not solo_end or datetime.fromisoformat(r["t"]) < datetime.fromisoformat(solo_end)]
    rpc = [r for r in geth if re.search(r"Served engine_(newPayload|forkchoiceUpdated)",r.get("msg", ""))]
    methods = sorted({m.group(0) for r in rpc for m in [re.search(r"engine_\w+",r.get("msg", ""))] if m})
    identity = get("identity.json",{})
    metadata = identity.get("data",{}).get("metadata",{})
    custody_fields = {k:v for k,v in metadata.items() if "custody" in k.lower() or k.lower()=="cgc"}
    comparison = get("checkpoint-comparison.json",{})
    alternate = get("checkpoint-alternative.json",{})
    manual = get("checkpoint-beaconchain-manual.json",{})
    checkpoint_ok = bool(comparison.get("verified") or manual.get("verified"))
    auth = get("jwt-hmac-test.json",{})
    infra_path = ROOT / "evidence/week01/prerequisites-wsl/tools-check.json"
    infra = json.loads(infra_path.read_text(encoding="utf-8")) if infra_path.exists() else []
    infra_ready = any("condition met" in r.get("stdout", "") and r.get("returncode")==0 for r in infra)
    infra_deleted = any("Deleted nodes" in r.get("stderr", "") and r.get("returncode")==0 for r in infra)
    header_progress = [r for r in geth if r.get("msg")=="Syncing beacon headers"]
    state_progress = [r for r in geth if r.get("msg")=="Syncing: state download in progress"]
    chain_progress = [r for r in geth if r.get("msg")=="Syncing: chain download in progress"]
    state_note = "상태 다운로드 로그를 확보했습니다." if state_progress else "이번 WSL2 관찰 시간 안에는 상태 다운로드 단계의 로그를 확보하지 못했습니다. 전체 동기화 완료를 의미하지 않습니다."
    chain_note = "블록 본문·영수증 다운로드 로그를 확보했습니다." if chain_progress else "이번 WSL2 관찰에서는 블록 본문·영수증 다운로드 단계 도달을 확인하지 못했습니다."
    results = {
        "run_id":run_id, "manifest":manifest,
        "prerequisites_ready":infra_ready,"kind_deleted":infra_deleted,
        "el_only_sample_count":len(solo),"el_only_block_numbers":[s["el"]["eth_blockNumber"] for s in solo if s["el"].get("eth_blockNumber") is not None],
        "beacon_warning_count_total":len(warning),"el_only_warning_count":len(solo_warning),"engine_methods":methods,
        "custody_fields":custody_fields,"checkpoint_verified_beaconchain":checkpoint_ok,
        "checkpoint_alternate":alternate,"jwt_http_status":{k:v.get("http_status") for k,v in auth.items()},
        "last_sample":rows[-1] if rows else None,
        "last_header_progress":header_progress[-1] if header_progress else None,
        "last_state_progress":state_progress[-1] if state_progress else None,
        "last_chain_progress":chain_progress[-1] if chain_progress else None}
    (output / "checklist-results.json").write_text(json.dumps(clean(results),ensure_ascii=False,indent=2),encoding="utf-8")
    if rows:
        with (output / "samples.csv").open("w",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    for name, records in (("geth",geth),("prysm",prysm)):
        buckets = {}
        for row in records:
            message = row.get("msg", "")
            if re.search(r"no consensus updates|no beacon client|Served engine_(newPayload|forkchoiceUpdated)|Connected to new endpoint|Custody info|Synced to head|Syncing beacon headers|Syncing: (chain|state)|Blockchain stopped|shutting down|Stopping beacon",message,re.I):
                buckets.setdefault(message,[]).append(clean(row))
        chosen=[]
        for message, items in buckets.items():
            chosen.extend(items[:2])
            if len(items)>2:
                chosen.append(items[-1])
        chosen.sort(key=lambda row:row.get("time",row.get("t","")))
        (output/(name+"-excerpts.jsonl")).write_text("\n".join(json.dumps(r,ensure_ascii=False) for r in chosen)+"\n",encoding="utf-8")
    log_image(output/"01-el-only.png","01 | EL without CL | observed warning",[clean(r) for r in solo_warning[:2]])
    connection=[r for r in prysm if r.get("msg")=="Connected to new endpoint"][:1]
    connection.extend([r for r in rpc if "engine_newPayload" in r.get("msg", "")][:2])
    connection.extend([r for r in rpc if "engine_forkchoiceUpdated" in r.get("msg", "")][:2])
    connection.sort(key=lambda row:row.get("time",row.get("t","")))
    log_image(output/"02-engine-api.png","02 | EL + CL | actual Engine API method logs",[clean(r) for r in connection])
    final_header=get("finalized-header.json",{})
    msg=final_header.get("data",{}).get("header",{}).get("message",{})
    root_rows=[{"time":"Local Beacon API", "level":"JSON", "msg":"headers/finalized", "slot":msg.get("slot"),"state_root":msg.get("state_root")}]
    for row in alternate.get("sources",[]):
        if row.get("match") and row.get("state_roots"):
            root_rows.append({"time":"Independent source", "level":"JSON", "msg":row["url"], "http_status":row["http_status"],"state_root":msg.get("state_root"),"match":True})
    root_rows.append({"time":"Assigned explorer", "level":"HTTP", "msg":"hoodi.beaconcha.in", "page_status":403,"API_status":401,"verified":checkpoint_ok})
    log_image(output/"03-checkpoint.png","03 | Same-slot Beacon state_root comparison",root_rows,
              subtitle="Captured API responses | independent sources | assigned explorer access error retained")
    stages = header_progress[:1]+header_progress[-1:]+chain_progress[:1]+state_progress[:1]+chain_progress[-1:]+state_progress[-1:]
    stages.sort(key=lambda row:row.get("t", ""))
    log_image(output/"04-sync-stages.png","04 | geth snap sync | progress over time",[clean(r) for r in stages])
    custody_rows = [r for r in prysm if r.get("msg")=="Custody info"][:1]
    custody_rows += [{"time":"Captured node/identity", "level":"API", "msg":"metadata fields", **metadata}]
    log_image(output/"05-custody.png","05 | PeerDAS | node/identity response and log",[clean(r) for r in custody_rows],
              subtitle="Captured node/identity metadata + actual Custody info log | identifiers redacted")
    checkpoint_status = "지정 탐색기와 일치 확인" if checkpoint_ok else "지정 탐색기 대조 미완료 (접근 오류 기록 확인)"
    if alternate.get("verified"):
        checkpoint_status += "; 대체 독립 공급자에서는 일치 확인"
    elapsed=manifest.get("observed_seconds")
    started=clock(manifest["started_utc"]) if manifest.get("started_utc") else "진행 중"
    ended=clock(manifest["stopped_utc"]) if manifest.get("stopped_utc") else "진행 중"
    du_summary = " / ".join(Path(line.split(maxsplit=1)[1]).name + " " + line.split()[0] for line in manifest.get("du", "").splitlines() if len(line.split(maxsplit=1))==2)
    cleanup = get("cleanup.json", [])
    cleanup_status = "체인 데이터 삭제 확인 완료" if cleanup and all(r.get("Status") in {"removed","already_absent"} for r in cleanup) else "체인 데이터 정리 대기"
    article = f"""# 과제1 재실행: 상세 가이드에 따른 증거

기준: `과제1_노드_손으로_띄우기.pdf` 2쪽 전체. 관찰 시간은 운영자 추가 공지에 따라 20분을 적용했습니다.
이 기록은 실행 증거와 기술 메모이며, 개인 리서치 글의 본문은 직접 작성합니다.

| 구분 | 결과 |
| --- | --- |
| 환경 | WSL2 Ubuntu, Linux용 geth·Prysm 바이너리 |
| 시작 / 종료 완료 | {started} / {ended} |
| 관찰 시간 | {elapsed}초 (첫 90초는 geth만 실행) |
| 체크포인트 공급자 | {manifest.get('checkpoint',get('checkpoint-probes.json'))} |
| Docker·Kurtosis / kind Ready·삭제 | [설치 검증 기록](../prerequisites-wsl/tools-check.json), Ready={infra_ready}, 삭제={infra_deleted} |
| 종료 상태 | `{json.dumps(manifest.get('shutdown',{}),ensure_ascii=False)}` |
| 정리 전 du 결과 | {du_summary} |
| 체인 데이터 정리 | {cleanup_status} |

관찰 시간은 monotonic 시계로 측정했습니다. WSL 벽시계 타임스탬프의 단순 차이와 몇 초 차이가 있습니다.

## ① CL 없는 EL

처음 90초 동안 geth만 실행하고 Prysm 프로세스는 시작하지 않았습니다.
EL 단독 표본의 블록 높이: `{results['el_only_block_numbers']}`.
피어 연결과 합의 계층이 제공하는 체인 head 정보는 구분해야 합니다.
geth는 합의 클라이언트로부터 동기화 목표 head를 받아야 공개 PoS 체인을 따라갈 수 있습니다.

실제 버전의 경고 문구와 횟수는 원본 로그로 판단합니다.
짧은 단독 구간에서 경고가 여러 번 반복됐다고 가정하지 않습니다.
v1.17.10의 문구는 `Beacon client online, but no consensus updates received in a while`였습니다.
이 문구는 Prysm 시작 전에도 관찰됐으므로, 문구의 online만으로 실제 CL 연결을 판정하지 않습니다.
실제 연결은 ②의 프로세스 시작 시각과 Engine API 호출 로그를 함께 봅니다.

![EL 단독 로그](01-el-only.png)

## ② EL·CL 연결

Prysm 시작 시각과 geth 단독 구간은 [run.json](run.json)에 구분했습니다.
geth의 실제 RPC 처리 로그에서 확인한 메서드: `{', '.join(methods)}`.
`engine_newPayload` 계열은 실행 페이로드 검증 요청, `engine_forkchoiceUpdated` 계열은 합의 계층의 head 정보 전달에 연결됩니다.
메서드 호출 성공 로그는 실행 페이로드가 최종 VALID라는 뜻과 구분해야 합니다.

![실제 Engine API 로그](02-engine-api.png)

## ③ 체크포인트 검증

결과: **{checkpoint_status}**.
로컬 응답은 [finalized-header.json](finalized-header.json), 외부 요청 결과는 [checkpoint-comparison.json](checkpoint-comparison.json)에 있습니다.
대체 독립 공급자 대조는 [checkpoint-alternative.json](checkpoint-alternative.json)에 있습니다.
![같은 슬롯의 상태 루트 대조](03-checkpoint.png)
같은 slot의 **Beacon 헤더 state_root**를 비교합니다. Beacon 블록 root나 EL 상태 루트와 혼동하지 않습니다.
HTTP 200 자체를 체크포인트 내용의 정확성 검증으로 간주하지 않습니다.

## ④ 동기화 단계

30초 간격의 `eth_syncing`, `net_peerCount`, Beacon `node/syncing`, `node/peer_count`는 [samples.csv](samples.csv)에 있습니다.
geth 헤더 다운로드 이후 블록 본문·영수증 및 상태 다운로드가 진행되는지를 실제 로그에서 확인합니다.
20분에 관찰을 종료하며 전체 동기화를 기다리지 않습니다.
{chain_note} {state_note}
헤더 다운로드는 로그의 downloaded·left 값으로 확인하며, 이 단계에서 `eth_syncing`의 currentBlock 등이 계속 0이어도 다운로드가 없다고 판단하지 않습니다.
앞선 Windows 실행의 본문·상태 다운로드 로그는 별도 실행 증거이며 이번 실행에서 관찰했다고 합치지 않습니다.

![동기화 단계 로그](04-sync-stages.png)

## ⑤ PeerDAS 커스터디

`node/identity` 전체 응답의 공개용 사본: [identity.json](identity.json).
원본 응답은 로컬에 보존하고 주소·피어 식별자는 공개용 사본에서 가렸습니다.
응답의 metadata에서 찾은 커스터디 필드: `{json.dumps(custody_fields,ensure_ascii=False)}`.
custody와 sampling을 구분하며, origin sidecar 수신 수를 커스터디 설정값으로 대신하지 않습니다.
이번 실행은 밸리데이터 없는 풀노드이고 `custody_group_count=4`입니다.
Fulu 사양의 컬럼 수와 전체 custody 그룹 수는 각각 128이므로 그룹당 컬럼은 1개이며, 이번 노드의 custody 대상은 **4개 컬럼**입니다.
한편 최소 sampling 범위는 `max(8, custody_group_count)`이므로 **8개**이며, custody 대상 수와 구분합니다.

![identity와 커스터디](05-custody.png)

## CS 연결: JWT·HMAC

인증된 Engine API 8551에 같은 읽기용 요청을 보내 토큰 조건만 바꿨습니다.
실제 HTTP 결과: `{results['jwt_http_status']}`. 원본 응답: [jwt-hmac-test.json](jwt-hmac-test.json).

HS256은 `HMAC-SHA256(공유 비밀키, base64url(header) + '.' + base64url(payload))`로 인증 태그를 만듭니다.
서버는 같은 비밀키로 계산한 태그와 전달된 태그를 대조합니다.
서로 다른 비밀키이면 검증에 실패합니다. 토큰에는 발급 시각 `iat`도 포함하며, geth는 시각 조건도 확인합니다.
JWT의 header·payload는 인코딩된 내용이며 암호화된 내용으로 해석하지 않습니다.
이번 기록에는 JWT 비밀값과 실제 인증 토큰을 포함하지 않았습니다.

프로세스별 TCP·UDP 리슨 포트는 [listening-ports.txt](listening-ports.txt)에 있습니다.
8545·8551은 로컬 루프백 바인딩을 확인합니다. 현대 Prysm의 QUIC UDP 13000 사용 여부도 실제 출력에 따라 구분합니다.

## 정리 및 제출

관찰 종료 후 geth가 디스크 쓰기를 마칠 때까지 기다렸습니다.
`du -sh`와 파일 크기를 기록한 뒤 체인 DB만 정리하며, 실제 삭제 결과는 별도 정리 기록을 확인합니다.
설정·원본 실행 로그·응답 증거는 체인 DB와 별도로 보관합니다.
실제 삭제 결과: [cleanup.json](cleanup.json). 앞선 Windows 실행과 이번 WSL 실행에서 만든 geth·Prysm DB만 대상으로 했습니다.
이미지는 실제 수집 로그·API 응답을 렌더링한 발췌이며 원본 콘솔 스크린샷은 아닙니다.

제출 대상은 노션의 과제1 페이지와 구글 폼입니다. GitHub 증거 링크는 보조 자료로 사용할 수 있습니다.
개인 글과 폼 제출을 수행했다고 표시하지 않았습니다.

## 공식 자료

- [Engine API JWT 인증 사양](https://github.com/ethereum/execution-apis/blob/main/src/engine/authentication.md)
- [geth 동기화 방식](https://geth.ethereum.org/docs/fundamentals/sync-modes)
- [Fulu DAS core](https://ethereum.github.io/consensus-specs/specs/fulu/das-core/)

AI 사용 범위: 지침 대조, 도구 설치, 실행 자동화, 로그·API·포트·JWT 실험 및 사실 정리.
"""
    (output/"assignment1-results.md").write_text(article,encoding="utf-8")
    print(json.dumps({"output":str(output),"results":results},ensure_ascii=False),flush=True)


if __name__ == "__main__":
    main()
