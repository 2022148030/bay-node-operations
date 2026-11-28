# 과제 3 GitOps 배포와 장애 복구 실측 기록

Argo CD를 통해 geth를 배포하고 Prometheus와 Grafana로 상태를 확인했다. 버전 업그레이드, 블록 정지 장애, Revert 복구, selfHeal까지 실행해 마지막 상태가 Synced / Healthy이고 블록이 다시 증가하는 것을 검증했다. 이 기록은 AI가 실행 자동화로 수집한 결과이며 개인 리서치 글과 구분한다.

## 실행 환경과 최종 상태

- 검증 시각: 2026-11-28T23:39:08+09:00
- 저장소: https://github.com/2022148030/bay-node-operations
- 클러스터: `kind-bay-gitops`. 기존 2주차 `bay` 클러스터는 삭제하지 않고 Docker 컨테이너를 정지해 데이터를 보존했다.
- geth: `Geth/v1.17.5-stable-9621c6ad/linux-amd64/go1.26.5`
- 최종 설정: `replicas: 1`, `--dev.period=12`, Argo CD `selfHeal: true`, `prune: true`
- 최종 블록 높이: 38 → 41 (40초 확인 구간)
- 모든 파드 Ready, geth 타깃 UP, 블록 정지 알람 해제 확인.
- Prometheus, Grafana, Alertmanager와 geth의 데이터는 PVC에 저장한다. 클러스터 자체를 삭제하면 kind 내부 데이터도 잃을 수 있으므로 유지한다.

## 배포와 PR

