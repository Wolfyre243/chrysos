import { apiSlice } from "@/state/api-slice";

import type { HealthStatusDTO } from "../health.dto";

export const healthApiSlice = apiSlice.injectEndpoints({
  endpoints: (builder) => ({
    getReadiness: builder.query<HealthStatusDTO, void>({
      // Without a timeout, a server that hangs would never count as down.
      query: () => ({ url: "/health/ready", timeout: 10_000 }),
    }),
  }),
});

export const { useGetReadinessQuery } = healthApiSlice;
