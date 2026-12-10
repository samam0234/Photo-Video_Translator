# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `c350bf1` |
| 브랜치 | `feature/media-targets` |
| 작성자 | while |
| 일시 | 2026-12-11 01:54 |
| 메시지 | `feat(video): 2GB 업로드와 영상 시간순 표시` |

## 변경 내용

- 업로드 한도를 200MB에서 2GB로 올리고, Next.js 본문 한도도 그보다 크게 둠
- 영상 번역 결과를 시작 시각순으로 위에서 아래로, 몇 분 몇 초의 음성과 문자로 표시

## 변경 이유

한도가 200MB면 15분 안팎의 영상을 올릴 수 없었고, 구간이 초 단위 표로만 보여 순서가 한눈에 들어오지 않았다.

## 검증

- 영상 모드 안내 문구에 2GB가 보이는 것 확인
- 시각이 뒤섞인 결과를 넣으면 0분 12초, 1분 15초, 2분 05초 순으로 표시되는 것 확인

## 갱신한 문서

Docs/Architecture/ai-server.md, Docs/Architecture/system-overview.md, Docs/guidance/run-guide.md, Docs/plan/roadmap.md
