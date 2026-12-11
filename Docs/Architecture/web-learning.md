# 웹 언어 학습 (용어집·번역 메모리)

> 최종 갱신: 2026-12-12 (v1.0) · 브랜치 `feature/web-language-learning`

## 1. 목적 (사용자 결정, 2026-12-12)

- AI 가 **다른 사이트에서 실제로 쓰이는 언어 표현**을 배워, 번역(추론)할 때 참고한다.
- **사용자 데이터는 학습에 쓰지 않는다.** 로컬 사용자가 올린 사진·영상·번역 기록은 용어집에 저장하지 않고, 공유 DB 에도 올리지 않는다 (기기 안에만 저장).
- 모델 자체를 다시 학습하지 않는다. 배운 결과는 **용어집(번역 메모리)** 이고, 번역할 때 지시(system)에 덧붙인다.
- 학습할 사이트는 **운영자가 허용한 목록만** 쓴다.

## 2. 구성

| 위치 | 역할 |
|------|------|
| `apps/ai-server/app/crawler.py` | 안전한 페이지 읽기 (§3) |
| `apps/ai-server/app/learning.py` | 학습 작업: 페이지 읽기 → 표현 뽑기 → 확인 → 저장 (§4) |
| `apps/ai-server/app/lexicon.py` | 저장소 SQLite `DATA_DIR/lexicon/lexicon.db` (허용 사이트, 배운 표현) |
| `apps/ai-server/app/translate.py` · `engine.py` | 번역할 때 문장에 나오는 표현만 찾아 번역 지시에 붙임 (§5) |
| `apps/web/src/app/learn/` · `components/LanguageLearning.tsx` | 운영자 화면 `/learn` |
| `apps/web/src/server/services/language-learning.ts` | AI 서버로 요청 전달 |
| `apps/web/src/server/guards/admin-guard.ts` | 운영자 확인 (§6) |

## 3. 안전한 페이지 읽기 (`crawler.py`)

| 항목 | 규칙 |
|------|------|
| 대상 | http/https, 허용 목록 도메인과 그 하위 도메인, 포트 80/443 |
| 주소 확인 | DNS 결과가 모두 공인 인터넷 주소여야 함 (사설·루프백·링크로컬 거부 → SSRF 방지). 예: `localtest.me`(127.0.0.1) 거부 확인 |
| 리다이렉트 | 자동으로 따라가지 않고 한 단계씩 다시 검사, 최대 3번 |
| robots.txt | 준수. 없으면(4xx) 허용, 서버 오류(5xx)·확인 실패면 읽지 않음 |
| 요청 간격 | 같은 사이트 2초 이상 (robots 의 Crawl-delay 가 더 길면 그 값, 최대 30초) |
| 크기·시간 | 2MB, 15초 (웹 요청 제한 시간 — LLM 무제한 규칙과 무관) |
| 형식 | HTML·일반 텍스트만. 글자 인코딩: HTTP 헤더 → `<meta charset>` → UTF-8 (Shift_JIS 페이지 대응) |
| 식별 | User-Agent `PVT-LanguageLearner/0.1`. `CRAWLER_CONTACT` 로 연락처 추가 (위키백과 등은 연락처 없는 수집기를 403 으로 막음) |

남은 위험: DNS 확인 뒤 실제 연결 사이에 주소가 바뀌는 경우(DNS rebinding)는 완전히 막지 못한다. 허용 목록 도메인만 방문하므로 위험은 낮다.

## 4. 학습 작업 (`learning.py`)

번역 작업과 같은 대기열(한 번에 하나)에서 `kind: "learn"` 작업으로 실행한다. 조회는 `GET /jobs/{id}`.

1. 시작 주소(없으면 `https://도메인/`, `https://www.도메인/`)부터 같은 사이트 안 링크를 따라 최대 N 페이지 (1~30, 기본 5). 실패한 주소는 페이지 수에 넣지 않음 (시도는 최대 3N)
2. 페이지 언어(`<html lang>`)가 배울 언어와 다르면 건너뜀
3. 본문 앞부분(문장이 있는 줄, 최대 3500자)을 LLM 에 보내 관용구·구어·용어·외래어·고유명사와 자연스러운 번역·설명·예문을 뽑음 (페이지당 최대 15개)
4. 표현·예문이 **실제로 페이지에 있는지** 확인 (지어낸 표현 제거)
5. 한 번 더 LLM 이 예문 속 뜻과 번역이 맞는지 확인 → 틀리면 고치거나 버림 (확인 결과가 깨지면 그 페이지 표현은 저장하지 않음)
6. 읽기 표시(후리가나 `（くめん）`)를 빼고 저장. 같은 표현·번역은 `seen` 만 올림

**페이지 원문은 저장하지 않는다.** 표현, 번역, 짧은 설명, 예문(120자 이하), 출처 주소만 남긴다.

## 5. 번역에 반영

- `translate_texts()` 가 번역할 문장들에서 용어집 표현을 찾음 (긴 표현 우선, 최대 30개)
- 찾은 표현을 "실제 웹 사용에서 배운 참고 용어집" 으로 번역 지시(system) 끝에 붙임 (`engine.chat_json`, role=translator). 문맥에 안 맞으면 쓰지 않도록 지시
- **읽기만 한다.** 사용자 문장은 용어집에 쓰지 않고, 조회 횟수도 남기지 않는다
- 작업 응답의 `lexiconUsed` = 참고한 표현 수. 번역 화면 아래에 "웹 학습 용어 N개 참고" 로 표시

## 6. API

AI 서버 (Next.js 가 같은 경로로 전달, `/api` 접두사):

| 메서드·경로 | 설명 |
|------|------|
| `GET /learn/sources` | 허용 사이트 목록 |
| `POST /learn/sources` `{domain, note?}` | 추가 (주소를 넣어도 도메인만 남김, `www.` 제거, IP·localhost 거부) |
| `DELETE /learn/sources/{id}` | 삭제 (이미 배운 표현은 남음) |
| `POST /learn` `{domain, seeds?, sourceLang, targetLang, maxPages?}` | 학습 작업 생성 → 202 `LearnJob` |
| `GET /learn/entries?sourceLang&targetLang&q&limit` | 배운 표현 + 통계 |
| `DELETE /learn/entries/{id}` | 잘못 배운 표현 삭제 |

형식은 `apps/web/src/shared/contracts.ts` (`LearnSource`, `LexiconEntry`, `LexiconList`, `LearnRequest`, `LearnResult`, `LearnJob`).

**운영자 확인** (`admin-guard.ts`): `LEARN_ADMIN_TOKEN` 을 설정하면 `x-admin-token` 헤더가 같아야 한다. 설정하지 않으면 개발 서버에서만 열리고 프로덕션(배포·데스크톱 앱)에서는 401. 로그인 기능이 생기면 운영자 계정 확인으로 바꾼다.

## 7. 한계·남은 일

- 표현 품질은 모델에 좌우된다. gemma4:e4b 는 스스로 확인하는 단계에서도 대부분 "맞음" 으로 판단해, 틀린 번역이 일부 남는다 (예: 抜手を切った). 운영자 화면에서 지울 수 있다. 클라우드 API 연동 후 더 큰 모델로 학습하면 나아질 것
- 용어집은 지금 AI 서버 데이터 폴더(SQLite)에 있다. 글로벌 DB 가 생기면 `lexicon.py` 만 바꾼다
- 자동 주기 학습(일정)은 없음. 운영자가 화면에서 실행
- 운영자 화면은 로그인이 없어 토큰으로만 보호
