"""배포 팩 만들기·설치 — 데스크톱 앱 배포 방식 A (설치 파일 + 모델 팩).

큰 파일(모델 9.6GB, Ollama 실행 파일 3.3GB)은 설치 파일 하나에 넣을 수 없으므로(2GB 제한)
"팩" 으로 나눠 배포한다. 팩 = 색인 파일 1개(<이름>.pack.json) + 조각 파일 여러 개(<이름>.pack.001, .002 …).
각 조각은 1900MiB 이하 → GitHub Releases(파일당 2GiB 미만)에 올릴 수 있다.

팩 내부 형식: 파일들을 색인 순서대로 이어 붙인 데이터를 조각으로 자른 것 (압축 없음 — 모델은 압축 효과가 거의 없음).
색인에 파일별·조각별 크기와 SHA-256 을 기록해 설치할 때 전부 검사한다.

사용 (apps/ai-server 에서):
  python -m app.packs build-model gemma4:e4b --out <폴더>                 # Ollama 모델 → 모델 팩 (모든 변형 포함)
  python -m app.packs build-dir <Ollama 설치 폴더> --name ollama-runtime --out <폴더> \
        --exclude "ollama app.exe" --exclude "unins*"                     # 폴더 → 런타임 팩
  python -m app.packs verify <폴더>/<이름>.pack.json                        # 조각이 다 있는지·크기 확인
  python -m app.packs install <폴더>/<이름>.pack.json --to <설치 폴더>       # 검사하며 설치
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

FORMAT = "pvt-pack/1"
DEFAULT_PART_BYTES = 1900 * 1024 * 1024  # 1900MiB < 2GiB
CHUNK = 8 * 1024 * 1024

Progress = Callable[[int, int], None]


class PackError(RuntimeError):
    """팩이 없거나 손상됨 — 메시지에 어떤 조각을 다시 받아야 하는지 적는다."""


# ------------------------------------------------------------------ 만들기
class _PartWriter:
    def __init__(self, out: Path, name: str, part_bytes: int):
        self.out, self.name, self.limit = out, name, part_bytes
        self.parts: list[dict] = []
        self._f = None
        self._h = None
        self._n = 0

    def _open(self):
        part = f"{self.name}.pack.{len(self.parts) + 1:03d}"
        self.parts.append({"name": part, "size": 0, "sha256": ""})
        self._f, self._h, self._n = (self.out / part).open("wb"), hashlib.sha256(), 0

    def _close_part(self):
        if self._f:
            self._f.close()
            self.parts[-1].update(size=self._n, sha256=self._h.hexdigest())
            self._f = None

    def write(self, data: bytes):
        view = memoryview(data)
        while view:
            if self._f is None or self._n >= self.limit:
                self._close_part()
                self._open()
            take = min(len(view), self.limit - self._n)
            self._f.write(view[:take])
            self._h.update(view[:take])
            self._n += take
            view = view[take:]

    def close(self) -> list[dict]:
        self._close_part()
        return self.parts


def build(name: str, kind: str, root: Path, rel_files: list[str], out: Path, *,
          meta: dict | None = None, part_bytes: int = DEFAULT_PART_BYTES, progress: Progress | None = None) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    total = sum((root / r).stat().st_size for r in rel_files)
    writer, files, done = _PartWriter(out, name, part_bytes), [], 0
    for rel in rel_files:
        h, size = hashlib.sha256(), 0
        with (root / rel).open("rb") as f:
            while chunk := f.read(CHUNK):
                writer.write(chunk)
                h.update(chunk)
                size += len(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        files.append({"path": PurePosixPath(*Path(rel).parts).as_posix(), "size": size, "sha256": h.hexdigest()})
    index = {
        "format": FORMAT,
        "name": name,
        "kind": kind,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "meta": meta or {},
        "totalSize": total,
        "files": files,
        "parts": writer.close(),
    }
    path = out / f"{name}.pack.json"
    path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


MANIFEST_LIST = "application/vnd.ollama.manifest.list.v2+json"
MANIFEST = "application/vnd.docker.distribution.manifest.v2+json"


def _blob(models_dir: Path, digest: str) -> Path:
    return models_dir / "blobs" / digest.replace(":", "-")


def model_files(models_dir: Path, model: str, runner: str = "llamacpp") -> tuple[list[str], dict]:
    """Ollama 모델 이름 → 팩에 넣을 파일 목록. 라이선스 파일도 blob 으로 함께 들어간다.

    Ollama 모델 폴더 구조 (0.40.x 기준, 2026-12-09 조사):
      manifests-v2/ollama.com/<ns>/<이름>/<태그>         실행기별 변형 목록 (최신 Ollama 가 먼저 읽음)
      manifests/registry.ollama.ai/<ns>/<이름>/<태그>    예전 형식 manifest (ggml 변형 + 변형 목록 blob)
      manifests/registry.ollama.ai/<ns>/<실행기>/<해시>   변형별 manifest (예: library/llamacpp/a3d2…)
      blobs/sha256-<해시>                                실제 파일 (모델, 이미지 인식 projector, 라이선스 …)
    예) gemma4:e4b = ggml 변형(9.6GB) + llamacpp 변형(8.6GB 모델 + 0.99GB projector).
    현재 Ollama 는 llamacpp 실행기를 쓰며, manifests-v2 가 없으면 ggml 변형으로 떨어져 이미지 인식이 빈 결과가 된다.

    runner: "llamacpp"(기본) = 현재 Ollama 가 쓰는 변형만 (gemma4:e4b 9.61GB, 이미지 인식 정상 확인)
            "all" = 모든 변형 (19.22GB — Ollama 가 다른 실행기로 바뀔 때 대비용)
    런타임 팩의 Ollama 버전과 짝을 맞춰 만든다 (Ollama 가 바뀌면 다시 시험).
    """
    repo, _, tag = model.partition(":")
    tag = tag or "latest"
    ns, _, mname = repo.rpartition("/")
    ns = ns or "library"
    legacy = Path("manifests", "registry.ollama.ai", ns, mname, tag)
    v2 = Path("manifests-v2", "ollama.com", ns, mname, tag)
    if not (models_dir / legacy).exists() and not (models_dir / v2).exists():
        raise PackError(f"모델 manifest 가 없습니다: {model} (ollama pull {model} 필요)")

    def read(rel: Path) -> dict:
        return json.loads((models_dir / rel).read_text(encoding="utf-8"))

    files: list[str] = []
    variants: list[dict] = []  # {runner, digest, manifest}

    def add_file(rel: Path):
        r = str(rel)
        if r not in files:
            if not (models_dir / rel).exists():
                raise PackError(f"파일이 없습니다: {rel} (ollama pull {model} 로 다시 받으세요)")
            files.append(r)

    def blob_rel(d: str) -> Path:
        return Path("blobs", d.replace(":", "-"))

    def collect_list(lst: dict):
        for sub in lst.get("manifests", []):
            if any(v["digest"] == sub["digest"] for v in variants):
                continue
            mpath = blob_rel(sub["digest"])
            hexd = sub["digest"].split(":", 1)[1]
            tagged = Path("manifests", "registry.ollama.ai", ns, str(sub.get("runner")), hexd)
            src = mpath if (models_dir / mpath).exists() else tagged
            variants.append({"runner": sub.get("runner"), "digest": sub["digest"], "manifest": read(src),
                             "files": [p for p in (mpath, tagged) if (models_dir / p).exists()]})

    legacy_top = read(legacy) if (models_dir / legacy).exists() else None
    if (models_dir / v2).exists():
        collect_list(read(v2))
    if legacy_top:
        for layer in legacy_top["layers"]:
            if layer["mediaType"] == MANIFEST_LIST:
                collect_list(json.loads(_blob(models_dir, layer["digest"]).read_text(encoding="utf-8")))

    chosen = [v for v in variants if runner == "all" or v["runner"] == runner]
    if not chosen:
        raise PackError(f"{model} 에 '{runner}' 실행기 변형이 없습니다. (있는 변형: {[v['runner'] for v in variants]})")

    if (models_dir / v2).exists():
        add_file(v2)
    if legacy_top and (runner == "all" or legacy_top.get("runner") == runner or not (models_dir / v2).exists()):
        add_file(legacy)
        add_file(blob_rel(legacy_top["config"]["digest"]))
        for layer in legacy_top["layers"]:
            add_file(blob_rel(layer["digest"]))  # 변형 목록·하위 manifest blob 포함
    for v in chosen:
        for p in v["files"]:
            add_file(p)
        add_file(blob_rel(v["manifest"]["config"]["digest"]))
        for layer in v["manifest"]["layers"]:
            add_file(blob_rel(layer["digest"]))
    return files, {"model": model, "runner": runner,
                   "variants": [{"runner": v["runner"], "digest": v["digest"]} for v in chosen]}


def dir_files(root: Path, exclude: list[str]) -> list[str]:
    out = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(p.name, pat) for pat in exclude):
            out.append(rel)
    return out


# ------------------------------------------------------------------ 확인·설치
def load_index(index_path: Path) -> dict:
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if index.get("format") != FORMAT:
        raise PackError(f"지원하지 않는 팩 형식: {index.get('format')}")
    return index


def verify(index_path: Path) -> dict:
    """조각이 모두 있고 크기가 맞는지 빠르게 확인 (내용 검사는 설치하면서 한다)."""
    index, folder = load_index(index_path), index_path.parent
    bad = []
    for part in index["parts"]:
        p = folder / part["name"]
        if not p.exists():
            bad.append(f"{part['name']} (없음)")
        elif p.stat().st_size != part["size"]:
            bad.append(f"{part['name']} (크기 다름: {p.stat().st_size} ≠ {part['size']})")
    if bad:
        raise PackError("다음 조각을 다시 받아 같은 폴더에 두세요: " + ", ".join(bad))
    return index


def _safe_rel(rel: str) -> PurePosixPath:
    p = PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or any(":" in part or part == "" for part in p.parts):
        raise PackError(f"허용되지 않는 경로가 팩에 있습니다: {rel}")
    return p


class _PartReader:
    """조각들을 하나의 흐름처럼 순서대로 읽으며, 조각이 끝날 때마다 SHA-256 을 확인한다."""

    def __init__(self, folder: Path, parts: list[dict]):
        self.folder, self.parts, self.i = folder, parts, -1
        self._f = None
        self._h = None
        self._left = 0
        self._next()

    def _finish_part(self):
        if self._f:
            self._f.close()
            part = self.parts[self.i]
            if self._h.hexdigest() != part["sha256"]:
                raise PackError(f"{part['name']} 이(가) 손상되었습니다. 이 조각을 다시 받으세요.")
            self._f = None

    def _next(self):
        self._finish_part()
        self.i += 1
        if self.i < len(self.parts):
            part = self.parts[self.i]
            self._f, self._h, self._left = (self.folder / part["name"]).open("rb"), hashlib.sha256(), part["size"]

    def read(self, n: int) -> bytes:
        while self._f and self._left == 0:
            self._next()
        if not self._f:
            return b""
        data = self._f.read(min(n, self._left))
        if not data:
            raise PackError(f"{self.parts[self.i]['name']} 이(가) 중간에 끊겼습니다. 이 조각을 다시 받으세요.")
        self._h.update(data)
        self._left -= len(data)
        return data

    def close(self):
        while self._f and self._left == 0:
            self._next()
        if self._f:
            raise PackError("팩 데이터가 색인보다 깁니다 (조각 손상).")


def install(index_path: Path, to: Path, progress: Progress | None = None) -> dict:
    index = verify(index_path)
    to.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(to).free
    if free < index["totalSize"]:
        raise PackError(f"디스크 공간이 부족합니다: 필요 {index['totalSize'] / 1e9:.1f}GB, 남은 공간 {free / 1e9:.1f}GB")

    reader, done = _PartReader(index_path.parent, index["parts"]), 0
    for entry in index["files"]:
        dest = to / Path(*_safe_rel(entry["path"]).parts)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".partial")
        h, left = hashlib.sha256(), entry["size"]
        try:
            with tmp.open("wb") as f:
                while left:
                    data = reader.read(min(CHUNK, left))
                    if not data:
                        raise PackError("팩 데이터가 색인보다 짧습니다 (조각 손상).")
                    f.write(data)
                    h.update(data)
                    left -= len(data)
                    done += len(data)
                    if progress:
                        progress(done, index["totalSize"])
            if h.hexdigest() != entry["sha256"]:
                raise PackError(f"{entry['path']} 검사 실패 (조각 손상). 팩을 다시 받으세요.")
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
    reader.close()
    marker = {"name": index["name"], "kind": index["kind"], "meta": index["meta"],
              "packCreatedAt": index["createdAt"], "installedAt": datetime.now(timezone.utc).isoformat()}
    (to / f".installed-{index['name']}.json").write_text(json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")
    return index


# ------------------------------------------------------------------ 명령줄
def _printer(label: str) -> Progress:
    state = {"pct": -1, "t0": time.monotonic()}

    def show(done: int, total: int):
        pct = int(done * 100 / total) if total else 100
        if pct != state["pct"] and (pct % 5 == 0 or pct == 100):
            state["pct"] = pct
            print(f"  {label} {pct:3d}%  {done / 1e9:6.2f}/{total / 1e9:.2f}GB  {time.monotonic() - state['t0']:5.1f}s", flush=True)
    return show


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.packs", description="배포 팩 만들기·설치")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b1 = sub.add_parser("build-model", help="Ollama 모델 → 모델 팩")
    b1.add_argument("model")
    b1.add_argument("--models-dir", type=Path, default=Path(os.getenv("OLLAMA_MODELS", Path.home() / ".ollama" / "models")))
    b1.add_argument("--name")
    b1.add_argument("--runner", default="llamacpp", help="llamacpp(기본: 현재 Ollama 실행기 변형만) 또는 all(모든 변형)")
    b2 = sub.add_parser("build-dir", help="폴더 → 팩 (예: Ollama 런타임)")
    b2.add_argument("root", type=Path)
    b2.add_argument("--name", required=True)
    b2.add_argument("--exclude", action="append", default=[])
    for b in (b1, b2):
        b.add_argument("--out", type=Path, required=True)
        b.add_argument("--part-mb", type=int, default=DEFAULT_PART_BYTES // (1024 * 1024))
    v = sub.add_parser("verify", help="조각이 모두 있는지 확인")
    v.add_argument("index", type=Path)
    i = sub.add_parser("install", help="검사하며 설치")
    i.add_argument("index", type=Path)
    i.add_argument("--to", type=Path, required=True)
    i.add_argument("--json", action="store_true", help="진행 상황을 한 줄씩 JSON 으로 출력 (데스크톱 앱이 읽음)")
    a = ap.parse_args(argv)

    if getattr(a, "json", False):  # 기계가 읽는 출력: {"type": "progress"|"done"|"error", ...}
        def emit(obj: dict):
            print(json.dumps(obj, ensure_ascii=False), flush=True)
        last = {"t": 0.0}

        def jprog(done: int, total: int):
            now = time.monotonic()
            if now - last["t"] >= 0.25 or done == total:
                last["t"] = now
                emit({"type": "progress", "done": done, "total": total})
        try:
            idx = install(a.index, a.to, progress=jprog)
            emit({"type": "done", "name": idx["name"], "files": len(idx["files"]), "total": idx["totalSize"]})
            return 0
        except (PackError, OSError) as exc:
            emit({"type": "error", "message": str(exc)})
            return 1

    try:
        if a.cmd == "build-model":
            files, meta = model_files(a.models_dir, a.model, a.runner)
            name = a.name or a.model.replace(":", "-").replace("/", "-")
            path = build(name, "model", a.models_dir, files, a.out, meta=meta,
                         part_bytes=a.part_mb * 1024 * 1024, progress=_printer("팩 만들기"))
        elif a.cmd == "build-dir":
            files = dir_files(a.root, a.exclude)
            path = build(a.name, "dir", a.root, files, a.out, meta={"files": len(files)},
                         part_bytes=a.part_mb * 1024 * 1024, progress=_printer("팩 만들기"))
        elif a.cmd == "verify":
            idx = verify(a.index)
            print(f"정상: {idx['name']} 조각 {len(idx['parts'])}개, {idx['totalSize'] / 1e9:.2f}GB")
            return 0
        else:
            idx = install(a.index, a.to, progress=_printer("설치"))
            print(f"설치 완료: {idx['name']} → {a.to} (파일 {len(idx['files'])}개)")
            return 0
        idx = load_index(path)
        print(f"완료: {path} — 조각 {len(idx['parts'])}개, 파일 {len(idx['files'])}개, {idx['totalSize'] / 1e9:.2f}GB")
        for p in idx["parts"]:
            print(f"  {p['name']}  {p['size'] / 1024 / 1024:8.1f}MiB")
        return 0
    except PackError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
