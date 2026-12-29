/**
 * A small Vim engine for a plain textarea. It is pure: given the state, the
 * text, the cursor and one key, it returns the new state, text and cursor,
 * so the editor component only applies the result and keeps the undo
 * history. Insert mode is left to the browser; the engine only watches for
 * the key that leaves it.
 *
 * Supported: counts; motions h j k l w b e 0 ^ $ gg G { } f t F T ; , and the
 * arrow keys; operators d c y > < with a motion, a doubled operator (dd) or
 * a text object (iw aw i" a" i' a' i` a` i( a( ib i[ a[ i{ a{ iB i< a<);
 * x X s S D C Y p P r J ~ i a I A o O v V u Ctrl+R, Ctrl+D/Ctrl+U, and
 * / ? n N * # handed to the editor's search. Not supported: `.`, macros,
 * marks, named registers and ex commands.
 */
import {
  bracketObject,
  charClass,
  clampNormal,
  column,
  firstNonBlank,
  lastCharPos,
  leadingWhitespace,
  lineEnd,
  lineStart,
  moveLines,
  nextParagraph,
  nextWordStart,
  prevParagraph,
  prevWordStart,
  quoteObject,
  wordEnd,
  wordObject,
  type Range,
} from "./text";

export type VimMode = "normal" | "insert" | "visual" | "visual-line";

export type Register = { text: string; linewise: boolean };

type Find = { key: string; char: string };

export type VimState = {
  mode: VimMode;
  /** Keys of a command still being typed, such as `d2` before `w`. */
  pending: string[];
  /** The fixed end of a visual selection; the cursor is the moving end. */
  anchor: number;
  /** The column `j`/`k` aim for, kept across short lines. */
  goal: number | null;
  register: Register | null;
  lastFind: Find | null;
};

export type VimAction =
  | { type: "undo"; count: number }
  | { type: "redo"; count: number }
  /** Open the search, with this text when given. */
  | { type: "search"; query?: string }
  | { type: "searchNext"; count: number; backward: boolean };

export type VimResult = {
  /** False when the browser should handle the key itself. */
  handled: boolean;
  state: VimState;
  text: string;
  cursor: number;
  action?: VimAction;
};

export function initialVimState(): VimState {
  return {
    mode: "normal",
    pending: [],
    anchor: 0,
    goal: null,
    register: null,
    lastFind: null,
  };
}

/** The key as the engine names it, or null for keys it never handles. */
export function keyToken(event: {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
}): string | null {
  if (event.metaKey || event.altKey) return null;
  if (event.ctrlKey) {
    return event.key.length === 1 ? `<C-${event.key.toLowerCase()}>` : null;
  }
  return event.key;
}

/** The textarea selection that shows the state: a one-character block in normal mode. */
export function vimSelection(
  state: VimState,
  text: string,
  cursor: number,
): { start: number; end: number; backward: boolean } {
  if (state.mode === "insert") {
    return { start: cursor, end: cursor, backward: false };
  }
  if (state.mode === "normal") {
    const hasChar = cursor < text.length && text[cursor] !== "\n";
    return {
      start: cursor,
      end: hasChar ? cursor + 1 : cursor,
      backward: false,
    };
  }
  const backward = cursor < state.anchor;
  const low = Math.min(cursor, state.anchor);
  const high = Math.max(cursor, state.anchor);
  if (state.mode === "visual-line") {
    const end = lineEnd(text, high);
    return {
      start: lineStart(text, low),
      end: Math.min(end + 1, text.length),
      backward,
    };
  }
  return { start: low, end: Math.min(high + 1, text.length), backward };
}

const ESCAPE_KEYS = new Set(["Escape", "<C-[>", "<C-c>"]);

const KEY_ALIASES: Record<string, string> = {
  ArrowLeft: "h",
  ArrowRight: "l",
  ArrowDown: "j",
  ArrowUp: "k",
  Home: "0",
  End: "$",
  Backspace: "h",
  Enter: "+",
  Delete: "x",
};

