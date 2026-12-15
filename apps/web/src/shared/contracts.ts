/**
 * API 계약(Contract) — 프론트엔드와 백엔드가 주고받는 데이터 모양의 단일 정의.
 *
 * 백엔드를 Nest.js / Spring Boot 로 분리하더라도 이 계약(요청/응답 형식)은 그대로 유지한다.
 * 분리된 메인 백엔드는 이 파일과 동일한 JSON 형식을 반환해야 한다.
 * (상세: Docs/Architecture/backend-split-policy.md)
 */

/** 동작 모드: local = 오프라인/제한 기능, online = 인터넷 + 로그인 필요 */
export type AppMode = "local" | "online";

/** 처리할 미디어 종류 */
export type MediaKind = "image" | "video";

/** 영상에서 번역할 대상. audio = 음성, onscreen = 화면 속 글자(내부 텍스트) */
export type VideoTarget = "audio" | "onscreen";

/** 요청 시 모드를 서버에 알려주는 HTTP 헤더 이름 */
export const MODE_HEADER = "x-app-mode";

export interface Language {
  code: string; // ISO 639-1 (예: ko, en, ja) 또는 "auto"
  name: string;
}

/** 영상 STT 결과의 구간(자막 한 줄) */
export interface Segment {
  start: number; // 초
  end: number; // 초
  original: string;
  translated: string;
  track?: VideoTarget; // 음성 / 내부 텍스트. 예전 작업에는 없을 수 있다
}

export interface TranslateResult {
  id: string;
  kind: MediaKind;
  fileName: string;
  sourceLang: string; // 감지되었거나 사용자가 지정한 원문 언어
  targetLang: string;
  originalText: string;
  translatedText: string;
  segments?: Segment[]; // 영상일 때만
  provider: { recognizer: string; translator: string };
  mock: boolean; // true 이면 실제 AI 가 아닌 가짜(Mock) 결과
  createdAt: string; // ISO 8601
}

export interface HealthInfo {
  status: "ok";
  backend: "internal" | "external"; // internal = Next.js 내부 처리, external = 분리된 메인 백엔드로 전달
  version: string;
  time: string;
  ai: {
    reachable: boolean; // FastAPI AI 서버 응답 여부
    model?: string; // 로컬 모델 이름 (gemma4:e4b)
    ollamaReachable?: boolean;
    modelAvailable?: boolean;
    queue?: number; // 대기 + 실행 중 작업 수
  };
}

/* ------------------------------------------------------------------ 작업(Job) */
/**
 * 번역은 작업 방식으로 처리한다: 생성 → 상태 조회(반복) → 결과 파일 다운로드.
 * 로컬 LLM 은 시간 제한 없이 끝날 때까지 실행되므로, 요청 하나로 기다리지 않는다.
 * FastAPI AI 서버(apps/ai-server/app/jobs.py)의 Job.to_dict() 와 같은 형식.
 */
export type JobStatus = "queued" | "running" | "done" | "failed";

export interface JobFile {
  name: string; // 다운로드 경로에 쓰는 파일 이름
  label: string; // 화면 표시용 (예: "번역 이미지 (PNG)")
  mime: string;
  size: number; // bytes
}

export interface JobFallback {
  from: "online";
  to: "local";
  reason: string;
  at: string; // ISO
}

export interface Job {
  id: string;
  kind: MediaKind;
  fileName: string;
  sourceLang: string;
  targetLang: string;
  targets: VideoTarget[]; // 영상에서 선택한 번역 대상. 사진은 빈 배열
  status: JobStatus;
  stage: string; // queued | prepare | ocr | extract | stt | translate | render | subtitle | done | failed
  stageLabel: string; // 화면 표시용 단계 이름
  progress: { current: number; total: number } | null; // 예: 음성 조각 3/12
  tokens: number; // 모델이 생성한 토큰 수 (멈추지 않고 일하는 중인지 확인용)
  notice: string | null; // 진행 중 안내 (예: Ollama 재연결 대기 — 작업은 실패하지 않고 계속 재시도)
  mode: AppMode; // 요청한 모드
  inferSpeed: 1 | 1.5; // 1.5면 같은 모델로 프롬프트를 1.5배 큰 묶음으로 처리
  fallback: JobFallback | null; // 온라인 API 가 끊겨 로컬 LLM 으로 전환된 기록 (전환 후 끝까지 로컬로 처리)
  queuePosition: number | null; // 대기 순번 (대기 중일 때만)
  createdAt: string;
  startedAt: string | null;
  finishedAt: string | null;
  elapsedSec: number;
  result: TranslateResult | null;
  files: JobFile[];
  error: string | null;
  lexiconUsed?: number; // 번역에 참고한 웹 학습 용어 수 (사용자 문장은 용어집에 저장하지 않음)
}

