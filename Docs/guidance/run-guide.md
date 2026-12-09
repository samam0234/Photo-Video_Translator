# 실행 가이드

> 최종 갱신: 2026-12-09 (v1.3)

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

## 5. 알려진 문제

- 폴더 경로에 `&` 가 있어 `npx next ...` 처럼 직접 실행하면 실패한다. 항상 `npm run <스크립트>` 를 사용한다.
- `npm run typecheck` 는 `dev` 또는 `build` 를 한 번 실행한 뒤에 사용한다.
- AI 서버를 재시작하면 이전 작업은 조회할 수 없다 (결과 파일은 `apps/ai-server/data/jobs/` 에 남음).
