# 1주차 Hoodi 관찰 실습 절차

이 문서는 `과제1_노드_손으로_띄우기.pdf` 2쪽을 기준으로 한 실행 절차와 설정 근거입니다.
제출 대상은 노션의 과제1 페이지와 구글 폼이며, 개인 리서치 글의 본문은 직접 작성합니다.

## 범위

- 최신 운영 공지에 따라 관찰 시간은 **20분**입니다. 2시간 관찰은 하지 않습니다.
- geth 실행 클라이언트와 Prysm 비콘 노드를 바이너리로 실행합니다.
- Hoodi 연결, JWT·Engine API 통신, 동기화 시작, PeerDAS 관련 로그를 관찰합니다.
- 밸리데이터·지갑·스테이킹은 구성하지 않습니다.
- 전체 동기화 완료는 이번 실습의 목표가 아닙니다.

## 실행

Windows에서는 WSL2 Ubuntu를 사용합니다. Ubuntu에서 프로젝트 디렉토리로 이동한 뒤 실행합니다.

```bash
source scripts/activate-wsl.sh
python3 scripts/check_prerequisites_wsl.py
python3 scripts/run_assignment1_wsl.py
```

스크립트는 geth를 시작한 시점부터 총 20분을 측정합니다. 첫 90초는 CL 없이 EL을 관찰하고 이후 Prysm을 연결합니다.
체크포인트 다운로드와 초기화 시간도 포함합니다.
API·메트릭 포트에 다른 프로세스가 있으면 시작하지 않습니다.
각 실행은 독립적인 실행 ID를 사용하며 기존 데이터를 덮어쓰지 않습니다.

수집 위치:

- `.local/hoodi/<실행 ID>/run.json`: 실행 옵션, 시간, PID, 종료 결과
- `.local/hoodi/<실행 ID>/geth.jsonl`: geth 원본 로그
- `.local/hoodi/<실행 ID>/prysm.jsonl`: Prysm 원본 로그
- `.local/hoodi/<실행 ID>/samples.jsonl`: 30초 간격의 API 상태와 용량
- `.local/hoodi/<실행 ID>/`: 원본 API 응답과 외부 탐색기 응답도 보관
- `evidence/week01/<실행 ID>/`: 공개용 API 응답·시계열·인증·포트 증거
- `data/hoodi/<실행 ID>/`: 노드 DB 및 체인 데이터

20분 후 SIGINT(Ctrl+C에 해당)로 두 클라이언트를 정상 종료합니다.
누적 데이터가 20GiB를 넘으면 조기 종료합니다. geth 자체의 최소 여유 공간 보호도 활성화합니다.
이는 관찰 시간 제한과 별개의 용량 보호 기준이며, 측정 주기에 따라 잠깐 초과할 수 있습니다.
정상 종료 처리는 관찰 종료 후 별도로 기다립니다. 90초 안에 끝나지 않은 프로세스는 추가 종료 조치를 하고 그 사실을 기록합니다.

중간에 종료해야 하면 해당 실행 로그 폴더에 빈 `STOP` 파일을 만듭니다.
스크립트는 다음 확인 시 정상 종료 절차를 실행합니다.

관찰이 종료된 후에는 다음 명령으로 공개용 증거를 다시 생성할 수 있습니다.
이미지 생성에는 Python 패키지 Pillow가 필요합니다.

```powershell
python .\scripts\summarize_assignment1.py
```

결과는 `evidence/week01/<실행 ID>/`에 저장됩니다. 원본 로그의 로컬 경로와 네트워크 식별자는 공개 발췌에서 가립니다.

## geth 옵션과 이유

| 옵션 | 이유 |
| --- | --- |
| `--hoodi` | 공개 Hoodi 테스트넷 사용. chain ID와 network ID는 560048이어야 함 |
| `--datadir` | 프로젝트의 실행별 폴더에 데이터 저장 |
| `--syncmode snap` | 현재 상태를 받는 일반적인 동기화 방식으로 시작 |
| `--cache 512` | 16GB 노트북에서 캐시 예산을 512MiB로 제한. 프로세스 전체 메모리 상한은 아님 |
| `--maxpeers 25` | 실습 중 피어 연결 수를 제한 |
| `--nat none` | WSL2에서 자동 NAT 포트 매핑 없이 아웃바운드 피어 연결로 관찰 |
| `--datadir.minfreedisk 15360` | geth 자체의 여유 디스크 보호 기준을 15GiB로 지정 |
| `--http --http.addr 127.0.0.1 --http.port 8545` | 로컬 관찰용 JSON-RPC |
| `--http.api eth,net,web3` | 동기화·블록·피어·버전 확인에 필요한 API |
| `--authrpc.addr 127.0.0.1 --authrpc.port 8551` | Prysm이 연결하는 JWT 인증 Engine API |
| `--authrpc.vhosts localhost,127.0.0.1` | 로컬 호스트명 허용 |
| `--authrpc.jwtsecret` | Prysm과 같은 JWT 파일 사용 |
| `--ipcdisable` | 이번 관찰에서 사용하지 않는 IPC 비활성화 |
| `--log.format json --verbosity 4` | 실제 Engine API 메서드 처리 로그를 확보하기 위한 디버그 수준 로그 |

