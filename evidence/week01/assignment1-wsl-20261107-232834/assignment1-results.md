# 과제1 재실행: 상세 가이드에 따른 증거

기준: `과제1_노드_손으로_띄우기.pdf` 2쪽 전체. 관찰 시간은 운영자 추가 공지에 따라 20분을 적용했습니다.
이 기록은 실행 증거와 기술 메모이며, 개인 리서치 글의 본문은 직접 작성합니다.

| 구분 | 결과 |
| --- | --- |
| 환경 | WSL2 Ubuntu, Linux용 geth·Prysm 바이너리 |
| 시작 / 종료 완료 | 2026-11-07 23:28:34 KST / 2026-11-07 23:49:19 KST |
| 관찰 시간 | 1200.4초 (첫 90초는 geth만 실행) |
| 체크포인트 공급자 | https://hoodi.checkpoint.sigp.io |
| Docker·Kurtosis / kind Ready·삭제 | [설치 검증 기록](../prerequisites-wsl/tools-check.json), Ready=True, 삭제=True |
| 종료 상태 | `{"geth": {"signal": "SIGINT", "returncode": 0}, "prysm": {"signal": "SIGINT", "returncode": 0}}` |
| 정리 전 du 결과 | geth 1.5G / prysm 837M |
| 체인 데이터 정리 | 체인 데이터 삭제 확인 완료 |

관찰 시간은 monotonic 시계로 측정했습니다. WSL 벽시계 타임스탬프의 단순 차이와 몇 초 차이가 있습니다.

## ① CL 없는 EL

처음 90초 동안 geth만 실행하고 Prysm 프로세스는 시작하지 않았습니다.
EL 단독 표본의 블록 높이: `['0x0', '0x0']`.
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
geth의 실제 RPC 처리 로그에서 확인한 메서드: `engine_forkchoiceUpdatedV3, engine_newPayloadV4`.
`engine_newPayload` 계열은 실행 페이로드 검증 요청, `engine_forkchoiceUpdated` 계열은 합의 계층의 head 정보 전달에 연결됩니다.
메서드 호출 성공 로그는 실행 페이로드가 최종 VALID라는 뜻과 구분해야 합니다.

![실제 Engine API 로그](02-engine-api.png)

## ③ 체크포인트 검증

결과: **지정 탐색기 대조 미완료 (접근 오류 기록 확인); 대체 독립 공급자에서는 일치 확인**.
로컬 응답은 [finalized-header.json](finalized-header.json), 외부 요청 결과는 [checkpoint-comparison.json](checkpoint-comparison.json)에 있습니다.
대체 독립 공급자 대조는 [checkpoint-alternative.json](checkpoint-alternative.json)에 있습니다.
![같은 슬롯의 상태 루트 대조](03-checkpoint.png)
같은 slot의 **Beacon 헤더 state_root**를 비교합니다. Beacon 블록 root나 EL 상태 루트와 혼동하지 않습니다.
HTTP 200 자체를 체크포인트 내용의 정확성 검증으로 간주하지 않습니다.

## ④ 동기화 단계

30초 간격의 `eth_syncing`, `net_peerCount`, Beacon `node/syncing`, `node/peer_count`는 [samples.csv](samples.csv)에 있습니다.
geth 헤더 다운로드 이후 블록 본문·영수증 및 상태 다운로드가 진행되는지를 실제 로그에서 확인합니다.
20분에 관찰을 종료하며 전체 동기화를 기다리지 않습니다.
이번 WSL2 관찰에서는 블록 본문·영수증 다운로드 단계 도달을 확인하지 못했습니다. 이번 WSL2 관찰 시간 안에는 상태 다운로드 단계의 로그를 확보하지 못했습니다. 전체 동기화 완료를 의미하지 않습니다.
헤더 다운로드는 로그의 downloaded·left 값으로 확인하며, 이 단계에서 `eth_syncing`의 currentBlock 등이 계속 0이어도 다운로드가 없다고 판단하지 않습니다.
앞선 Windows 실행의 본문·상태 다운로드 로그는 별도 실행 증거이며 이번 실행에서 관찰했다고 합치지 않습니다.

![동기화 단계 로그](04-sync-stages.png)

## ⑤ PeerDAS 커스터디

`node/identity` 전체 응답의 공개용 사본: [identity.json](identity.json).
원본 응답은 로컬에 보존하고 주소·피어 식별자는 공개용 사본에서 가렸습니다.
응답의 metadata에서 찾은 커스터디 필드: `{"custody_group_count": "4"}`.
custody와 sampling을 구분하며, origin sidecar 수신 수를 커스터디 설정값으로 대신하지 않습니다.
이번 실행은 밸리데이터 없는 풀노드이고 `custody_group_count=4`입니다.
Fulu 사양의 컬럼 수와 전체 custody 그룹 수는 각각 128이므로 그룹당 컬럼은 1개이며, 이번 노드의 custody 대상은 **4개 컬럼**입니다.
한편 최소 sampling 범위는 `max(8, custody_group_count)`이므로 **8개**이며, custody 대상 수와 구분합니다.

![identity와 커스터디](05-custody.png)

## CS 연결: JWT·HMAC

인증된 Engine API 8551에 같은 읽기용 요청을 보내 토큰 조건만 바꿨습니다.
실제 HTTP 결과: `{'missing': 401, 'wrong_secret': 401, 'correct_secret': 200}`. 원본 응답: [jwt-hmac-test.json](jwt-hmac-test.json).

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
