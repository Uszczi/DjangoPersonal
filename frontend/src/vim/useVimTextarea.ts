import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { clampNormal } from "./text";
import {
  initialVimState,
  keyToken,
  vimKey,
  vimSelection,
  type VimState,
} from "./vim";

import type { KeyboardEvent, RefObject } from "react";

type Snapshot = { text: string; cursor: number };

const HISTORY_LIMIT = 200;

/** Styles that decide where text wraps, copied onto the measuring mirror. */
const MIRRORED_STYLES = [
  "box-sizing",
  "padding-top",
  "padding-right",
  "padding-bottom",
  "padding-left",
  "font-family",
  "font-size",
  "font-weight",
  "font-style",
  "letter-spacing",
  "line-height",
  "tab-size",
  "white-space",
  "word-break",
  "overflow-wrap",
  "word-spacing",
  "text-indent",
  "text-transform",
];

/**
 * Scrolls the textarea so `pos` is visible. Browsers do not reliably scroll
 * to a selection set from script, so this measures where the position lands
 * in a hidden copy of the field.
 */
function revealPosition(textarea: HTMLTextAreaElement, pos: number) {
  const style = getComputedStyle(textarea);
  const mirror = document.createElement("div");
  for (const name of MIRRORED_STYLES) {
    mirror.style.setProperty(name, style.getPropertyValue(name));
  }
  mirror.style.position = "absolute";
  mirror.style.visibility = "hidden";
  mirror.style.top = "0";
  mirror.style.left = "-9999px";
  mirror.style.border = "0";
  mirror.style.boxSizing = "border-box";
  mirror.style.width = `${textarea.clientWidth}px`;
  mirror.textContent = textarea.value.slice(0, pos);
  const marker = document.createElement("span");
  marker.textContent = textarea.value.slice(pos, pos + 1) || ".";
  mirror.append(marker);
  document.body.append(mirror);
  const top = marker.offsetTop;
  const height = marker.offsetHeight;
  mirror.remove();
  if (top < textarea.scrollTop) textarea.scrollTop = top;
  else if (top + height > textarea.scrollTop + textarea.clientHeight) {
    textarea.scrollTop = top + height - textarea.clientHeight;
  }
}

type Options = {
  enabled: boolean;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  /** The field's current text; a change from `onChange` lands here. */
  value: string;
  onChange: (value: string) => void;
  /** `/`, `?`, `*` and `#`: open the search, with this text when given. */
  onSearch: (query?: string) => void;
  /** `n` and `N`: step through the search's matches. */
  onSearchStep: (delta: number) => void;
};

/**
 * Vim keys for a controlled textarea. The engine (`vim.ts`) decides what a
 * key does; this hook feeds it the field's text and cursor, applies the
 * result, shows the normal-mode cursor as a one-character selection and keeps
 * the undo history (a whole insert session is one step, as in Vim).
 */
