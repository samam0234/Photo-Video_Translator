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
2. 사진/영상을 고른 뒤 파일을 끌어다 놓거나 클릭해서 선택. 사진은 여러 장을 ZIP으로 올릴 수 있다. 영상은 **2GB**까지 (15분 안팎)
3. 영상은 **음성** / **내부 텍스트** 중 번역할 항목을 고른다. 화면 글자는 한 번 읽은 뒤 빠뜨린 줄을 다시 읽는다. 가로쓰기는 왼쪽부터, 한국어·일본어 세로쓰기는 오른쪽 위 칸부터 읽는다. 결과는 영상 시작부터 아래 방향으로, 몇 분 몇 초에 나온 음성과 문자를 보여 준다
4. 원문 언어(기본 자동 감지) → 번역 언어 선택 → **번역 시작**. 로컬 모드의 **추론 1.5배**를 켜면 같은 gemma4:e4b 가 이미지·음성 입력을 한 번에 768개씩 처리한다. 더 작은 모델로 바꾸지 않는다
5. 진행 상자: 단계(글자 인식/음성 인식 n/전체/번역/파일 생성), 경과 시간, 생성 토큰
   - 로컬 모델은 **끝날 때까지 시간 제한 없이** 실행. 첫 실행은 모델 로딩 때문에 30초 정도 더 걸림
   - Ollama 가 꺼져도 작업이 실패하지 않고 "Ollama 연결 대기 중" 으로 기다림 → Ollama 를 다시 켜면 이어서 진행
6. 완료 후 오른쪽 **번역 결과 파일**: 미리보기 + 다운로드 버튼. 영상은 그 아래 **영상 시간순** 목록. 최근 목록은 브라우저에 남고, 각 항목의 **삭제**로 목록에서 지운다. 이 컴퓨터에 저장한 `.pvx`도 같이 지운다. 로컬 모드에서는 지정한 폴더에 ZIP보다 작은 LZMA(`.pvx`)로 저장할 수 있다. **기록 보기**는 원본 사진을 그대로 연다. 드라이브 전체(`D:\`)는 폴더 창이 받지 않으므로 화면의 **D: 드라이브** 버튼을 누른다. 누르면 `저장 폴더: D:\` 로 바뀐다.
   - 이미지: 번역 이미지(PNG), 텍스트(TXT)
   - 영상: 번역 영상(MP4, 자막 입힘), 번역 자막(SRT), 원문 자막(SRT), 텍스트(TXT)
   - 음성 파일: MP4 제외 나머지

### 웹 언어 학습 (운영자 화면 `/learn`)

1. 번역 화면 아래 **웹 언어 학습(운영자)** 링크 또는 `http://localhost:3000/learn`
2. **허용 사이트** 에 도메인 추가 (예: `jnto.go.jp`). 하위 도메인 포함, IP·사설 주소 불가
3. 사이트·배울 언어·번역 언어·최대 페이지를 고르고 **학습 시작** → 끝날 때까지 진행 표시 (1페이지에 약 20초~1분)
4. **배운 표현** 표에서 확인, 잘못 배운 표현은 **삭제**
5. 이후 번역 결과 아래에 "웹 학습 용어 N개 참고" 가 보이면 용어집이 쓰인 것
- 개발 서버(`npm run dev`)에서는 토큰 없이 열림. 배포·데스크톱 앱에서는 `apps/web/.env.local` 에 `LEARN_ADMIN_TOKEN` 을 넣고 화면의 운영자 토큰 칸에 같은 값을 입력
- 위키백과처럼 연락처 없는 수집기를 막는 사이트는 AI 서버 환경변수 `CRAWLER_CONTACT` 에 연락처(URL·메일)를 넣는다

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

## 5. 데스크톱 앱(EXE) 빌드

로컬 LLM·팩은 내장하지 않는다 (2026-12-09 취소). 최초 1회:

```powershell
npm install --prefix apps/desktop
```

| 명령 (루트) | 결과 |
|------|------|
| `npm run desktop:dir` | 설치 없이 실행하는 폴더 `apps/desktop/dist/win-unpacked/` (시험용) |
| `npm run desktop:dist` | 설치 파일 `apps/desktop/dist/release/PhotoVideoTranslator-Setup-<버전>.exe` |

- 웹 빌드 + `ai-server.exe`(PyInstaller) 만들기가 함께 실행되어 수 분 걸린다.
- 설치 위치: `%LOCALAPPDATA%\Programs\PhotoVideoTranslator` (관리자 권한 불필요, 조용한 설치·제거는 `/S`).
- 데이터·로그: `%LOCALAPPDATA%\PhotoVideoTranslator\` (`logs\main.log` 부터 확인). 제거할 때 이 폴더도 지울지 묻는다 (기본 [아니요] = 남김). `/S` 는 남기고 `/S --delete-app-data` 는 지운다. 업데이트 설치 때는 항상 남긴다.
- 현재 AI 처리는 임시 엔진(사용자 PC 의 Ollama)을 쓴다. 클라우드 API 연동 후 교체 예정.
- 시험용: `PVT_APP_DIR`(데이터 위치 바꾸기) 환경변수.

## 6. 알려진 문제

- 폴더 경로에 `&` 가 있어 `npx next ...` 처럼 직접 실행하면 실패한다. 항상 `npm run <스크립트>` 를 사용한다.
- `npm run typecheck` 는 `dev` 또는 `build` 를 한 번 실행한 뒤에 사용한다.
- AI 서버를 재시작해도 `job.json` 이 있는 작업은 다시 조회된다. 끝나지 않았던 작업은 원본 파일이 있으면 처음부터 다시 실행된다.
- 설치 파일은 코드 서명이 없어 Windows SmartScreen 경고가 뜬다 ("추가 정보 → 실행").
