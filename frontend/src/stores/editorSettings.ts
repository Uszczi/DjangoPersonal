import { create } from "zustand";
import { persist } from "zustand/middleware";

type EditorSettingsState = {
  /** Whether a Notatka's source field takes Vim keys (normal, insert and visual modes). */
  vimMode: boolean;
  setVimMode: (vimMode: boolean) => void;
};

/** How the Notatka editor behaves, remembered on this device. */
export const useEditorSettingsStore = create<EditorSettingsState>()(
  persist(
    (set) => ({
      vimMode: false,
      setVimMode: (vimMode) => set({ vimMode }),
    }),
    {
      name: "djangopersonal.editor",
      partialize: (state) => ({ vimMode: state.vimMode }),
    },
  ),
);
