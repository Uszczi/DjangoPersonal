import { describe, expect, it } from "vitest";

import {
  atTimeOfDay,
  dayAtPoint,
  dayCountLabel,
  dayKey,
  dayKeyOf,
} from "@/features/counters/daySelection";

// December 2026 starts on a Tuesday: one blank cell before the 1st.
const DECEMBER = "2026-12";
const WIDTH = 350; // 50 points a cell

describe("dayAtPoint", () => {
  it("finds the day under a point, after the leading blanks", () => {
    expect(dayAtPoint(75, 10, WIDTH, DECEMBER)).toBe(1);
    expect(dayAtPoint(10, 60, WIDTH, DECEMBER)).toBe(7);
    expect(dayAtPoint(349, 60, WIDTH, DECEMBER)).toBe(13);
  });

  it("is null over a blank cell or past the last day", () => {
    expect(dayAtPoint(10, 10, WIDTH, DECEMBER)).toBeNull();
    // Row 4 (y 200–250): 28, 29, 30, 31, then blanks.
    expect(dayAtPoint(175, 210, WIDTH, DECEMBER)).toBe(31);
    expect(dayAtPoint(225, 210, WIDTH, DECEMBER)).toBeNull();
  });

  it("is null outside the grid or before it is laid out", () => {
    expect(dayAtPoint(-1, 10, WIDTH, DECEMBER)).toBeNull();
    expect(dayAtPoint(WIDTH, 10, WIDTH, DECEMBER)).toBeNull();
    expect(dayAtPoint(75, -1, WIDTH, DECEMBER)).toBeNull();
    expect(dayAtPoint(75, 10, 0, DECEMBER)).toBeNull();
  });
});

describe("atTimeOfDay", () => {
  it("puts the current time of day on the chosen day", () => {
    const day = new Date(2026, 11, 3);
    const now = new Date(2026, 11, 10, 18, 31, 11, 369);

    expect(atTimeOfDay(day, now)).toEqual(
      new Date(2026, 11, 3, 18, 31, 11, 369),
    );
  });

  it("keeps the day when the month is shorter than now's day", () => {
    const day = new Date(2026, 1, 28);
    const now = new Date(2026, 2, 31, 9, 0);

    expect(atTimeOfDay(day, now)).toEqual(new Date(2026, 1, 28, 9, 0));
  });
});

describe("dayKey", () => {
  it("keys a moment by its local day", () => {
    expect(dayKeyOf(new Date(2026, 11, 3, 23, 59))).toBe(dayKey(DECEMBER, 3));
  });
});

describe("dayCountLabel", () => {
  it("says dzień for one and dni otherwise", () => {
    expect(dayCountLabel(1)).toBe("1 dzień");
    expect(dayCountLabel(2)).toBe("2 dni");
    expect(dayCountLabel(5)).toBe("5 dni");
  });
});