const OPERATORS = new Set(["d", "c", "y", ">", "<"]);
const FIND_KEYS = new Set(["f", "t", "F", "T"]);
const MOTIONS = new Set([
  "h",
  "j",
  "k",
  "l",
  " ",
  "+",
  "-",
  "w",
  "b",
  "e",
  "0",
  "^",
  "$",
  "G",
  "gg",
  "{",
  "}",
  ";",
  ",",
]);
const NORMAL_COMMANDS = new Set([
  "i",
  "a",
  "I",
  "A",
  "o",
  "O",
  "x",
  "X",
  "s",
  "S",
  "D",
  "C",
  "Y",
  "p",
  "P",
  "J",
  "~",
  "v",
  "V",
  "u",
  "/",
  "?",
  "n",
  "N",
  "*",
  "#",
  "<C-r>",
  "<C-d>",
  "<C-u>",
]);
const VISUAL_COMMANDS = new Set([
  "d",
  "x",
  "X",
  "D",
  "y",
  "Y",
  "c",
  "s",
  "S",
  "C",
  "p",
  "P",
  "o",
  "O",
  "~",
  "u",
  "U",
  "J",
  ">",
  "<",
  "v",
  "V",
  "n",
  "N",
  "/",
  "?",
  "<C-d>",
  "<C-u>",
]);

type MotionKey = { key: string; arg?: string };

type Parsed =
  | { kind: "incomplete" }
  | { kind: "invalid" }
  | { kind: "motion"; count: number | null; motion: MotionKey }
  | { kind: "command"; count: number | null; key: string; arg?: string }
  | { kind: "object"; around: boolean; arg: string }
  | {
      kind: "operator";
      count: number | null;
      op: string;
      target:
        | { kind: "line" }
        | { kind: "motion"; motion: MotionKey }
        | { kind: "object"; around: boolean; arg: string };
    };

function readCount(tokens: string[], at: number): [number | null, number] {
  let digits = "";
  let i = at;
  while (
    i < tokens.length &&
    /^[0-9]$/.test(tokens[i]) &&
    !(digits === "" && tokens[i] === "0")
  ) {
    digits += tokens[i++];
  }
  return [digits ? Number(digits) : null, i];
}

function readMotion(
  tokens: string[],
  at: number,
): MotionKey | "incomplete" | "invalid" {
  const key = tokens[at];
  if (key === undefined) return "incomplete";
  if (key === "g") {
    const next = tokens[at + 1];
    if (next === undefined) return "incomplete";
    return next === "g" ? { key: "gg" } : "invalid";
  }
  if (FIND_KEYS.has(key)) {
    const arg = tokens[at + 1];
    if (arg === undefined) return "incomplete";
    return arg.length === 1 ? { key, arg } : "invalid";
  }
  return MOTIONS.has(key) ? { key } : "invalid";
}

function multiply(a: number | null, b: number | null): number | null {
  if (a === null && b === null) return null;
  return (a ?? 1) * (b ?? 1);
}

function parse(tokens: string[], visual: boolean): Parsed {
  const [count, at] = readCount(tokens, 0);
  const key = tokens[at];
  if (key === undefined) return { kind: "incomplete" };

  if (visual && (key === "i" || key === "a")) {
    const arg = tokens[at + 1];
    if (arg === undefined) return { kind: "incomplete" };
    return { kind: "object", around: key === "a", arg };
  }
  if (key === "r") {
    const arg = tokens[at + 1];
    if (arg === undefined) return { kind: "incomplete" };
    return arg.length === 1
      ? { kind: "command", count, key, arg }
      : { kind: "invalid" };
  }
  if (visual ? VISUAL_COMMANDS.has(key) : NORMAL_COMMANDS.has(key)) {
    return { kind: "command", count, key };
  }
  if (!visual && OPERATORS.has(key)) {
    const [inner, next] = readCount(tokens, at + 1);
    const total = multiply(count, inner);
    const target = tokens[next];
    if (target === undefined) return { kind: "incomplete" };
    if (target === key) {
      return {
        kind: "operator",
        count: total,
        op: key,
        target: { kind: "line" },
      };
    }
    if (target === "i" || target === "a") {
      const arg = tokens[next + 1];
      if (arg === undefined) return { kind: "incomplete" };
      return {
        kind: "operator",
        count: total,
        op: key,
        target: { kind: "object", around: target === "a", arg },
      };
    }
    const motion = readMotion(tokens, next);
    if (motion === "incomplete" || motion === "invalid")
      return { kind: motion };
    return {
      kind: "operator",
      count: total,
      op: key,
      target: { kind: "motion", motion },
    };
  }
  const motion = readMotion(tokens, at);
  if (motion === "incomplete" || motion === "invalid") return { kind: motion };
  return { kind: "motion", count, motion };
}

