import { describe, expect, test } from "vitest";

import {
  initialVimState,
  vimKey,
  vimSelection,
  type VimState,
} from "@/vim/vim";

/** "<Esc>" style names to the keys the engine sees; everything else is one key per character. */
function tokens(keys: string): string[] {
  const names: Record<string, string> = {
    Esc: "Escape",
    CR: "Enter",
    BS: "Backspace",
  };
  const out: string[] = [];
  for (let i = 0; i < keys.length; i++) {
    if (keys[i] === "<") {
      const close = keys.indexOf(">", i);
      if (close > i + 1) {
        const name = keys.slice(i + 1, close);
        out.push(names[name] ?? (name.startsWith("C-") ? `<${name}>` : name));
        i = close;
        continue;
      }
    }
    out.push(keys[i]);
  }
  return out;
}

/**
 * Types `keys` into `text` with the cursor at the `|`. Insert-mode keys the
 * engine leaves alone are typed like a textarea would. Returns the text with
 * `|` at the cursor.
 */
function run(source: string, keys: string, start?: VimState) {
  let cursor = source.indexOf("|");
  let text = source.replace("|", "");
  let state = start ?? initialVimState();
  const actions = [];
  for (const key of tokens(keys)) {
    const result = vimKey(state, text, cursor, key);
    if (!result.handled) {
      if (state.mode !== "insert") throw new Error(`unhandled ${key}`);
      const typed = key === "Enter" ? "\n" : key;
      if (key === "Backspace") {
        text = text.slice(0, cursor - 1) + text.slice(cursor);
        cursor--;
      } else {
        text = text.slice(0, cursor) + typed + text.slice(cursor);
        cursor += typed.length;
      }
      continue;
    }
    ({ state, text, cursor } = result);
    if (result.action) actions.push(result.action);
  }
  return {
    out: `${text.slice(0, cursor)}|${text.slice(cursor)}`,
    state,
    actions,
  };
}

const out = (source: string, keys: string) => run(source, keys).out;

describe("motions", () => {
  test("h j k l with counts", () => {
    expect(out("|abc\ndef", "ll")).toBe("ab|c\ndef");
    expect(out("|abc\ndef", "5l")).toBe("ab|c\ndef");
    expect(out("ab|c\ndef", "j")).toBe("abc\nde|f");
    expect(out("abc\nde|f", "kh")).toBe("a|bc\ndef");
  });

  test("j keeps the goal column across a short line", () => {
    expect(out("abc|d\nx\nabcdef", "jj")).toBe("abcd\nx\nabc|def");
  });

  test("words", () => {
    expect(out("|foo bar.baz", "w")).toBe("foo |bar.baz");
    expect(out("|foo bar.baz", "ww")).toBe("foo bar|.baz");
    expect(out("|foo bar", "e")).toBe("fo|o bar");
    expect(out("foo ba|r", "b")).toBe("foo |bar");
    expect(out("foo\n\n|bar", "b")).toBe("foo\n|\nbar");
  });

  test("line starts and ends", () => {
    expect(out("  ab|cd", "0")).toBe("|  abcd");
    expect(out("  ab|cd", "^")).toBe("  |abcd");
    expect(out("|abcd\nx", "$")).toBe("abc|d\nx");
  });

  test("gg, G and a line number", () => {
    expect(out("a\nb\n|c", "gg")).toBe("|a\nb\nc");
    expect(out("|a\nb\n  c", "G")).toBe("a\nb\n  |c");
    expect(out("|a\nb\nc", "2G")).toBe("a\n|b\nc");
  });

  test("paragraphs", () => {
    expect(out("|a\nb\n\nc", "}")).toBe("a\nb\n|\nc");
    expect(out("a\n\nb\n|c", "{")).toBe("a\n|\nb\nc");
  });

  test("f t F T ; ,", () => {
    expect(out("|a,b,c", "f,")).toBe("a|,b,c");
    expect(out("|a,b,c", "f,;")).toBe("a,b|,c");
    expect(out("|a,b,c", "t,")).toBe("|a,b,c");
    expect(out("|ab,c", "t,")).toBe("a|b,c");
    expect(out("a,b,|c", "F,")).toBe("a,b|,c");
    expect(out("a,b,|c", "T,")).toBe("a,b,|c");
    expect(out("|a,b,c", "2f,")).toBe("a,b|,c");
    expect(out("|abc", "fz")).toBe("|abc");
  });

  test("arrow keys move like hjkl", () => {
    expect(out("|ab\ncd", "<ArrowRight><ArrowDown>")).toBe("ab\nc|d");
  });
});

