/**
 * 로컬 모드 기록 저장 위치.
 * 브라우저 폴더 창은 드라이브 최상위(D:\)를 이름이 없는 폴더로 보거나 거절한다.
 * 이 컴퓨터에서 돌아가는 Next.js 가 드라이브 글자를 확인하고 그 경로에 파일을 쓴다.
 */
import { execFile } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { Readable } from "node:stream";
import type { ReadableStream as NodeWebStream } from "node:stream/web";
import { pipeline } from "node:stream/promises";
import { promisify } from "node:util";

import type { LocalDrive, LocalFolder } from "@/shared/contracts";
import { ApiError } from "@/server/http/response";

const execFileAsync = promisify(execFile);
const MARK_NAME = /^\.pvt-mark-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const RECORD_NAME = /^[0-9a-f]{32}\.pvx$/;
const BLOCKED = [
  /^[a-z]:\\windows(?:\\|$)/i,
  /^[a-z]:\\program files(?:\\|$)/i,
  /^[a-z]:\\program files \(x86\)(?:\\|$)/i,
];

function normalizeDir(raw: string): string {
  let text = raw.trim().replace(/\//g, "\\");
  if (/^[A-Za-z]:$/.test(text)) text += "\\";
  if (text.includes("..")) throw new ApiError(400, "BAD_REQUEST", "상위 폴더로 올라가는 경로는 쓸 수 없습니다.");
  if (!/^[A-Za-z]:\\/.test(text)) {
    throw new ApiError(400, "BAD_REQUEST", "드라이브 경로여야 합니다. 예: D:\\");
  }
  const resolved = path.win32.resolve(text);
  if (BLOCKED.some((pattern) => pattern.test(resolved))) {
    throw new ApiError(400, "BAD_REQUEST", "시스템 폴더는 저장 위치로 쓸 수 없습니다.");
  }
  return resolved;
}

function recordName(raw: string): string {
  const name = path.win32.basename(raw);
  if (!RECORD_NAME.test(name)) throw new ApiError(400, "BAD_REQUEST", "저장 파일 이름이 올바르지 않습니다.");
  return name;
}

function targetFile(dir: string, name: string): string {
  const folder = path.win32.resolve(normalizeDir(dir));
  const target = path.win32.resolve(folder, recordName(name));
  if (path.win32.dirname(target).toLowerCase() !== folder.toLowerCase()) {
    throw new ApiError(400, "BAD_REQUEST", "저장 경로가 지정한 폴더 밖입니다.");
  }
  return target;
}

async function windowsDrives(): Promise<LocalDrive[]> {
  try {
    const { stdout } = await execFileAsync("fsutil", ["fsinfo", "drives"], { timeout: 4000, windowsHide: true });
    const letters = [...stdout.matchAll(/([A-Za-z]):\\/g)].map((match) => match[1].toUpperCase());
    const unique = [...new Set(letters)];
    if (unique.length > 0) {
      return unique.map((letter) => ({ id: letter, label: `${letter}:`, path: `${letter}:\\` }));
    }
  } catch {
    // fsutil 이 없으면 아래 글자 검사로 넘긴다.
  }
  const found: LocalDrive[] = [];
  for (let code = 65; code <= 90; code++) {
    const letter = String.fromCharCode(code);
    const root = `${letter}:\\`;
    try {
      await fs.promises.access(root);
      found.push({ id: letter, label: `${letter}:`, path: root });
    } catch {
      // 없는 드라이브
    }
  }
  return found;
}

export async function listDrives(): Promise<LocalDrive[]> {
  if (process.platform !== "win32") {
    const home = os.homedir();
    return [{ id: "home", label: "홈", path: home }];
  }
  return windowsDrives();
}

export async function selectFolder(raw: string): Promise<LocalFolder> {
  const folder = process.platform === "win32" ? normalizeDir(raw) : path.resolve(raw);
  try {
    await fs.promises.access(folder);
  } catch {
    throw new ApiError(400, "BAD_REQUEST", `${folder} 폴더를 열 수 없습니다.`);
  }
  const probe = path.join(folder, `.pvt-write-test-${process.pid}`);
  try {
    await fs.promises.writeFile(probe, "ok");
  } catch {
    throw new ApiError(400, "BAD_REQUEST", `${folder} 에 파일을 쓸 수 없습니다.`);
  } finally {
    await fs.promises.unlink(probe).catch(() => undefined);
  }
  const label = folder.endsWith("\\") || folder.endsWith("/") ? folder : folder + path.sep;
  return { path: folder, label };
}

/** 브라우저가 드라이브 최상위를 고르면 이름이 비므로, 표식 파일로 어느 드라이브인지 찾는다. */
export async function findMarkedDrive(name: string): Promise<LocalFolder> {
  if (!MARK_NAME.test(name)) throw new ApiError(400, "BAD_REQUEST", "드라이브 표식 이름이 올바르지 않습니다.");
  const drives = await listDrives();
  for (const drive of drives) {
    const candidate = path.join(drive.path, name);
    try {
      await fs.promises.access(candidate);
    } catch {
      continue;
    }
    await fs.promises.unlink(candidate).catch(() => undefined);
    return selectFolder(drive.path);
  }
  throw new ApiError(404, "BAD_REQUEST", "고른 드라이브를 찾지 못했습니다. 화면의 드라이브 버튼을 눌러 주세요.");
}

export async function writeRecord(dir: string, name: string, body: ReadableStream<Uint8Array> | null): Promise<LocalFolder> {
  if (!body) throw new ApiError(400, "BAD_REQUEST", "저장할 내용이 없습니다.");
  const target = targetFile(dir, name);
  await fs.promises.mkdir(path.win32.dirname(target), { recursive: true });
  await pipeline(Readable.fromWeb(body as NodeWebStream<Uint8Array>), fs.createWriteStream(target));
  const folder = path.win32.dirname(target);
  return { path: folder.endsWith("\\") ? folder : `${folder}\\`, label: folder };
}

export async function deleteRecord(dir: string, name: string): Promise<{ name: string }> {
  const target = targetFile(dir, name);
  try {
    await fs.promises.unlink(target);
  } catch (err) {
    const code = (err as NodeJS.ErrnoException).code;
    if (code === "ENOENT") return { name: recordName(name) };
    throw new ApiError(400, "BAD_REQUEST", "저장한 기록 파일을 지우지 못했습니다.");
  }
  return { name: recordName(name) };
}

export async function openRecord(dir: string, name: string): Promise<{ stream: ReadableStream; size: number }> {
  const target = targetFile(dir, name);
  try {
    const stat = await fs.promises.stat(target);
    const stream = Readable.toWeb(fs.createReadStream(target)) as ReadableStream;
    return { stream, size: stat.size };
  } catch {
    throw new ApiError(404, "BAD_REQUEST", "저장한 기록 파일을 찾지 못했습니다.");
  }
}
