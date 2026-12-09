# 실행 가이드

> 최종 갱신: 2026-12-09 (v1.4 — 데스크톱 앱 빌드 추가)

## 1. 준비

1. **Ollama** 설치 후 실행 (작업 표시줄 아이콘 또는 `ollama serve`)
2. 모델 설치 확인:
   ```powershell
   ollama list
   ```
   `gemma4:e4b` 가 없으면:
   ```powershell
   ollama pull gemma4:e4b
   ```
3. 최초 1회 설치 (루트 폴더):
   ```powershell
   npm install --prefix apps/web
   ```
   ```powershell
   npm run ai:setup
   ```

## 2. 실행 (루트 폴더, 터미널 2개)

```powershell
npm run ai
```

```powershell
npm run dev
```

- 웹: http://localhost:3000
- AI 서버 API 문서: http://127.0.0.1:8000/docs

## 3. 화면 사용법

1. 상단 상태: **서버** 정상, **AI** `gemma4:e4b 준비됨`, **인터넷**, **로컬/온라인 모드** (온라인은 작업 보류)
   - `AI 서버 꺼짐` → `npm run ai` 실행 / `Ollama 꺼짐` → Ollama 실행 / `미설치` → `ollama pull gemma4:e4b`
2. 이미지·영상·음성 파일을 끌어다 놓거나 클릭해서 선택
3. 원문 언어(기본 자동 감지) → 번역 언어 선택 → **번역 시작**
4. 진행 상자: 단계(글자 인식/음성 인식 n/전체/번역/파일 생성), 경과 시간, 생성 토큰
   - 로컬 모델은 **끝날 때까지 시간 제한 없이** 실행. 첫 실행은 모델 로딩 때문에 30초 정도 더 걸림
   - Ollama 가 꺼져도 작업이 실패하지 않고 "Ollama 연결 대기 중" 으로 기다림 → Ollama 를 다시 켜면 이어서 진행
5. 완료 후 오른쪽 **번역 결과 파일**: 미리보기 + 다운로드 버튼
   - 이미지: 번역 이미지(PNG), 텍스트(TXT)
   - 영상: 번역 영상(MP4, 자막 입힘), 번역 자막(SRT), 원문 자막(SRT), 텍스트(TXT)
   - 음성 파일: MP4 제외 나머지

## 4. API 직접 호출

```powershell
curl.exe http://localhost:3000/api/health
```

```powershell
curl.exe -F "file=@C:\path\to\photo.png;type=image/png" -F "targetLang=ko" -H "x-app-mode: local" http://localhost:3000/api/translate/image
```

응답의 `data.id` 로 상태 조회:

```powershell
curl.exe http://localhost:3000/api/jobs/<작업ID>
```

## 5. 데스크톱 앱(EXE) 빌드 — 배포 방식 A

준비: 위 1번(Ollama + `gemma4:e4b`, `npm run ai:setup`)을 마친 상태. 최초 1회:

```powershell
npm install --prefix apps/desktop
```

| 명령 (루트) | 결과 |
|------|------|
| `npm run desktop:dir` | 설치 없이 실행하는 폴더 `apps/desktop/dist/win-unpacked/` (시험용) |
| `npm run desktop:dist` | 설치 파일 `apps/desktop/dist/release/PhotoVideoTranslator-Setup-<버전>.exe` |
| `npm run desktop:packs` | 런타임 팩 + 모델 팩을 같은 `dist/release/` 에 만듦 (약 13.2GB, 1분 안팎) |

- 웹 빌드 + `ai-server.exe`(PyInstaller) 만들기가 함께 실행되어 수 분 걸린다.
- 팩은 이 PC 에 설치된 Ollama(`%LOCALAPPDATA%\Programs\Ollama`)와 모델을 묶는다. 다른 위치면 `OLLAMA_DIR` 환경변수로 지정.
- 배포: `dist/release/` 의 설치 파일 + 팩 파일을 **한 폴더**로 전달 → 사용자가 설치 파일 실행 → 앱 첫 실행 때 같은 폴더의 팩을 찾아 설치 (못 찾으면 폴더 선택 화면).
- 설치 위치: `%LOCALAPPDATA%\Programs\PhotoVideoTranslator` (관리자 권한 불필요, 조용한 설치·제거는 `/S`).
- 설치된 앱의 데이터·로그: `%LOCALAPPDATA%\PhotoVideoTranslator\` (`logs\main.log` 부터 확인). 앱을 제거할 때 이 폴더(모델 약 12.3GB)도 지울지 묻는다 (기본 [아니요] = 남김, 남기면 다시 설치할 때 모델 설치를 건너뜀). 조용한 제거 `/S` 는 남기고, `/S --delete-app-data` 는 지운다. 업데이트 설치 때는 항상 남긴다.
- 시험용: `PVT_APP_DIR`(설치 위치 바꾸기), `PVT_PACK_DIR`(팩 폴더 지정) 환경변수.

## 6. 알려진 문제

- 폴더 경로에 `&` 가 있어 `npx next ...` 처럼 직접 실행하면 실패한다. 항상 `npm run <스크립트>` 를 사용한다.
- `npm run typecheck` 는 `dev` 또는 `build` 를 한 번 실행한 뒤에 사용한다.
- AI 서버를 재시작하면 이전 작업은 조회할 수 없다 (결과 파일은 `apps/ai-server/data/jobs/` 에 남음).
- 설치 파일은 코드 서명이 없어 Windows SmartScreen 경고가 뜬다 ("추가 정보 → 실행").
