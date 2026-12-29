/**
 * Plain-string helpers for the Vim engine: lines, words and paired
 * delimiters, all as offsets into the text.
 */

const WORD = /[\p{L}\p{N}_]/u;

/** 0 for whitespace (and past either end), 1 for word characters, 2 for punctuation. */
export function charClass(ch: string | undefined): 0 | 1 | 2 {
  if (ch === undefined || /\s/.test(ch)) return 0;
  return WORD.test(ch) ? 1 : 2;
}

export function lineStart(text: string, pos: number): number {
  if (pos <= 0) return 0;
  return text.lastIndexOf("\n", pos - 1) + 1;
}

/** The offset of the line's `\n`, or the end of the text on the last line. */
export function lineEnd(text: string, pos: number): number {
  const i = text.indexOf("\n", pos);
  return i < 0 ? text.length : i;
}

/** Where a block cursor can stand on this line: its last character, or its start when empty. */
export function lastCharPos(text: string, pos: number): number {
  const start = lineStart(text, pos);
  const end = lineEnd(text, pos);
  return end > start ? end - 1 : start;
}

/** Normal mode never leaves the cursor on a line's `\n` (except on an empty line). */
export function clampNormal(text: string, pos: number): number {
  const p = Math.max(0, Math.min(pos, text.length));
  return Math.min(p, lastCharPos(text, p));
}

export function firstNonBlank(text: string, pos: number): number {
  let i = lineStart(text, pos);
  const end = lineEnd(text, pos);
  while (i < end && (text[i] === " " || text[i] === "\t")) i++;
  return Math.min(i, lastCharPos(text, pos));
}

export function leadingWhitespace(text: string, pos: number): string {
  const start = lineStart(text, pos);
  const end = lineEnd(text, pos);
  let i = start;
  while (i < end && (text[i] === " " || text[i] === "\t")) i++;
  return text.slice(start, i);
}

/** The start of the line `delta` lines away, stopping at the first or last line. */
export function moveLines(text: string, pos: number, delta: number): number {
  let start = lineStart(text, pos);
  for (let i = 0; i < delta; i++) {
    const end = lineEnd(text, start);
    if (end >= text.length) break;
    start = end + 1;
  }
  for (let i = 0; i > delta; i--) {
    if (start === 0) break;
    start = lineStart(text, start - 1);
  }
  return start;
}

export function column(text: string, pos: number): number {
  return pos - lineStart(text, pos);
}

/** `w`: the start of the next word; an empty line counts as a word. */
export function nextWordStart(text: string, pos: number): number {
  const n = text.length;
  if (pos >= n) return n;
  let i = pos;
  const cls = charClass(text[i]);
  if (cls !== 0) while (i < n && charClass(text[i]) === cls) i++;
  while (i < n && charClass(text[i]) === 0) {
    if (text[i] === "\n" && text[i + 1] === "\n") return i + 1;
    i++;
  }
  return i;
}

/** `e`: the last character of this or the next word. */
export function wordEnd(text: string, pos: number): number {
  const n = text.length;
  let i = pos + 1;
  while (i < n && charClass(text[i]) === 0) i++;
  if (i >= n) return Math.max(0, n - 1);
  const cls = charClass(text[i]);
  while (i + 1 < n && charClass(text[i + 1]) === cls) i++;
  return i;
}

/** `b`: the start of this or the previous word. */
export function prevWordStart(text: string, pos: number): number {
  let i = pos - 1;
  while (i > 0 && charClass(text[i]) === 0) {
    if (text[i] === "\n" && text[i - 1] === "\n") return i;
    i--;
  }
  if (i <= 0) return 0;
  const cls = charClass(text[i]);
  while (i > 0 && charClass(text[i - 1]) === cls) i--;
  return i;
}

/** `}`: the next empty line after this paragraph (or the end of the text). */
export function nextParagraph(text: string, pos: number): number {
  let start = lineStart(text, pos);
  // Leave the empty lines we stand on, then find the next one.
  let seenText = false;
  for (;;) {
    const end = lineEnd(text, start);
    const empty = end === start;
    if (!empty) seenText = true;
    else if (seenText) return start;
    if (end >= text.length) return text.length;
    start = end + 1;
  }
}

/** `{`: the previous empty line before this paragraph (or the start of the text). */
export function prevParagraph(text: string, pos: number): number {
  let start = lineStart(text, pos);
  let seenText = false;
  for (;;) {
    const empty = lineEnd(text, start) === start;
    if (!empty) seenText = true;
    else if (seenText) return start;
    if (start === 0) return 0;
    start = lineStart(text, start - 1);
  }
}

export type Range = { start: number; end: number };

/** `iw` / `aw` around `pos`, never crossing a line break. */
export function wordObject(text: string, pos: number, around: boolean): Range {
  const lineS = lineStart(text, pos);
  const lineE = lineEnd(text, pos);
  if (lineS === lineE) return { start: lineS, end: lineE };
  const p = Math.min(pos, lineE - 1);
  const cls = charClass(text[p]);
  let start = p;
  let end = p + 1;
  while (start > lineS && charClass(text[start - 1]) === cls) start--;
  while (end < lineE && charClass(text[end]) === cls) end++;
  if (!around || cls === 0) return { start, end };
  let trailing = end;
  while (trailing < lineE && charClass(text[trailing]) === 0) trailing++;
  if (trailing > end) return { start, end: trailing };
  let leading = start;
  while (leading > lineS && charClass(text[leading - 1]) === 0) leading--;
  return { start: leading, end };
}

/** `i"` / `a"` on the current line: the pair around the cursor, else the next one. */
export function quoteObject(
  text: string,
  pos: number,
  quote: string,
  around: boolean,
): Range | null {
  const lineS = lineStart(text, pos);
  const lineE = lineEnd(text, pos);
  const quotes: number[] = [];
  for (let i = lineS; i < lineE; i++) {
    if (text[i] === quote && text[i - 1] !== "\\") quotes.push(i);
  }
  for (let i = 0; i + 1 < quotes.length; i += 2) {
    const open = quotes[i];
    const close = quotes[i + 1];
    if (pos <= close) {
      return around
        ? { start: open, end: close + 1 }
        : { start: open + 1, end: close };
    }
  }
  return null;
}

/** `i(` / `a(` and friends: the innermost pair enclosing the cursor. */
export function bracketObject(
  text: string,
  pos: number,
  open: string,
  close: string,
  around: boolean,
): Range | null {
  let start = -1;
  if (text[pos] === open) start = pos;
  else {
    let depth = 0;
    for (let i = text[pos] === close ? pos - 1 : pos; i >= 0; i--) {
      if (text[i] === close) depth++;
      else if (text[i] === open) {
        if (depth === 0) {
          start = i;
          break;
        }
        depth--;
      }
    }
  }
  if (start < 0) return null;
  let depth = 0;
  for (let i = start + 1; i < text.length; i++) {
    if (text[i] === open) depth++;
    else if (text[i] === close) {
      if (depth === 0) {
        return around ? { start, end: i + 1 } : { start: start + 1, end: i };
      }
      depth--;
    }
  }
  return null;
}
