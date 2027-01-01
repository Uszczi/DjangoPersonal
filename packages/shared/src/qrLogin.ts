/**
 * The text a QR login's code travels in, from the browser's QR code to the app.
 *
 * It is a link into the mobile app (its `djangopersonal` scheme), so the phone's
 * own camera app opens the confirmation screen too, not only the app's scanner.
 */

const SCHEME = "djangopersonal:";
const PATH = "qr-login";

/** The link a browser shows as its QR code. */
export function qrLoginLink(code: string): string {
  return `${SCHEME}//${PATH}?code=${encodeURIComponent(code)}`;
}

/** The code in a scanned text, or `null` when it is not a QR login link. */
export function parseQrLoginLink(text: string): string | null {
  const match = /^djangopersonal:\/\/+qr-login\/?\?(.*)$/.exec(text.trim());
  if (!match) return null;
  const code = new URLSearchParams(match[1]).get("code");
  return code ? code : null;
}

/** How often the browser asks whether its QR code was approved. */
export const QR_LOGIN_POLL_MS = 2000;
