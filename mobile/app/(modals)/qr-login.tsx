import { CameraView, useCameraPermissions } from "expo-camera";
import { router, useLocalSearchParams } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@personal/shared/api";
import { apiErrorMessage, isNotFound } from "@personal/shared/apiErrorMessage";
import type { QrLoginDetails } from "@personal/shared/generated/api";
import { parseQrLoginLink } from "@personal/shared/qrLogin";

import { browserLabel } from "@/features/accounts/browserLabel";
import { Button } from "@/ui/Button";
import { card, common, form } from "@/ui/classes";

/**
 * Signs a browser in by its QR code: scan the code the web login page shows,
 * check which browser asks, then confirm. Opened from the Konto tab, or by the
 * phone's own camera app through the code's `djangopersonal://qr-login` link.
 */
export default function QrLoginScreen() {
  const params = useLocalSearchParams<{ code?: string }>();
  // A link opened while this screen is already up brings a new code: start over with it.
  return <QrLoginFlow key={params.code ?? ""} linkCode={params.code ?? null} />;
}

function QrLoginFlow({ linkCode }: { linkCode: string | null }) {
  const [code, setCode] = useState<string | null>(linkCode);

  return code === null ? (
    <Scanner onCode={setCode} />
  ) : (
    <Confirmation code={code} onScanAgain={() => setCode(null)} />
  );
}

/** Back to where the user came from; to Start when a link opened the app here. */
function close() {
  if (router.canGoBack()) router.back();
  else router.replace("/");
}

function Scanner({ onCode }: { onCode: (code: string) => void }) {
  const [permission, requestPermission] = useCameraPermissions();
  const [unknownCode, setUnknownCode] = useState(false);
  const insets = useSafeAreaInsets();
  // The camera reports the same code many times a second; act on it once.
  const handled = useRef(false);

  if (permission === null) {
    return (
      <View className={common.center}>
        <ActivityIndicator />
      </View>
    );
  }

  if (!permission.granted) {
    return (
      <View className={`${common.center} gap-4`}>
        <Text className="text-center text-sm text-ink">
          Aby zeskanować kod QR z przeglądarki, aplikacja potrzebuje dostępu do
          aparatu.
        </Text>
        <View className="flex-row">
          <Button
            label="Zezwól na aparat"
            onPress={() => void requestPermission()}
          />
        </View>
      </View>
    );
  }

  return (
    <View className={common.screen}>
      <CameraView
        style={{ flex: 1 }}
        facing="back"
        barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
        onBarcodeScanned={({ data }) => {
          if (handled.current) return;
          const scanned = parseQrLoginLink(data);
          if (scanned === null) {
            setUnknownCode(true);
            return;
          }
          handled.current = true;
          onCode(scanned);
        }}
      />
      <View
        className="gap-1 px-5 pt-5"
        style={{ paddingBottom: 20 + insets.bottom }}
      >
        <Text className="text-sm font-medium text-ink">
          Skieruj aparat na kod QR na stronie logowania w przeglądarce.
        </Text>
        {unknownCode && (
          <Text className={form.error}>
            To nie jest kod logowania DjangoPersonal.
          </Text>
        )}
      </View>
    </View>
  );
}

/** The step's message for a failed request: a gone code is the usual case, said plainly. */
async function failureMessage(error: unknown): Promise<string> {
  return isNotFound(error)
    ? "Ten kod QR wygasł albo został już użyty. Pokaż nowy w przeglądarce."
    : apiErrorMessage(error);
}

type Step =
  | { kind: "loading" }
  | { kind: "asking"; details: QrLoginDetails }
  | { kind: "approving"; details: QrLoginDetails }
  | { kind: "done" }
  | { kind: "error"; message: string };

function Confirmation({
  code,
  onScanAgain,
}: {
  code: string;
  onScanAgain: () => void;
}) {
  const [step, setStep] = useState<Step>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    api
      .authQrDescribe({ qrLoginCode: { code } })
      .then((details) => {
        if (!cancelled) setStep({ kind: "asking", details });
      })
      .catch(async (error: unknown) => {
        const message = await failureMessage(error);
        if (!cancelled) setStep({ kind: "error", message });
      });
    return () => {
      cancelled = true;
    };
  }, [code]);

  async function approve(details: QrLoginDetails) {
    setStep({ kind: "approving", details });
    try {
      await api.authQrApprove({ qrLoginCode: { code } });
      setStep({ kind: "done" });
    } catch (error) {
      setStep({ kind: "error", message: await failureMessage(error) });
    }
  }

  if (step.kind === "loading") {
    return (
      <View className={common.center}>
        <ActivityIndicator />
      </View>
    );
  }

  return (
    <ScrollView
      className={common.screen}
      contentContainerClassName={form.content}
    >
      {(step.kind === "asking" || step.kind === "approving") && (
        <View className={card.section}>
          <Text className={card.kicker}>LOGOWANIE PRZEGLĄDARKI</Text>
          <Text className={card.title}>Zalogować tę przeglądarkę?</Text>
          <Text className="text-sm text-ink">
            {browserLabel(step.details.userAgent)}
          </Text>
          <Text className={common.muted}>
            Adres IP: {step.details.clientAddress || "nieznany"}
          </Text>
          <Text className={form.hint}>
            Potwierdź tylko, jeśli to Twoja przeglądarka, a kod pochodzi z jej
            ekranu. Zyska ona pełny dostęp do konta.
          </Text>
          <View className="mt-2 flex-row gap-[9px]">
            <Button
              label="Anuluj"
              variant="secondary"
              disabled={step.kind === "approving"}
              onPress={close}
            />
            <Button
              label="Zaloguj"
              isBusy={step.kind === "approving"}
              onPress={() => void approve(step.details)}
            />
          </View>
        </View>
      )}
      {step.kind === "done" && (
        <View className={card.section}>
          <Text className={card.title}>Przeglądarka zalogowana</Text>
          <Text className={common.muted}>
            Za chwilę otworzy się w niej aplikacja.
          </Text>
          <View className="mt-2 flex-row">
            <Button label="Gotowe" onPress={close} />
          </View>
        </View>
      )}
      {step.kind === "error" && (
        <View className={card.section}>
          <Text className={form.error}>{step.message}</Text>
          <View className="mt-2 flex-row gap-[9px]">
            <Button label="Zamknij" variant="secondary" onPress={close} />
            <Button label="Skanuj ponownie" onPress={onScanAgain} />
          </View>
        </View>
      )}
    </ScrollView>
  );
}
