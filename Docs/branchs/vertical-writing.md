# 브랜치 기록: `feature/vertical-writing`

| 항목 | 내용 |
|------|------|
| 브랜치 | `feature/vertical-writing` |
| 기준 브랜치 | `develop` |
| 기간 | 2026-12-17 ~ 2026-12-17 |
| 작성자 | while |
| 병합 | `develop` → `main` · `--no-ff` 사용 (병합 커밋은 `git log --merges` 로 확인) |

## 목적

한국어·일본어 세로쓰기(오른쪽 위 → 아래, 다음 칸은 왼쪽)와 가로쓰기(왼쪽 → 오른쪽, 다음 줄은 아래)를 구분해 읽고 그린다.

## 포함 커밋

| 커밋 ID | 메시지 | 기록 파일 |
|---------|--------|-----------|
| `b2a290d` | feat(ocr): 한국어·일본어 세로쓰기를 오른쪽 위부터 읽음 | `Docs/branchs/commits/261217_0040_b2a290d_while_feature-vertical-writing.md` |
| `b499342` | docs(commits): b2a290d 기록 추가 | (기록 파일) |
| `bc7bb66` | feat(render): 세로 칸의 번역문을 위에서 아래로 그림 | `Docs/branchs/commits/261217_0041_bc7bb66_while_feature-vertical-writing.md` |
| `f2e888b` | docs(commits): bc7bb66 기록 추가 | (기록 파일) |

## 변경 요약

상자 배치와 모델의 `flow` 로 읽기 방향을 정한다. 세로 칸의 글자는 위에서 아래로 합치고 칸은 오른쪽부터 번역한다. 번역 이미지의 세로 칸은 한 자씩 위에서 아래로 덮어 쓴다.

## 검증

세로·가로 샘플의 읽기 순서, 세로 칸 그리기, 모듈 컴파일.

## 남은 일 / 주의사항

글자 상자가 정사각에 가깝고 모델이 `flow` 를 비우면 가로쓰기로 본다. 배경이 복잡한 사진의 덮기 품질은 아직 그대로다.
