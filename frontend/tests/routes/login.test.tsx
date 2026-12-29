/** The login page's QR login: the browser shows a code and signs in once the app approves it. */

import { cleanup, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";

import { useAuthStore } from "@personal/shared/stores/auth";

import { renderApp } from "../renderApp";

vi.mock("@personal/shared/qrLogin", async (importOriginal) => ({
  ...(await importOriginal<object>()),
  QR_LOGIN_POLL_MS: 5,
}));

function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function fakeServer(statuses: string[]) {
  const started: string[] = [];
  const polls: unknown[] = [];
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/auth/qr/") {
        started.push(`code-${started.length + 1}`);
        return jsonResponse(
          {
            code: started.at(-1),
            poll_secret: `secret-${started.length}`,
            expires_at: "2026-12-01T12:02:00Z",
          },
          201,
        );
      }
      if (url === "/api/v1/auth/qr/poll/") {
        polls.push(JSON.parse(String(init?.body)));
        const status = statuses.shift() ?? "pending";
        return jsonResponse(
          status === "approved"
            ? { status, access: "qr-access", refresh: "qr-refresh" }
            : { status },
        );
      }
      if (url === "/api/v1/auth/me/")
        return jsonResponse({ id: "1", username: "member" });
      if (url.startsWith("/api/v1/timer/"))
        return jsonResponse({
          entry: null,
          server_now: "2026-12-01T12:00:00Z",
        });
      return jsonResponse([]);
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return { started, polls };
}

describe("QR login", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  test("signs in as the user who approved the code in the app", async () => {
    const { polls } = fakeServer(["pending", "approved"]);
    const user = userEvent.setup();
    renderApp("/login", { authenticated: false });

    await user.click(
      await screen.findByRole("button", {
        name: "Zaloguj kodem QR z aplikacji",
      }),
    );

    expect(
      await screen.findByRole("img", { name: "Kod QR do logowania" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(useAuthStore.getState().user?.username).toBe("member"),
    );
    expect(useAuthStore.getState().access).toBe("qr-access");
    expect(polls[0]).toEqual({ poll_secret: "secret-1" });
  });

  test("an expired code is replaced by a new one", async () => {
    const { started } = fakeServer(["expired"]);
    const user = userEvent.setup();
    renderApp("/login", { authenticated: false });

    await user.click(
      await screen.findByRole("button", {
        name: "Zaloguj kodem QR z aplikacji",
      }),
    );

    await waitFor(() => expect(started).toEqual(["code-1", "code-2"]));
    expect(useAuthStore.getState().user).toBeNull();
  });
});
