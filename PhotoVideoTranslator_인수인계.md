# Photo & Video Translator 인수인계 문서

**프로젝트명**: Photo & Video Translator (사진·영상 음성/텍스트 번역기)  
**부제**: 사진 OCR + 영상 음성/텍스트 인식 후 다국어 번역 웹/데스크톱 앱  
**작성일**: 2026-12-09  
**버전**: 1.4 (최종 수정: 2026-12-09)  
**SSOT**: `AGENTS.md` (루트)  
**상태**: 로컬 모드 실제 AI 동작 (FastAPI AI 서버 + Ollama gemma4:e4b) · 온라인 모드 보류  
**기반 문서**: 기획서_사진영상번역기.md / .docx (※ .docx 는 v1.1 기준, md 가 최신)

> **v1.4 변경 요약**
> - 온라인 모드에서 클라우드 API 가 끊기면 **로컬 LLM(gemma4:e4b)으로 자동 전환** — 작업은 실패하지 않고 끝까지 로컬로 완료
> - 데스크톱 앱(EXE) 다운로드에 **로컬 LLM(Ollama 실행 파일 + gemma4:e4b 모델) 내장** — 별도 설치 없이 오프라인 동작
> - 내장 배포 방식 **A 확정**: 설치 파일 + 런타임 팩(3.57GB, 조각 2개) + 모델 팩(9.61GB, 조각 5개). 조각은 1900MiB 이하 → GitHub Releases 에 올릴 수 있음
> - **Electron 데스크톱 앱 1차 패키징** (`apps/desktop`): 설치 파일 168MiB. 앱 첫 실행 때 같은 폴더의 팩을 찾아 설치(진행률·폴더 선택) → AI 서버·웹 서버·내장 Ollama 를 빈 포트로 실행 → 종료 시 모두 정리
>
> **v1.3 변경 요약**
> - §2.2 AI 서버 정책 추가: **FastAPI** 별도 AI 서버(`apps/ai-server`), 로컬 모델 **gemma4:e4b**(Ollama), 온라인(클라우드 API)은 작업 보류
> - §2.2 로컬 LLM **무제한 실행** 규칙 (작업이 끝날 때까지 시간 제한 없음)
> - §4.1 번역 결과 **파일 다운로드**(번역 이미지 PNG · 자막 입힌 영상 MP4 · SRT · TXT) 추가
> - §7 에이전트 폴더명을 사용자 지시로 **`.AI_Handover/`** (점으로 시작) 로 확정
>
> **v1.2 변경 요약**
> - §2.1 백엔드 전환 정책 추가 (Next.js 기본 → 사용자 지시 시에만 Nest.js/Spring Boot 분리)
> - §6.2 커밋 기록 파일 작성 순서 보완 (커밋 ID 는 커밋 후에만 알 수 있음)
> - §13 현재 구현 상태 추가

---

## 1. 프로젝트 개요

사진 속 텍스트와 영상 속 음성을 자동으로 인식한 뒤 원하는 언어로 번역해주는 애플리케이션이다.  
웹에서 바로 사용할 수 있으며, 동시에 **데스크톱용 EXE 파일**을 다운로드하여 로컬에서도 실행 가능하다.

### 동작 모드
- **로컬 모드 (오프라인)**: 인터넷 없이도 기본 기능 사용 가능 (로컬 모델 또는 제한된 기능)
- **온라인 모드**: 인터넷 연결 필수. 로그인 후 클라우드 AI, 히스토리 동기화 등 고급 기능 활성화

### 핵심 가치
- 여행·학습·업무 중 외국어 사진/영상을 즉시 이해
- 웹에서 바로 사용 + 데스크톱 EXE로 로컬 실행
- 온라인 전환 시 로그인 및 고급 기능 제공
- AI 기반 고정밀 인식 + 번역

**중요 (필수·예외 없음)**: 온라인 전용 기능(클라우드 AI, 동기화 등)은 반드시 인터넷 연결 + 로그인 확인 후에만 활성화한다. 로컬 모드에서는 해당 기능을 절대 호출하지 않는다.

---

## 2. 기술 스택

