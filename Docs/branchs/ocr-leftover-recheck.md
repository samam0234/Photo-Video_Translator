# 브랜치 기록: `feature/ocr-leftover-recheck`

| 항목 | 내용 |
|------|------|
| 브랜치 | `feature/ocr-leftover-recheck` |
| 기준 브랜치 | `develop` |
| 기간 | 2026-12-29 ~ 2026-12-29 |
| 작성자 | while |
| 병합 | `develop` → `main` · `--no-ff` 사용 (병합 커밋은 `git log --merges` 로 확인) |

## 목적

남은 OCR 오인식 3건을 원본 만화 사진 재번역으로 확인하고 보완한다.

## 포함 커밋

| 커밋 ID | 메시지 | 기록 파일 |
|---------|--------|-----------|
| `c857478` | fix(ocr): 세로 칸 OCR 후보를 여러 그림에서 모아 글자별로 비교 | `Docs/branchs/commits/261229_1328_c857478_while_feature-ocr-leftover-recheck.md` |
| `73542ae` | docs(commits): c857478 기록 추가 | (기록 파일) |

## 변경 요약

세로 칸의 글자를 가로로 늘어놓은 여러 그림과 첫 읽기에서 후보를 모아 글자별로 비교한다. `が激突した` 는 원본에서 같은 칸의 글임을 확인했다.

## 검증

원본 만화 사진(1000×566) 재번역. 자세한 결과는 `Docs/vaildates/2026-12-29_ocr-leftover-recheck.md`.

## 남은 일 / 주의사항

`呼ばれた` 가 `呼ばれる` 로 읽힌다. 다른 세로쓰기 사진은 확인하지 않았다.
