"""AI 엔진 선택 — 모든 인식·번역 호출은 여기를 거친다.

- 로컬 모드  : 로컬 LLM(Ollama gemma4:e4b)만 사용. 클라우드는 절대 호출하지 않는다.
- 온라인 모드: 클라우드 API 를 먼저 쓰고, API 가 끊기거나 실패하면 **로컬 LLM 으로 자동 전환**한다.
  한 번 전환된 작업은 끝날 때까지 로컬로 처리한다 (결과 일관성, 끊긴 API 를 반복 호출하지 않음).
  전환 사실은 작업의 fallback 항목으로 화면에 표시된다.

로컬 LLM 쪽 규칙(시간 제한 없음, 끊기면 무한 재시도)은 ollama_client.py 가 그대로 지킨다.
"""
import logging

from .cloud_client import CloudUnavailable, cloud
from .config import settings
from .jobs import Job
from .ollama_client import ollama

log = logging.getLogger("ai-server.engine")

LOCAL_TAG = f"ollama:{settings.local_model}"


async def chat_json(job: Job, prompt: str, *, media: list[bytes] | None = None, system: str | None = None, role: str) -> dict:
    """role: "recognizer"(글자·음성 인식) | "translator"(번역) — 결과에 어느 엔진이 처리했는지 기록한다.

    번역 호출에는 웹에서 배운 용어집(job.lexicon_hint)을 지시 끝에 덧붙인다.
    """
    if role == "translator" and job.lexicon_hint:
        system = f"{system}\n\n{job.lexicon_hint}" if system else job.lexicon_hint
    if job.mode == "online" and job.fallback is None:
        try:
            data = await cloud.chat_json(system + "\n\n" + prompt if system else prompt, media=media)
            job.engines[role] = cloud.tag
            return data
        except CloudUnavailable as exc:
            log.warning("job %s: 온라인 API 사용 불가(%s) → 로컬 %s 로 전환", job.id, exc, settings.local_model)
            job.switch_to_local(str(exc))
            job.stage_label = job.stage_label.replace("온라인 API", label(job))  # 진행 표시도 로컬로 바꿈

    data = await ollama.chat_json(
        prompt,
        media=media,
        system=system,
        on_token=job.add_token,
        on_notice=job.set_notice,
        speed=job.infer_speed,
    )
    job.engines[role] = LOCAL_TAG
    return data


def label(job: Job) -> str:
    """진행 단계 표시용 엔진 이름."""
    if job.mode == "online" and job.fallback is None:
        return "온라인 API"
    return settings.local_model if job.mode == "local" else f"{settings.local_model} · 로컬 전환됨"
