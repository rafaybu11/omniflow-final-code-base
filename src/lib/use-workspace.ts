import { useQuery } from "@tanstack/react-query";
import { useServerFn } from "@tanstack/react-start";
import { getWorkspace, type Workspace } from "./omniflow.functions";

export function useWorkspace() {
  const fetchWorkspace = useServerFn(getWorkspace);
  return useQuery<Workspace>({
    queryKey: ["workspace"],
    queryFn: () => fetchWorkspace(),
    staleTime: 10_000,
    retry: 2,
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 8000),
    refetchOnWindowFocus: false,
    refetchOnReconnect: true,
  });
}