## Prysm 옵션과 이유

| 옵션 | 이유 |
| --- | --- |
| `--hoodi` | geth와 동일한 네트워크 선택 |
| `--datadir` | 실행별 프로젝트 폴더 사용 |
| `--execution-endpoint http://127.0.0.1:8551` | geth의 인증된 Engine API에 연결 |
| `--jwt-secret` | geth와 같은 32바이트 비밀값 파일 사용 |
| `--checkpoint-sync-url` | 공개 공급자의 최근 체크포인트에서 시작. 초기 상태에 대해 공급자를 신뢰하는 방식 |
| `--genesis-beacon-api-url` | 과제 PDF와 같이 동일 공급자에서 genesis 상태를 받도록 명시 |
| `--p2p-max-peers 40` | 피어 수와 노트북 자원 사용 사이의 실습용 절충 |
| `--http-host 127.0.0.1 --http-port 3500` | 로컬 Beacon REST API 관찰 |
| `--rpc-host 127.0.0.1` | gRPC 서버를 로컬에 바인딩 |
| `--monitoring-host 127.0.0.1` | 기본 8080 메트릭 포트를 로컬에 바인딩 |
| `--log-format json --verbosity debug` | 커스터디와 초기화 관련 세부 로그 확보 |
| `--accept-terms-of-use` | 비대화식 실행을 위한 이용조건 수락 옵션 |

아카이브 모드 및 과거 블록 backfill은 활성화하지 않습니다.
PeerDAS 커스터디 컬럼 수는 기본 네트워크·클라이언트 동작을 관찰하며 임의로 조정하지 않습니다.

## 확인할 증거

1. CL 없는 EL: 첫 90초 동안의 경고와 블록 높이, 피어 연결 여부
2. EL·CL 연결: Prysm 시작 전후와 실제 `engine_newPayload`·`engine_forkchoiceUpdated` 처리 로그
3. 체크포인트 검증: 로컬 `headers/finalized`와 같은 slot의 외부 탐색기 Beacon state_root 대조
4. 동기화 단계: geth 로그 단계와 `eth_syncing` 시간별 표본
5. PeerDAS: `node/identity` 전체 응답의 `metadata.custody_group_count` 등 실제 필드 확인

추가로 Docker hello-world, kind bay 클러스터 Ready와 삭제, Kurtosis 버전을 확인합니다.
CS 질문은 JWT·HMAC을 선택해 토큰 없음·잘못된 비밀·정상 비밀의 HTTP 응답을 비교합니다.
프로세스별 실제 리슨 포트도 `ss -tulpn`으로 수집합니다.

관찰 후에는 `du -sh`를 기록하고, 노드가 종료된 것을 확인한 다음 이번 실습이 만든 체인 데이터만 삭제합니다.
원본 로그·API 응답·설정·증거 이미지는 별도로 보존합니다.

`eth_blockNumber`가 0이거나 `is_optimistic=true`라는 이유만으로 초기 동기화가 실패했다고 단정하지 않습니다.
실행 계층이 상태를 받는 동안에는 비콘 체인의 head를 따라가도 실행 검증이 완료되지 않을 수 있습니다.
실제로 수집된 값과 로그를 함께 확인합니다.

PeerDAS에서 custody와 sampling도 구분합니다. Fulu DAS 사양은 최소 custody 그룹 수를 4,
최소 샘플 수를 8로 정하고, 샘플링 범위를 `max(SAMPLES_PER_SLOT, custody_group_count)`로 계산합니다.
따라서 custody 그룹 4와 origin sidecar 수신 8이 함께 보이는 것만으로 설정 불일치라고 판단하지 않습니다.
실제 토픽 가입 목록은 로그에서 따로 확인합니다.

## 직접 작성할 글의 질문

- 실행 클라이언트와 합의 클라이언트를 왜 함께 띄워야 했는가?
- 일반 JSON-RPC 8545와 인증된 Engine API 8551은 어떤 역할이 다른가?
- 체크포인트 다운로드, CL head 추적, EL snap sync는 어떻게 달랐는가?
- 관찰된 custody group·column은 무엇이며 전반기 블롭 학습과 어떻게 연결되는가?
- 관찰 중 경고는 어떤 로그·지표로 판단했는가?
- 20분 동안의 데이터 증가량과 실습 범위는 무엇이었는가?

## 공식 자료

- [Prysm JWT 인증과 Hoodi 연결](https://prysm.offchainlabs.com/docs/configure-prysm/authentication/)
- [geth 동기화 방식](https://geth.ethereum.org/docs/fundamentals/sync-modes)
- [geth 합의 클라이언트 연결](https://geth.ethereum.org/docs/getting-started/consensus-clients)
- [Prysm 실행 옵션](https://prysm.offchainlabs.com/docs/configure-prysm/parameters/)
- [공개 체크포인트 공급자 목록](https://eth-clients.github.io/checkpoint-sync-endpoints/)
- [Fulu DAS Core: custody와 sampling](https://ethereum.github.io/consensus-specs/specs/fulu/das-core/)
