import { describe, expect, it } from "vitest";

import { mixColor } from "@/features/expenses/mixColor";

describe("mixColor", () => {
  it("lays a share of the colour over the base", () => {
    expect(mixColor("#000000", "#ffffff", 0.5)).toBe("#808080");
    expect(mixColor("#d45b3e", "#ffffff", 1)).toBe("#d45b3e");
    expect(mixColor("#d45b3e", "#ffffff", 0)).toBe("#ffffff");
  });

  it("reads three-digit hex", () => {
    expect(mixColor("#f00", "#000", 1)).toBe("#ff0000");
  });

  it("returns a colour that is not hex unmixed", () => {
    expect(mixColor("rgb(1, 2, 3)", "#ffffff", 0.5)).toBe("rgb(1, 2, 3)");
    expect(mixColor("#d45b3e", "white", 0.5)).toBe("#d45b3e");
  });
});
