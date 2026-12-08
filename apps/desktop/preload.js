// 설치·시작 화면(setup.html, file://)과 메인 프로세스 사이의 최소한의 통로.
// 같은 창에 나중에 웹 화면(http://127.0.0.1)이 열리므로, file:// 페이지에서만 노출한다.
const { contextBridge, ipcRenderer } = require("electron");

if (location.protocol === "file:") {
  contextBridge.exposeInMainWorld("pvt", {
    onStatus: (fn) => ipcRenderer.on("status", (_e, v) => fn(v)),
    onProgress: (fn) => ipcRenderer.on("progress", (_e, v) => fn(v)),
    onNeedFolder: (fn) => ipcRenderer.on("need-folder", (_e, v) => fn(v)),
    chooseFolder: async () => {
      const dir = await ipcRenderer.invoke("choose-folder");
      if (dir) ipcRenderer.send("folder-chosen", dir);
      return dir;
    },
    openLogs: () => ipcRenderer.send("open-logs"),
  });
}