| 영역 | 기술 | 비고 |
|------|------|------|
| Frontend / Web | Next.js (App Router) + React + TypeScript | 확정 |
| UI | shadcn/ui + Tailwind CSS | |
| 상태 관리 | Zustand | 로컬/온라인 모드 상태 |
| 파일 업로드 | react-dropzone | 드래그앤드롭 + 미리보기 |
| Desktop | Electron (추천) 또는 Tauri + electron-builder | EXE 패키징 |
| Backend (BFF) | Next.js Route Handlers | 웹·데스크톱 공통 |
| Auth / DB / Storage | Supabase (PostgreSQL + Auth + Storage) | 온라인 모드 |
| 로컬 저장 | SQLite 또는 IndexedDB | 오프라인 히스토리 |
| **AI 서버** | **Python 3.12 + FastAPI** (`apps/ai-server`) | 확정 (v1.3). AI 처리 전용 별도 서버 |
| **AI (로컬, 확정)** | **Ollama + `gemma4:e4b`** — 이미지 글자 인식·음성 인식·번역을 한 모델로 처리 | 확정 (v1.3) |
| AI (온라인) | Gemini / GPT-4o / Claude Vision (OCR), OpenAI Whisper API (STT), DeepL (번역) | **작업 보류** |
| AI (로컬 대안) | Tesseract / EasyOCR, Whisper.cpp / faster-whisper | 필요 시 검토 |
| 영상 처리 | ffmpeg (`imageio-ffmpeg` 패키지에 포함된 실행 파일) | 공통 |
| 배포 | Vercel (웹) + GitHub Releases (EXE) | |

**필수**: Electron 또는 Tauri로 Next.js 앱을 패키징하여 EXE를 생성하고, 웹에서 다운로드 링크를 제공한다.

### 2.1 백엔드 전환 정책 (필수·예외 없음)

- **기본**: 백엔드는 Next.js Route Handlers(`apps/web/src/app/api/**/route.ts`)로만 구현한다.
- **전환 조건**: 사용자가 **"이거 백엔드를 nest.js/Spring Boot로 변경할꺼다"** 라고 명시한 순간에만 전환한다. 에이전트는 분리 필요성을 *보고*할 수는 있으나, 지시 없이 별도 백엔드 서버를 만들지 않는다.
- **전환 시 Next.js 에 남기는 것 (간단한 서버 구조)**: 로그인 세션 확인, 로컬/온라인 모드 가드, 메인 백엔드로 요청 전달(프록시), 응답 형식 통일, 단순 조회(`/api/health`, `/api/languages`).
- **전환 시 메인 백엔드로 옮기는 것 (복잡한 로직)**: OCR·STT·번역 파이프라인, 영상 처리(ffmpeg), 작업 큐, 히스토리·DB 접근, 사용량·과금, 외부 AI API 키.
- **지금부터 지켜야 할 코드 규칙**
  1. 요청/응답 형식은 `apps/web/src/shared/contracts.ts` 에만 정의한다 (분리 후에도 동일 형식 유지).
  2. 비즈니스 로직은 `apps/web/src/server/services/` 에만 작성한다. Route Handler 에 로직을 직접 쓰지 않는다.
  3. Route Handler 는 `routeToBackend()`(`server/gateway/backend-gateway.ts`)를 통해 처리한다 → 분리 시 환경변수 `MAIN_BACKEND_URL` 만 설정하면 전달 방식으로 바뀐다.
  4. 프론트엔드는 `src/lib/api-client.ts` 를 통해 같은 출처의 `/api/*` 만 호출한다.
- 상세 절차: `Docs/Architecture/backend-split-policy.md`

### 2.2 AI 서버 정책 — FastAPI (필수·예외 없음)

- **AI 처리는 별도 서버**에서 한다: `apps/ai-server` (Python **FastAPI**). Next.js 는 AI 를 직접 호출하지 않고 `AI_SERVER_URL`(기본 `http://127.0.0.1:8000`)로 AI 서버에 요청한다. 브라우저는 AI 서버를 직접 호출하지 않는다.
- AI 서버는 §2.1 의 "메인 백엔드"와 다르다. AI 연산만 맡는 작업 서버이며, 나중에 메인 백엔드가 분리되면 메인 백엔드가 AI 서버를 호출한다.
- **로컬 모드 = 로컬 모델 `gemma4:e4b`** (Ollama). 이 모델 하나로 이미지 글자 인식(OCR), 음성 인식(STT), 번역을 모두 처리한다. 로컬 모드에서는 클라우드 API 를 절대 호출하지 않는다.
- **온라인 모드(클라우드 API)는 작업 보류.** 현재 온라인 요청은 거절한다(로그인·API 미구현).
- **온라인 → 로컬 자동 전환 (v1.4, 필수·예외 없음)**: 온라인 모드 작업 중 클라우드 API 가 끊기거나 실패하면(연결 실패·시간 초과·5xx·사용량 초과·인증 실패) 작업을 실패시키지 않고 **로컬 LLM(gemma4:e4b)으로 전환**해 끝까지 처리한다.
  - 한 번 전환된 작업은 끝까지 로컬로 처리한다 (끊긴 API 를 반복 호출하지 않음, 결과 일관성).
  - 전환 사실과 이유는 작업 정보(`fallback`)에 남기고 화면에 표시한다.
  - 반대 방향(로컬 → 온라인)은 절대 없다. 로컬 모드는 클라우드를 호출하지 않는다.
  - 클라우드 호출에는 시간 제한을 둔다(전환을 위해). 무제한 규칙은 로컬 LLM 전용이다.
  - 구현 위치: `apps/ai-server/app/engine.py` (전환 장치 완료, 클라우드 API 자체는 보류)
