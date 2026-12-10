import {
  daysInMonth,
  leadingBlankDays,
  monthKeyOf,
  type MonthKey,
} from "@personal/shared/expenseMonth";

const WEEK = 7;

/** The days selected in a Counter's calendar: local midnights by `dayKey`. */
export type DaySelection = ReadonlyMap<string, Date>;

export const NO_DAYS: DaySelection = new Map();

/** A local calendar day as `yyyy-mm-d`, the key entries are grouped by. */
export function dayKey(month: MonthKey, day: number): string {
  return `${month}-${day}`;
}

/** The `dayKey` of the local day a moment falls on. */
export function dayKeyOf(at: Date): string {
  return dayKey(monthKeyOf(at), at.getDate());
}

/**
 * The day of `month` under a point of its day grid (weeks of seven square
 * cells, `width` wide, the 1st after the leading blanks), or `null` over a
 * blank cell or outside the grid.
 */
export function dayAtPoint(
  x: number,
  y: number,
  width: number,
  month: MonthKey,
): number | null {
  if (width <= 0 || x < 0 || y < 0 || x >= width) return null;
  const cell = width / WEEK;
  const index = Math.floor(y / cell) * WEEK + Math.floor(x / cell);
  const day = index - leadingBlankDays(month) + 1;
  return day >= 1 && day <= daysInMonth(month) ? day : null;
}

/**
 * The moment a new entry gets on a chosen day: that day at the current time,
 * so today's is now, like "+1", and each day's entry stays on that day.
 */
export function atTimeOfDay(day: Date, now: Date): Date {
  const at = new Date(now);
  at.setFullYear(day.getFullYear(), day.getMonth(), day.getDate());
  return at;
}

/** Polish plural for a number of days: 1 dzień, 2 dni. */
export function dayCountLabel(count: number): string {
  return count === 1 ? "1 dzień" : `${count} dni`;
}
