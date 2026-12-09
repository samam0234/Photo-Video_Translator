# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `fff15da` |
| 브랜치 | `feature/remove-embedded-llm` |
| 작성자 | while |
| 일시 | 2026-12-09 20:13 |
| 메시지 | `refactor(desktop): 로컬 LLM 내장 제거 및 모드 정의 갱신` |

## 변경 내용

- AI 서버: `app/packs.py`, `app/ollama_runtime.py`, `OLLAMA_BIN`·`OLLAMA_MODELS_DIR`, `ai-server.exe packs` 명령 제거
- 데스크톱: 첫 실행 팩 설치·폴더 선택 화면, 내장 Ollama 정리, `desktop:packs`, 설치 프로그램의 `pack-source.txt` 기록 제거. 제거 시 데이터 삭제 묻기는 유지(문구 변경)
- 문서: AGENTS.md §2-1, desktop-bundle.md(v2.0), ai-server.md, run-guide, roadmap, glossary, system-overview, find_debug 16번

## 변경 이유

용량(약 13GB)으로 인한 다운로드 문제 가능성과 사용자 PC 사양 문제로, 사용자가 로컬 LLM 내장을 취소했다.
모드는 로컬(기록을 기기 안에만 저장)/글로벌(DB 저장·운영자 열람)로 재정의했고 둘 다 클라우드 API 를 쓴다.

## 검증

- AI 서버 import 및 compileall 통과, Electron 파일 `node --check` 통과
- `npm run desktop:dir` 빌드 통과
- 빌드된 앱 실행: 웹·AI 서버 정상 기동(/api/health ok), 앱 종료 후 ai-server 프로세스 남지 않음
- 미검증: 설치 파일(NSIS) 설치→제거 재시험, 이미지·영상 번역 재시험

## 갱신한 문서

AGENTS.md, README.md, Docs/Architecture/(ai-server, desktop-bundle, system-overview), Docs/guidance/run-guide.md, Docs/plan/roadmap.md, Docs/trainings/glossary.md, Docs/find_debug/2026-12-09.md
