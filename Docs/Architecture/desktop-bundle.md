# 데스크톱 앱(EXE)에 로컬 LLM 내장 — 설계

> 최종 갱신: 2026-12-09 (v1.4) · **배포 방식 A 확정 (사용자 결정, 2026-12-09)** · 상태: 팩 만들기·설치 도구와 내장 Ollama 실행 완료, Electron 패키징 미착수 (roadmap 3-x)

## 1. 요구사항 (사용자 지시)

- 앱을 다운로드하면 **로컬 LLM 도 함께 들어 있어야 한다.** 사용자가 Ollama 나 모델을 따로 설치하지 않아도 된다.
- 설치 후에는 **인터넷 없이** 로컬 모드로 번역이 되어야 한다.

## 2. 앱에 들어갈 것과 크기 (2026-12-09 이 PC 에서 측정)

| 구성 요소 | 내용 | 크기 |
|-----------|------|------|
| Electron + Next.js (standalone) | 화면 + `/api/*` | 약 0.3GB (예상) |
| AI 서버 | FastAPI 를 PyInstaller 등으로 실행 파일화 (파이썬 포함) | 약 0.1~0.2GB (예상) |
| ffmpeg | `imageio-ffmpeg` 에 들어 있는 실행 파일 | 약 0.08GB |
| **Ollama 실행 파일** | `ollama.exe` + GPU 라이브러리(CUDA 12·13, ROCm, Vulkan) → **런타임 팩** | **3.57GB** (파일 984개, 조각 2개) |
| **gemma4:e4b 모델** | llamacpp 변형: 모델 8.6GB + 이미지 인식 projector 0.99GB + 라이선스 → **모델 팩** | **9.61GB** (파일 8개, 조각 5개) |
| **합계** | | **약 13.6GB** (설치 파일 1개 + 조각 7개 + 색인 2개) |

## 3. 배포 시 걸리는 제한 (빌드 단계에서 다시 확인할 것)

- **GitHub Releases**: 파일 하나당 2GiB 미만이어야 한다 → 13GB 를 파일 하나로 올릴 수 없다.
- **NSIS 설치 파일**(electron-builder 기본 Windows 설치 형식): 2GB 를 넘는 설치 파일을 만들 수 없는 것으로 알려져 있다.
- 따라서 "EXE 파일 하나에 전부" 는 불가능하다. → **방식 A 로 확정**.
- Ollama 실행 파일도 3.3GB 라 설치 파일에 넣을 수 없다 → 모델과 같은 방식으로 **런타임 팩**으로 나눈다.

## 4. 배포 방식 후보

| 방식 | 내용 | 장점 | 단점 |
|------|------|------|------|
| **A. 설치 파일 + 모델 팩 (분할)** ✅ 확정 | 설치 파일(앱 + AI 서버 + Ollama)과 모델 팩(1.9GB 씩 나눈 파일 6개 정도)을 함께 내려받음. 설치 프로그램이 같은 폴더의 모델 팩을 찾아 합쳐서 설치 | 완전 오프라인 설치 가능, GitHub Releases 사용 가능 | 파일 여러 개를 받아야 함 |
| B. 자체 저장소 + 다운로드 설치기 | 작은 설치기가 자체 저장소(S3/R2 등)에서 전체 묶음을 받아 설치 | 사용자는 파일 하나만 실행 | 저장소 비용·트래픽 비용, 설치할 때 인터넷 필요 |
| C. 앱만 설치 + 첫 실행 시 모델 받기 | 앱과 Ollama 만 설치, 모델 9.6GB 는 처음 켤 때 내려받음(이어받기 지원) | 설치 파일이 가장 작음 | 엄밀히는 "내장" 이 아님. 첫 실행에 인터넷 필요 |

크기를 줄이는 방법 (어느 방식이든 적용 가능):
- Ollama 의 GPU 라이브러리 중 필요한 것만 넣기 (예: NVIDIA 용만) → 3.4GB 에서 줄어듦
- 더 작은 양자화 모델 사용 (품질 저하 확인 필요)

## 5. 앱 안에서의 동작 (AI 서버 쪽 — 구현 완료)

`apps/ai-server/app/ollama_runtime.py`

| 설정 (환경변수) | 앱에서 넣을 값 (예) |
|-----------------|---------------------|
| `OLLAMA_BIN` | `<앱 설치 폴더>\resources\ollama\ollama.exe` |
| `OLLAMA_MODELS_DIR` | `%LOCALAPPDATA%\PhotoVideoTranslator\models` (모델 팩을 설치한 곳) |
| `OLLAMA_URL` | `http://127.0.0.1:11435` — 사용자가 따로 설치한 Ollama(11434)와 겹치지 않게 다른 포트 |

