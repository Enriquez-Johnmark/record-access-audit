import { useMutation, useQuery } from "@tanstack/react-query"

import { api, ApiError } from "@/api/client"
import type { DemoLoginRequest, DemoStatus } from "@/api/types"
import { demoKeys } from "@/app/query-keys"

/** The demo's status, or null outside demo mode (the API has no such route). */
export function useDemo() {
  return useQuery({
    queryKey: demoKeys.status(),
    queryFn: async () => {
      try {
        return await api<DemoStatus>("GET", "/api/demo")
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null
        throw error
      }
    },
    // The day's live summaries and the next reset move on their own.
    refetchInterval: (query) => (query.state.data ? 30_000 : false),
    staleTime: 15_000,
  })
}

/** K2: logs in with a demo account's email and the demo password, with no
 *  email; the API refuses any other pair (K9). A new page load, so every
 *  query starts afresh. */
export function useDemoLogin() {
  return useMutation({
    mutationFn: (login: DemoLoginRequest) => api<{ who: string }>("POST", "/api/demo/login", login),
    onSuccess: ({ who }) => location.assign(who === "patient" ? "/report" : "/"),
  })
}

/** K5: a fresh demo for everyone; it logs everyone out, so back to the login page. */
export function useResetDemo() {
  return useMutation({
    mutationFn: () => api("POST", "/api/demo/reset"),
    onSuccess: () => location.assign("/login"),
  })
}
