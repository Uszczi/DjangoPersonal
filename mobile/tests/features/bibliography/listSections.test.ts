import { describe, expect, it } from "vitest";

import type { YearGroup, YearRow } from "@personal/shared/bibliographyYears";

import { yearSections } from "@/features/bibliography/listSections";

/** Rows are passed through untouched, so a placeholder stands in for each. */
function rows(count: number, tag: string): YearRow[] {
  return Array.from(
    { length: count },
    (_, index) =>
      ({ item: `${tag}-${index}`, attempt: null }) as unknown as YearRow,
  );
}

const planned: YearGroup = {
  key: "planned",
  label: "Planowane",
  rows: rows(2, "planned"),
  months: [],
};
const february = rows(1, "feb");
const january = rows(2, "jan");
const year: YearGroup = {
  key: "2026",
  label: "2026",
  rows: [...february, ...january],
  months: [
    { key: "2026-02", label: "luty", rows: february },
    { key: "2026-01", label: "styczeń", rows: january },
  ],
};

describe("yearSections", () => {
  it("gives a year one headerless section without dividers", () => {
    const sections = yearSections([year], false, new Set());

    expect(sections).toEqual([{ key: "2026", data: year.rows }]);
  });

  it("splits a year by month with dividers, the bar on its first month", () => {
    const sections = yearSections([year], true, new Set());

    expect(
      sections.map((section) => [
        section.key,
        section.month,
        section.year?.count,
      ]),
    ).toEqual([
      ["2026-02", "luty", 3],
      ["2026-01", "styczeń", undefined],
    ]);
  });

  it("shows a folded year as its bar alone", () => {
    const sections = yearSections([year], true, new Set(["2026"]));

    expect(sections).toEqual([
      { key: "2026", year: { key: "2026", label: "2026", count: 3 }, data: [] },
    ]);
  });

  it("folds the planned items under a bar, dividers or not", () => {
    for (const dividers of [false, true]) {
      const open = yearSections([planned], dividers, new Set());
      const folded = yearSections([planned], dividers, new Set(["planned"]));

      expect(open[0]).toMatchObject({ year: { count: 2 }, data: planned.rows });
      expect(folded[0]).toMatchObject({ year: { count: 2 }, data: [] });
    }
  });
});