동작:
1. AI 서버가 켜질 때 `OLLAMA_URL` 에 Ollama 가 없으면 내장 `ollama.exe serve` 를 창 없이 실행
2. 5초마다 확인 → 내장 Ollama 가 죽으면 **자동으로 다시 실행** (작업 중이어도 AI 서버의 무한 재시도가 이어받아 계속 진행)
3. AI 서버가 정상 종료되면 내장 Ollama 도 종료
4. 상태는 `/health` 의 `ollama.managed / running / pid / restarts` 로 확인
5. 로그: `DATA_DIR/ollama.log`

검증 (2026-12-09): 내장 실행 7.4초 후 모델 사용 가능 → 강제 종료 → 5.4초 만에 자동 재실행 → AI 서버 종료 시 함께 종료 확인.

## 6. 팩 (방식 A) — 구현 완료

도구: `apps/ai-server/app/packs.py` (AI 서버 실행 파일에 함께 들어가 설치 시에도 같은 코드 사용)

```
배포 폴더 (GitHub Releases 에 그대로 올림)
├── PhotoVideoTranslator-Setup.exe     앱 + AI 서버 (2GB 미만, 패키징 미착수)
├── ollama-runtime.pack.json           색인 (파일별·조각별 크기·SHA-256)
├── ollama-runtime.pack.001 ~ 002      1900MiB 이하 조각
├── gemma4-e4b.pack.json
└── gemma4-e4b.pack.001 ~ 005
```

| 명령 (apps/ai-server 에서) | 하는 일 |
|------|---------|
| `python -m app.packs build-model gemma4:e4b --out <폴더>` | 모델 팩 만들기 (기본: llamacpp 변형만, `--runner all` 은 모든 변형 19.22GB) |
| `python -m app.packs build-dir <Ollama 폴더> --name ollama-runtime --exclude "ollama app.exe" --exclude "unins*" --exclude app.ico --out <폴더>` | 런타임 팩 만들기 |
| `python -m app.packs verify <색인.json>` | 조각이 다 있는지·크기가 맞는지 (빠짐 → 어느 조각을 다시 받을지 안내) |
| `python -m app.packs install <색인.json> --to <설치 폴더>` | 조각·파일 SHA-256 검사하며 설치, 손상 시 해당 조각 이름 안내, 디스크 공간 사전 확인, 경로 탈출 차단 |

팩 형식: 파일들을 이어 붙여 1900MiB 단위로 자른 것 (압축 없음). 설치 중 실패하면 만들던 파일(`.partial`)은 지워진다. 설치 완료 표시: `<설치 폴더>/.installed-<이름>.json`.

### Ollama 모델 폴더에서 꼭 넣어야 하는 것 (2026-12-09 조사, Ollama 0.40.21)

| 경로 | 의미 |
|------|------|
| `manifests-v2/ollama.com/library/gemma4/e4b` | **실행기별 변형 목록** — 최신 Ollama 가 먼저 읽고 llamacpp 변형을 고름. **없으면 ggml 변형으로 떨어져 이미지 인식이 빈 결과** |
| `manifests/registry.ollama.ai/library/llamacpp/<해시>` + `blobs/sha256-a3d2…` | llamacpp 변형 manifest |
| `blobs/sha256-5cd492…` (8.6GB) / `sha256-30df56…` (0.99GB) | llamacpp 모델 / **이미지 인식 projector** |
| `manifests/registry.ollama.ai/library/gemma4/e4b` + `blobs/sha256-4c27…` (9.6GB) | 예전 형식(ggml 변형) — llamacpp 만 쓸 때는 **넣지 않음** (넣으면서 모델 파일을 빼면 "model not found") |

### 검증 (2026-12-09)

- 모델 팩 9.61GB 만들기 약 18초, 설치 약 18초 / 런타임 팩 3.57GB 만들기 20초, 설치 8.5초
- **설치한 런타임 + 설치한 모델만으로** AI 서버 실행 → 7.6초 후 모델 사용 가능 → 이미지·영상 번역 결과가 원래 환경과 동일 (llama-server 가 llamacpp 모델 + projector 사용 확인)
- 작은 팩으로: 조각 손상 → "t.pack.002 이(가) 손상되었습니다", 조각 빠짐 → "t.pack.003 (없음)", `../` 경로 → 설치 거부

## 7. 남은 일

