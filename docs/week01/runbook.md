# 1주차 Hoodi 관찰 실습 절차

이 문서는 실행 절차와 설정 근거입니다. 제출할 개인 리서치 글의 본문은 직접 작성합니다.

## 범위

- 최신 운영 공지에 따라 관찰 시간은 **20분**입니다. 2시간 관찰은 하지 않습니다.
- geth 실행 클라이언트와 Prysm 비콘 노드를 바이너리로 실행합니다.
- Hoodi 연결, JWT·Engine API 통신, 동기화 시작, PeerDAS 관련 로그를 관찰합니다.
- 밸리데이터·지갑·스테이킹은 구성하지 않습니다.
- 전체 동기화 완료는 이번 실습의 목표가 아닙니다.

## 실행

Python 3.10 이상을 설치한 Windows의 프로젝트 디렉토리에서 실행합니다.

```powershell
. .\scripts\activate.ps1
python .\scripts\hoodi_preflight.py
python .\scripts\observe_hoodi.py --minutes 20 --checkpoint https://beaconstate-hoodi.chainsafe.io
```

스크립트는 두 클라이언트를 시작한 시점부터 20분을 측정합니다. 체크포인트 다운로드와 초기화 시간도 포함합니다.
API·메트릭 포트에 다른 프로세스가 있으면 시작하지 않습니다.
각 실행은 독립적인 실행 ID를 사용하며 기존 데이터를 덮어쓰지 않습니다.

수집 위치:

- `.local/hoodi/<실행 ID>/run.json`: 실행 옵션, 시간, PID, 종료 결과
- `.local/hoodi/<실행 ID>/geth.jsonl`: geth 원본 로그
- `.local/hoodi/<실행 ID>/prysm.jsonl`: Prysm 원본 로그
- `.local/hoodi/<실행 ID>/samples.jsonl`: 30초 간격의 API 상태와 용량
- `.local/hoodi/<실행 ID>/prysm-metrics.txt`: 종료 전 Prysm 메트릭
- `data/hoodi/<실행 ID>/`: 노드 DB 및 체인 데이터

20분 후 Ctrl+Break 신호로 두 클라이언트를 정상 종료합니다.
누적 데이터가 20GiB를 넘거나 드라이브 여유 공간이 15GiB 미만이면 조기 종료합니다.
이는 관찰 시간 제한과 별개의 용량 보호 기준이며, 측정 주기에 따라 잠깐 초과할 수 있습니다.
정상 종료 처리는 관찰 종료 후 별도로 기다립니다. 신호 후 60초 안에 끝나지 않은 프로세스는 강제 종료하고 그 사실을 기록합니다.

중간에 종료해야 하면 해당 실행 로그 폴더에 빈 `STOP` 파일을 만듭니다.
스크립트는 다음 확인 시 정상 종료 절차를 실행합니다.

관찰이 종료된 후에는 다음 명령으로 공개용 증거를 다시 생성할 수 있습니다.
이미지 생성에는 Python 패키지 Pillow가 필요합니다.

```powershell
python .\scripts\summarize_hoodi.py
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
| `--datadir.minfreedisk 15360` | geth 자체의 여유 디스크 보호 기준을 15GiB로 지정 |
| `--http --http.addr 127.0.0.1 --http.port 8545` | 로컬 관찰용 JSON-RPC |
| `--http.api eth,net,web3` | 동기화·블록·피어·버전 확인에 필요한 API |
| `--authrpc.addr 127.0.0.1 --authrpc.port 8551` | Prysm이 연결하는 JWT 인증 Engine API |
| `--authrpc.vhosts localhost,127.0.0.1` | 로컬 호스트명 허용 |
| `--authrpc.jwtsecret` | Prysm과 같은 JWT 파일 사용 |
| `--ipcdisable` | 이번 관찰에서 사용하지 않는 IPC 비활성화 |
| `--log.format json --verbosity 3` | 파싱 가능한 정보 수준 로그 |

## Prysm 옵션과 이유

| 옵션 | 이유 |
| --- | --- |
| `--hoodi` | geth와 동일한 네트워크 선택 |
| `--datadir` | 실행별 프로젝트 폴더 사용 |
| `--execution-endpoint http://127.0.0.1:8551` | geth의 인증된 Engine API에 연결 |
| `--jwt-secret` | geth와 같은 32바이트 비밀값 파일 사용 |
| `--checkpoint-sync-url` | 공개 공급자의 최근 체크포인트에서 시작. 초기 상태에 대해 공급자를 신뢰하는 방식 |
| `--p2p-max-peers 40` | 피어 수와 노트북 자원 사용 사이의 실습용 절충 |
| `--http-host 127.0.0.1 --http-port 3500` | 로컬 Beacon REST API 관찰 |
| `--rpc-host 127.0.0.1` | gRPC 서버를 로컬에 바인딩 |
| `--monitoring-host 127.0.0.1 --monitoring-port 18080` | 로컬 PeerDAS·동기화 메트릭 관찰 |
| `--log-format json --verbosity debug` | 커스터디와 초기화 관련 세부 로그 확보 |
| `--accept-terms-of-use` | 비대화식 실행을 위한 이용조건 수락 옵션 |

아카이브 모드 및 과거 블록 backfill은 활성화하지 않습니다.
PeerDAS 커스터디 컬럼 수는 기본 네트워크·클라이언트 동작을 관찰하며 임의로 조정하지 않습니다.

## 확인할 증거

1. geth: Hoodi chain ID `0x88bb0`, 피어 수, `eth_syncing`의 목표·현재 블록과 상태 다운로드 증가
2. Prysm: Hoodi 선택, 체크포인트 초기화, 실행 클라이언트 연결, 피어 연결, head slot
3. JWT: 두 노드의 같은 파일 경로 사용 및 성공적인 실행 엔드포인트 연결. 파일 내용은 공개하지 않음
4. PeerDAS: 커스터디 그룹·컬럼 관련 실제 로그와 가능하면 메트릭
5. 종료: 두 프로세스의 정상 종료 로그와 관찰 후 데이터 크기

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
