# AI 서버 (FastAPI) 설계

> 최종 갱신: 2026-12-09 (v1.4) · 위치: `apps/ai-server` · 실행: 루트에서 `npm run ai` → http://127.0.0.1:8000 (`/docs` 에 자동 API 문서)

## 1. 역할

| 항목 | 내용 |
|------|------|
| 하는 일 | 이미지 글자 인식(OCR) · 음성 인식(STT) · 번역 · 결과 파일 생성 (번역 이미지, 자막, 자막 입힌 영상) |
| 로컬 모델 | Ollama `gemma4:e4b` (이미지·음성 입력 지원, Q4_K_M, 약 9.6GB) — 한 모델이 인식과 번역을 모두 담당 |
| 온라인 모드 | 클라우드 API — **작업 보류**. API 가 끊기면 로컬 gemma4:e4b 로 **자동 전환** (§6) |
| 앱 내장 | `OLLAMA_BIN` 이 있으면 내장 Ollama 를 직접 실행·감시 (§7, [desktop-bundle.md](desktop-bundle.md)) |
| 호출 주체 | Next.js(`apps/web`)만 호출. 브라우저 직접 호출 없음 |
| 메인 백엔드와의 관계 | AI 연산 전용 서버. 나중에 Nest/Spring 메인 백엔드가 생기면 그 서버가 AI 서버를 호출 |

## 2. 파일 구성

| 파일 | 내용 |
|------|------|
| `app/main.py` | FastAPI 앱, 엔드포인트, 업로드 저장(1MB 단위 스트리밍, 크기 제한) |
| `app/jobs.py` | `Job`(상태·단계·진행률·토큰 수·안내 문구·결과·파일) + `JobManager`(대기열, 작업자 1개) |
| `app/engine.py` | **모든 인식·번역 호출의 입구**. 모드에 따라 클라우드/로컬 선택, API 끊김 시 로컬 전환 |
| `app/cloud_client.py` | 온라인 클라우드 API (작업 보류 — 지금은 항상 '사용 불가' → 로컬 전환) |
| `app/ollama_runtime.py` | 내장 Ollama 실행·감시·재실행 (앱 내장용) |
| `app/ollama_client.py` | Ollama `/api/chat` 스트리밍 호출. **timeout 없음**, `keep_alive:-1`, 연결 끊김 시 **무한 재시도** |
| `app/pipelines.py` | 이미지·영상 처리 순서, 프롬프트 |
| `app/translate.py` | 문장 목록 번역 (20개씩, 개수가 안 맞으면 한 줄씩 다시) |
| `app/render.py` | 번역 이미지 그리기 + 글자 위치 보정(`refine_box`) |
| `app/media.py` | ffmpeg: 정보 확인, 음성 추출, 무음 구간 분할, SRT 작성, 자막 입히기 |
| `app/langs.py` | 언어 이름, 언어별 폰트 (ko 맑은 고딕, ja Yu Gothic, zh Microsoft YaHei, th Leelawadee, 기타 Arial) |
| `app/config.py` | 환경변수 (`.env.example` 참고) |

## 3. API

모든 응답은 Next.js 와 같은 봉투 형식 `{ok, data}` / `{ok:false, error:{code,message}}`.

| 메서드·경로 | 설명 | 응답 |
|-------------|------|------|
| `GET /health` | 모델 이름, Ollama 연결·모델 설치 여부, 대기 작업 수 | 200 |
| `POST /jobs/{image\|video}` | form: `file`, `sourceLang`(auto), `targetLang`(ko) → 작업 생성 | 202 `Job` / 400 / 413 / 415 |
| `GET /jobs/{id}` | 작업 상태 | 200 `Job` / 404 |
| `GET /jobs/{id}/files/{name}` | 결과 파일 다운로드 (작업에 등록된 파일만, Range 지원) | 200·206 / 404 |

Next.js 경로와의 대응: `/api/translate/{kind}` → `/jobs/{kind}`, `/api/jobs/{id}` → `/jobs/{id}`, `/api/jobs/{id}/files/{name}` → 같은 경로.

## 4. 처리 흐름

### 이미지
1. EXIF 회전 보정 → 최대 1536px 로 줄여 **PNG** 로 모델에 전송 (JPEG 은 좌표가 크게 틀리는 사례 확인)
2. gemma4: 줄마다 `{text, box_2d:[y0,x0,y1,x1] (0~1000)}` 반환
3. **좌표 보정** (`refine_box`): 모델의 가로 좌표는 정확하지만 세로가 최대 1~1.5줄 어긋남 → 예측 상자 위아래를 넓게 보고, 윤곽선이 몰린 가로 띠(글자 줄) 중 **가로 폭이 예측과 가장 비슷한** 줄을 선택. 간판 테두리선(가로 80% 이상 / 위아래로 이어지는 세로선)은 제외. 맞는 줄이 없으면 모델 좌표 사용
4. 번역 → 글자 영역을 주변 배경색으로 덮고, 원래 글자색으로 번역문을 상자 크기에 맞춰 그림
5. 결과: `<원본이름>_<언어>.png`, `translation.txt`

