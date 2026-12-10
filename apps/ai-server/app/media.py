"""ffmpeg 도구 모음 — 음성 추출, 무음 구간으로 말 구간 찾기, 자막 입히기.

ffmpeg 실행 파일은 imageio-ffmpeg 패키지에 포함된 것을 사용한다 (시스템 설치 불필요).
subprocess 에 인자 목록을 넘기므로 경로에 & 같은 특수문자가 있어도 안전하다.
"""
import re
import shutil
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg

from .config import settings

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


class MediaError(RuntimeError):
    pass


def _run(args: list[str], cwd: Path | None = None, check: bool = True) -> str:
    p = subprocess.run(
        [FFMPEG, "-hide_banner", "-nostdin", *args],
        cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if check and p.returncode != 0:
        raise MediaError(f"ffmpeg 실패: {p.stderr.strip()[-600:]}")
    return p.stderr


def probe(path: Path) -> dict:
    """영상/음성 스트림 존재 여부와 길이."""
    err = _run(["-i", str(path)], check=False)
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", err)
    duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None
    video_lines = [l for l in err.splitlines() if "Video:" in l and "attached pic" not in l]
    return {"duration": duration, "has_video": bool(video_lines), "has_audio": "Audio:" in err}


def extract_audio(src: Path, dst: Path):
    """음성 인식용 16kHz 모노 WAV 추출."""
    _run(["-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)])


def wav_duration(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def speech_chunks(wav: Path) -> list[tuple[float, float]]:
    """무음 구간을 기준으로 말하는 구간(=자막 한 줄 후보)을 찾고, 너무 길면 나눈다."""
    duration = wav_duration(wav)
    err = _run(["-i", str(wav), "-af", "silencedetect=noise=-35dB:d=0.35", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]

    speech, cur = [], 0.0
    for i, s in enumerate(starts):
        s = max(0.0, s)
        if s - cur > 0.25:
            speech.append((cur, s))
        cur = ends[i] if i < len(ends) else duration
    if duration - cur > 0.25:
        speech.append((cur, duration))

    # 1초 미만 조각은 앞 조각과 합침 (단, 최대 길이 이내)
    max_len = settings.max_audio_chunk_sec
    merged: list[list[float]] = []
    for s, e in speech:
        if merged and (e - s < 1.0 or merged[-1][1] - merged[-1][0] < 1.0) and e - merged[-1][0] <= max_len:
            merged[-1][1] = e
        else:
            merged.append([s, e])

    # 최대 길이를 넘는 조각은 균등 분할, 앞뒤로 약간 여유
    chunks = []
    for s, e in merged:
        n = max(1, int((e - s) // max_len) + (1 if (e - s) % max_len else 0))
        step = (e - s) / n
        for k in range(n):
            a, b = s + k * step, s + (k + 1) * step
            chunks.append((max(0.0, a - 0.15), min(duration, b + 0.15)))
    return chunks


def slice_wav(src: Path, dst: Path, start: float, end: float):
    with wave.open(str(src)) as r:
        rate = r.getframerate()
        r.setpos(int(start * rate))
        frames = r.readframes(int((end - start) * rate))
        params = r.getparams()
    with wave.open(str(dst), "wb") as w:
        w.setparams(params)
        w.writeframes(frames)


def _srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def write_srt(path: Path, items: list[tuple[float, float, str]]):
    lines = []
    for i, (s, e, text) in enumerate(items, 1):
        lines += [str(i), f"{_srt_time(s)} --> {_srt_time(e)}", text.strip(), ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def extract_frames(src: Path, dst_dir: Path, interval: float) -> list[tuple[float, Path]]:
    """영상에서 interval 초마다 프레임을 뽑아 (시각, 파일) 목록으로 돌려준다."""
    if interval <= 0:
        raise MediaError("프레임 간격이 올바르지 않습니다.")
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True)
    _run([
        "-y", "-i", str(src),
        "-vf", f"fps=1/{interval},scale='min(1280,iw)':-2",
        "-q:v", "4", str(dst_dir / "frame_%06d.jpg"),
    ])
    frames = sorted(dst_dir.glob("frame_*.jpg"))
    return [(round(i * interval, 3), path) for i, path in enumerate(frames)]


def burn_subtitles(
    job_dir: Path,
    src_name: str,
    srt_name: str,
    out_name: str,
    font_file: Path,
    font_family: str,
    align: int = 2,
    extra: list[tuple[str, int]] | None = None,
):
    """영상에 자막을 입혀 MP4 로 저장. 필터 경로 이스케이프 문제를 피하려고 작업 폴더에서 상대 경로로 실행.

    align 2 는 아래, 8 은 위. extra 로 자막을 한 장 더 얹을 수 있다 (음성은 아래, 내부 텍스트는 위).
    """
    fonts = job_dir / "fonts"
    fonts.mkdir(exist_ok=True)
    if not (fonts / font_file.name).exists():
        shutil.copy(font_file, fonts / font_file.name)

    def style(alignment: int) -> str:
        return (
            f"FontName={font_family},FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            f"BorderStyle=1,Outline=2,Shadow=0,Alignment={alignment},MarginV=24"
        )

    layers = [(srt_name, align), *(extra or [])]
    filters = ["scale=trunc(iw/2)*2:trunc(ih/2)*2"]
    filters += [f"subtitles={name}:fontsdir=fonts:force_style='{style(alignment)}'" for name, alignment in layers]
    vf = ",".join(filters)
    _run(
        ["-y", "-i", src_name, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_name],
        cwd=job_dir,
    )
    shutil.rmtree(fonts, ignore_errors=True)
