# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `d21979d` |
| 브랜치 | `feature/photo-zip-history` |
| 작성자 | while |
| 일시 | 2026-12-13 06:50 |
| 메시지 | `feat(image): 사진 ZIP 번역과 로컬 압축 기록 저장을 추가` |

## 변경 내용

- 사진 모드에서 ZIP 안의 이미지를 한 작업으로 순서대로 번역 (최대 40장)
- 완료 기록을 지정한 폴더에 LZMA(`.pvx`)로 저장. ZIP deflate보다 작고, 원본 사진은 픽셀이 같은 무손실 WebP로 넣음
- 드라이브 최상위(`D:\`)는 브라우저 폴더 창이 받지 않으므로 드라이브 버튼으로 지정하고, 이 PC의 Next.js가 그 경로에 파일을 씀
- 기록 보기는 저장 파일의 원본 사진을 먼저 크게 연다
- 최근 목록의 삭제 버튼으로 브라우저 기록과 저장한 `.pvx`를 지움

## 변경 이유

사진 여러 장을 한 번에 번역하고, 로컬 모드 기록을 사용자가 고른 드라이브 폴더에 용량을 줄여 남기며, 다시 볼 때 원본이 보이게 하려고.

## 검증

- 그라데이션 PNG 기준 ZIP 1844바이트, `.pvx` 460바이트. 브라우저 LZMA 풀기에서 `original/` 확인
- `D:\` 선택 API와 화면에서 `저장 폴더: D:\` 표시 확인
- 최근 목록 삭제·확인 후 해당 항목만 사라지는 것 확인
- `tsc --noEmit` 통과

## 갱신한 문서

Docs/Architecture/ai-server.md, Docs/Architecture/system-overview.md, Docs/guidance/run-guide.md, Docs/plan/roadmap.md, Docs/trainings/glossary.md, Docs/find_debug/2026-12-13.md
