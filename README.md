# Photo & Video Translator

사진 속 글자와 영상 속 음성을 인식해 원하는 언어로 번역하는 웹/데스크톱 앱입니다.
번역 결과는 **번역 이미지(PNG)**, **자막을 입힌 번역 영상(MP4)**, **자막(SRT)**, **텍스트(TXT)** 로 내려받을 수 있습니다.

> **현재 상태 (2026-12-09)**: 로컬 모드에서 실제 AI(Ollama `gemma4:e4b`)로 동작. 온라인 모드(클라우드 API)는 작업 보류.

## 준비물

| 항목 | 버전/비고 |
|------|-----------|
| Node.js | 20 이상 (개발: 24.14) |
| Python | 3.12 (`py -3.12`) |
| Ollama | 실행 중이어야 함, 모델 `gemma4:e4b` 설치 (`ollama pull gemma4:e4b`) |
| ffmpeg | 설치 불필요 (AI 서버 패키지 `imageio-ffmpeg` 에 포함) |

## 실행 방법 (루트 폴더에서)

최초 1회:

```powershell
npm install --prefix apps/web
```

```powershell
npm run ai:setup
```

실행 (터미널 2개):

```powershell
npm run ai
```

```powershell
npm run dev
```

브라우저에서 http://localhost:3000 → 상단에 `AI: gemma4:e4b 준비됨` 확인 → 파일 업로드 → **번역 시작** → 결과 파일 다운로드.

| 명령 (루트) | 설명 |
|------|------|
| `npm run ai` | FastAPI AI 서버 (http://127.0.0.1:8000, API 문서 `/docs`) |
| `npm run dev` | 웹 개발 서버 |
| `npm run build` / `npm start` | 웹 프로덕션 빌드 / 실행 |
| `npm run lint` / `npm run typecheck` | 코드 검사 |
| `npm run desktop:dist` / `npm run desktop:packs` | 데스크톱 앱 설치 파일 / 런타임·모델 팩 (로컬 LLM 내장, `Docs/guidance/run-guide.md` §5) |

환경변수 예시: `apps/web/.env.example`, `apps/ai-server/.env.example`

## 구조

```
apps/web/src            Next.js — 화면 + /api/* (모드 가드·AI 서버로 전달)
├── app/                page.tsx, app/api/**/route.ts
├── components/         UI
├── lib/api-client.ts   프론트 → /api 호출
├── shared/contracts.ts API 계약 (Job, TranslateResult …)
└── server/             config · guards · gateway · services

apps/ai-server/app      FastAPI — 작업 큐 + Ollama + ffmpeg + 번역 이미지 그리기
├── main.py             /health, /jobs/{kind}, /jobs/{id}, /jobs/{id}/files/{name}
├── jobs.py             작업 관리 (순서대로 하나씩, 시간 제한 없음)
├── ollama_client.py    gemma4:e4b 호출 (timeout 없음, 끊기면 무한 재시도)
├── pipelines.py        이미지 / 영상 처리 순서
├── render.py           번역 이미지 그리기 (글자 위치 보정)
└── media.py            ffmpeg (음성 추출, 무음 분할, 자막 입히기)
```

## 문서

- 규칙(SSOT): [AGENTS.md](AGENTS.md)
- 기획서: [기획서_사진영상번역기.md](기획서_사진영상번역기.md)
- 인수인계: [PhotoVideoTranslator_인수인계.md](PhotoVideoTranslator_인수인계.md)
- 문서 목차: [Docs/README.md](Docs/README.md)

## 라이선스

[MIT](LICENSE)
