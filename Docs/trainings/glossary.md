# 용어집

> 최종 갱신: 2026-12-09 · 새 용어가 나오면 추가한다.

## 기능 용어

| 용어 | 뜻 | 이 프로젝트에서 |
|------|----|----------------|
| **OCR** (Optical Character Recognition) | 이미지 속 글자를 텍스트로 읽어내는 기술 | 사진 번역의 1단계. `OcrProvider` |
| **STT** (Speech-to-Text) | 음성을 텍스트로 바꾸는 기술 | 영상 번역의 1단계. `SttProvider` (예: Whisper) |
| **번역 (Translation)** | 텍스트를 다른 언어로 바꾸기 | 2단계. `TranslatorProvider` (예: DeepL) |
| **세그먼트 (Segment)** | 영상 음성의 한 구간(시작~끝 초 + 문장) | 영상 결과 표의 한 줄. 자막 한 줄과 같음 |
| **언어 자동 감지** | 원문 언어를 프로그램이 판단 | `sourceLang = "auto"` |
| **로컬 모드** | 인터넷 없이 제한된 기능만 사용 | 클라우드 AI 호출 금지 |
| **온라인 모드** | 인터넷 + 로그인 후 클라우드 AI·동기화 사용 | 현재는 로그인 기능이 없어 항상 거절(401) |
| **Mock (목)** | 진짜 대신 쓰는 가짜 구현 | v1.2 뼈대 단계에서 사용, v1.3 부터 실제 AI 로 교체 |
| **ffmpeg** | 영상/음성 변환 프로그램 | 음성 추출·무음 분할·자막 입히기 (`imageio-ffmpeg` 에 포함된 것 사용) |
| **SRT** | 자막 파일 형식 (번호, 시작 --> 끝 시간, 문장) | 영상 번역 결과 다운로드 파일 |
| **자막 입히기 (번인, burn-in)** | 자막을 영상 화면에 직접 그려 넣기 | 번역 MP4 (`media.burn_subtitles`) |
| **무음 구간 감지 (silencedetect)** | 소리가 작은 구간을 찾는 ffmpeg 기능 | 말하는 구간 = 자막 한 줄로 나누는 기준 |
| **바운딩 박스 (box_2d)** | 글자가 있는 사각형 좌표 | 모델이 0~1000 비율로 줌 → 픽셀로 변환 |
| **좌표 보정 (refine)** | 모델 좌표 주변에서 실제 글자 위치를 다시 찾기 | `render.refine_box` |
| **번역 이미지** | 원래 글자를 지우고 번역문을 그 자리에 쓴 이미지 | 이미지 번역 결과 PNG |

## 구조·백엔드 용어

