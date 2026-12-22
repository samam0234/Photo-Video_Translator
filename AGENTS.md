# AGENTS.md — 공유 규칙 (SSOT, 단일 출처)

모든 AI 에이전트(Claude, Codex, Cursor, Gemini 등)와 사람 기여자는 작업 시작 전 이 파일을 읽는다.
에이전트별 파일(`CLAUDE.md`, `.AI_Handover/.<Agent>/`)은 이 파일을 **가리키기만** 하고 규칙을 복사하지 않는다.

- 프로젝트 배경·기능: `기획서_사진영상번역기.md`, `PhotoVideoTranslator_인수인계.md`
- 문서 목차: `Docs/README.md`
- Next.js 앱 전용 주의사항: `apps/web/AGENTS.md` (Next.js 16 은 학습 데이터와 API 가 다를 수 있음 → `node_modules/next/dist/docs/` 확인)

---

## 1. 프로젝트 구조

```
/                       루트: 규칙·필수 파일·편의 스크립트(package.json)
├── apps/web/           Next.js 16 (App Router) — 프론트엔드 + 백엔드(Route Handlers)
├── apps/ai-server/     Python 3.12 + FastAPI — AI 서버 (Ollama gemma4:e4b, ffmpeg, Pillow)
├── .AI_Handover/       에이전트별 전용 메모
└── Docs/               설계·계획·기록 문서
```

## 2. 백엔드 전환 정책 (필수·예외 없음)

1. 백엔드는 **Next.js Route Handlers** 로만 구현한다.
2. 사용자가 **"이거 백엔드를 nest.js/Spring Boot로 변경할꺼다"** 라고 명시한 순간에만 메인 백엔드를 분리한다. 그 전에는 별도 백엔드 서버를 만들지 않는다.
3. 분리 후 Next.js 에는 간단한 서버 구조(인증 확인·모드 가드·요청 전달·단순 조회)만 남기고, 복잡한 로직은 메인 백엔드로 옮긴다.
4. 분리에 대비해 지금부터:
   - 요청/응답 형식은 `apps/web/src/shared/contracts.ts` 에만 정의
   - 비즈니스 로직은 `apps/web/src/server/services/` 에만 작성 (Route Handler 에 직접 쓰지 않음)
   - Route Handler 는 `routeToBackend()` 를 거쳐 처리
   - 프론트엔드는 `src/lib/api-client.ts` 로 `/api/*` 만 호출
5. 상세: `Docs/Architecture/backend-split-policy.md`

## 2-1. AI 서버 정책 (필수·예외 없음)

1. AI 처리(글자 인식·음성 인식·번역·결과 파일 생성)는 **FastAPI AI 서버 `apps/ai-server`** 에서만 한다. Next.js 는 `AI_SERVER_URL` 로 요청만 전달하고, 브라우저는 AI 서버를 직접 부르지 않는다.
2. **모드 정의 (2026-12-09 사용자 결정)**: 로컬·글로벌 모두 인터넷이 필요하고 클라우드 API 로 처리한다. 차이는 **저장 위치**다 — 로컬 = 기록이 사용자 기기 안에만 저장되어 개인 맞춤 학습만 함, 글로벌 = DB 에 저장되어 운영자가 열람. 타 플랫폼 검색·크롤링은 하지 않는다. 클라우드 API 연동(제공자·키·비용 한도)은 **작업 보류** — 사용자 지시 전에는 구현하지 않는다. 그 전까지 `gemma4:e4b`(Ollama, 사용자가 직접 설치·실행)는 **개발용 임시 엔진**으로만 쓴다.
3. **임시 엔진(Ollama)은 작업이 끝날 때까지 무제한 실행한다.**
   - Ollama 호출에 timeout 을 넣지 않는다 (`httpx.AsyncClient(timeout=None)`), `keep_alive: -1`.
   - Ollama 연결 끊김·5xx 는 작업 실패가 아니라 **무한 재시도**(대기 최대 30초 간격).
   - 처리는 작업(Job) 방식: 생성 → 조회 → 다운로드. 요청 하나로 끝까지 기다리는 동기 API 를 만들지 않는다.
   - 화면은 완료/실패까지 조회를 멈추지 않는다.
4. 상태 확인(health)용 호출만 짧은 제한 시간(3초)을 허용한다.
5. **온라인 → 로컬 자동 전환**: 온라인 모드에서 클라우드 API 가 끊기거나 실패하면 작업을 실패시키지 않고 로컬 LLM 으로 전환해 끝까지 처리한다. 모든 인식·번역 호출은 `app/engine.py` 를 거친다 (Ollama·클라우드를 파이프라인에서 직접 부르지 않음). 클라우드 호출에는 전환을 위한 시간 제한을 둔다. 로컬 모드는 클라우드를 절대 호출하지 않는다.
6. **데스크톱 앱은 로컬 LLM 을 내장하지 않는다 (필수·예외 없음)** — 용량(약 13GB)과 사용자 PC 사양 문제로 방식 A(런타임 팩+모델 팩)를 취소했다. 팩 도구·내장 Ollama 실행 코드는 제거됨. 앱은 가벼운 껍데기(웹+AI 서버)만 포함한다. 상세: `Docs/Architecture/desktop-bundle.md`
7. **웹 언어 학습**: 운영자가 허용한 사이트만 읽는다 (robots.txt 준수, 사설 주소 차단). 배운 결과는 용어집이고 번역 지시에 참고로만 붙인다. **사용자가 올린 데이터는 용어집에 쓰지 않는다** (읽기만). 페이지 원문은 저장하지 않는다. 상세: `Docs/Architecture/web-learning.md`
8. 상세: `Docs/Architecture/ai-server.md`