describe("editing", () => {
  test("x X and counts", () => {
    expect(out("|abc", "x")).toBe("|bc");
    expect(out("|abcd", "2x")).toBe("|cd");
    expect(out("ab|c", "x")).toBe("a|b");
    expect(out("ab|c", "X")).toBe("a|c");
  });

  test("dd removes lines and p puts them back below", () => {
    expect(out("|a\nb\nc", "dd")).toBe("|b\nc");
    expect(out("a\nb\n|c", "dd")).toBe("a\n|b");
    expect(out("|a\nb\nc", "2dd")).toBe("|c");
    expect(out("|a\nb\nc", "ddp")).toBe("b\n|a\nc");
    expect(out("a\n|b", "ddP")).toBe("|b\na");
  });

  test("d with motions and text objects", () => {
    expect(out("|foo bar", "dw")).toBe("|bar");
    expect(out("foo |bar\nbaz", "dw")).toBe("foo| \nbaz");
    expect(out("|foo bar baz", "d2w")).toBe("|baz");
    expect(out("|foo bar baz", "2dw")).toBe("|baz");
    expect(out("ab|cd", "d$")).toBe("a|b");
    expect(out("ab|cd", "D")).toBe("a|b");
    expect(out("a\n|b\nc\nd", "dj")).toBe("a\n|d");
    expect(out("a\nb\n|c", "dgg")).toBe("|");
    expect(out("x foo|bar y", "diw")).toBe("x | y");
    expect(out("x foo|bar y", "daw")).toBe("x |y");
    expect(out('say "he|llo" now', 'di"')).toBe('say "|" now');
    expect(out("f(a, |b)", "da(")).toBe("|f");
    expect(out("[a [|b] c]", "di[")).toBe("[a [|] c]");
    expect(out("|a,b,c", "dt,")).toBe("|,b,c");
    expect(out("|a,b,c", "df,")).toBe("|b,c");
  });

  test("c changes and enters insert mode", () => {
    const { out: text, state } = run("|foo bar", "cw");
    expect(text).toBe("| bar");
    expect(state.mode).toBe("insert");
    expect(out("|foo bar", "cwbaz<Esc>")).toBe("ba|z bar");
    expect(out("  a|bc\nd", "ccx<Esc>")).toBe("  |x\nd");
    expect(out("a|bc", "Cx<Esc>")).toBe("a|x");
    expect(out("|abc", "sx<Esc>")).toBe("|xbc");
  });

  test("y yanks without changing the text", () => {
    expect(out("|ab\ncd", "yyjp")).toBe("ab\ncd\n|ab");
    expect(out("|foo bar", "ywP")).toBe("foo| foo bar");
    expect(out("|foo bar", "yiw$p")).toBe("foo barfo|o");
  });

  test("p puts characters after the cursor and P before", () => {
    expect(out("|ab", "xp")).toBe("b|a");
    expect(out("a|b", "xP")).toBe("|ba");
    expect(out("|ab", "x3p")).toBe("baa|a");
  });

  test("r ~ J", () => {
    expect(out("|abc", "rx")).toBe("|xbc");
    expect(out("|abc", "2rx")).toBe("x|xc");
    expect(out("|abc", "5rx")).toBe("|abc");
    expect(out("|aBc", "3~")).toBe("Ab|C");
    expect(out("|a\n  b\nc", "J")).toBe("a| b\nc");
    expect(out("|a\nb\nc", "3J")).toBe("a b| c");
  });

  test("> and < indent whole lines", () => {
    expect(out("|a\nb", ">j")).toBe("  |a\n  b");
    expect(out("  |a", "<<")).toBe("|a");
  });
});