### 영상·음성
1. ffmpeg 로 16kHz 모노 WAV 추출 (음성 트랙 없으면 실패 처리)
2. `silencedetect` 로 무음 구간을 찾아 말하는 구간으로 나눔 (1초 미만 조각은 합치고, 20초 초과는 균등 분할) → **자막 시간이 정확해짐** (모델이 직접 주는 시간값은 부정확)
3. 조각마다 gemma4 음성 인식 → 문장 목록 번역
4. 결과: 번역 SRT, 원문 SRT, `translation.txt`, (영상일 때) 번역 자막을 입힌 `<원본이름>_<언어>.mp4` (libx264 + aac)

## 5. "무제한 실행" 보장 지점 (필수·예외 없음)

| 위치 | 방법 |
|------|------|
| AI 서버 → Ollama | `httpx.AsyncClient(timeout=None)` — 연결·읽기 시간 제한 없음 |
| 모델 메모리 | `keep_alive: -1` — 작업 사이에 모델을 내리지 않음 |
| Ollama 꺼짐·재시작 | 작업 실패 대신 2→4→…→30초 간격으로 **무한 재시도**, 화면에 안내 문구 표시 |
| 요청 구조 | 작업 방식(202 즉시 응답) → 브라우저·Next.js 연결 시간 제한과 무관 |
| 작업자 | 하나씩 순서대로 끝까지 실행, 실행 시간 제한 없음 |
| 화면 | 1.5초마다 조회, 완료/실패 전까지 멈추지 않음. AI 서버 응답이 없으면 재연결 표시 후 계속 조회 |

실패로 끝나는 경우는 "다시 해도 안 되는 오류"뿐이다. 예: 모델 미설치, 파일 손상, 음성 트랙 없음, 모델 응답이 JSON 이 아님.

주의:
- 모델이 같은 말을 끝없이 반복하는 경우에도 생성 길이를 제한하지 않으므로 작업이 끝나지 않을 수 있다. 화면의 "생성 토큰" 수로 진행 여부를 확인한다.
- Ollama 자체의 모델 로딩 제한(`OLLAMA_LOAD_TIMEOUT`, 기본 5분)은 Ollama 쪽 설정이다. 아주 느린 PC 라면 늘려 둔다.

## 6. 온라인 → 로컬 자동 전환 (v1.4, 필수·예외 없음)

```
온라인 작업 ─► engine.chat_json ─► 클라우드 API ── 성공 ──► 결과
                                     │
                                     └ 끊김·시간 초과·5xx·429·인증 실패 (CloudUnavailable)
                                          ▼
                              job.switch_to_local(이유)  → fallback 기록, 진행 표시 변경
                                          ▼
                              로컬 gemma4:e4b (시간 제한 없음·무한 재시도) ─► 결과
```

- 모드는 요청 헤더 `x-app-mode` 로 받는다 (Next.js 가 전달). 기본값 `local`.
- 전환은 **작업 단위**: 한 번 전환되면 그 작업의 나머지 호출은 모두 로컬 (끊긴 API 를 반복 호출하지 않음).
- 결과의 `provider.recognizer / translator` 에 실제로 처리한 엔진이 남는다 (예: 인식은 클라우드, 번역은 로컬).
- 작업 정보 `fallback: {from:"online", to:"local", reason, at}` → 화면에 "로컬 모델로 자동 전환" 안내.
- 로컬 모드 작업은 클라우드를 절대 호출하지 않는다.
- 현재 클라우드 API 는 보류 상태라 온라인 작업은 첫 호출에서 바로 로컬로 전환된다. 또 Next.js 의 모드 가드가 로그인 없는 온라인 요청을 401 로 막으므로, 화면에서 온라인 작업이 만들어지는 일은 아직 없다.

## 7. 내장 Ollama 실행 (앱 내장 기반, v1.4)

- `OLLAMA_BIN` 이 설정된 경우만 동작 (개발 환경에서는 비워 둠 → 사용자가 실행한 Ollama 사용).
- 시작 시 `OLLAMA_URL` 에 Ollama 가 없으면 `ollama.exe serve` 실행 (`OLLAMA_HOST`, `OLLAMA_MODELS` 지정, 창 없음).
- 5초마다 감시 → 죽으면 다시 실행 (`restarts` 증가). AI 서버 정상 종료 시 함께 종료.
- `/health` 의 `ollama` 에 `managed, running, pid, restarts` 추가, `cloud: {configured, provider}` 추가.
- 상세·배포 크기: [desktop-bundle.md](desktop-bundle.md)

## 8. 한계 (현재)

- 작업 목록은 메모리에 저장 → AI 서버를 재시작하면 이전 작업 조회 불가 (파일은 `apps/ai-server/data/jobs/` 에 남음)
- 결과 파일 자동 삭제 없음 (보관 정책 미정)
- 영상 **화면 속 글자** 번역은 미구현 (음성만)
- 번역 이미지 품질은 모델 좌표 정확도에 좌우됨. 배경이 복잡한 사진은 보정이 실패해 위치가 어긋날 수 있음