type MotionResult = {
  pos: number;
  linewise?: boolean;
  inclusive?: boolean;
  /** The goal column afterwards; undefined forgets it. */
  goal?: number;
  lastFind?: Find;
};

function findOnLine(
  text: string,
  pos: number,
  key: string,
  char: string,
  count: number,
): number | null {
  const forward = key === "f" || key === "t";
  const lineS = lineStart(text, pos);
  const lineE = lineEnd(text, pos);
  let i = pos;
  for (let n = 0; n < count; n++) {
    let j = forward ? i + 1 : i - 1;
    while (j >= lineS && j < lineE && text[j] !== char) j += forward ? 1 : -1;
    if (j < lineS || j >= lineE) return null;
    i = j;
  }
  if (key === "t") return Math.max(pos, i - 1);
  if (key === "T") return Math.min(pos, i + 1);
  return i;
}

function evalMotion(
  text: string,
  pos: number,
  motion: MotionKey,
  countGiven: number | null,
  state: VimState,
  forOperator: boolean,
): MotionResult | null {
  const count = countGiven ?? 1;
  const goal = state.goal ?? column(text, pos);
  switch (motion.key) {
    case "h":
      return { pos: Math.max(lineStart(text, pos), pos - count) };
    case "l":
    case " ":
      return {
        pos: Math.min(
          forOperator ? lineEnd(text, pos) : lastCharPos(text, pos),
          pos + count,
        ),
      };
    case "j":
    case "k": {
      const start = moveLines(text, pos, motion.key === "j" ? count : -count);
      return {
        pos: Math.min(start + goal, lastCharPos(text, start)),
        linewise: true,
        goal,
      };
    }
    case "+":
    case "-": {
      const start = moveLines(text, pos, motion.key === "+" ? count : -count);
      return { pos: firstNonBlank(text, start), linewise: true };
    }
    case "0":
      return { pos: lineStart(text, pos) };
    case "^":
      return { pos: firstNonBlank(text, pos) };
    case "$": {
      const start = moveLines(text, pos, count - 1);
      return forOperator
        ? { pos: lineEnd(text, start) }
        : { pos: lastCharPos(text, start), goal: Number.MAX_SAFE_INTEGER };
    }
    case "w": {
      let p = pos;
      let before = pos;
      for (let n = 0; n < count; n++) {
        before = p;
        p = nextWordStart(text, p);
      }
      // `dw` on a line's last word stops at the end of that line.
      if (forOperator && text.slice(before, p).includes("\n")) {
        p = Math.max(pos, lineEnd(text, before));
      }
      return { pos: p };
    }
    case "b": {
      let p = pos;
      for (let n = 0; n < count; n++) p = prevWordStart(text, p);
      return { pos: p };
    }
    case "e": {
      let p = pos;
      for (let n = 0; n < count; n++) p = wordEnd(text, p);
      return { pos: p, inclusive: true };
    }
    case "G":
    case "gg": {
      const start =
        countGiven !== null
          ? moveLines(text, 0, countGiven - 1)
          : motion.key === "G"
            ? lineStart(text, text.length)
            : 0;
      return { pos: firstNonBlank(text, start), linewise: true };
    }
    case "}":
    case "{": {
      let p = pos;
      for (let n = 0; n < count; n++) {
        p =
          motion.key === "}" ? nextParagraph(text, p) : prevParagraph(text, p);
      }
      return { pos: p };
    }
    case "f":
    case "t":
    case "F":
    case "T":
    case ";":
    case ",": {
      let find: Find | null =
        motion.arg !== undefined ? { key: motion.key, char: motion.arg } : null;
      if (!find) {
        if (!state.lastFind) return null;
        find =
          motion.key === ";"
            ? state.lastFind
            : {
                key: swapCase(state.lastFind.key),
                char: state.lastFind.char,
              };
      }
      const found = findOnLine(text, pos, find.key, find.char, count);
      if (found === null) return null;
      const forward = find.key === "f" || find.key === "t";
      const lastFind =
        motion.arg !== undefined ? find : (state.lastFind ?? undefined);
      return { pos: found, inclusive: forward, lastFind };
    }
  }
  return null;
}

