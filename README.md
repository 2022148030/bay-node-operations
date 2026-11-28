# BAY Node Operations

BAY 노드 운영 크루의 6주 실습을 기록하는 개인 포트폴리오입니다.
설정 이유, 관찰한 로그와 지표, 문제 해결 과정, 주간 리서치 글을 정리합니다.

## 로컬 도구 사용

프로젝트 디렉토리의 PowerShell에서 실행합니다.

```powershell
. .\scripts\activate.ps1
kind version
kubectl version --client
kurtosis version
geth version
beacon-chain --version
go version
gh --version
```

스크립트 실행 정책으로 차단되면, 현재 터미널에서만 다음을 실행한 뒤 다시 활성화합니다.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
. .\scripts\activate.ps1
```

- 실행 파일: `tools/bin/`
- Go: `tools/go/`
- 다운로드 원본: `tools/downloads/`
- 설치 버전·출처·체크섬: `tools/installed-tools.json`
- 프로젝트 전용 kubeconfig와 Go 캐시: `.local/`
- Docker Desktop, WSL2 Ubuntu, Git은 기존 시스템 설치를 사용합니다.
- Docker 이미지·볼륨 및 Kurtosis의 기본 사용자 설정은 각 도구의 기본 저장소를 사용합니다.
- 활성화는 현재 PowerShell 세션에만 적용됩니다.

GitHub 로그인은 기존 WSL Ubuntu 세션을 사용합니다. Windows용 `gh`의 로그인 저장소와는 별개입니다.
현재 프로젝트에서 인증된 GitHub 명령을 실행하려면 다음 래퍼를 사용합니다.

```powershell
.\scripts\github.ps1 repo view 2022148030/bay-node-operations
```

공식 배포처에서 로컬 도구를 다시 설치하려면 Python 3.10 이상으로 실행합니다.

```powershell
python .\tools\install_tools.py
```

설치 스크립트는 실행 시점의 최신 안정 버전을 받습니다. 기존 다운로드가 있으면 체크섬을 다시 확인하고 재사용합니다.
kind·Kurtosis·Prysm·GitHub CLI는 공식 GitHub release asset의 SHA-256,
kubectl·Go는 공식 SHA-256으로 검증합니다.
geth는 공식 Azure 배포처의 Content-MD5로 전송 오류를 확인합니다. geth PGP 서명 검증은 별도 수행하지 않았습니다.

## 실습 일정

| 주차 | 실습 | 기록할 결과 |
| --- | --- | --- |
| 1 | geth + Prysm으로 Hoodi 동기화 시작 관찰 | 로그, 플래그 이유, JWT·Engine API, PeerDAS 관찰 |
| 2 | 로컬 devnet, kind 배포, 트랜잭션 추적 | Kubernetes 설정, 파드 상태, trace |
| 3 | GitOps, Prometheus·Grafana, 알림 | 업그레이드 PR, 대시보드, 알림 기준 |
| 4 | 장애 게임데이 | 증상·원인·근거·조치·재발 방지 |
| 5 | Go RPC 게이트웨이 | 뒤처진 노드 제외, 재시도, 장애 전환 로그 |
| 6 | 최종 발표, 선택 reorg 인덱서 | 저장소와 실습 결과 발표 |

1주차는 `과제1_노드_손으로_띄우기.pdf`를 기준으로 WSL2 Ubuntu에서 수행합니다.
운영자의 추가 공지에 따라 관찰 시간을 20분으로 적용하고, 증거와 용량을 기록한 뒤 체인 데이터를 정리합니다.

```bash
# WSL Ubuntu에서 이 프로젝트 디렉토리로 이동한 뒤
source scripts/activate-wsl.sh
python3 scripts/check_prerequisites_wsl.py
python3 scripts/run_assignment1_wsl.py
```

- [과제1 상세 가이드 재실행 결과](evidence/week01/assignment1-wsl-20261107-232834/assignment1-results.md)
- [상세 요구사항 점검](docs/week01/requirements-audit.md)

- [실행 절차와 옵션의 이유](docs/week01/runbook.md)
- [이전 Windows 실행 기록](evidence/week01/20261107-183214/observation.md): 상세 가이드 확인 전의 별도 실행

로컬 devnet과 Kubernetes 배포는 이후 주차의 실습입니다.

## 주간 글

매주 실습 증거와 직접 쓴 리서치 글을 함께 제출합니다. 글은 A4 1~2쪽을 기준으로 합니다.

1. 제목 아래 핵심 요약 2~4문장
2. 이번 주 한 일
3. 막힌 지점과 원인
4. 로그·지표에 근거한 해결 과정
5. geth 코드 또는 강의와의 연결
6. 남은 질문과 공식 문서 출처
7. AI 사용 범위 한 줄

리서치 글 본문은 참가자가 직접 작성합니다. 도구 설치, 실행 자동화, 로그 관찰과 증거 정리에는 AI를 사용했습니다.

## 공개 저장소 관리

설치 바이너리, 블록체인 데이터, JWT, 개인키, 지갑 keystore, 토큰, 원본 교육 PDF는 커밋하지 않습니다.
로그와 화면 캡처를 올리기 전에는 인증 정보가 포함되어 있는지 확인합니다.

## 공식 설치 문서

- [kind](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/)
- [Kurtosis](https://docs.kurtosis.com/install/)
- [geth](https://geth.ethereum.org/docs/getting-started/installing-geth)
- [Prysm](https://prysm.offchainlabs.com/docs/install-prysm/install-with-script/)
- [Go](https://go.dev/dl/)
- [GitHub CLI](https://cli.github.com/)

## 과제 3 GitOps와 모니터링

- [실행 결과와 접속 방법](docs/week03/results.md)
- [Grafana 및 알람 캡처와 실측 증거](evidence/week03/)
- [Argo CD Application](argocd/geth-app.yaml) · [geth 설정과 알람 규칙](k8s/)
