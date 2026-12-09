import type { Language } from "@/shared/contracts";

/** 지원 언어 목록 (MVP). 실제 번역 엔진 연동 후 엔진이 지원하는 목록으로 맞춘다. */
export const LANGUAGES: Language[] = [
  { code: "auto", name: "자동 감지" },
  { code: "ko", name: "한국어" },
  { code: "en", name: "영어" },
  { code: "ja", name: "일본어" },
  { code: "zh", name: "중국어" },
  { code: "es", name: "스페인어" },
  { code: "fr", name: "프랑스어" },
  { code: "de", name: "독일어" },
  { code: "vi", name: "베트남어" },
  { code: "th", name: "태국어" },
];
