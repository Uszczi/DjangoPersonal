import { useNavigate } from "@tanstack/react-router";
import { useCallback } from "react";

import { Button } from "@/design-system";
import { qrLoginLink } from "@personal/shared/qrLogin";

import { QrCode } from "./QrCode";
import { useQrLogin } from "./useQrLogin";

/** Signing in by scanning a QR code with the mobile app, where the user is already signed in. */
export function QrLoginPanel() {
  const navigate = useNavigate();
  const onSignedIn = useCallback(() => void navigate({ to: "/" }), [navigate]);
  const { state, restart } = useQrLogin(onSignedIn);

  return (
    <div className="flex flex-col items-center gap-3 text-center">
      <p className="text-[13px] text-ink-soft">
        Otwórz aplikację na telefonie, w zakładce Konto wybierz „Zaloguj
        przeglądarkę” i zeskanuj kod.
      </p>
      <div className="flex aspect-square w-full max-w-[240px] items-center justify-center">
        {state.kind === "showing" && (
          <QrCode value={qrLoginLink(state.code)} label="Kod QR do logowania" />
        )}
        {state.kind === "loading" && (
          <p className="text-[13px] text-muted" role="status">
            Przygotowywanie kodu…
          </p>
        )}
        {state.kind === "stopped" && (
          <Button variant="secondary" type="button" onClick={restart}>
            Pokaż nowy kod
          </Button>
        )}
        {state.kind === "error" && (
          <div className="flex flex-col items-center gap-3">
            <p className="text-[13px] text-danger" role="alert">
              {state.message}
            </p>
            <Button variant="secondary" type="button" onClick={restart}>
              Spróbuj ponownie
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
