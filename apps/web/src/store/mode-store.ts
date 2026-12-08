"use client";

import { create } from "zustand";
import type { AppMode } from "@/shared/contracts";

interface ModeState {
  mode: AppMode;
  online: boolean; // 브라우저가 감지한 인터넷 연결 여부
  setMode: (mode: AppMode) => void;
  setOnline: (online: boolean) => void;
}

/** 로컬/온라인 모드 전역 상태 (Zustand) */
export const useModeStore = create<ModeState>((set) => ({
  mode: "local",
  online: true,
  setMode: (mode) => set({ mode }),
  // 인터넷이 끊기면 온라인 모드를 강제로 해제한다 (필수 규칙)
  setOnline: (online) => set((s) => ({ online, mode: online ? s.mode : "local" })),
}));