- [x] 배포 방식 결정 → **A (설치 파일 + 모델 팩)**, 2026-12-09 사용자 결정
- [x] 팩 만들기·설치 도구 (`app/packs.py`)
- [x] 설치 흐름: 앱 **첫 실행 때** 팩을 찾아 설치 (진행률 표시), 못 찾으면 폴더 선택 화면 (§8)
- [x] Electron 메인 프로세스가 AI 서버 실행 파일을 띄우고 환경변수를 넘김, 앱 종료 시 프로세스 전체 정리 (§8)
- [x] AI 서버 실행 파일화 (PyInstaller, `ai-server.exe` 147MB + ffmpeg)
- [x] 포트 충돌 대비: AI 서버·웹 서버·내장 Ollama 모두 실행 때마다 빈 포트를 골라 사용
- [x] NSIS 설치 파일 실제 설치 → 첫 실행(팩 자동 발견·설치·번역) → 제거 시험 (2026-12-09, `vaildates/2026-12-09_desktop-app.md` §5)
- [x] **제거 후 데이터 처리** → **제거할 때 묻기**로 결정 (2026-12-09 사용자 결정, §8.3)
- [ ] 팩과 Ollama 버전 짝 맞추기: 런타임 팩의 Ollama 버전이 바뀌면 모델 팩 구조(실행기 변형)를 다시 시험
- [ ] 사용자가 이미 Ollama + gemma4:e4b 를 갖고 있으면 그것을 쓰는 선택지 (디스크 절약)
- [ ] 모델 라이선스: 모델 팩에 Gemma 라이선스 파일(blob `sha256-7339fa…`)이 함께 들어감. 앱 화면·설치 프로그램에도 고지할지 검토. Ollama 는 MIT (런타임 팩에 라이선스 파일 포함)
- [ ] 설치 공간 안내: 팩 13.2GB + 설치 후 13.2GB → 설치 중 약 27GB 필요 (설치 후 팩 파일은 지워도 됨). 지금은 `packs install` 이 공간 부족이면 오류로 멈춤
- [ ] 코드 서명 (서명 없으면 Windows SmartScreen 경고), 앱 아이콘
- [ ] 폰트: 번역 이미지는 Windows 기본 글꼴(맑은 고딕)을 사용 — 다른 언어(태국어 등) 글꼴이 없는 PC 확인 필요
- [ ] NVIDIA 이외 GPU·GPU 없는 PC 에서 내장 Ollama 동작 확인

## 8. 데스크톱 앱 (Electron) — 구현 (2026-12-09)

배포할 때 한 폴더에 둘 파일 (총 약 13.4GB):

```
PhotoVideoTranslator-Setup-0.1.0.exe        168MiB   설치 프로그램
ollama-runtime.pack.json + .part001~002     3.57GB   런타임 팩 (Ollama)
gemma4-e4b.pack.json + .part001~005         9.61GB   모델 팩
```

위치: `apps/desktop` (Electron 45.6.1, electron-builder 26.18.0)

| 파일 | 역할 |
|------|------|
| `main.js` | 메인 프로세스: 팩 설치 → 서버 시작 → 창에 화면 표시 → 종료 정리 |
| `setup.html` + `preload.js` | 설치·시작 상태 화면 (진행률, 팩 폴더 선택). `preload` 는 `file://` 화면에서만 기능을 노출하고 웹 화면에는 아무것도 노출하지 않음 |
| `installer.nsh` | 설치: 설치 프로그램이 실행된 폴더를 `pack-source.txt` 로 기록 → 첫 실행 때 그 폴더에서 팩을 찾음. 제거: 데이터 삭제 여부 질문 (§8.3). 설치 위치 `%LOCALAPPDATA%\Programs\PhotoVideoTranslator` (사용자 단위, 관리자 권한 불필요) |
| `scripts/build.mjs` | `stage`(웹 standalone + ai-server.exe 모으기) / `dir` / `installer` / `packs` |
| `scripts/after-pack.cjs` | 웹 서버(`node_modules` 포함)를 `resources/web` 으로 복사 (§8.3) |

### 8.1 첫 실행 흐름

1. 설치 표시 파일 확인: `%LOCALAPPDATA%\PhotoVideoTranslator\ollama\.installed-ollama-runtime.json`, `models\.installed-*.json`
2. 없으면 팩(`*.pack.json`)을 찾는다. 순서: 환경변수 `PVT_PACK_DIR` → `pack-source.txt`(설치 프로그램을 실행한 폴더) → 앱 폴더 → 다운로드 폴더 → 못 찾으면 **"팩 폴더 선택"** 화면
3. `ai-server.exe packs install <팩> --to <폴더> --json` 을 실행하고 진행률(JSON 줄)을 화면 진행 막대로 표시. 런타임 팩 → 모델 팩 순서
4. 설치가 끝나면 팩 파일은 지워도 된다 (화면에 안내)

