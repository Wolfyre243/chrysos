import type { ErrorBody } from "@/types/error.types";

/**
 * The server's own error body from an RTK Query `error`, or `null` when the
 * server never answered. A proxy that can't reach the server answers with a
 * status too, but without this body.
 */
export function getErrorBody(error: unknown): ErrorBody | null {
  if (typeof error !== "object" || error === null || !("data" in error)) {
    return null;
  }
  const { data } = error;
  const isErrorBody =
    typeof data === "object" &&
    data !== null &&
    "code" in data &&
    "message" in data &&
    "details" in data;
  return isErrorBody ? (data as ErrorBody) : null;
}
