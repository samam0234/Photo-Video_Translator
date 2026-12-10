# 브랜치 기록: `feature/media-targets`

| 항목 | 내용 |
|------|------|
| 브랜치 | `feature/media-targets` |
| 기준 브랜치 | `develop` |
| 기간 | 2026-12-10 ~ 2026-12-11 |
| 작성자 | while |
| 병합 | `develop` → `main` · `--no-ff` 사용 (병합 커밋은 `git log --merges` 로 확인) |

## 목적

사진과 영상을 나누고, 영상은 고른 항목만 번역한다. 용량·시간순 표시와 번역 말투를 함께 맞춘다.

## 포함 커밋

| 커밋 ID | 메시지 | 기록 파일 |
|---------|--------|-----------|
| `e152d20` | feat(video): 사진·영상 선택과 음성·내부 텍스트 분리 | `Docs/branchs/commits/261211_0153_e152d20_while_feature-media-targets.md` |
| `f3a5fc3` | docs(commits): e152d20 기록 추가 | (기록 파일) |
| `c350bf1` | feat(video): 2GB 업로드와 영상 시간순 표시 | `Docs/branchs/commits/261211_0154_c350bf1_while_feature-media-targets.md` |
| `32435b5` | docs(commits): c350bf1 기록 추가 | (기록 파일) |
| `2c229b0` | fix(translate): 같은 장면은 한 번만 번역하고 문장을 다듬음 | `Docs/branchs/commits/261211_0155_2c229b0_while_feature-media-targets.md` |
| `32de413` | docs(commits): 2c229b0 기록 추가 | (기록 파일) |
| `1ff3fe1` | feat(translate): 존댓말과 반말을 문장마다 구분 | `Docs/branchs/commits/261211_0155_1ff3fe1_while_feature-media-targets.md` |
| `1028ccb` | docs(commits): 1ff3fe1 기록 추가 | (기록 파일) |

## 변경 요약

영상은 음성·내부 텍스트 중 선택한 것만 번역하고, 2GB까지 올릴 수 있다. 결과는 영상 시작부터 시간순이다. 같은 장면은 한 번만 번역하고, 존댓말·반말을 문장마다 맞춘다.

## 검증

화면 선택, 시간순 정렬, 장면 묶기, 말투 판별을 확인했다. 2GB 파일 전체 업로드는 하지 않았다.

## 남은 일 / 주의사항

인식이 틀린 글자는 다듬기로 복구되지 않는다. 8초 안의 비슷한 줄은 한 장면으로 본다.