- **데스크톱 앱에 로컬 LLM 내장 (v1.4)**: EXE 다운로드에 Ollama 실행 파일과 `gemma4:e4b` 모델을 함께 넣어, 사용자가 따로 설치하지 않아도 오프라인으로 동작하게 한다. AI 서버는 `OLLAMA_BIN` 이 설정되면 내장 Ollama 를 직접 실행하고, 죽으면 다시 띄운다(`app/ollama_runtime.py`). 배포 방식 **A 확정** (설치 파일 + 런타임 팩 + 모델 팩, 팩 도구 `app/packs.py`). 상세: `Docs/Architecture/desktop-bundle.md`
- **로컬 LLM 무제한 실행 (필수·예외 없음)**
  1. 로컬 LLM(Ollama) 호출에는 **시간 제한(timeout)을 두지 않는다.** 작업이 끝날 때까지 계속 실행한다.
  2. 모델은 메모리에서 내리지 않는다 (`keep_alive: -1`).
  3. 요청-응답을 오래 붙잡지 않도록 **작업(Job) 방식**으로 처리한다: 작업 생성 → 상태 조회(반복) → 결과 다운로드. 그래서 브라우저·Next.js 의 연결 시간 제한이 작업을 끊을 수 없다.
  4. 화면도 작업이 `완료` 또는 `실패`가 될 때까지 조회를 멈추지 않는다 (AI 서버 연결이 잠시 끊겨도 재시도).
  5. 작업은 한 번에 하나씩 순서대로 처리한다 (로컬 GPU 과부하 방지).
- **결과 파일**: 번역 이미지(PNG — 원래 글자 위치에 번역문을 덮어씀), 번역 자막을 입힌 영상(MP4), 자막(SRT), 원문/번역 텍스트(TXT)를 각각 다운로드할 수 있다.
- 상세: `Docs/Architecture/ai-server.md`

---

## 3. 시스템 아키텍처

```
[웹 브라우저] 또는 [데스크톱 EXE (Electron/Tauri)]
        │
        ▼
[Next.js Frontend + Local Backend]
        │
        ├─ 로컬 모드: 로컬 처리 (제한적 OCR/STT 또는 캐시)
        │
        └─ 온라인 모드 (인터넷 필요)
             │
             ▼
        [Next.js Backend (BFF)] ──► [AI Services]
             │                      ├─ OCR / Vision
             │                      ├─ Speech-to-Text
             │                      └─ Translation
             ▼
        [Supabase: Auth + DB + Storage]
```

**현재 실제 구조 (v1.3)**

```
[브라우저] ──/api/*──► [Next.js (apps/web) : 모드 가드·검증·전달]
                              │ AI_SERVER_URL (기본 http://127.0.0.1:8000)
                              ▼
                   [FastAPI AI 서버 (apps/ai-server) : 작업 큐]
                              ├─ ffmpeg : 음성 추출 · 무음 구간 분할 · 자막 입히기
                              ├─ Pillow : 번역 이미지 그리기
                              ▼
                   [Ollama : gemma4:e4b]  이미지/음성 인식 + 번역 (시간 제한 없음)
```

백엔드 분리 이후(사용자 지시 시에만): `[웹/EXE] → [Next.js 얇은 BFF] → MAIN_BACKEND_URL → [Nest.js 또는 Spring Boot 메인 백엔드] → [FastAPI AI 서버]` (§2.1)

- **웹 앱**: Next.js로 제공, EXE 다운로드 링크 제공
- **데스크톱 앱**: Electron 또는 Tauri로 Next.js 앱을 패키징하여 EXE 생성
- **모드 전환**: 온라인 모드는 인터넷 연결 확인 후 로그인 가능, 온라인 전용 기능 활성화
- **AI 호출**: 온라인 모드에서만 클라우드 AI 사용 (API 키는 서버 또는 안전한 로컬 저장)

