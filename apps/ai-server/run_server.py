"""AI 서버 실행 파일 진입점 — PyInstaller 로 ai-server.exe 를 만들 때 사용한다 (데스크톱 앱 내장용).

  ai-server.exe                     서버 실행 (AI_HOST, AI_PORT 환경변수, 기본 127.0.0.1:8000)
  ai-server.exe packs <명령> ...     팩 도구 (build-model / build-dir / verify / install) — app/packs.py

개발 중에는 그대로 `npm run ai` (uvicorn) 를 쓴다. 이 파일은 실행 파일화 전용이다.
"""
import os
import sys


def main() -> int:
    # Electron 이 표준 출력을 UTF-8 로 읽는다 (한글 진행 메시지)
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    if len(sys.argv) > 1 and sys.argv[1] == "packs":
        from app.packs import main as packs_main
        return packs_main(sys.argv[2:])

    import uvicorn
    from app.main import app

    uvicorn.run(app, host=os.getenv("AI_HOST", "127.0.0.1"), port=int(os.getenv("AI_PORT", "8000")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
