// Data from the server, kept fresh while Helo is working on something.
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "./api";

const WHILE_WORKING = 1500;

export const useMe = () =>
  useQuery({ queryKey: ["me"], queryFn: api.me, staleTime: 60_000, retry: (n, e) => !(e instanceof ApiError && e.status === 401) && n < 1 });

export const useDevices = () => useQuery({ queryKey: ["devices"], queryFn: api.devices });

export const useOverview = () =>
  useQuery({ queryKey: ["overview"], queryFn: api.overview, refetchInterval: (q) => (q.state.data?.jobs.length ? WHILE_WORKING : false) });

export const useLetter = (id: string, enabled = true) =>
  useQuery({ queryKey: ["letter", id], queryFn: () => api.letter(id), enabled, refetchInterval: (q) => (q.state.data?.jobs.length ? WHILE_WORKING : false) });

export const usePeople = () => useQuery({ queryKey: ["people"], queryFn: api.people, staleTime: 60_000 });

/** Only for whoever manages the household; the server refuses anybody else. */
export const useSignIns = (manages: boolean) => useQuery({ queryKey: ["sign-ins"], queryFn: api.signIns, enabled: manages, staleTime: 60_000 });

/** Asked only when nobody is signed in: whether this Helo is new. */
export const useSetupState = () => useQuery({ queryKey: ["first-setup"], queryFn: api.setupState });

export const useCalendars = () => useQuery({ queryKey: ["calendars"], queryFn: api.calendars });

/** The one amount an open letter asks for, if code could confirm it (D71). */
export function useAmounts() {
  const { data } = useQuery({ queryKey: ["to-pay", "", "", ""], queryFn: () => api.toPay("", "", "") });
  return (letter: string) => data?.items.find((x) => x.counted && x.document === letter)?.amount;
}
