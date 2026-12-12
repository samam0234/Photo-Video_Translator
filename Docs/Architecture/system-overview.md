# 시스템 개요 (현재 구현 기준)

> 최종 갱신: 2026-12-09 (v1.3) · 백엔드: Next.js 내부 처리(internal) · AI: FastAPI AI 서버 + Ollama gemma4:e4b

## 1. 전체 구조

```
[브라우저] ──/api/*──► [Next.js apps/web :3000]   모드 가드 · 요청 전달 · 응답 형식 통일
                              │ AI_SERVER_URL
                              ▼
                   [FastAPI apps/ai-server :8000]  작업 큐 · ffmpeg · 번역 이미지 그리기
                              │ OLLAMA_URL
                              ▼
                   [Ollama :11434  gemma4:e4b]     이미지/음성 인식 + 번역 (시간 제한 없음)
```

AI 서버 상세: [ai-server.md](ai-server.md) · 웹 언어 학습: [web-learning.md](web-learning.md) · 데스크톱 앱: [desktop-bundle.md](desktop-bundle.md) · 백엔드 분리: [backend-split-policy.md](backend-split-policy.md)

## 2. Next.js 폴더 구조

```
apps/web/src
├── app/
│   ├── page.tsx                          화면 (ModeBar + Translator)
│   └── api/
│       ├── health/route.ts               GET  서버·AI 서버·모델 상태
│       ├── languages/route.ts            GET  언어 목록
│       ├── translate/image/route.ts      POST 이미지 번역 작업 생성 → 202 Job
│       ├── translate/video/route.ts      POST 영상/음성 번역 작업 생성 → 202 Job
│       └── jobs/[id]/
│           ├── route.ts                  GET  작업 상태
│           └── files/[name]/route.ts     GET  결과 파일 다운로드 (Range 전달)
├── components/ModeBar.tsx                서버·AI·인터넷 상태(10초마다 갱신), 모드 전환
├── components/Translator.tsx             업로드(2GB) · 진행 표시 · 결과 파일 · 영상 시간순(위→아래)
├── lib/api-client.ts                     프론트 → /api/* (유일한 호출 지점)
├── store/mode-store.ts                   Zustand: 모드, 인터넷 연결
├── shared/contracts.ts                   API 계약: Job, JobFile, TranslateResult, HealthInfo …
└── server/
    ├── config/env.ts                     AI_SERVER_URL, MAIN_BACKEND_URL
    ├── http/response.ts                  ok()/fail()/ApiError
    ├── guards/mode-guard.ts              online → 401 (작업 보류·로그인 미구현)
    ├── gateway/backend-gateway.ts        내부 처리 vs 메인 백엔드 전달
    └── services/
        ├── providers.ts                  AI 서버 주소 (두 모드 모두 AI 서버 → 온라인 API 끊김 시 AI 서버가 로컬로 전환)
        ├── translation-pipeline.ts       AI 서버 호출: 작업 생성(업로드 스트리밍)·조회·파일
        └── languages.ts                  지원 언어 목록
```

## 3. 요청 흐름 (번역 1건)

```
1. 브라우저  POST /api/translate/image (multipart, x-app-mode: local)
2. Next.js   guardMode → routeToBackend → createJob: 본문을 그대로 AI 서버로 흘려보냄
3. AI 서버   파일 저장 → 작업 대기열 등록 → 202 { status: "queued" }
4. 브라우저  1.5초마다 GET /api/jobs/{id}  (완료/실패까지 무제한)
5. AI 서버   작업자: 인식 → 번역 → 결과 파일 생성 (단계·진행률·토큰 수 갱신)
6. 브라우저  status=done → 결과 텍스트 + 번역 이미지/영상 미리보기 + 다운로드 버튼
7. 다운로드  GET /api/jobs/{id}/files/{name} → AI 서버 파일 (Content-Disposition: attachment)
```

## 4. API 계약 요약

| 메서드 · 경로 | 성공 | 오류 |
|---------------|------|------|
| `GET /api/health` | `HealthInfo` (+ `ai.reachable/model/ollamaReachable/modelAvailable/queue`) | — |
| `GET /api/languages` | `Language[]` | — |
| `POST /api/translate/{image\|video}` | 202 `Job` | 400, 401(온라인), 413, 415, 503(AI 서버 꺼짐) |
| `GET /api/jobs/{id}` | `Job` | 404(작업 없음), 503 |
| `GET /api/jobs/{id}/files/{name}` | 파일 (200/206) | 404, 503 |

`Job`: `id, kind, fileName, sourceLang, targetLang, mode, fallback{from,to,reason,at}|null, status(queued|running|done|failed), stage, stageLabel, progress{current,total}|null, tokens, notice, queuePosition, createdAt, startedAt, finishedAt, elapsedSec, result: TranslateResult|null, files: JobFile[], error`

`JobFile`: `name, label, mime, size` — 이미지: 번역 PNG + TXT / 영상: 번역 SRT + 원문 SRT + 자막 입힌 MP4 + TXT / 음성 파일: MP4 제외

## 5. 모드 규칙 구현 위치

| 규칙 | 구현 |
|------|------|
| 인터넷이 끊기면 온라인 모드 해제 | `store/mode-store.ts` |
| 온라인 요청 거절 (작업 보류·로그인 미구현) | `server/guards/mode-guard.ts` (401) |
| 온라인 API 끊김 → 로컬 자동 전환 | `apps/ai-server/app/engine.py` (Next.js 는 `x-app-mode` 헤더 전달) |
| (임시) 클라우드 연동 전까지 gemma4:e4b(Ollama) 만 사용. 최종 정의는 desktop-bundle.md §2 | `apps/ai-server` (Ollama 만 호출) |
| 로컬 모드 저장 폴더. 드라이브 최상위(`D:\`)는 브라우저 폴더 창이 이름을 비우거나 거절하므로, 이 PC의 Next.js 가 드라이브를 확인하고 `.pvx` 를 쓴다. 최근 목록 삭제는 브라우저 기록과 그 파일을 지운다 | `GET/POST/DELETE /api/local-storage/*`, `server/services/local-storage.ts` |
