import { useEffect, useState } from "react";

import { api } from "@personal/shared/api";
import { apiErrorMessage } from "@personal/shared/apiErrorMessage";
import { QR_LOGIN_POLL_MS } from "@personal/shared/qrLogin";
import { useAuthStore } from "@personal/shared/stores/auth";

/** How many codes in a row are shown before the page waits for a click (about 10 minutes). */
const MAX_CODES = 5;

export type QrLoginState =
  | { kind: "loading" }
  | { kind: "showing"; code: string }
  | { kind: "stopped" }
  | { kind: "error"; message: string };

/**
 * Runs a QR login: asks for a code, polls until the app approves it, then
 * signs in and calls `onSignedIn`. An expired code is replaced by a new one,
 * up to {@link MAX_CODES} times; after that `restart` starts again.
 */
export function useQrLogin(onSignedIn: () => void) {
  const signIn = useAuthStore((state) => state.signInWithTokens);
  const [state, setState] = useState<QrLoginState>({ kind: "loading" });
  const [round, setRound] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let codes = 0;

    async function fail(error: unknown) {
      const message = await apiErrorMessage(error);
      if (!cancelled) setState({ kind: "error", message });
    }

    const wait = (step: () => Promise<void>) => {
      timer = setTimeout(() => step().catch(fail), QR_LOGIN_POLL_MS);
    };

    async function start() {
      if (codes >= MAX_CODES) {
        setState({ kind: "stopped" });
        return;
      }
      codes += 1;
      setState({ kind: "loading" });
      const started = await api.authQrCreate();
      if (cancelled) return;
      setState({ kind: "showing", code: started.code });
      wait(() => poll(started.pollSecret));
    }

    async function poll(pollSecret: string) {
      const status = await api.authQrPoll({ qrLoginPoll: { pollSecret } });
      if (cancelled) return;
      if (status.status === "approved" && status.access && status.refresh) {
        await signIn(status.access, status.refresh);
        if (!cancelled) onSignedIn();
      } else if (status.status === "pending") {
        wait(() => poll(pollSecret));
      } else {
        await start();
      }
    }

    start().catch(fail);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [round, signIn, onSignedIn]);

  return { state, restart: () => setRound((value) => value + 1) };
}