function swapCase(value: string): string {
  return value === value.toLowerCase()
    ? value.toUpperCase()
    : value.toLowerCase();
}

function textObject(
  text: string,
  pos: number,
  around: boolean,
  arg: string,
): Range | null {
  switch (arg) {
    case "w":
      return wordObject(text, pos, around);
    case '"':
    case "'":
    case "`":
      return quoteObject(text, pos, arg, around);
    case "(":
    case ")":
    case "b":
      return bracketObject(text, pos, "(", ")", around);
    case "[":
    case "]":
      return bracketObject(text, pos, "[", "]", around);
    case "{":
    case "}":
    case "B":
      return bracketObject(text, pos, "{", "}", around);
    case "<":
    case ">":
      return bracketObject(text, pos, "<", ">", around);
  }
  return null;
}

type Edit = { state: VimState; text: string; cursor: number };

function replaceRange(
  text: string,
  start: number,
  end: number,
  insert: string,
): string {
  return text.slice(0, start) + insert + text.slice(end);
}

function indentLines(block: string, op: string): string {
  return block
    .split("\n")
    .map((line) => {
      if (op === ">") return line ? `  ${line}` : line;
      if (line.startsWith("\t")) return line.slice(1);
      return line.replace(/^ {1,2}/, "");
    })
    .join("\n");
}

function changeCase(value: string, op: string): string {
  if (op === "u") return value.toLowerCase();
  if (op === "U") return value.toUpperCase();
  return [...value]
    .map((ch) =>
      ch === ch.toLowerCase() ? ch.toUpperCase() : ch.toLowerCase(),
    )
    .join("");
}

function joinLines(
  text: string,
  pos: number,
  joins: number,
): { text: string; cursor: number } {
  let t = text;
  let cursor = pos;
  for (let n = 0; n < joins; n++) {
    const end = lineEnd(t, pos);
    if (end >= t.length) break;
    let next = end + 1;
    while (t[next] === " " || t[next] === "\t") next++;
    const nextEmpty = next >= t.length || t[next] === "\n";
    const thisEmptyOrSpaced =
      end === lineStart(t, end) || t[end - 1] === " " || t[end - 1] === "\t";
    const separator =
      nextEmpty || thisEmptyOrSpaced || t[next] === ")" ? "" : " ";
    t = replaceRange(t, end, next, separator);
    cursor = separator ? end : Math.max(lineStart(t, end), end - 1);
  }
  return { text: t, cursor: clampNormal(t, cursor) };
}

/**
 * Applies an operator to a range. Linewise ranges are given as any two
 * positions on their first and last lines; charwise ones as [start, end).
 */