| 작업 | PR | 검증 |
| --- | --- | --- |
| 초기 구성 | [#1](https://github.com/2022148030/bay-node-operations/pull/1) | Argo CD가 k8s/를 동기화, geth v1.17.4와 수집 타깃 정상 |
| 버전 업그레이드 | [#2](https://github.com/2022148030/bay-node-operations/pull/2) | v1.17.5 RPC 응답 확인, 기존 블록 높이 유지 |
| 장애 재현 | [#3](https://github.com/2022148030/bay-node-operations/pull/3) | `--dev.period=0`, warning과 critical Firing |
| 장애 Revert 복구 | [#4](https://github.com/2022148030/bay-node-operations/pull/4) | 원래 주기로 복구, 블록 증가와 알람 해제 |

geth Service, StatefulSet, ServiceMonitor, PrometheusRule과 대시보드 ConfigMap은 Argo CD가 Git에서 가져왔다. 직접 apply한 것은 Argo CD의 Application과 모니터링/Argo CD 설치 리소스다. 단계별 PR 머지 후 Application의 Refresh annotation으로 저장소 갱신 확인을 요청했으며 geth 워크로드를 직접 수정해 배포하지 않았다. selfHeal 실습에서만 의도적으로 kubectl scale을 사용했다.

## 모니터링과 알람 규칙

Grafana에는 `chain_head_block`, `txpool_pending`, `up{job="geth-dev"}`, 블록 정지 `ALERTS` 패널 4개를 저장했다. ServiceMonitor 수집 간격은 15초이며 `release: monitoring` 라벨이 설치된 Prometheus의 선택 조건과 일치한다.

| 알람 | 조건 | 지속 조건 | 심각도 |
| --- | --- | --- | --- |
| GethDown | `up{job="geth-dev"} == 0` | 1분 | critical |
| GethBlockStalled | `changes(max by (job) (chain_head_block)[2m:15s]) == 0` | 1분 | warning |
| GethBlockStalledLong | `changes(max by (job) (chain_head_block)[5m:15s]) == 0` | 1분 | critical |

규칙은 첨부 파일 기준을 유지했다. job으로 먼저 합쳐 파드 교체 시 instance 라벨이 바뀌어도 같은 노드 작업의 블록 높이를 이어서 평가한다. 12초 블록 간격에 비해 충분한 관찰 구간과 지속 조건을 두어 짧은 재시작에 대한 오탐을 줄인다. 이번 업그레이드에서 블록 정지 알람은 발생하지 않았다. 운영 환경에서는 단일 geth 작업을 전제로 한 집계 범위를 노드별 식별 조건에 맞춰 다시 설계해야 한다.

## 실측 시간

블록이 멈춘 높이는 34이며 마지막 블록의 체인 타임스탬프는 2026-11-28T23:29:53+09:00이다. Firing 시각은 Prometheus 원시 ALERTS 시계열의 첫 Firing 샘플로 계산했다.

| 항목 | 실측 |
| --- | --- |
| warning Firing까지, 마지막 블록 기준 | 197.4초 |
| critical Firing까지, 마지막 블록 기준 | 377.4초 |
| warning Firing까지, 장애 PR 머지 기준 | 200.4초 |
| critical Firing까지, 장애 PR 머지 기준 | 380.4초 |
| 복구 PR 머지 → 블록 증가 및 알람 해제 확인 | 38.2초 |
| scale 0 → Git의 replicas 1 복원 관측 | 2.97초 |
| scale 0 → 새 파드 Ready 관측 | 10.35초 |

복구 확인은 약 5초 간격, selfHeal 상태는 약 1초 간격으로 관측했다. 클라이언트 왕복 시간을 포함하므로 이 표는 관측 시점 기준이다. 업그레이드 중 로컬 RPC 실패는 2회 샘플에서 관측됐다. 마지막 정상 응답과 다음 정상 응답 사이 간격은 17.3초이며, 파드 교체 후 port-forward 재연결도 포함하므로 정확한 서비스 중단 시간과 같다고 단정하지 않는다.

## 증거

- [Grafana 업그레이드 후](../../evidence/week03/grafana-upgrade.png)
- [Grafana 장애와 알람](../../evidence/week03/grafana-firing.png)
- [Prometheus warning 및 critical Firing](../../evidence/week03/prometheus-alerts-firing.png)
- [Grafana 최종 복구 상태](../../evidence/week03/grafana-final.png)
- [Prometheus 최종 알람 해제](../../evidence/week03/prometheus-alerts-final.png)
- [시간 계산 원본](../../evidence/week03/timings.json), [원시 시계열](../../evidence/week03/history-raw.json)
- [selfHeal 관측](../../evidence/week03/selfheal-observations.json), [이벤트](../../evidence/week03/selfheal-events.txt)
- [최종 파드](../../evidence/week03/final-pods.txt), [최종 Application](../../evidence/week03/final-application.json)

## 로컬 접속과 재개

현재 실행 중인 port-forward는 127.0.0.1에만 바인딩한다.

| 서비스 | 주소 |
| --- | --- |
| Grafana | http://127.0.0.1:3000/d/bay-geth-operations/bay-geth-operations |
| Prometheus | http://127.0.0.1:9090/alerts |
| Argo CD | https://127.0.0.1:8080 |
| geth RPC | http://127.0.0.1:8545 |

로컬 실행 폴더의 `scripts/run_project.py connect`는 port-forward 프로세스를 시작하고 파드 교체 후 종료된 연결을 다시 만든다. kubeconfig는 실행 폴더의 `.local/kube/config`, UI 로그인 정보는 `.local/ui-credentials.json`에 있으며 Git에 업로드하지 않는다. Docker Desktop을 다시 켠 뒤 이 연결 스크립트를 실행하면 접속을 재개할 수 있다.

다른 환경에서 재설치할 때는 `infra/versions.json`의 버전, `infra/monitoring-values.yaml`, `argocd/geth-app.yaml`을 사용한다. 모니터링 CRD를 먼저 설치한 뒤 Argo CD Application을 등록한다. 개인 키, 토큰, 비밀번호, kubeconfig와 원본 교육 자료는 저장소에 넣지 않았다.

## 실행 중 해결한 문제

- Docker 엔진이 중지되어 있어 Docker Desktop을 시작했다. 기존 클러스터를 보존하고 메모리를 확보하기 위해 기존 bay 노드와 Kurtosis 엔진을 정지했다.
- Windows에서 YAML을 수정할 때 CRLF가 들어가 WSL Git의 whitespace 검사에 걸렸다. LF로 저장하도록 수정한 뒤 업그레이드 diff가 이미지 한 줄인지 다시 검증했다.
- 일반 화면 제어 연결은 호스트 및 최소화된 창 오류가 났다. 사용자 브라우저 프로필과 분리된 headless Chrome 테스트 세션에서 실제 Grafana와 Prometheus를 열어 캡처했다.
- 기본 모니터링 스택에는 kind에서 접근할 수 없는 control-plane 타깃 관련 알람이 있을 수 있다. 과제의 geth 규칙 3개는 별도로 검증했고 캡처 화면은 Geth로 필터링했다.

## 공식 문서

- [Argo CD automated sync and self-healing](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [kube-prometheus-stack values](https://github.com/prometheus-community/helm-charts/blob/main/charts/kube-prometheus-stack/values.yaml)
- [Prometheus HTTP API](https://prometheus.io/docs/prometheus/latest/querying/api/)
