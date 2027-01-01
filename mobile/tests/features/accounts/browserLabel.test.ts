import { describe, expect, test } from "vitest";

import { browserLabel } from "@/features/accounts/browserLabel";

describe("browserLabel", () => {
  test("names the browser and the system", () => {
    expect(
      browserLabel(
        "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0",
      ),
    ).toBe("Firefox, Linux");
    expect(
      browserLabel(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36 Edg/140.0",
      ),
    ).toBe("Edge, Windows");
    expect(
      browserLabel(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
      ),
    ).toBe("Safari, macOS");
  });

  test("an unknown agent still gets a label", () => {
    expect(browserLabel("")).toBe("Nieznana przeglądarka");
  });
});
