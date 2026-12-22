# 브랜치 기록: `feature/ocr-vertical-box-fix`

| 항목 | 내용 |
|------|------|
| 브랜치 | `feature/ocr-vertical-box-fix` |
| 기준 브랜치 | `develop` |
| 기간 | 2026-12-22 ~ 2026-12-22 |
| 작성자 | while |
| 병합 | `develop` → `main` · `--no-ff` 사용 (병합 커밋은 `git log --merges` 로 확인) |

## 목적

화면 끝 세로 글자 상자가 칸을 덮지 못해 원문이 남는 문제, 옆 칸이 한 줄로 섞이는 문제, 인식 오탈자를 줄인다.

## 포함 커밋

| 커밋 ID | 메시지 | 기록 파일 |
|---------|--------|-----------|
| `08c5cdf` | fix(ocr): 세로 글자 칸 상자와 줄 섞임·오탈자를 보정 | `Docs/branchs/commits/261222_2005_08c5cdf_while_feature-ocr-vertical-box-fix.md` |
| `a9feb67` | docs(commits): 08c5cdf 기록 추가 | (기록 파일) |

## 변경 요약

말풍선 바탕에서 세로 칸을 다시 나누고 칸마다 다시 읽는다. 같은 가나가 하나 더 붙은 읽기는 짧은 쪽을 고른다. 샘플 영상 내부 텍스트 전체 재번역으로 시간순 자막과 중복 감소를 확인했다.

## 검증

만화 사진(1000×566) 재번역, 샘플 영상(382.88초) 내부 텍스트 재번역, lint·build·typecheck. 자세한 결과는 `Docs/vaildates/2026-12-22_ocr-vertical-box.md`.

## 남은 일 / 주의사항

비슷한 한자와 작은 가나 오인식이 일부 남는다.
