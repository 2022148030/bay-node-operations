# 1주차 Hoodi 관찰: 자동 수집 사실 기록

이 문서는 AI가 실행 로그와 API 응답을 정리한 증거입니다. 참가자가 직접 작성해야 하는 리서치 글을 대신하지 않습니다.

| 항목 | 실제 결과 |
| --- | --- |
| 시작 | 2026-11-07 18:32:14 KST |
| 관찰 종료 | 2026-11-07 18:52:15 KST |
| 프로세스 종료 완료 | 2026-11-07 18:53:07 KST |
| 관찰 시간 | 1200.7초 |
| 종료 이유 | `time_limit` |
| 체인 ID | `0x88bb0` (560048: Hoodi) |
| geth 최대 연결 피어 | 11 |
| Prysm 최대 연결 피어 | 40 |
| geth 최대 동기화 현재 블록 | 389049 |
| geth 최대 동기화 목표 블록 | 3967731 |
| geth 헤더 다운로드 최대 진행값 | 3967702 |
| geth 다운로드 계정 최대 수 | 3792668 |
| geth 다운로드 계정 최대 바이트 | 829410488 |
| geth 최종 상태 다운로드 로그의 진행률 | 7.41% |
| geth 최종 체인 다운로드 로그의 진행률 | 10.23% |
| 최종 표본 EL 블록 | 0 |
| 최종 표본 CL head slot | 4319308 |
| 최종 표본 CL sync distance | 0 |
| 최종 표본 CL is_syncing / is_optimistic | False / True |
| 최종 표본 el_offline | False |
| custody groupCount | 4 |
| 최종 데이터 | 8.045 GiB (8,638,005,070 bytes) |
| 표본 수 | 40 (30초 주기) |

원본 옵션은 [commands.json](commands.json), 시계열은 [samples.csv](samples.csv), 기계 판독 요약은 [summary.json](summary.json)에 있습니다.
최종 API 표본은 관찰 종료 약 30초 전 값일 수 있습니다. 종료 시 용량은 정상 종료 처리 후 별도로 측정합니다.
용량은 파일의 논리적 크기 합계로, 디스크에 실제 할당된 공간과 다를 수 있습니다.

## JWT·Engine API와 동기화

두 클라이언트에 동일한 로컬 JWT 파일 경로를 전달했습니다. 비밀값은 증거에 포함하지 않았습니다.
geth의 8545는 관찰용 JSON-RPC, 8551은 Prysm이 연결하는 JWT 인증 Engine API입니다.
Prysm에서 `el_offline=false`가 관찰되었는지: **True**.
이 값과 실제 블록 처리·geth 동기화 로그를 함께 확인합니다.

완전한 실행 상태 동기화 여부는 `eth_syncing`과 최종 상태를 기준으로 판단해야 합니다.
CL이 head를 따라가거나 `is_syncing=false`여도 `is_optimistic=true`이면 실행 계층 검증 완료를 의미하지 않습니다.

## PeerDAS 관찰

실제 `Custody info` 로그의 `groupCount`는 **4**입니다.
관찰 중 가입 로그에서 확인된 컬럼 토픽 번호: `1, 5, 17, 19, 33, 42, 71, 75, 87, 95, 102, 103, 108, 117, 124`.
이 목록은 관찰 중 가입한 토픽의 합집합입니다. custody 그룹 수, 구독 토픽 수, 요청한 sidecar 수는 서로 다른 값이며 동일하다고 가정하지 않습니다.
최초 origin 데이터 컬럼 수신 및 후속 수신은 [Prysm 로그 발췌](prysm-excerpts.jsonl)에서 확인합니다.

## 로그 증거

아래 이미지는 원본 JSONL의 일부를 읽기 쉽게 렌더링한 것으로 콘솔 스크린샷은 아닙니다.
원본 로그는 로컬 `.local/hoodi/<실행 ID>/`에 보관했고, 공개 발췌에서는 네트워크 주소·피어 식별자·로컬 절대 경로를 가렸습니다.

![geth 로그 발췌](geth-logs.png)

![Prysm 로그 발췌](prysm-logs.png)

## 종료

`{"prysm": {"signal": "CTRL_BREAK_EVENT", "returncode": 0}, "geth": {"signal": "CTRL_BREAK_EVENT", "returncode": 0}}`

관찰 후 DB는 보존했습니다. 자동 재시작이나 백그라운드 체인 동기화는 설정하지 않았습니다.
geth 종료 중 backfill 취소 및 `Failed to journal in-memory trie nodes: layer stale` 로그가 남았습니다.
두 클라이언트의 종료 코드는 0이며, geth의 `Blockchain stopped`를 확인했습니다. 보존한 미완료 DB의 재시작 검증은 수행하지 않았습니다.

## 설정·접속 중 확인한 점

- 운영자 추가 공지에 따라 2시간 대신 최대 20분을 적용했습니다.
- 문서 예시 `hoodi.beaconstate.info`는 사전 확인에서 DNS 조회가 실패했습니다.
- ethPandaOps 상태 다운로드 API는 사전 확인에서 HTTP 403을 반환했습니다.
- 실제 실행은 응답이 확인된 ChainSafe 체크포인트 `https://beaconstate-hoodi.chainsafe.io`를 사용했습니다.
- Windows 실행 세션은 콘솔 창 핸들이 0이어도 콘솔 코드페이지가 존재했습니다. 이를 감지하도록 하고 Ctrl+Break 전달을 임시 프로세스로 확인한 뒤 노드를 시작했습니다.
- 초기 피어 연결 실패와 동기화 경고는 원본 로그에 보존했습니다. 일부 geth 경고는 공개 발췌에도 포함했습니다. 최종 진행 지표와 함께 해석합니다.

설정 이유와 재실행 방법은 [runbook](../../../docs/week01/runbook.md)에 있습니다.
AI 사용 범위: 공식 문서 확인, 실행 스크립트 작성, 노드 실행·관찰, 로그 정리. 개인 리서치 글은 작성하지 않았습니다.
