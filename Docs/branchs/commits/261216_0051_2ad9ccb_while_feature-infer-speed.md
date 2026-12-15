# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `2ad9ccb` |
| 브랜치 | `feature/infer-speed` |
| 작성자 | while |
| 일시 | 2026-12-16 00:51 |
| 메시지 | `feat(infer): 같은 모델로 추론 1.5배 버튼을 추가` |

## 변경 내용

- 로컬 모드에 **추론 1.5배** 버튼을 추가하고, 켠 상태는 이 브라우저에 남김
- 작업 생성 시 `inferSpeed` 를 넘기고, 1.5이면 Ollama 프롬프트 묶음(`num_batch`)을 512에서 768로 키움
- 진행 표시에 `추론 1.5배`를 붙임

## 변경 이유

같은 gemma4:e4b 로 이미지·음성 입력을 더 빨리 처리하려고. 더 작은 모델이나 양자화로 바꾸지 않는다.

## 검증

- `inference_options(1.5)` 의 `num_batch` 가 768인지 확인
- `1.5` 가 아닌 값은 기본 속도로 떨어지는지 확인
- 화면에서 버튼을 켜고 끄면 `추론 1.5배` / `추론 1.5배 켜짐` 이 바뀌는지 확인
- 웹 `tsc --noEmit` 통과

## 갱신한 문서

Docs/Architecture/ai-server.md, Docs/guidance/run-guide.md, Docs/plan/roadmap.md, Docs/trainings/glossary.md
