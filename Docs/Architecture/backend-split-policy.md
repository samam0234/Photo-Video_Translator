# 백엔드 분리 정책 (Next.js → Nest.js / Spring Boot)

> 최종 갱신: 2026-12-09 · 상태: **분리 안 함 (Next.js 내부 처리)**

## 1. 원칙 (필수·예외 없음)

- 지금은 백엔드를 **Next.js Route Handlers** 로만 구현한다.
- 사용자가 **"이거 백엔드를 nest.js/Spring Boot로 변경할꺼다"** 라고 명시한 순간에만 분리한다.
- 에이전트는 분리가 필요해 보이는 신호(아래 §4)를 **보고**만 하고, 지시 없이 별도 서버를 만들지 않는다.

## 2. 분리 후 역할 나누기

| Next.js 에 남는 것 (간단한 서버 구조) | 메인 백엔드로 가는 것 (복잡한 로직) |
|---------------------------------------|-------------------------------------|
| 화면(프론트엔드) 전체 | OCR · STT · 번역 파이프라인 (`server/services/*`) |
| `/api/*` 입구 (Route Handlers) | 영상 처리 (ffmpeg), 작업 큐·비동기 처리 |
| 로그인 세션 확인, 모드 가드 | 히스토리·DB 접근, 사용량·과금 |
| 메인 백엔드로 요청 전달 (프록시) | 외부 AI API 키 보관 |
| 단순 조회: `/api/health`, `/api/languages` | |

```
분리 전:  브라우저 → Next.js(/api/* → services) → AI
분리 후:  브라우저 → Next.js(/api/* → gateway) ──MAIN_BACKEND_URL──► Nest/Spring(services) → AI
```

## 3. 이미 준비된 것 (2026-12-09 뼈대)

| 준비 | 파일 | 분리 시 효과 |
|------|------|-------------|
| API 계약 한 곳 정의 | `shared/contracts.ts` | 메인 백엔드가 같은 JSON 형식만 지키면 프론트 수정 없음 |
| 로직은 services 에만 | `server/services/` | 이 폴더 로직을 그대로 옮겨 다시 작성 |
| 게이트웨이 | `server/gateway/backend-gateway.ts` | `MAIN_BACKEND_URL` 설정 시 자동으로 전달 방식 전환 |
| 프론트 호출 단일화 | `lib/api-client.ts` | 프론트는 계속 `/api/*` 만 호출 |
| 상태 확인 | `GET /api/health` 의 `backend` 값 | `internal` → `external` 로 바뀌는지 확인 |

## 4. 분리를 고려할 만한 신호 (보고용)

- 영상 처리 시간이 서버리스 함수 실행 제한을 넘는다
- 업로드 파일이 서버리스 요청 크기 제한을 넘는다
- 작업 큐·재시도·예약 작업이 필요하다
- 백엔드 담당자/팀이 따로 생긴다, 트래픽이 커진다

## 5. 분리 절차 (지시를 받은 뒤)

1. `feature/backend-split-<nest|spring>` 브랜치 생성
2. 메인 백엔드 프로젝트 생성: `apps/api` (Nest.js) 또는 `apps/api-spring` (Spring Boot)
3. `shared/contracts.ts` 와 동일한 요청/응답으로 엔드포인트 구현: `POST /translate/image`, `POST /translate/video` (게이트웨이가 쓰는 경로)
4. `server/services/` 로직 이전 → 메인 백엔드에서 테스트
5. `apps/web/.env.local` 에 `MAIN_BACKEND_URL=http://localhost:4000` 설정
6. `/api/health` 의 `backend` 가 `external` 인지, 화면 번역이 그대로 되는지 확인
7. Next.js 에서 옮겨 간 `server/services/*` 는 사용자 승인 후 삭제 (삭제는 지시 필요)
8. 이 문서와 `system-overview.md`, AGENTS.md §2, 기획서 §4.2.1 을 "분리 완료" 로 갱신

## 6. 분리 시 결정할 것

- 인증: 메인 백엔드도 Supabase JWT 를 직접 검증할지, Next.js 만 검증하고 내부망으로만 받을지
- 파일 전달: 게이트웨이를 거친 스트리밍 vs Storage 직접 업로드 후 경로만 전달
- 배포 위치: Vercel(웹) + 별도 서버(Render, Fly.io, AWS 등)