function applyOperator(
  state: VimState,
  text: string,
  cursor: number,
  op: string,
  start: number,
  end: number,
  linewise: boolean,
): Edit {
  const normal: VimState = { ...state, mode: "normal", goal: null };
  if (linewise || op === ">" || op === "<" || op === "J") {
    const from = lineStart(text, start);
    const lastLine = linewise ? end : Math.max(start, end - 1);
    const to = lineEnd(text, lastLine);
    const register: Register = {
      text: `${text.slice(from, to)}\n`,
      linewise: true,
    };
    switch (op) {
      case "d": {
        let cutFrom = from;
        let cutTo = to;
        if (to < text.length) cutTo = to + 1;
        else if (from > 0) cutFrom = from - 1;
        const t = replaceRange(text, cutFrom, cutTo, "");
        return {
          state: { ...normal, register },
          text: t,
          cursor: firstNonBlank(t, Math.min(cutFrom, t.length)),
        };
      }
      case "y":
        return {
          state: { ...normal, register },
          text,
          cursor:
            lineStart(text, cursor) === from
              ? cursor
              : clampNormal(text, from + column(text, cursor)),
        };
      case "c": {
        const indent = leadingWhitespace(text, from);
        return {
          state: { ...normal, mode: "insert", register },
          text: replaceRange(text, from, to, indent),
          cursor: from + indent.length,
        };
      }
      case ">":
      case "<": {
        const t = replaceRange(
          text,
          from,
          to,
          indentLines(text.slice(from, to), op),
        );
        return { state: normal, text: t, cursor: firstNonBlank(t, from) };
      }
      case "J": {
        const lines = text.slice(from, to).split("\n").length;
        const joined = joinLines(text, from, Math.max(lines - 1, 1));
        return { state: normal, ...joined };
      }
      default: {
        const t = replaceRange(
          text,
          from,
          to,
          changeCase(text.slice(from, to), op),
        );
        return { state: normal, text: t, cursor: clampNormal(t, from) };
      }
    }
  }

  const register: Register = { text: text.slice(start, end), linewise: false };
  switch (op) {
    case "d": {
      const t = replaceRange(text, start, end, "");
      return {
        state: { ...normal, register },
        text: t,
        cursor: clampNormal(t, start),
      };
    }
    case "c":
      return {
        state: { ...normal, mode: "insert", register },
        text: replaceRange(text, start, end, ""),
        cursor: start,
      };
    case "y":
      return {
        state: { ...normal, register },
        text,
        cursor: clampNormal(text, start),
      };
    default: {
      const t = replaceRange(
        text,
        start,
        end,
        changeCase(text.slice(start, end), op),
      );
      return { state: normal, text: t, cursor: clampNormal(t, start) };
    }
  }
}

function put(
  state: VimState,
  text: string,
  cursor: number,
  before: boolean,
  count: number,
): Edit {
  const normal: VimState = { ...state, mode: "normal", goal: null };
  const register = state.register;
  if (!register || !register.text) return { state: normal, text, cursor };
  const body = register.text.repeat(count);
  if (register.linewise) {
    if (before) {
      const at = lineStart(text, cursor);
      const t = replaceRange(text, at, at, body);
      return { state: normal, text: t, cursor: firstNonBlank(t, at) };
    }
    const end = lineEnd(text, cursor);
    if (end < text.length) {
      const t = replaceRange(text, end + 1, end + 1, body);
      return { state: normal, text: t, cursor: firstNonBlank(t, end + 1) };
    }
    const t = `${text}\n${body.slice(0, -1)}`;
    return { state: normal, text: t, cursor: firstNonBlank(t, end + 1) };
  }
  const onChar = cursor < text.length && text[cursor] !== "\n";
  const at = before || !onChar ? cursor : cursor + 1;
  const t = replaceRange(text, at, at, body);
  return {
    state: normal,
    text: t,
    cursor: clampNormal(t, at + body.length - 1),
  };
}

function enterInsert(state: VimState, text: string, cursor: number): Edit {
  return {
    state: { ...state, mode: "insert", goal: null },
    text,
    cursor,
  };
}

const HALF_PAGE = 15;

