import type { ErrorBody } from "@/types/error.types";

export interface HealthStatusDTO {
  status: "ok";
}

export type DependencyStatus = "ok" | "failed";

/** The 503 the readiness route sends when a dependency is down. */
export interface NotReadyDTO extends ErrorBody<
  Record<string, DependencyStatus>
> {
  code: "not_ready";
}
