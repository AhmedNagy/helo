// Data from the server, kept fresh while Helo is working on something.
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

const WHILE_WORKING = 1500;

export const useMe = () => useQuery({ queryKey: ["me"], queryFn: api.me, staleTime: 60_000 });

export const useOverview = () =>
  useQuery({ queryKey: ["overview"], queryFn: api.overview, refetchInterval: (q) => (q.state.data?.jobs.length ? WHILE_WORKING : false) });

export const useLetter = (id: string) =>
  useQuery({ queryKey: ["letter", id], queryFn: () => api.letter(id), refetchInterval: (q) => (q.state.data?.jobs.length ? WHILE_WORKING : false) });
