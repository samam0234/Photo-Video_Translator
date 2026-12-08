"""온라인 모드용 클라우드 AI API 클라이언트 — **작업 보류** (사용자 지시 전 구현하지 않음).

지금은 연결된 클라우드 API 가 없으므로 항상 CloudUnavailable 을 던진다.
→ engine.py 가 이를 받아 로컬 gemma4:e4b 로 자동 전환하므로, 온라인 모드 작업도 끝까지 완료된다.

구현 시 규칙 (필수·예외 없음):
- 클라우드 호출에는 시간 제한(CLOUD_TIMEOUT_SEC)을 둔다. (무제한 규칙은 로컬 LLM 전용)
- 연결 실패·시간 초과·5xx·429(사용량 초과)·인증 실패·응답 해석 실패 → CloudUnavailable 을 던진다.
  그러면 작업은 실패하지 않고 로컬 LLM 으로 전환되어 계속 진행된다.
- API 키는 이 서버의 환경변수에서만 읽는다. 브라우저·Next.js 클라이언트 코드로 보내지 않는다.
"""
from .config import settings


class CloudUnavailable(Exception):
    """클라우드 API 를 지금 쓸 수 없음 → 로컬 LLM 으로 전환할 이유."""


class CloudClient:
    @property
    def configured(self) -> bool:
        return False  # 작업 보류: 연결된 클라우드 API 없음

    @property
    def tag(self) -> str:
        return f"cloud:{settings.cloud_provider or 'none'}"

    async def chat_json(self, prompt: str, *, media: list[bytes] | None = None) -> dict:
        if not self.configured:
            raise CloudUnavailable("온라인 API 가 연결되어 있지 않습니다 (온라인 모드 작업 보류)")
        raise CloudUnavailable("온라인 API 미구현")

    def status(self) -> dict:
        return {"configured": self.configured, "provider": settings.cloud_provider or None}


cloud = CloudClient()
