# AI 서버 (FastAPI)

사진·영상 번역의 AI 처리 전담 서버. 웹(`apps/web`)의 Next.js 만 이 서버를 호출한다.
설계 상세: [Docs/Architecture/ai-server.md](../../Docs/Architecture/ai-server.md)

## 실행 (루트 폴더에서)

```powershell
npm run ai:setup
```

```powershell
npm run ai
```

- 주소: http://127.0.0.1:8000 · API 문서: http://127.0.0.1:8000/docs
- Ollama 실행 + `gemma4:e4b` 설치 필요 (`ollama pull gemma4:e4b`)
- 설정 변경: `.env.example` 를 참고해 환경변수로 지정 (OLLAMA_URL, LOCAL_MODEL, DATA_DIR, MAX_UPLOAD_MB, MAX_AUDIO_CHUNK_SEC, FONTS_DIR, 앱 내장용 OLLAMA_BIN·OLLAMA_MODELS_DIR, 온라인용 CLOUD_PROVIDER)

## 필수 규칙

- 로컬 LLM 호출에는 **시간 제한을 두지 않는다** (`timeout=None`, `keep_alive:-1`). Ollama 연결이 끊겨도 작업을 실패시키지 않고 무한 재시도한다.
- 처리는 작업(Job) 방식: `POST /jobs/{image|video}` → `GET /jobs/{id}` → `GET /jobs/{id}/files/{name}`
- 결과 파일은 `data/jobs/<작업ID>/` 에 저장된다 (`data/` 는 git 에서 제외).
- 온라인 모드 작업은 클라우드 API 가 끊기면 로컬 LLM 으로 자동 전환해 끝까지 처리한다 (`app/engine.py`). 인식·번역 호출은 반드시 `engine.chat_json` 을 거친다.
- `OLLAMA_BIN` 을 설정하면 내장 Ollama 를 직접 실행하고 죽으면 다시 띄운다 (`app/ollama_runtime.py`, 앱 내장용).
- 배포 팩 (데스크톱 앱 배포 방식 A): `python -m app.packs build-model gemma4:e4b --out <폴더>` / `build-dir` / `verify` / `install` — 상세 `Docs/Architecture/desktop-bundle.md` §6