---

## 4. 주요 기능

### 4.1 공통 기능
1. 파일 업로드 (이미지/영상, 드래그 앤 드롭 + 미리보기)
2. 인식 + 번역 + 결과 표시 (원문/번역문 병렬)
3. 결과 복사 및 다운로드
4. **번역 결과 파일 다운로드** (v1.3): 이미지 → 번역문을 덮어쓴 PNG / 영상 → 번역 자막을 입힌 MP4 + SRT 자막 / 공통 → TXT

### 4.2 모드별 기능

| 기능 | 로컬 모드 | 온라인 모드 |
|------|-----------|-------------|
| 기본 OCR/STT/번역 | 로컬 모델 gemma4:e4b | 고정밀 클라우드 AI (끊기면 로컬 gemma4:e4b 로 자동 전환) |
| 로그인 | 불가 | 가능 |
| 히스토리 | 로컬 저장 | 클라우드 동기화 |
| EXE 다운로드 | 웹에서 가능 (로컬 LLM 내장) | - |
| 고급 기능 | 제한 | 전체 사용 |

### 4.3 부가 기능
- 로컬 ↔ 온라인 모드 전환 버튼 (온라인은 인터넷 + 로그인 필요)
- 진행 상태 표시
- 언어 선택 및 자동 감지
- 히스토리 조회

---

## 5. 사용 방식 (User Flow)

1. 웹 접속 또는 EXE 실행
2. 현재 모드 확인 (로컬 / 온라인)
3. 파일 업로드 → 언어 선택 → 번역 시작
4. 결과 확인
5. (웹에서) “데스크톱 앱 다운로드”로 EXE 받기
6. 온라인 모드 전환 시: 인터넷 확인 → 로그인 → 고급 기능 활성화

---

## 6. 코딩 수칙 (필수·예외 없음)

### 6.1 커밋 메시지 형식
- **형식**: `type(scope): 한국어 요약`
- **type / scope**: 영어 (`feat`, `fix`, `docs`, `refactor`, `chore`, `test`, `style`, `perf` 등)
- **요약 + 본문**: 한국어

**올바른 예시**
```
feat(ocr): 이미지 OCR 및 번역 API 연동 구현

사용자가 업로드한 이미지에서 텍스트를 추출하고
선택한 언어로 번역한 결과를 병렬 표시하도록 추가했다.
```

**잘못된 예시 (금지)**
```
❌ added ocr feature
❌ feat: 이미지 번역 추가 (scope 누락)
❌ fix(backend): fixed translation bug (영어 본문)
```

### 6.2 커밋 기록 문서화 (필수)
모든 커밋 시 아래 규칙으로 기록 파일을 생성·커밋한다.
- 경로: `Docs/branchs/commits/`
- 파일명: `YYMMDD_HHMM_[커밋ID앞7자리]_[작성자]_[브랜치명].md`
- 템플릿: `Docs/branchs/_template.md` 또는 `Docs/branchs/commits/_template.md` 사용
- 기록 파일도 **같은 브랜치**에 함께 커밋·푸시
- **작성 순서**: 커밋 ID 는 커밋한 뒤에야 정해지므로, ① 작업 커밋 → ② 그 커밋 ID 로 기록 파일 생성 → ③ `docs(commits): …` 커밋으로 기록 파일 추가 순서로 진행한다.
- `Docs/branchs/commits/` 폴더는 필수·예외 없음 (절대 삭제 금지)

### 6.3 브랜치 전략 (필수·예외 없음)
- 모든 작업은 **`feature/*` 브랜치**에서만 수행
- `develop`, `main` 브랜치는 **병합 전용**
- 브랜치 시작은 `main` → `develop` → `feature/*`, 병합은 반대(`feature/*` → `develop` → `main`)
- 병합은 반드시 `--no-ff` 옵션 사용 (이력 보존)
- **브랜치 하나가 끝날 때마다 병합하지 않는다**
- 요청받은 작업을 전부 커밋한 뒤, **사용자 명시적 지시**가 있을 때만 한 번에 총 병합
- 병합 기록 문서도 총 병합 시점에 한 번에 작성

### 6.4 되돌리기 어려운 작업 (필수·예외 없음)
다음 작업은 **사용자의 명시적 지시**가 있을 때만 수행한다.
- `git push`
- 브랜치 병합
- 파일/브랜치 삭제
- 기존 파일 덮어쓰기 (force)