## 3. 모드·보안 (필수·예외 없음)

- 온라인 전용 기능(클라우드 AI, 동기화)은 **인터넷 연결 + 로그인 확인 후에만** 실행한다. 로컬 모드에서는 절대 호출하지 않는다. (`server/guards/mode-guard.ts`)
- API 키는 클라이언트에 노출하지 않는다. `NEXT_PUBLIC_` 접두사로 비밀 값을 넣지 않는다. 서버 설정은 `server/config/env.ts` 에서만 읽는다.
- `.env*` 실제 값 파일은 커밋하지 않는다. 예시는 `apps/web/.env.example`.

## 4. Git 규칙 (필수·예외 없음)

- 작업은 **`feature/*` 브랜치**에서만. `develop`, `main` 은 병합 전용, 병합은 `--no-ff`.
- **브랜치 흐름 (필수·예외 없음)**: 시작은 항상 `main` → `develop` → `feature/*` (기능 브랜치는 반드시 `develop` 에서 만든다). 병합은 반대 방향 `feature/*` → `develop` → `main`.
  - `main`, `develop` 이 아직 없으면 먼저 만든다 (`main` 기준점 커밋 → `develop`). 기능 브랜치를 `main`·다른 기능 브랜치에서 만들지 않는다.
- 작업 파트마다 `develop` 에서 그 파트에 맞는 `feature/*` 브랜치를 만들고, 커밋도 그 브랜치에 맞게 나눈다. 서로 다른 파트(예: OCR 보정, Git 규칙 문서)를 한 브랜치나 한 커밋에 섞지 않는다.
- 커밋 메시지: `type(scope): 한국어 요약` + 한국어 본문. type/scope 는 영어.
  - 예: `feat(ocr): 이미지 OCR 및 번역 API 연동 구현`
- 커밋 기록: `Docs/branchs/commits/YYMMDD_HHMM_[커밋ID7]_[작성자]_[브랜치명].md` (템플릿 `Docs/branchs/commits/_template.md`)
  - 순서: 작업 커밋 → 그 커밋 ID 로 기록 파일 작성 → `docs(commits): …` 로 커밋
- 커밋이 끝나면 사용자가 다시 말하지 않아도 나눈 브랜치를 `feature/*` → `develop` → `main` 순서로 `--no-ff` 병합한다. 병합 기록(`Docs/branchs/<브랜치>.md`)도 그때 작성한다.
- 병합이 끝나면 `origin` 의 `develop`, `main`, 해당 `feature/*` 를 푸시한다.
- 다음은 **사용자 명시적 지시가 있을 때만**: 파일/브랜치 삭제, 기존 파일 덮어쓰기(force). `push --force`, `reset --hard` 는 사실상 금지.

## 5. 문서 갱신 (필수·예외 없음)

작업할 때마다 관련 `Docs/` 문서를 함께 갱신한다.

| 작업 | 갱신할 문서 |
|------|-------------|
| 구조·API 변경 | `Docs/Architecture/` |
| 할 일·우선순위 변경 | `Docs/plan/roadmap.md` |
| 오류·실행 문제 | `Docs/find_debug/YYYY-MM-DD.md` |
| 검증 결과 | `Docs/vaildates/` |
| 실행 방법 변경 | `Docs/guidance/run-guide.md`, `README.md` |
| 새 용어 등장 | `Docs/trainings/glossary.md` |

## 6. 실행·검증 명령 (루트에서)

```powershell
npm run ai:setup   # 최초 1회: AI 서버 가상환경(.venv) 생성 + 패키지 설치
npm run ai         # AI 서버 http://127.0.0.1:8000 (API 문서 /docs) — Ollama 실행 필요
npm run dev        # 개발 서버 http://localhost:3000
npm run build      # 프로덕션 빌드 (타입 생성 포함)
npm run lint
npm run typecheck  # build 또는 dev 를 한 번 실행한 뒤에 사용 (Next 가 타입을 생성함)
npm run desktop:dir    # 데스크톱 앱 실행 폴더 (apps/desktop/dist/win-unpacked) — 최초 1회 npm install --prefix apps/desktop
npm run desktop:dist   # 데스크톱 앱 설치 파일 (apps/desktop/dist/release)
```

> 폴더 경로에 `&` 가 있어 `npx next`, `node_modules/.bin/*` 는 Windows 에서 실패한다. 스크립트는 `node node_modules/...` 로 실행하도록 되어 있으니 그대로 사용한다.

## 7. 기타

- 필수 규칙은 "필수·예외 없음"으로 강도를 명시한다.
- 역할 분리 위반 금지: UI 컴포넌트에서 서버 코드(`src/server/**`)를 import 하지 않는다.
