# 커밋 기록

| 항목 | 내용 |
|------|------|
| 커밋 ID | `43003e1` |
| 브랜치 | `feature/job-persist` |
| 작성자 | while |
| 일시 | 2026-12-10 23:49 |
| 메시지 | `feat(jobs): AI 서버 재시작 후에도 작업을 이어서 조회` |

## 변경 내용

- AI 서버: 작업 상태를 `data/jobs/{id}/job.json` 에 저장. 재시작 후 완료·실패는 그대로 조회하고, 대기·실행 중은 원본 파일이 있으면 처음부터 다시 실행
- 화면: `localStorage` 키 `pvt.jobId` 로 새로고침·탭 재오픈 후 같은 작업을 이어서 조회
- 결과 파일 다운로드 경로가 작업 폴더 밖으로 나가지 않게 확인

## 변경 이유

작업 목록이 메모리에만 있어 AI 서버를 재시작하면 진행 중인 번역을 이어서 볼 수 없었다.

## 검증

- 임시 폴더에서 완료 작업 복원, 실행 중 작업 재대기, 원본 없는 작업 실패, 작업자 재실행 확인
- AI 서버 재시작 후 저장해 둔 완료 작업을 `GET /jobs/{id}` 와 `/api/jobs/{id}` 로 조회
- 브라우저에서 작업 ID 를 넣고 새로고침하면 원문·번역문이 다시 표시됨. 확인 후 시험 작업과 저장 키는 제거

## 갱신한 문서

Docs/Architecture/ai-server.md, Docs/guidance/run-guide.md, Docs/plan/roadmap.md, Docs/trainings/glossary.md
