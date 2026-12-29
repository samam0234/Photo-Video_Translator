# Docs 목차

> 작업할 때마다 관련 문서를 함께 갱신한다 (필수·예외 없음, `AGENTS.md` §5).
> 최종 갱신: 2026-12-29

| 폴더 | 용도 | 주요 문서 |
|------|------|-----------|
| [plan/](plan/) | 초기 기획·로직·DB·배포 계획 | [기획·인수인계 평가](plan/2026-12-09_기획_인수인계_평가.md), [로드맵(남은 작업)](plan/roadmap.md) |
| [Architecture/](Architecture/) | 시스템·계층·데이터 흐름 | [시스템 개요](Architecture/system-overview.md), [AI 서버](Architecture/ai-server.md), [앱 내장 설계](Architecture/desktop-bundle.md), [웹 언어 학습](Architecture/web-learning.md), [백엔드 분리 정책](Architecture/backend-split-policy.md) |
| [branchs/](branchs/) | 브랜치·커밋 기록 | [브랜치 기록 안내](branchs/README.md), [브랜치 기록 템플릿](branchs/_template.md), [commits/](branchs/commits/), 병합 기록: [init-skeleton](branchs/init-skeleton.md), [ai-fallback-bundle](branchs/ai-fallback-bundle.md), [desktop-packaging](branchs/desktop-packaging.md), [render-bg-quality](branchs/render-bg-quality.md), [ocr-vertical-box-fix](branchs/ocr-vertical-box-fix.md), [git-auto-merge-push](branchs/git-auto-merge-push.md) |
| [find_debug/](find_debug/) | 작업/실행 디버깅 일일 기록 | [2026-12-09](find_debug/2026-12-09.md), [2026-12-12](find_debug/2026-12-12.md), [2026-12-22](find_debug/2026-12-22.md), [2026-12-23](find_debug/2026-12-23.md), [2026-12-24](find_debug/2026-12-24.md), [2026-12-26](find_debug/2026-12-26.md), [2026-12-29](find_debug/2026-12-29.md) |
| [guidance/](guidance/) | 기능·실행 가이드 | [실행 가이드](guidance/run-guide.md) (데스크톱 앱 빌드 §5) |
| [trainings/](trainings/) | 학습·연구 정리 | [용어집](trainings/glossary.md) |
| [repeater/](repeater/) | 서버 연결·인프라 장애와 해결 | (기록 없음) |
| [vaildates/](vaildates/) | 검증·체크리스트 | [2026-12-09 뼈대 검증](vaildates/2026-12-09_skeleton.md), [2026-12-09 AI 서버 검증](vaildates/2026-12-09_ai-server.md), [자동 전환·내장 검증](vaildates/2026-12-09_fallback-bundle.md), [데스크톱 앱 검증](vaildates/2026-12-09_desktop-app.md), [웹 언어 학습 검증](vaildates/2026-12-12_web-learning.md), [세로 글자 상자 검증](vaildates/2026-12-22_ocr-vertical-box.md), [비슷한 글자 오인식 검증](vaildates/2026-12-23_ocr-similar-char.md), [남은 칸 오인식 검증](vaildates/2026-12-24_ocr-remaining-misread.md), [남은 칸 오인식 보완 검증](vaildates/2026-12-26_ocr-leftover-misread.md), [남은 오인식 재번역 검증](vaildates/2026-12-29_ocr-leftover-recheck.md) |
| [web_management/](web_management/) | 배포 전/배포 시 웹 관리 기록 | (기록 없음) |

> 폴더명 `branchs`, `vaildates` 는 인수인계 문서의 표기를 그대로 따른 것이다 (영문 철자 수정 여부는 [평가 문서](plan/2026-12-09_기획_인수인계_평가.md) §3 참고).