describe("insert mode", () => {
  test("i a I A o O open insert mode at the right place", () => {
    expect(out("a|b", "ix<Esc>")).toBe("a|xb");
    expect(out("a|b", "ax<Esc>")).toBe("ab|x");
    expect(out("  a|b", "Ix<Esc>")).toBe("  |xab");
    expect(out("a|b", "Ax<Esc>")).toBe("ab|x");
    expect(out("  a|b\nc", "ox<Esc>")).toBe("  ab\n  |x\nc");
    expect(out("a\n|b", "Ox<Esc>")).toBe("a\n|x\nb");
  });

  test("leaves typing to the browser and Escape steps back one", () => {
    const { state } = run("|", "i");
    expect(vimKey(state, "", 0, "q").handled).toBe(false);
    expect(vimKey(state, "", 0, "Enter").handled).toBe(false);
    expect(out("|", "ihello<Esc>")).toBe("hell|o");
  });
});

describe("visual mode", () => {
  test("v selects characters and d deletes them", () => {
    expect(out("|abcd", "vld")).toBe("|cd");
    expect(out("ab|cd", "vhhd")).toBe("|d");
  });

  test("V selects lines", () => {
    expect(out("a\n|b\nc\nd", "Vjd")).toBe("a\n|d");
    expect(out("|a\nb", "Vyjp")).toBe("a\nb\n|a");
  });

  test("text objects, case and indent", () => {
    expect(out("x foo|bar y", "viwU")).toBe("x |FOOBAR y");
    expect(out("|ab\ncd", "Vj>")).toBe("  |ab\n  cd");
    expect(out("|abc", "vlc<Esc>")).toBe("|c");
  });

  test("p replaces the selection and keeps what it replaced", () => {
    const { out: text, state } = run("|foo bar", "yiwwviwp");
    expect(text).toBe("foo fo|o");
    expect(state.register?.text).toBe("bar");
  });

  test("Escape leaves visual mode", () => {
    const { state } = run("|abc", "vl<Esc>");
    expect(state.mode).toBe("normal");
  });

  test("the selection covers the characters under both ends", () => {
    const { state } = run("|abcd", "v");
    expect(vimSelection(state, "abcd", 2)).toEqual({
      start: 0,
      end: 3,
      backward: false,
    });
    expect(vimSelection(initialVimState(), "ab\n", 1)).toEqual({
      start: 1,
      end: 2,
      backward: false,
    });
  });
});

describe("pending keys and actions", () => {
  test("a partial command waits and Escape drops it", () => {
    expect(run("|abc", "d2").state.pending).toEqual(["d", "2"]);
    expect(run("|abc", "d<Esc>x").out).toBe("|bc");
    expect(run("|abc", "dz").state.pending).toEqual([]);
  });

  test("normal mode swallows unknown printable keys", () => {
    expect(vimKey(initialVimState(), "abc", 0, "Q").handled).toBe(true);
    expect(vimKey(initialVimState(), "abc", 0, "Tab").handled).toBe(false);
    expect(vimKey(initialVimState(), "abc", 0, "<C-f>").handled).toBe(false);
  });

  test("undo, redo and search are left to the editor", () => {
    expect(run("|abc", "2u").actions).toEqual([{ type: "undo", count: 2 }]);
    expect(run("|abc", "<C-r>").actions).toEqual([{ type: "redo", count: 1 }]);
    expect(run("|abc", "/").actions).toEqual([{ type: "search" }]);
    expect(run("|abc", "N").actions).toEqual([
      { type: "searchNext", count: 1, backward: true },
    ]);
    expect(run("x fo|o y", "*").actions).toEqual([
      { type: "search", query: "foo" },
    ]);
  });
});