| 용어 | 뜻 | 이 프로젝트에서 |
|------|----|----------------|
| **Next.js** | React 기반 웹 프레임워크. 화면과 서버 코드를 한 프로젝트에 | `apps/web` (버전 16.5) |
| **App Router** | Next.js 의 폴더 = 주소 방식 | `src/app/` |
| **Route Handler** | `app/**/route.ts` 에 쓰는 API 함수 (GET/POST 등) | 현재 백엔드 전부 |
| **BFF** (Backend For Frontend) | 프론트 전용 얇은 서버. 인증 확인·전달 담당 | 백엔드 분리 후 Next.js 의 역할 |
| **메인 백엔드** | 복잡한 로직을 맡는 별도 서버 | 사용자 지시 시 Nest.js 또는 Spring Boot |
| **Nest.js** | Node.js(TypeScript) 백엔드 프레임워크 | 분리 후보 1 (같은 언어라 이전 쉬움) |
| **Spring Boot** | Java/Kotlin 백엔드 프레임워크 | 분리 후보 2 (대규모·기업 환경) |
| **게이트웨이 (Gateway)** | 요청을 어디서 처리할지 정하는 관문 | `routeToBackend()` — 내부 처리 vs 메인 백엔드 전달 |
| **프록시 (Proxy)** | 받은 요청을 다른 서버로 그대로 넘겨주기 | 분리 후 게이트웨이가 하는 일 |
| **API 계약 (Contract)** | 요청/응답 데이터 모양의 약속 | `shared/contracts.ts` |
| **봉투 형식 (Envelope)** | 응답을 `{ok, data}` / `{ok, error}` 로 감싸는 규칙 | 모든 `/api/*` 응답 |
| **가드 (Guard)** | 조건을 통과해야만 다음으로 보내는 검사 | `guardMode()` — 온라인이면 로그인 확인 |
| **Provider (공급자)** | 실제 기능을 제공하는 구현체(교체 가능) | Mock → Gemini/DeepL 등으로 교체 예정 |
| **서비스 계층** | 비즈니스 로직만 모아둔 곳 | `server/services/` (분리 시 통째로 이전) |
| **multipart/form-data** | 파일을 업로드할 때 쓰는 요청 형식 | 번역 API 요청 |
| **환경변수 (.env)** | 코드 밖에 두는 설정·비밀 값 | `apps/web/.env.example` 참고, 실제 값은 `.env.local` |
| **Zustand** | 가벼운 React 전역 상태 라이브러리 | 모드 상태 `store/mode-store.ts` |
| **Tailwind CSS** | 클래스 이름으로 스타일 지정 | 전체 UI |
| **Supabase** | 인증·DB·파일저장 서비스 | Phase 3 로그인·히스토리 |
| **Electron** | 웹 앱을 데스크톱 프로그램(EXE)으로 감싸는 도구 | Phase 2 |
| **standalone 빌드** | Next.js 서버를 단독 실행 가능한 형태로 빌드 | EXE 안에 서버 내장 시 필요 |
| **폴백 (Fallback, 자동 전환)** | 주 수단이 안 될 때 예비 수단으로 바꾸는 것 | 온라인 API 끊김 → 로컬 gemma4:e4b |
| **내장 (Bundle)** | 프로그램 안에 필요한 것을 함께 넣어 배포 | 앱에 Ollama 실행 파일 + 모델 포함 (로컬 LLM 내장 취소 — 참고용) |
| **감시 (Watchdog)** | 프로그램이 죽었는지 주기적으로 보고 다시 살리는 장치 | 내장 Ollama 5초마다 확인 (로컬 LLM 내장 취소 — 참고용) |
| **팩 (Pack)** | 큰 파일들을 이어 붙여 2GB 미만 조각으로 나눈 배포 묶음 + 색인(.pack.json) | 런타임 팩, 모델 팩 (`app/packs.py`) (로컬 LLM 내장 취소 — 참고용) |
| **모델 팩 / 런타임 팩** | gemma4:e4b 모델 파일 묶음 / Ollama 실행 파일 묶음 | 배포 방식 A (로컬 LLM 내장 취소 — 참고용) |
| **SHA-256 (해시)** | 파일 내용의 지문. 한 글자만 바뀌어도 달라짐 | 팩 조각·파일 손상 검사 (로컬 LLM 내장 취소 — 참고용) |
| **manifest / blob** | Ollama 모델의 목록 파일 / 실제 데이터 파일 | 모델 팩에 넣을 파일 결정 (로컬 LLM 내장 취소 — 참고용) |
| **projector (mmproj)** | 이미지를 언어 모델이 이해하는 형태로 바꾸는 부속 모델 | 없으면 이미지 글자 인식이 빈 결과 |
| **실행기 변형 (runner variant)** | 같은 모델의 실행 방식별 버전 (ggml / llamacpp) | gemma4:e4b 는 llamacpp 변형 사용 |
| **PyInstaller** | 파이썬 프로그램을 실행 파일(.exe)로 묶는 도구 | `ai-server.exe` (`apps/ai-server/build_exe.py`) |
| **Electron** | 웹 화면을 데스크톱 앱 창으로 띄우는 도구 (Chromium + Node.js) | `apps/desktop` |
| **메인 프로세스 / preload** | Electron 앱의 본체(서버 실행·창 관리) / 화면과 본체 사이의 좁은 통로 | `main.js`, `preload.js` |
| **utilityProcess** | Electron 이 따로 띄우는 Node 실행 공간. 별도 Node 설치 없이 서버를 돌림 | 웹 서버(`server.js`) 실행 |
| **standalone 빌드** | Next.js 를 실행에 필요한 파일만 모아 `server.js` 하나로 돌리는 빌드 | 데스크톱 앱 안의 웹 서버 |
| **NSIS** | Windows 설치 프로그램을 만드는 도구 | `PhotoVideoTranslator-Setup-*.exe`, `installer.nsh` |
| **electron-builder** | Electron 앱을 설치 파일로 묶는 도구 | `npm run desktop:dist` |
| **win-unpacked** | 설치 없이 바로 실행할 수 있는 앱 폴더 (시험용) | `apps/desktop/dist/win-unpacked` |
| **afterPack 훅** | 앱을 묶은 직후 추가 작업을 하는 단계 | 웹 서버 `node_modules` 복사 |
| **프로세스 트리** | 한 프로그램과 그것이 띄운 하위 프로그램 전체 | 앱 종료 시 AI 서버→Ollama→llama-server 함께 종료 |
| **코드 서명** | 실행 파일에 발행자 인증서를 붙이는 것. 없으면 Windows 가 경고 | 배포 전 남은 일 |
| **FastAPI** | 파이썬 웹 서버 프레임워크. 자동 API 문서(/docs) 제공 | AI 서버 `apps/ai-server` |
| **AI 서버** | AI 처리만 하는 별도 서버 | FastAPI, 포트 8000 |
| **로컬 모드 / 글로벌 모드** | 둘 다 인터넷·클라우드 API 사용. 로컬 = 기록이 내 기기에만 저장(개인 맞춤), 글로벌 = DB 저장·운영자 열람 | 2026-12-09 사용자 정의 |
| **Ollama** | 내 PC 에서 LLM 을 실행해 주는 프로그램 (포트 11434) | gemma4:e4b 실행 |
| **gemma4:e4b** | Google 의 소형 멀티모달 모델 (글·이미지·음성 입력) | 로컬 모드의 인식 + 번역 전부 |
| **로컬 LLM** | 인터넷 없이 내 PC 에서 돌리는 대형 언어 모델 | gemma4:e4b |
| **작업 (Job)** | 오래 걸리는 처리를 "주문서"처럼 맡기고 나중에 결과를 찾아가는 방식 | 생성(202) → 조회 → 다운로드 |
| **내부 텍스트** | 영상 화면 안에 보이는 글자. 음성과 따로 선택해 번역한다 | `targets=onscreen`, 위쪽 자막 |
| **번역 다듬기** | 초벌 번역을 원문과 다시 비교해, 뜻이 어긋나거나 어색한 문장을 고치는 단계 | 화면의 "번역을 문장에 맞게 다듬는 중" |
| **작업 기록 (job.json)** | 작업 상태와 결과를 디스크에 남겨, 서버를 다시 켜도 조회할 수 있게 한 파일 | `data/jobs/{id}/job.json` |
| **작업 큐 (Queue)** | 작업을 줄 세워 순서대로 처리 | 한 번에 1개씩 (GPU 과부하 방지) |
| **폴링 (Polling)** | 결과가 나올 때까지 주기적으로 상태를 물어보기 | 화면이 1.5초마다 조회, 시간 제한 없음 |
| **timeout (시간 제한)** | 일정 시간 안에 응답이 없으면 포기하는 설정 | 로컬 LLM 호출에는 **두지 않음** (필수 규칙) |
| **keep_alive** | Ollama 가 모델을 메모리에 유지하는 시간 | `-1` = 계속 유지 |
| **재시도 (Retry)** | 실패하면 잠시 후 다시 시도 | Ollama 연결 끊김 시 무한 재시도 |
| **토큰 (Token)** | 모델이 글을 만드는 최소 단위 | 화면의 "생성 토큰" = 모델이 일하고 있다는 표시 |
| **스트리밍** | 데이터를 한 번에 받지 않고 조금씩 흘려 받기/보내기 | 업로드 전달, 모델 응답 수신 |
| **Range 요청 (206)** | 파일의 일부만 요청 | 영상 미리보기에서 구간 이동 |
| **가상환경 (.venv)** | 프로젝트 전용 파이썬 패키지 폴더 | `apps/ai-server/.venv` (`npm run ai:setup`) |
| **서버리스 (Serverless)** | 요청 때만 실행되는 함수형 서버(Vercel 등). 크기·시간 제한 있음 | 영상 처리의 제약 |

## Git·문서 용어

| 용어 | 뜻 |
|------|----|
| **SSOT** (Single Source of Truth) | 규칙의 원본을 한 곳(`AGENTS.md`)에만 두는 원칙 |
| **feature 브랜치** | 작업용 브랜치 (`feature/*`). 여기서만 작업 |
| **--no-ff 병합** | 병합 기록을 남기는 병합 방식 |
| **HTTP 상태 코드** | 200 성공, 400 잘못된 요청, 401 로그인 필요, 405 메서드 불가, 413 파일 큼, 415 형식 불가, 500 서버 오류, 502 상위 서버 오류 |
