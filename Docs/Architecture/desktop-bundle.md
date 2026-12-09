# 데스크톱 앱(EXE) — 설계

> 최종 갱신: 2026-12-09 (v2.0) · **로컬 LLM 내장 취소 (사용자 결정, 2026-12-09)** · 앱은 웹 + AI 서버만 포함하는 가벼운 껍데기

## 1. 결정 이력

- 처음 요구: 앱에 로컬 LLM(Ollama + gemma4:e4b)을 내장해 인터넷 없이 번역. 배포 방식 A(설치 파일 + 런타임 팩 + 모델 팩, 합계 약 13.6GB)를 구현·검증했다.
- **취소 사유**: 용량이 너무 커서 다운로드 중 문제가 생길 수 있고, 사용자 PC 사양이 낮으면 이용자가 곤란해질 수 있다.
- 구현했던 코드(팩 도구 `app/packs.py`, 내장 Ollama 실행 `app/ollama_runtime.py`, 첫 실행 팩 설치 화면, 팩 만들기 스크립트)는 `feature/remove-embedded-llm` 에서 제거했다. 과거 구현은 git 기록(`feature/ai-fallback-bundle`, `feature/desktop-packaging`)에 남아 있다.

## 2. 모드 재정의

| | 로컬 모드 | 글로벌 모드 |
|---|---|---|
| 처리 | 클라우드 API (인터넷 필요) | 클라우드 API (인터넷 필요) |
| 기록 저장 | 사용자 기기 안에서만 | 서버 DB |
| 개인 맞춤 학습 | 기기에 쌓은 기록으로만 | 운영자가 전체 기록 열람 |
| 타 플랫폼 검색·크롤링 | 안 함 | 안 함 |

클라우드 API 연동(제공자·키·비용 한도)은 아직 정해지지 않아 **작업 보류**. 그 전까지 AI 처리는 사용자 PC 의 Ollama(개발용 임시 엔진)를 쓴다.

## 3. 앱 구성

```
PhotoVideoTranslator.exe            Electron 앱
resources/app.asar                  main.js · preload.js · setup.html
resources/web/                      Next.js standalone (server.js + node_modules + .next/static + public)
resources/ai-server/ai-server.exe   FastAPI AI 서버 (PyInstaller, ffmpeg 포함)
```

- 설치 파일 약 168MiB 이하 (모델·팩 없음).
- electron-builder 의 `extraResources` 는 `node_modules` 폴더를 빼고 복사해서 웹 서버가 실행되지 않는다 → `afterPack` 훅(`scripts/after-pack.cjs`)으로 직접 복사.
- `.env*` 파일은 stage 단계에서 지워 비밀 값이 들어가지 않게 한다.

## 4. 실행·종료

- 매번 빈 포트 2개를 골라 AI 서버·웹 서버에 배정 (고정 포트 충돌 없음).
- `ai-server.exe` 실행: `AI_PORT`, `DATA_DIR` 전달. 웹 서버: Electron `utilityProcess.fork(resources/web/server.js)`, `AI_SERVER_URL` 전달, `127.0.0.1` 에만 열림.
- `/health`(AI) → `/api/health`(웹) 가 응답하면 창에 웹 화면 표시.
- 종료: `taskkill /T /F` 로 AI 서버 프로세스 트리를 끝날 때까지 기다리며 정리 + 웹 서버 종료.
- 같은 앱을 두 번 실행하면 기존 창을 앞으로 가져옴 (단일 실행).
- 로그: `%LOCALAPPDATA%\PhotoVideoTranslator\logs\` (`main.log`, `ai-server.log`, `web-server.log`), 데이터: `...\data\`.
- 시험용 환경변수: `PVT_APP_DIR` (데이터 위치 변경).

## 5. 제거 시 데이터 처리 (사용자 결정: 제거할 때 묻기)

`installer.nsh` 의 `customUnInstall`. 대상: `%LOCALAPPDATA%\PhotoVideoTranslator`(작업 결과·기록·로그) + `%APPDATA%\Photo Video Translator`(Electron 캐시)

| 제거 방법 | 동작 |
|------|------|
| 일반 제거 | "번역 기록과 작업 결과도 함께 삭제할까요?" — **기본 버튼 [아니요]** |
| 업데이트 설치 (`--updated`) | 묻지 않고 항상 남김 |
| 조용한 제거 `/S` | 남김 |
| 조용한 제거 `/S --delete-app-data` | 묻지 않고 삭제 |
| 데이터 폴더가 없을 때 | 묻지 않음 |

`installer.nsh` 는 한국어 메시지 때문에 **UTF-8 BOM** 으로 저장해야 한다.

## 6. 남은 일

- 코드 서명 (없으면 Windows SmartScreen 경고), 앱 아이콘
- 웹 화면에 EXE 다운로드 버튼 (GitHub Releases, roadmap 3-3)
- 클라우드 API 연동 후: 로컬 모드의 기기 내 저장(기록 파일) 구현, 임시 엔진(Ollama) 제거 여부 결정
- 이번 변경 후 설치→실행→제거 재시험 (이 문서 작성 시점에는 빌드까지는 시험하지 않음)
