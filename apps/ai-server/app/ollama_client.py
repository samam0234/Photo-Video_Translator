"""Ollama 로컬 LLM 클라이언트.

필수·예외 없음: 로컬 LLM 호출에는 시간 제한을 두지 않는다 (timeout=None).
작업이 끝날 때까지 기다리며, 모델은 메모리에서 내리지 않는다 (keep_alive=-1).
Ollama 가 꺼지거나 연결이 끊겨도 작업을 실패시키지 않고 다시 연결될 때까지 재시도한다.
응답은 스트리밍으로 받아 생성된 토큰 수를 실시간으로 알려준다(살아 있음을 확인하는 용도).
"""
import asyncio
import base64
import json
import logging
import re
from typing import Callable

import httpx

from .config import settings

log = logging.getLogger("ai-server.ollama")

# 기본 프롬프트 묶음. 1.5배 모드는 이 크기의 1.5배(768)로 이미지·음성 입력을 처리한다.
# 모델 가중치나 양자화는 바꾸지 않는다.
NORMAL_BATCH = 512
FAST_SPEED = 1.5


def inference_options(speed: float) -> dict:
    """같은 모델의 추론 옵션. 1.5배면 프롬프트 묶음만 768로 키운다."""
    options: dict = {"temperature": 0}
    if speed == FAST_SPEED:
        options["num_batch"] = int(NORMAL_BATCH * FAST_SPEED)
    return options


class OllamaError(RuntimeError):
    """다시 시도해도 해결되지 않는 오류 (모델 없음, 잘못된 요청, 응답 해석 불가 등) → 작업 실패."""


class _Retryable(Exception):
    """Ollama 연결 끊김·서버 오류 → 작업을 멈추지 않고 재시도."""


def _parse_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    raise OllamaError(f"모델 응답을 JSON 으로 해석할 수 없습니다: {text[:300]}")


class OllamaClient:
    def __init__(self, base_url: str, model: str):
        self.base_url = base_url
        self.model = model

    async def chat_json(
        self,
        prompt: str,
        *,
        media: list[bytes] | None = None,
        system: str | None = None,
        on_token: Callable[[], None] | None = None,
        on_notice: Callable[[str | None], None] | None = None,
        speed: float = 1.0,
    ) -> dict:
        """프롬프트(+이미지/음성)를 보내고 JSON 응답을 받는다. 시간 제한 없음, 연결 끊김 시 무한 재시도."""
        message: dict = {"role": "user", "content": prompt}
        if media:
            # Ollama 는 이미지·음성 모두 images 필드(base64)로 받는다 (gemma4 는 audio 지원)
            message["images"] = [base64.b64encode(m).decode() for m in media]
        messages = [{"role": "system", "content": system}] if system else []
        messages.append(message)
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "think": False,
            "format": "json",
            "keep_alive": -1,  # 모델을 메모리에 계속 유지
            "options": inference_options(speed),
        }
        attempt = 0
        while True:
            try:
                text = await self._stream(payload, on_token)
                if on_notice:
                    on_notice(None)
                return _parse_json(text)
            except _Retryable as exc:
                # Ollama 가 꺼졌거나 재시작 중 → 작업을 실패시키지 않고 다시 연결될 때까지 무한 재시도
                attempt += 1
                wait = min(30, 2 * attempt)
                log.warning("Ollama 연결 끊김(%s) — %d초 후 재시도 (%d회째)", exc, wait, attempt)
                if on_notice:
                    on_notice(f"Ollama 연결 대기 중 — {wait}초 후 재시도 ({attempt}회째). Ollama 를 실행해 두면 이어서 진행합니다.")
                await asyncio.sleep(wait)

    async def _stream(self, payload: dict, on_token: Callable[[], None] | None) -> str:
        parts: list[str] = []
        try:
            # timeout=None : 연결·읽기·쓰기 모두 무제한 (필수·예외 없음)
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as res:
                    if res.status_code >= 500:
                        raise _Retryable(f"HTTP {res.status_code}")
                    if res.status_code != 200:
                        body = (await res.aread()).decode(errors="replace")
                        raise OllamaError(f"Ollama 오류 {res.status_code}: {body[:300]}")
                    async for line in res.aiter_lines():
                        if not line:
                            continue
                        data = json.loads(line)
                        if "error" in data:
                            raise OllamaError(f"Ollama 오류: {data['error']}")
                        parts.append(data.get("message", {}).get("content", ""))
                        if on_token:
                            on_token()
                        if data.get("done"):
                            break
        except httpx.TransportError as exc:  # 연결 실패·연결 끊김 (시간 초과는 설정상 발생하지 않음)
            raise _Retryable(exc.__class__.__name__) from exc
        return "".join(parts)

    async def status(self) -> dict:
        """Ollama 연결 여부와 모델 설치 여부 (상태 확인용이므로 짧은 제한 시간 사용)."""
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                res = await client.get(f"{self.base_url}/api/tags")
                names = [m.get("name") for m in res.json().get("models", [])]
                return {"reachable": True, "modelAvailable": self.model in names}
        except Exception:
            return {"reachable": False, "modelAvailable": False}


ollama = OllamaClient(settings.ollama_url, settings.local_model)