### 8.2 실행·종료

- 매번 빈 포트 3개를 골라 AI 서버·웹 서버·내장 Ollama 에 배정 (고정 포트 충돌 없음)
- `ai-server.exe` 실행: `AI_PORT`, `OLLAMA_BIN`, `OLLAMA_MODELS_DIR`, `OLLAMA_URL`, `LOCAL_MODEL`, `DATA_DIR` 전달 → AI 서버가 내장 Ollama 를 띄움 (§5)
- 웹 서버: Electron `utilityProcess.fork(resources/web/server.js)` — 별도 Node 설치 불필요. `AI_SERVER_URL` 로 AI 서버 주소 전달, `127.0.0.1` 에만 열림
- `/health`(AI) → `/api/health`(웹) → 모델 사용 가능까지 기다린 뒤 창에 웹 화면 표시. 첫 실행 후 준비까지 약 7~11초
- 종료: `taskkill /T /F` 로 AI 서버 프로세스 트리를 **끝날 때까지 기다리며** 정리 + 앱 설치 폴더에서 실행 중인 `ollama`·`llama-server` 만 골라 종료 (사용자가 따로 설치한 Ollama 는 건드리지 않음). 시작할 때도 같은 정리를 해서 지난번 비정상 종료로 남은 프로세스를 없앰
- 같은 앱을 두 번 실행하면 기존 창을 앞으로 가져옴 (단일 실행)
- 로그: `%LOCALAPPDATA%\PhotoVideoTranslator\logs\` (`main.log`, `ai-server.log`, `web-server.log`, `pack-install.log`), 데이터: `...\data\`
- 시험용 환경변수: `PVT_APP_DIR`(설치 위치 변경), `PVT_PACK_DIR`(팩 폴더 지정)

### 8.3 제거 시 데이터 처리 (사용자 결정: 제거할 때 묻기)

`installer.nsh` 의 `customUnInstall`. 대상: `%LOCALAPPDATA%\PhotoVideoTranslator`(모델·내장 Ollama·작업 결과·로그, 약 12.3GB) + `%APPDATA%\Photo Video Translator`(Electron 캐시)

| 제거 방법 | 동작 |
|------|------|
| 일반 제거 (제어판·시작 메뉴) | "AI 모델과 번역 기록(약 12GB)도 함께 삭제할까요?" — **기본 버튼 [아니요]** (실수로 Enter 를 눌러도 지워지지 않음) |
| 업데이트 설치 (새 버전 덮어쓰기, 내부적으로 `--updated`) | 묻지 않고 항상 남김 → 모델 다시 설치 안 함 |
| 조용한 제거 `/S` | 남김 |
| 조용한 제거 `/S --delete-app-data` | 묻지 않고 삭제 (electron-builder 의 기존 옵션 이름을 그대로 사용) |
| 데이터 폴더가 없을 때 | 묻지 않음 |

- 지우기 전에 데이터 폴더에서 실행 중인 `ollama`·`llama-server` 를 종료 (앱이 강제 종료돼 남은 경우 파일 잠금 방지)
- 남겨 둔 상태에서 다시 설치하면 설치 표시 파일이 있으므로 팩 설치 없이 바로 실행됨
- `installer.nsh` 는 한국어 메시지 때문에 **UTF-8 BOM** 으로 저장해야 한다

### 8.4 빌드 결과물 구성

```
PhotoVideoTranslator.exe            Electron 앱
resources/app.asar                  main.js · preload.js · setup.html
resources/web/                      Next.js standalone (server.js + node_modules + .next/static + public)
resources/ai-server/ai-server.exe   FastAPI AI 서버 (PyInstaller, ffmpeg 포함)
```

- electron-builder 의 `extraResources` 는 `node_modules` 폴더를 빼고 복사해서 웹 서버가 실행되지 않는다 → `afterPack` 훅으로 직접 복사 (`find_debug` 12번)
- 설치 없이 실행하는 폴더 `dist/win-unpacked` 는 533MB, NSIS 설치 파일 `PhotoVideoTranslator-Setup-0.1.0.exe` 는 **168MiB** (2GB 제한 안쪽). `.env*` 파일은 stage 단계에서 지워 비밀 값이 들어가지 않게 함