export function useVimTextarea({
  enabled,
  textareaRef,
  value,
  onChange,
  onSearch,
  onSearchStep,
}: Options) {
  const [state, setState] = useState<VimState>(initialVimState);
  const stateRef = useRef(state);
  /** The moving end of the cursor in normal and visual mode. */
  const headRef = useRef(0);
  const undoRef = useRef<Snapshot[]>([]);
  const redoRef = useRef<Snapshot[]>([]);
  const insertStartRef = useRef<Snapshot | null>(null);
  /** A selection to show once a text change has reached the field. */
  const pendingRef = useRef<{ state: VimState; cursor: number } | null>(null);

  function show(next: VimState, cursor: number) {
    const textarea = textareaRef.current;
    if (!textarea) return;
    const selection = vimSelection(next, textarea.value, cursor);
    textarea.setSelectionRange(
      selection.start,
      selection.end,
      selection.backward ? "backward" : "forward",
    );
    revealPosition(textarea, cursor);
  }

  function apply(next: VimState, text: string, cursor: number) {
    stateRef.current = next;
    headRef.current = cursor;
    setState(next);
    if (text !== textareaRef.current?.value) {
      pendingRef.current = { state: next, cursor };
      onChange(text);
    } else {
      show(next, cursor);
    }
  }

  useLayoutEffect(() => {
    const pending = pendingRef.current;
    if (!pending) return;
    pendingRef.current = null;
    show(pending.state, pending.cursor);
    // show reads only refs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);

  // Turning Vim on starts in normal mode; turning it off leaves a plain caret.
  useEffect(() => {
    const textarea = textareaRef.current;
    const fresh: VimState = {
      ...initialVimState(),
      register: stateRef.current.register,
    };
    stateRef.current = fresh;
    setState(fresh);
    insertStartRef.current = null;
    if (!textarea || document.activeElement !== textarea) return;
    const pos = textarea.selectionStart;
    if (enabled) {
      const cursor = clampNormal(textarea.value, pos);
      headRef.current = cursor;
      const selection = vimSelection(fresh, textarea.value, cursor);
      textarea.setSelectionRange(selection.start, selection.end);
    } else {
      textarea.setSelectionRange(pos, pos);
    }
  }, [enabled, textareaRef]);

  function record(snapshot: Snapshot) {
    undoRef.current.push(snapshot);
    if (undoRef.current.length > HISTORY_LIMIT) undoRef.current.shift();
    redoRef.current = [];
  }

  function travel(
    from: Snapshot[],
    to: Snapshot[],
    current: Snapshot,
    count: number,
  ): Snapshot {
    let snapshot = current;
    for (let n = 0; n < count; n++) {
      const previous = from.pop();
      if (!previous) break;
      to.push(snapshot);
      snapshot = previous;
    }
    return snapshot;
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (!enabled || event.nativeEvent.isComposing) return;
    const token = keyToken(event);
    if (token === null) return;
    const textarea = event.currentTarget;
    const text = textarea.value;
    const previous = stateRef.current;
    const cursor =
      previous.mode === "visual" || previous.mode === "visual-line"
        ? headRef.current
        : textarea.selectionStart;
    const result = vimKey(previous, text, cursor, token);
    if (!result.handled) return;
    event.preventDefault();

    const before = { text, cursor };
    const wasInsert = previous.mode === "insert";
    const isInsert = result.state.mode === "insert";
    if (wasInsert && !isInsert) {
      const start = insertStartRef.current;
      insertStartRef.current = null;
      if (start && start.text !== text) record(start);
    } else if (!wasInsert && isInsert) {
      // The command that opened insert mode (o, c…) belongs to the same step.
      insertStartRef.current = before;
    } else if (result.text !== text) {
      record(before);
    }

    const action = result.action;
    if (action?.type === "undo" || action?.type === "redo") {
      const snapshot =
        action.type === "undo"
          ? travel(undoRef.current, redoRef.current, before, action.count)
          : travel(redoRef.current, undoRef.current, before, action.count);
      apply(
        result.state,
        snapshot.text,
        clampNormal(snapshot.text, snapshot.cursor),
      );
      return;
    }
    apply(result.state, result.text, result.cursor);
    if (action?.type === "search") onSearch(action.query);
    if (action?.type === "searchNext") {
      onSearchStep(action.backward ? -action.count : action.count);
    }
  }

  /** A click or focus in normal mode turns the caret into the block cursor. */
  function onSelect() {
    const textarea = textareaRef.current;
    if (!enabled || !textarea || stateRef.current.mode !== "normal") return;
    if (textarea.selectionStart !== textarea.selectionEnd) return;
    const cursor = clampNormal(textarea.value, textarea.selectionStart);
    headRef.current = cursor;
    const selection = vimSelection(stateRef.current, textarea.value, cursor);
    if (
      selection.start !== textarea.selectionStart ||
      selection.end !== textarea.selectionEnd
    ) {
      textarea.setSelectionRange(selection.start, selection.end);
    }
  }

  /** Selecting with the mouse enters visual mode; a click leaves it. */
  function onMouseUp() {
    const textarea = textareaRef.current;
    const current = stateRef.current;
    if (!enabled || !textarea || current.mode === "insert") return;
    const { selectionStart: start, selectionEnd: end } = textarea;
    if (end - start > 1) {
      const backward = textarea.selectionDirection === "backward";
      apply(
        {
          ...current,
          mode: "visual",
          anchor: backward ? end - 1 : start,
          pending: [],
        },
        textarea.value,
        backward ? start : end - 1,
      );
    } else {
      apply(
        { ...current, mode: "normal", pending: [] },
        textarea.value,
        clampNormal(textarea.value, start),
      );
    }
  }

  /** Puts the cursor at `pos` in normal mode (a search match, say). */
  function moveTo(pos: number) {
    const textarea = textareaRef.current;
    if (!textarea) return;
    const current = stateRef.current;
    const next: VimState =
      current.mode === "insert"
        ? current
        : { ...current, mode: "normal", pending: [] };
    apply(next, textarea.value, clampNormal(textarea.value, pos));
  }

  return {
    mode: state.mode,
    pending: state.pending.join(""),
    handlers: enabled ? { onKeyDown, onSelect, onMouseUp } : {},
    moveTo,
  };
}
