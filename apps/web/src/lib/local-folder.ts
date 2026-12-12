/**
 * 저장 폴더.
 * 일반 폴더는 브라우저 핸들(메모리·IndexedDB)로 두고,
 * 드라이브 최상위(D:\)는 브라우저가 이름을 비우거나 거절하므로 경로를 localStorage 에 둔다.
 * 그 경로의 파일 쓰기는 이 컴퓨터의 Next.js 가 한다.
 */
import { api } from "@/lib/api-client";

const DB_NAME = "pvt-folder";
const STORE = "handles";
const KEY = "records";
const LABEL_KEY = "pvt.folderLabel";
const PATH_KEY = "pvt.folderPath";

let memoryHandle: FileSystemDirectoryHandle | null = null;

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE)) request.result.createObjectStore(STORE);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function readHandle(): Promise<FileSystemDirectoryHandle | null> {
  try {
    const db = await openDb();
    return await new Promise((resolve, reject) => {
      const request = db.transaction(STORE).objectStore(STORE).get(KEY);
      request.onsuccess = () => resolve((request.result as FileSystemDirectoryHandle | undefined) ?? null);
      request.onerror = () => reject(request.error);
    });
  } catch {
    return null;
  }
}

async function writeHandle(handle: FileSystemDirectoryHandle) {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const request = db.transaction(STORE, "readwrite").objectStore(STORE).put(handle, KEY);
    request.onsuccess = () => resolve();
    request.onerror = () => reject(request.error);
  });
}

type FolderGrant = FileSystemDirectoryHandle & {
  queryPermission(options: { mode: "readwrite" }): Promise<PermissionState>;
  requestPermission(options: { mode: "readwrite" }): Promise<PermissionState>;
};

async function permitted(handle: FileSystemDirectoryHandle): Promise<boolean> {
  const folder = handle as FolderGrant;
  if (typeof folder.queryPermission !== "function") return true;
  const options = { mode: "readwrite" } as const;
  if ((await folder.queryPermission(options)) === "granted") return true;
  return (await folder.requestPermission(options)) === "granted";
}

function picker() {
  return (window as Window & { showDirectoryPicker?: (options?: { mode?: "readwrite" }) => Promise<FileSystemDirectoryHandle> })
    .showDirectoryPicker;
}

export function folderPickerAvailable() {
  return typeof window !== "undefined" && typeof picker() === "function";
}

export function storedFolderLabel(): string | null {
  try {
    return localStorage.getItem(LABEL_KEY);
  } catch {
    return null;
  }
}

function storedFolderPath(): string | null {
  try {
    return localStorage.getItem(PATH_KEY);
  } catch {
    return null;
  }
}

function rememberLabel(name: string) {
  const label = name.trim();
  if (!label) throw new Error("저장 폴더 이름이 비어 있습니다.");
  localStorage.setItem(LABEL_KEY, label);
  return label;
}

function rememberPath(folderPath: string) {
  localStorage.setItem(PATH_KEY, folderPath);
  memoryHandle = null;
  return rememberLabel(folderPath);
}

function clearPath() {
  localStorage.removeItem(PATH_KEY);
}

/** 드라이브 최상위는 이름이 비거나 `\` 뿐이다. `D:` 처럼 글자가 있으면 그 드라이브다. */
function driveRootPath(name: string): string | null {
  const trimmed = name.trim();
  if (/^[A-Za-z]:$/.test(trimmed)) return `${trimmed[0].toUpperCase()}:\\`;
  return null;
}

function isNamelessRoot(name: string) {
  const trimmed = name.trim();
  return trimmed === "" || trimmed === "\\" || trimmed === "/";
}

export async function folderName(): Promise<string | null> {
  const dir = storedFolderPath();
  if (dir) return rememberLabel(dir);
  if (memoryHandle) return rememberLabel(memoryHandle.name || "선택한 폴더");
  const handle = await readHandle();
  if (!handle) return storedFolderLabel();
  memoryHandle = handle;
  return rememberLabel(handle.name || "선택한 폴더");
}

export async function prepareFolder(): Promise<string> {
  const dir = storedFolderPath();
  if (dir) return rememberLabel(dir);
  if (!memoryHandle) memoryHandle = await readHandle();
  if (!memoryHandle || !(await permitted(memoryHandle))) return chooseFolder();
  return rememberLabel(memoryHandle.name || "선택한 폴더");
}

