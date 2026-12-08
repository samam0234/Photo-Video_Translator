"""AI 서버 설정. 모두 환경변수로 바꿀 수 있다 (.env.example 참고)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    # Ollama 주소와 로컬 모델 이름
    ollama_url: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    local_model: str = os.getenv("LOCAL_MODEL", "gemma4:e4b")
    # 내장 Ollama (데스크톱 앱용). 설정하면 AI 서버가 이 ollama.exe 를 직접 실행·감시한다.
    ollama_bin: Path | None = Path(os.environ["OLLAMA_BIN"]) if os.getenv("OLLAMA_BIN") else None
    # 내장 모델 폴더 (비우면 Ollama 기본 위치: %USERPROFILE%\.ollama\models)
    ollama_models_dir: Path | None = Path(os.environ["OLLAMA_MODELS_DIR"]) if os.getenv("OLLAMA_MODELS_DIR") else None
    # 온라인 모드 클라우드 API 이름 (작업 보류 — 아직 사용 안 함)
    cloud_provider: str = os.getenv("CLOUD_PROVIDER", "")
    # 작업 파일(업로드 원본, 결과물) 저장 위치
    data_dir: Path = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
    # 업로드 최대 크기(MB)
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "200"))
    # 음성 인식 한 조각의 최대 길이(초). 모델 오디오 입력 한도를 넘지 않도록 자른다.
    max_audio_chunk_sec: float = float(os.getenv("MAX_AUDIO_CHUNK_SEC", "20"))
    # Windows 폰트 폴더 (번역 이미지·자막 그리기용)
    fonts_dir: Path = Path(os.getenv("FONTS_DIR", "C:/Windows/Fonts"))


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