function runNormal(
  state: VimState,
  text: string,
  cursor: number,
  parsed: Exclude<Parsed, { kind: "incomplete" } | { kind: "invalid" }>,
): VimResult {
  const done = (edit: Edit, action?: VimAction): VimResult => ({
    handled: true,
    ...edit,
    action,
  });
  const unchanged = done({ state: { ...state, goal: null }, text, cursor });

  if (parsed.kind === "motion") {
    const m = evalMotion(
      text,
      cursor,
      parsed.motion,
      parsed.count,
      state,
      false,
    );
    if (!m) return done({ state, text, cursor });
    return done({
      state: {
        ...state,
        goal: m.goal ?? null,
        lastFind: m.lastFind ?? state.lastFind,
      },
      text,
      cursor: clampNormal(text, m.pos),
    });
  }

  if (parsed.kind === "operator") {
    const { op, target } = parsed;
    if (target.kind === "line") {
      const last = moveLines(text, cursor, (parsed.count ?? 1) - 1);
      return done(applyOperator(state, text, cursor, op, cursor, last, true));
    }
    if (target.kind === "object") {
      const range = textObject(text, cursor, target.around, target.arg);
      if (!range) return unchanged;
      return done(
        applyOperator(state, text, cursor, op, range.start, range.end, false),
      );
    }
    let motion = target.motion;
    // `cw` on a word changes to its end, like `ce`.
    if (op === "c" && motion.key === "w" && charClass(text[cursor]) !== 0) {
      motion = { key: "e" };
    }
    const m = evalMotion(text, cursor, motion, parsed.count, state, true);
    if (!m) return unchanged;
    const withFind = { ...state, lastFind: m.lastFind ?? state.lastFind };
    if (m.linewise) {
      return done(
        applyOperator(
          withFind,
          text,
          cursor,
          op,
          Math.min(cursor, m.pos),
          Math.max(cursor, m.pos),
          true,
        ),
      );
    }
    const start = Math.min(cursor, m.pos);
    const end = Math.min(
      Math.max(cursor, m.pos) + (m.inclusive ? 1 : 0),
      text.length,
    );
    if (start === end && op !== "c") return unchanged;
    return done(applyOperator(withFind, text, cursor, op, start, end, false));
  }

  if (parsed.kind !== "command") return unchanged;
  const count = parsed.count ?? 1;
  switch (parsed.key) {
    case "i":
      return done(enterInsert(state, text, cursor));
    case "a": {
      const onChar = cursor < text.length && text[cursor] !== "\n";
      return done(enterInsert(state, text, onChar ? cursor + 1 : cursor));
    }
    case "I":
      return done(enterInsert(state, text, firstNonBlank(text, cursor)));
    case "A":
      return done(enterInsert(state, text, lineEnd(text, cursor)));
    case "o": {
      const end = lineEnd(text, cursor);
      const indent = leadingWhitespace(text, cursor);
      return done(
        enterInsert(
          state,
          replaceRange(text, end, end, `\n${indent}`),
          end + 1 + indent.length,
        ),
      );
    }
    case "O": {
      const start = lineStart(text, cursor);
      const indent = leadingWhitespace(text, cursor);
      return done(
        enterInsert(
          state,
          replaceRange(text, start, start, `${indent}\n`),
          start + indent.length,
        ),
      );
    }
    case "x":
    case "s": {
      const end = Math.min(lineEnd(text, cursor), cursor + count);
      if (end === cursor) {
        return parsed.key === "s"
          ? done(enterInsert(state, text, cursor))
          : unchanged;
      }
      return done(
        applyOperator(
          state,
          text,
          cursor,
          parsed.key === "x" ? "d" : "c",
          cursor,
          end,
          false,
        ),
      );
    }
    case "X": {
      const start = Math.max(lineStart(text, cursor), cursor - count);
      if (start === cursor) return unchanged;
      return done(
        applyOperator(state, text, cursor, "d", start, cursor, false),
      );
    }
    case "S":
    case "Y": {
      const last = moveLines(text, cursor, count - 1);
      return done(
        applyOperator(
          state,
          text,
          cursor,
          parsed.key === "S" ? "c" : "y",
          cursor,
          last,
          true,
        ),
      );
    }
    case "D":
    case "C": {
      const end = lineEnd(text, moveLines(text, cursor, count - 1));
      const op = parsed.key === "D" ? "d" : "c";
      if (end === cursor) {
        return op === "c" ? done(enterInsert(state, text, cursor)) : unchanged;
      }
      return done(applyOperator(state, text, cursor, op, cursor, end, false));
    }
    case "p":
    case "P":
      return done(put(state, text, cursor, parsed.key === "P", count));
    case "J":
      return done({
        state: { ...state, goal: null },
        ...joinLines(text, cursor, Math.max(count - 1, 1)),
      });
    case "r": {
      const end = cursor + count;
      if (end > lineEnd(text, cursor) || parsed.arg === undefined) {
        return unchanged;
      }
      return done({
        state: { ...state, goal: null },
        text: replaceRange(text, cursor, end, parsed.arg.repeat(count)),
        cursor: end - 1,
      });
    }
    case "~": {
      const end = Math.min(lineEnd(text, cursor), cursor + count);
      if (end === cursor) return unchanged;
      const t = replaceRange(
        text,
        cursor,
        end,
        changeCase(text.slice(cursor, end), "~"),
      );
      return done({
        state: { ...state, goal: null },
        text: t,
        cursor: clampNormal(t, end),
      });
    }
    case "v":
    case "V":
      return done({
        state: {
          ...state,
          mode: parsed.key === "v" ? "visual" : "visual-line",
          anchor: cursor,
          goal: null,
        },
        text,
        cursor,
      });
    case "u":
      return done({ state, text, cursor }, { type: "undo", count });
    case "<C-r>":
      return done({ state, text, cursor }, { type: "redo", count });
    case "<C-d>":
    case "<C-u>": {
      const m = evalMotion(
        text,
        cursor,
        { key: parsed.key === "<C-d>" ? "j" : "k" },
        HALF_PAGE,
        state,
        false,
      );
      return done({
        state: { ...state, goal: m?.goal ?? null },
        text,
        cursor: clampNormal(text, m?.pos ?? cursor),
      });
    }
    case "/":
    case "?":
      return done({ state, text, cursor }, { type: "search" });
    case "n":
    case "N":
      return done(
        { state, text, cursor },
        { type: "searchNext", count, backward: parsed.key === "N" },
      );
    case "*":
    case "#": {
      const word = wordObject(text, cursor, false);
      const query = text.slice(word.start, word.end).trim();
      if (!query) return unchanged;
      return done({ state, text, cursor }, { type: "search", query });
    }
  }
  return unchanged;
}

