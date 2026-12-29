import { describe, expect, test } from "vitest";

import { parseQrLoginLink, qrLoginLink } from "@personal/shared/qrLogin";

describe("QR login link", () => {
  test("carries the code to the app", () => {
    expect(parseQrLoginLink(qrLoginLink("a-B_9/+="))).toBe("a-B_9/+=");
  });

  test("anything else scanned is not a QR login", () => {
    expect(parseQrLoginLink("https://example.com/?code=x")).toBeNull();
    expect(parseQrLoginLink("djangopersonal://qr-login")).toBeNull();
    expect(parseQrLoginLink("djangopersonal://task?code=x")).toBeNull();
  });
});