/** 화면의 드라이브 버튼. D:\\ 처럼 드라이브 전체를 저장 위치로 잡는다. */
export async function chooseDrive(drivePath: string): Promise<string> {
  const picked = await api.selectLocalFolder(drivePath);
  if (!picked.ok) throw new Error(picked.error.message);
  return rememberPath(picked.data.path);
}

export async function chooseFolder(): Promise<string> {
  const open = picker();
  if (!open) throw new Error("이 브라우저는 폴더 지정을 지원하지 않습니다. Chrome 또는 Edge 를 사용해 주세요.");
  const handle = await open({ mode: "readwrite" });
  const raw = handle.name ?? "";
  const lettered = driveRootPath(raw);
  if (lettered || isNamelessRoot(raw)) {
    const folderPath = lettered ?? (await pathOfNamelessRoot(handle));
    const picked = await api.selectLocalFolder(folderPath);
    if (!picked.ok) throw new Error(picked.error.message);
    return rememberPath(picked.data.path);
  }
  memoryHandle = handle;
  clearPath();
  const label = rememberLabel(raw);
  try {
    await writeHandle(handle);
  } catch {
    // 이 탭에서는 메모리에 남은 핸들로 저장할 수 있다.
  }
  return label;
}

async function pathOfNamelessRoot(handle: FileSystemDirectoryHandle): Promise<string> {
  const mark = `.pvt-mark-${crypto.randomUUID()}`;
  try {
    const file = await handle.getFileHandle(mark, { create: true });
    const writer = await file.createWritable();
    await writer.write("pvt");
    await writer.close();
  } catch {
    throw new Error("드라이브 최상위는 폴더 창이 이름을 주지 않습니다. 아래 드라이브 버튼을 눌러 지정하세요.");
  }
  try {
    const found = await api.findLocalMark(mark);
    if (!found.ok) throw new Error(found.error.message);
    return found.data.path;
  } finally {
    await handle.removeEntry(mark).catch(() => undefined);
  }
}

async function readyFolder(): Promise<FileSystemDirectoryHandle> {
  const handle = memoryHandle ?? (await readHandle());
  if (!handle) throw new Error("먼저 저장 폴더를 지정해 주세요.");
  memoryHandle = handle;
  if (!(await permitted(handle))) throw new Error("저장 폴더 접근이 허용되지 않았습니다. 폴더를 다시 지정해 주세요.");
  return handle;
}

async function saveOnDisk(name: string, blob: Blob) {
  const dir = storedFolderPath();
  if (!dir) return false;
  const res = await fetch(api.localFileUrl(dir, name), { method: "PUT", body: blob });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { error?: { message?: string } } | null;
    throw new Error(body?.error?.message || "지정한 폴더에 저장하지 못했습니다.");
  }
  return true;
}

export async function saveArchiveFile(name: string, blob: Blob) {
  if (await saveOnDisk(name, blob)) return;
  const folder = await readyFolder();
  const file = await folder.getFileHandle(name, { create: true });
  const writer = await file.createWritable();
  await writer.write(blob);
  await writer.close();
}

export async function deleteArchiveFile(name: string) {
  const dir = storedFolderPath();
  if (dir) {
    const res = await fetch(api.localFileUrl(dir, name), { method: "DELETE" });
    if (res.ok) return;
    const body = (await res.json().catch(() => null)) as { error?: { message?: string } } | null;
    throw new Error(body?.error?.message || "저장한 기록 파일을 지우지 못했습니다.");
  }
  const handle = memoryHandle ?? (await readHandle());
  if (!handle) return;
  memoryHandle = handle;
  try {
    await handle.removeEntry(name);
  } catch (err) {
    if (err instanceof DOMException && err.name === "NotFoundError") return;
    throw err instanceof Error ? err : new Error("저장한 기록 파일을 지우지 못했습니다.");
  }
}

export async function readArchiveFile(name: string): Promise<ArrayBuffer> {
  const dir = storedFolderPath();
  if (dir) {
    const res = await fetch(api.localFileUrl(dir, name));
    if (!res.ok) {
      const body = (await res.json().catch(() => null)) as { error?: { message?: string } } | null;
      throw new Error(body?.error?.message || "저장한 기록을 열지 못했습니다.");
    }
    return res.arrayBuffer();
  }
  const folder = await readyFolder();
  const file = await folder.getFileHandle(name);
  return (await file.getFile()).arrayBuffer();
}