function runVisual(
  state: VimState,
  text: string,
  cursor: number,
  parsed: Exclude<Parsed, { kind: "incomplete" } | { kind: "invalid" }>,
): VimResult {
  const done = (edit: Edit, action?: VimAction): VimResult => ({
    handled: true,
    ...edit,
    action,
  });
  const linewise = state.mode === "visual-line";
  const low = Math.min(state.anchor, cursor);
  const high = Math.max(state.anchor, cursor);
  const charEnd = Math.min(high + 1, text.length);

  if (parsed.kind === "motion") {
    const m = evalMotion(
      text,
      cursor,
      parsed.motion,
      parsed.count,
      state,
      false,
    );
    if (!m) return done({ state, text, cursor });
    return done({
      state: {
        ...state,
        goal: m.goal ?? null,
        lastFind: m.lastFind ?? state.lastFind,
      },
      text,
      cursor: clampNormal(text, m.pos),
    });
  }
  if (parsed.kind === "object") {
    const range = textObject(text, cursor, parsed.around, parsed.arg);
    if (!range || range.end <= range.start)
      return done({ state, text, cursor });
    return done({
      state: { ...state, mode: "visual", anchor: range.start, goal: null },
      text,
      cursor: range.end - 1,
    });
  }
  if (parsed.kind !== "command") return done({ state, text, cursor });

  const apply = (op: string, forceLinewise = linewise) =>
    done(
      applyOperator(
        state,
        text,
        cursor,
        op,
        low,
        forceLinewise ? high : charEnd,
        forceLinewise,
      ),
    );

  switch (parsed.key) {
    case "o":
    case "O":
      return done({
        state: { ...state, anchor: cursor },
        text,
        cursor: state.anchor,
      });
    case "v":
    case "V": {
      const mode = parsed.key === "v" ? "visual" : "visual-line";
      if (state.mode === mode) {
        return done({
          state: { ...state, mode: "normal", goal: null },
          text,
          cursor: clampNormal(text, cursor),
        });
      }
      return done({ state: { ...state, mode }, text, cursor });
    }
    case "d":
    case "x":
      return apply("d");
    case "X":
    case "D":
      return apply("d", true);
    case "y":
      return apply("y");
    case "Y":
      return apply("y", true);
    case "c":
    case "s":
      return apply("c");
    case "S":
    case "C":
      return apply("c", true);
    case "~":
    case "u":
    case "U":
    case ">":
    case "<":
    case "J":
      return apply(parsed.key);
    case "p":
    case "P": {
      const register = state.register;
      const removed = applyOperator(
        state,
        text,
        cursor,
        "d",
        low,
        linewise ? high : charEnd,
        linewise,
      );
      const pasted = put(
        { ...removed.state, register },
        removed.text,
        removed.cursor,
        // After deleting whole lines the cursor sits on the line that followed them.
        linewise || removed.cursor >= low,
        parsed.count ?? 1,
      );
      return done({
        ...pasted,
        state: { ...pasted.state, register: removed.state.register },
      });
    }
    case "<C-d>":
    case "<C-u>": {
      const m = evalMotion(
        text,
        cursor,
        { key: parsed.key === "<C-d>" ? "j" : "k" },
        HALF_PAGE,
        state,
        false,
      );
      return done({
        state: { ...state, goal: m?.goal ?? null },
        text,
        cursor: clampNormal(text, m?.pos ?? cursor),
      });
    }
    case "/":
    case "?":
      return done(
        { state: { ...state, mode: "normal" }, text, cursor },
        { type: "search" },
      );
    case "n":
    case "N":
      return done(
        { state: { ...state, mode: "normal" }, text, cursor },
        {
          type: "searchNext",
          count: parsed.count ?? 1,
          backward: parsed.key === "N",
        },
      );
  }
  return done({ state, text, cursor });
}

