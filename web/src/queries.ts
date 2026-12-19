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

export const useCalendars = () => useQuery({ queryKey: ["calendars"], queryFn: api.calendars });