한 번 승인한 것을 다른 상황에 임의로 확장 적용하지 않는다.  
force push, `reset --hard` 등 위험 명령은 금지에 가깝게 다룬다.

### 6.5 규칙의 단일 출처 (SSOT)
- 루트 `AGENTS.md`에 공유 규칙을 두고,
- CLAUDE.md, Cursor rules 등 에이전트별 파일은 이를 가리키기만 한다.
- 규칙이 여러 곳에 중복되어 어긋나는 것을 막는다.

### 6.6 기타 필수 규칙
- 온라인 모드 기능은 인터넷 + 로그인 검증 후에만 실행
- API 키는 절대 클라이언트에 노출하지 않는다 (서버 또는 안전한 로컬 암호화 저장)
- 필수 규칙은 "필수·예외 없음"으로 강도 명시
- 역할 분리 위반 금지

---

## 7. 에이전트 인수인계 구조

에이전트는 다음 폴더 구조를 **반드시** 생성해야 합니다.

```
.AI_Handover/                          # 메인 에이전트 폴더
├── .Agent/                           # 공통
├── .Claude/
├── .Codex/
├── .Grok/
├── .Gemini/
├── .Antigravity/
├── .Cursor/
├── .Manus/
├── .Kimi/
├── .Ollama/
├── .Opencode/
├── .Qwen/
└── .Windsurf/
```

각 에이전트 폴더 내부에는 해당 에이전트 전용 규칙/프롬프트 파일을 둡니다.  
공통 규칙은 `.AI_Handover/.Agent/` 또는 루트 `AGENTS.md`에 위치합니다.  
모든 에이전트는 작업 시작 전 `AGENTS.md`를 확인한다.

---

## 8. Docs 구조 (필수)

```
Docs/
├── plan/                             # 초기 기획·로직·DB·배포 계획
├── Architecture/                     # 시스템·계층·데이터 흐름 아키텍처
├── branchs/                          # 브랜치·커밋 기록
│   └── commits/                      # 커밋 기록 파일 저장 (필수)
├── find_debug/                       # 작업/실행 디버깅 일일 기록
├── guidance/                         # 기능·실행 가이드
├── trainings/                        # 학습·연구 정리
├── repeater/                         # 서버 연결·인프라 장애와 해결
├── vaildates/                        # 검증·체크리스트
└── web_management/                   # 배포 전/배포 시 웹 관리 기록
```

**필수**: `Docs/branchs/commits/` 폴더는 무조건 생성합니다.  
`Docs/branchs/_template.md`는 절대 삭제하지 않는다.

---

## 9. 필수 생성 파일

다음 파일들은 프로젝트 루트에 **반드시** 생성해야 합니다 (필수·예외 없음):

- `.gitattributes`
- `LICENSE` (MIT 또는 적절한 라이선스)
- `CONTRIBUTING.md`
- `SECURITY.md`
- `AGENTS.md` (SSOT - 공유 규칙 전체)
- `README.md` (프로젝트 소개 및 실행 방법)

---

## 10. 개발 단계 제안

1. Next.js 프로젝트 초기화 및 기본 UI (모드 표시 포함)
2. 이미지 OCR + 번역 (온라인)
3. Electron으로 데스크톱 EXE 패키징
4. 로컬/온라인 모드 구분 및 전환 로직
5. 로그인 + 히스토리 동기화 (Supabase)
6. 영상 처리 및 로컬 모델 옵션

---

## 11. 리스크 및 고려사항

- **모드 구분**: 온라인 기능은 반드시 인터넷 + 로그인 후에만 활성화
- **로컬 AI**: 앱에 내장 → 다운로드 약 13.6GB (모델 팩 9.61GB + 런타임 팩 3.57GB), 설치 중 약 27GB 공간 필요 → 방식 A 로 조각 배포 (`Docs/Architecture/desktop-bundle.md`)
- **비용**: 온라인 AI 사용량 관리
- **보안**: API 키는 서버 또는 안전한 로컬 암호화 저장
- **EXE 배포**: 코드 서명 및 업데이트 메커니즘 고려

---

## 12. 에이전트 작업 지침