/* ------------------------------------------------------------------ 웹 언어 학습 (운영자용) */
/**
 * 운영자가 허용한 사이트에서만 실제로 쓰이는 표현을 배워 용어집(번역 메모리)에 쌓는다.
 * 번역할 때 문장에 나오는 표현만 참고로 넣는다. 사용자가 올린 사진·영상·기록은 학습에 쓰지 않는다.
 * AI 서버(apps/ai-server/app/lexicon.py, learning.py)와 같은 형식.
 */
export interface LearnSource {
  id: number;
  domain: string; // 예: ja.wikipedia.org — 하위 도메인 포함
  note: string;
  createdAt: string;
}

export type LexiconKind = "idiom" | "slang" | "phrase" | "term" | "name";

export interface LexiconEntry {
  id: number;
  sourceLang: string;
  targetLang: string;
  term: string; // 원문 표현 (페이지에 실제로 있던 그대로)
  translation: string;
  kind: LexiconKind;
  note: string;
  example: string; // 페이지에서 가져온 짧은 예문 (120자 이하)
  url: string; // 출처
  domain: string;
  seen: number; // 여러 페이지에서 본 횟수
  createdAt: string;
  updatedAt: string;
}

export interface LexiconList {
  total: number;
  items: LexiconEntry[];
  stats: {
    entries: number;
    sources: number;
    pairs: { sourceLang: string; targetLang: string; count: number }[];
  };
}

export interface LearnRequest {
  domain: string; // 허용 목록에 있는 도메인
  seeds?: string[]; // 시작 주소 (없으면 도메인 첫 페이지)
  sourceLang: string; // 배울 언어 (auto 불가)
  targetLang: string; // 번역 언어
  maxPages?: number; // 1~30, 기본 5
}

export interface LearnPageLog {
  url: string;
  title?: string;
  status: "learned" | "skipped";
  reason?: string;
  learned: number;
  found?: number;
}

export interface LearnResult {
  kind: "learn";
  domain: string;
  sourceLang: string;
  targetLang: string;
  pagesVisited: number;
  learned: number; // 새로 배운 표현 수
  pages: LearnPageLog[];
  samples: Omit<LexiconEntry, "id" | "sourceLang" | "targetLang" | "url" | "domain" | "seen" | "createdAt" | "updatedAt">[];
}

/** 학습 작업. 번역 작업과 같은 대기열·조회 경로(/api/jobs/{id})를 쓴다 */
export type LearnJob = Omit<Job, "kind" | "result"> & { kind: "learn"; result: LearnResult | null };

/** 이 컴퓨터의 드라이브. path 는 그 드라이브 최상위 (예: D:\\) */
export interface LocalDrive {
  id: string;
  label: string;
  path: string;
}

/** 로컬 모드에서 기록을 쓸 폴더. 드라이브 최상위도 포함한다. */
export interface LocalFolder {
  path: string;
  label: string;
}

export type ErrorCode =
  | "BAD_REQUEST"
  | "UNSUPPORTED_MEDIA"
  | "FILE_TOO_LARGE"
  | "UNAUTHORIZED"
  | "NOT_IMPLEMENTED"
  | "UPSTREAM_ERROR"
  | "INTERNAL";

export interface ApiSuccess<T> {
  ok: true;
  data: T;
}

export interface ApiFailure {
  ok: false;
  error: { code: ErrorCode; message: string };
}

/** 모든 API 응답은 이 봉투(Envelope) 형식을 따른다 */
export type ApiResponse<T> = ApiSuccess<T> | ApiFailure;
