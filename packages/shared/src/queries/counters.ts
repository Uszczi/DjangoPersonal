/**
 * Counters and their Counter entries as server state. A Counter's total,
 * count and place in the list come from its entries, so an entry write
 * reloads the Counters.
 */
import {
  queryOptions,
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { api } from "../api";
import type { CounterEntryResponse } from "../generated/api";
import { compareIds } from "../ids";
import { counterKeys } from "./keys";

export type CounterEntryInput = {
  value: number;
  occurredAt: Date;
  note: string;
};

/**
 * This device's time zone: the server counts a Counter's streak in calendar
 * days, and only the client knows where its days begin. `undefined` (no Intl
 * time zone) leaves the server on UTC.
 */
function localTimeZone(): string | undefined {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || undefined;
  } catch {
    return undefined;
  }
}

/** Newest first, matching the server's order (occurred_at desc, then id desc). */
function newestFirst(entries: CounterEntryResponse[]): CounterEntryResponse[] {
  return [...entries].sort(
    (a, b) =>
      b.occurredAt.getTime() - a.occurredAt.getTime() || compareIds(b.id, a.id),
  );
}

export const countersQuery = queryOptions({
  queryKey: counterKeys.all,
  queryFn: ({ signal }) =>
    api.countersList({ tz: localTimeZone() }, { signal }),
});

export const counterEntriesQuery = (counterId: string) =>
  queryOptions({
    queryKey: counterKeys.entries(counterId),
    queryFn: ({ signal }) =>
      api.counterEntriesList({ counter: counterId }, { signal }),
  });

export function useCounters() {
  return useQuery(countersQuery);
}

/** A Counter's entries, newest first; `null` waits for a Counter. */
export function useCounterEntries(counterId: string | null) {
  return useQuery({
    ...counterEntriesQuery(counterId ?? ""),
    enabled: counterId !== null,
  });
}

/**
 * The entries of every Counter in `counterIds`, by Counter id; a Counter
 * whose entries have not loaded yet is missing. Shares each Counter's cache
 * with `useCounterEntries`.
 */
export function useEveryCounterEntries(counterIds: string[]) {
  return useQueries({
    queries: counterIds.map((id) => counterEntriesQuery(id)),
    combine: (results) => {
      const byCounter = new Map<string, CounterEntryResponse[]>();
      results.forEach((result, index) => {
        if (result.data) byCounter.set(counterIds[index], result.data);
      });
      return byCounter;
    },
  });
}

function updateEntries(
  queryClient: QueryClient,
  counterId: string,
  update: (entries: CounterEntryResponse[]) => CounterEntryResponse[],
) {
  queryClient.setQueryData(
    counterEntriesQuery(counterId).queryKey,
    (entries) => entries && update(entries),
  );
}

export type CounterInput = { name: string; color: string };

export function useCreateCounter() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CounterInput) =>
      api.countersCreate({ counterRequest: input, tz: localTimeZone() }),
    onSuccess: (created) => {
      // A counter with no entries yet sorts by its creation, so it goes first.
      queryClient.setQueryData(
        countersQuery.queryKey,
        (list) => list && [created, ...list],
      );
    },
  });
}

/** Change a Counter's name and colour. */
export function useUpdateCounter() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...input }: CounterInput & { id: string }) =>
      api.countersPartialUpdate({
        id,
        patchedCounterRequest: input,
        tz: localTimeZone(),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(countersQuery.queryKey, (list) =>
        list?.map((item) => (item.id === updated.id ? updated : item)),
      );
    },
  });
}

export function useDeleteCounter() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.countersDestroy({ id }),
    onSuccess: (_, id) => {
      queryClient.setQueryData(countersQuery.queryKey, (list) =>
        list?.filter((item) => item.id !== id),
      );
      queryClient.removeQueries({ queryKey: counterKeys.entries(id) });
    },
  });
}

/** Create (no `entry`) or update a Counter entry of `counterId`. */
export function useSaveCounterEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      counterId,
      input,
      entry,
    }: {
      counterId: string;
      input: CounterEntryInput;
      entry?: CounterEntryResponse | null;
    }) =>
      entry
        ? api.counterEntriesPartialUpdate({
            id: entry.id,
            patchedCounterEntryRequest: input,
          })
        : api.counterEntriesCreate({
            counterEntryRequest: { ...input, counter: counterId },
          }),
    onSuccess: (saved, { counterId }) => {
      updateEntries(queryClient, counterId, (entries) =>
        newestFirst([...entries.filter((item) => item.id !== saved.id), saved]),
      );
      void queryClient.invalidateQueries({ queryKey: counterKeys.all });
    },
  });
}

/**
 * Add many entries to one Counter in one request (days picked in a
 * calendar); the server saves all of them or none.
 */
export function useCreateCounterEntries() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      counterId,
      inputs,
    }: {
      counterId: string;
      inputs: CounterEntryInput[];
    }) =>
      api.counterEntriesBulkCreate({
        counterEntryBulkRequest: { counter: counterId, entries: inputs },
      }),
    onSuccess: (created, { counterId }) => {
      const ids = new Set(created.map((entry) => entry.id));
      updateEntries(queryClient, counterId, (entries) =>
        newestFirst([
          ...entries.filter((item) => !ids.has(item.id)),
          ...created,
        ]),
      );
      void queryClient.invalidateQueries({ queryKey: counterKeys.all });
    },
  });
}

export function useDeleteCounterEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (entry: CounterEntryResponse) =>
      api.counterEntriesDestroy({ id: entry.id }),
    onSuccess: (_, entry) => {
      updateEntries(queryClient, entry.counterId, (entries) =>
        entries.filter((item) => item.id !== entry.id),
      );
      void queryClient.invalidateQueries({ queryKey: counterKeys.all });
    },
  });
}

/**
 * Delete many entries of one Counter in one request (days cleared in a
 * calendar); the server deletes all of them or none.
 */
export function useDeleteCounterEntries() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      entries,
    }: {
      counterId: string;
      entries: CounterEntryResponse[];
    }) =>
      api.counterEntriesBulkDestroy({
        counterEntryBulkDeleteRequest: {
          ids: entries.map((entry) => entry.id),
        },
      }),
    onSuccess: (_, { counterId, entries: deleted }) => {
      const ids = new Set(deleted.map((entry) => entry.id));
      updateEntries(queryClient, counterId, (entries) =>
        entries.filter((item) => !ids.has(item.id)),
      );
      void queryClient.invalidateQueries({ queryKey: counterKeys.all });
    },
  });
}
