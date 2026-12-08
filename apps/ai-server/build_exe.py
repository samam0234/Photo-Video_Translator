"""ai-server.exe 만들기 (PyInstaller, 폴더 형태). 결과: apps/ai-server/build/dist/ai-server/

사용 (루트에서): npm run desktop:build-ai   또는   apps/ai-server/.venv/Scripts/python apps/ai-server/build_exe.py
"""
from pathlib import Path

import PyInstaller.__main__

HERE = Path(__file__).resolve().parent
PyInstaller.__main__.run([
    str(HERE / "run_server.py"),
    "--name", "ai-server",
    "--onedir",
    "--noconfirm",
    "--clean",
    "--console",  # 표준 출력으로 진행 상황을 전달 (Electron 이 창을 숨겨서 실행)
    "--paths", str(HERE),
    "--collect-submodules", "uvicorn",   # uvicorn 은 실행 중 하위 모듈을 동적으로 불러옴
    "--collect-data", "imageio_ffmpeg",  # 내장 ffmpeg 실행 파일
    "--distpath", str(HERE / "build" / "dist"),
    "--workpath", str(HERE / "build" / "work"),
    "--specpath", str(HERE / "build"),
])
