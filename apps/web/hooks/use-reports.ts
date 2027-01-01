import { useQuery } from "@tanstack/react-query"

import { request, type ReportListItem } from "@/lib/reports"

export function useReports() {
  return useQuery({
    queryKey: ["reports"],
    queryFn: () => request<ReportListItem[]>("/api/reports"),
    refetchInterval: ({ state }) =>
      state.data?.some((report) => report.status === "writing") ? 3000 : false,
  })
}