1. 이 문서를 읽고 프로젝트 루트에 `AGENTS.md`를 생성하여 SSOT로 사용합니다.
2. `.AI_Handover/` 전체 구조와 `Docs/` 전체 구조를 생성합니다.
3. 필수 파일 (`.gitattributes`, `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, `README.md`)을 생성합니다.
4. 모든 작업은 `feature/*` 브랜치에서만 진행하고, 커밋 시 반드시 커밋 기록 MD를 작성합니다.
5. 병합 / push / 삭제 / 덮어쓰기는 사용자 명시적 지시 후에만 수행합니다.
6. 온라인 기능 구현 시 반드시 모드 및 인증 가드를 적용합니다.
7. 백엔드는 Next.js Route Handlers 로 유지하고, 사용자 지시가 있을 때만 메인 백엔드를 분리합니다 (§2.1).
8. 작업할 때마다 `Docs/` 의 관련 문서(아키텍처·로드맵·디버깅 기록·검증 체크리스트)를 함께 갱신합니다.
9. AI 처리는 FastAPI AI 서버(`apps/ai-server`)에서만 합니다. 로컬 LLM 호출에 시간 제한을 넣지 않습니다 (§2.2).

---

## 13. 현재 구현 상태 (2026-12-09, v1.4)

| 항목 | 상태 | 위치 |
|------|------|------|
| 루트 필수 파일 / AGENTS.md / .AI_Handover / Docs 구조 | 완료 | 루트 |
| Next.js 16.5 앱 | 완료 | `apps/web` |
| API: health / languages / translate(image·video) / jobs / jobs files | 완료 (실제 AI) | `apps/web/src/app/api` |
| **FastAPI AI 서버** (작업 큐·무제한 실행·Ollama 재연결 무한 재시도) | 완료 | `apps/ai-server` |
| 이미지: gemma4 글자 인식 → 번역 → **번역 이미지 PNG** | 완료 | `apps/ai-server/app/pipelines.py`, `render.py` |
| 영상/음성: ffmpeg 음성 추출 → 무음 분할 → gemma4 음성 인식 → 번역 → **SRT + 자막 입힌 MP4** | 완료 | 같은 위치, `media.py` |
| 결과 파일 다운로드 (PNG·MP4·SRT·TXT) + 화면 미리보기 | 완료 | `src/components/Translator.tsx` |
| 모드 가드 (온라인 = 작업 보류, 401) | 완료 | `server/guards/mode-guard.ts` |
| 백엔드 게이트웨이 (분리 대비) | 완료 | `server/gateway/backend-gateway.ts` |
| 온라인 모드 (클라우드 API) | **보류** | — |
| 온라인 API 끊김 → 로컬 자동 전환 | 완료 (전환 장치. API 자체는 보류라 현재 온라인 작업은 항상 로컬로 처리) | `apps/ai-server/app/engine.py` |
| 내장 Ollama 자동 실행·재실행 (앱 내장 기반) | 완료 | `apps/ai-server/app/ollama_runtime.py` |
| 런타임 팩·모델 팩 만들기·설치 (배포 방식 A) | 완료 (실제 모델로 설치 후 번역 검증) | `apps/ai-server/app/packs.py` |
| **데스크톱 앱 (Electron)**: 설치 파일 168MiB + 팩, 첫 실행 팩 설치·빈 포트·종료 정리 | 1차 완료 (실제 설치→첫 실행→번역→제거 검증, 제거 시 모델 데이터 삭제 여부를 물음. 코드 서명·아이콘은 남음) | `apps/desktop`, `Docs/Architecture/desktop-bundle.md` §8 |
| 영상 속 글자(화면 텍스트) 번역 | 미착수 | — |
| 로그인(Supabase) · 히스토리 | 미착수 | — |

실행: 루트에서 `npm run ai` (AI 서버) + `npm run dev` (웹). Ollama 와 `gemma4:e4b` 가 설치돼 있어야 한다.  
데스크톱 앱: `npm run desktop:dist` (설치 파일) + `npm run desktop:packs` (팩) → `apps/desktop/dist/release/` (`Docs/guidance/run-guide.md` §5)  
남은 작업과 우선순위: `Docs/plan/roadmap.md`  
**주의**: 프로젝트 폴더 경로에 `&` 가 있어 Windows 에서 `npx`/`node_modules/.bin` 실행이 깨진다. npm 스크립트는 `node node_modules/...` 형태로 우회해 두었다 (`Docs/find_debug/2026-12-09.md`).

이 문서를 기반으로 바로 코딩을 시작할 수 있다.  
특정 부분(모드 전환 로직, Electron 설정, AI 연동 등)을 더 자세히 다듬고 싶으면 말씀해 주세요.