/** Handles one key in the given state; see the module docstring. */
export function vimKey(
  state: VimState,
  text: string,
  cursor: number,
  rawKey: string,
): VimResult {
  const skip: VimResult = { handled: false, state, text, cursor };

  if (state.mode === "insert") {
    if (!ESCAPE_KEYS.has(rawKey)) return skip;
    const back = Math.max(lineStart(text, cursor), cursor - 1);
    return {
      handled: true,
      state: { ...state, mode: "normal", pending: [], goal: null },
      text,
      cursor: clampNormal(text, back),
    };
  }

  if (ESCAPE_KEYS.has(rawKey)) {
    if (state.pending.length) {
      return { handled: true, state: { ...state, pending: [] }, text, cursor };
    }
    return {
      handled: true,
      state: { ...state, mode: "normal", goal: null },
      text,
      cursor: clampNormal(text, cursor),
    };
  }

  // After `r` or `f` the next key is a character, not a motion.
  const awaitsChar = ["r", ...FIND_KEYS].includes(state.pending.at(-1) ?? "");
  const key = awaitsChar ? rawKey : (KEY_ALIASES[rawKey] ?? rawKey);
  if (key.startsWith("<C-")) {
    const known = ["<C-r>", "<C-d>", "<C-u>"];
    if (!known.includes(key)) return skip;
  } else if (key.length !== 1) {
    // Tab, function keys and the like keep their browser meaning.
    return skip;
  }

  const visual = state.mode === "visual" || state.mode === "visual-line";
  const tokens = [...state.pending, key];
  const parsed = parse(tokens, visual);
  if (parsed.kind === "incomplete") {
    return {
      handled: true,
      state: { ...state, pending: tokens },
      text,
      cursor,
    };
  }
  const cleared = { ...state, pending: [] };
  if (parsed.kind === "invalid") {
    return { handled: true, state: cleared, text, cursor };
  }
  return visual
    ? runVisual(cleared, text, cursor, parsed)
    : runNormal(cleared, text, cursor, parsed);
}
