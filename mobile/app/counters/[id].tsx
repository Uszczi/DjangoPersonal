import { Stack, router, useLocalSearchParams } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  BackHandler,
  FlatList,
  Pressable,
  RefreshControl,
  Text,
  View,
} from "react-native";

import { apiErrorMessage } from "@personal/shared/apiErrorMessage";
import {
  entryCountLabel,
  formatEntryTime,
  signedValue,
} from "@personal/shared/counterFormat";
import { COUNTER_ENTRIES_LOAD_ERROR } from "@personal/shared/loadErrors";
import {
  useCounterEntries,
  useCounters,
  useCreateCounterEntries,
  useDeleteCounter,
  useDeleteCounterEntries,
  useSaveCounterEntry,
} from "@personal/shared/queries/counters";

import { Button } from "@/ui/Button";
import { ColorDot } from "@/ui/ColorDot";
import { ScreenHeader } from "@/ui/ScreenHeader";
import { Sheet, SheetItem } from "@/ui/Sheet";
import { CounterCalendar } from "@/features/counters/CounterCalendar";
import {
  atTimeOfDay,
  dayKeyOf,
  NO_DAYS,
  type DaySelection,
} from "@/features/counters/daySelection";
import { SelectionBar } from "@/features/counters/SelectionBar";
import { plusOneEntry } from "@/features/counters/plusOne";
import { common } from "@/ui/classes";

/** One Counter: its total, quick +1, a month calendar, and the entries to add, edit and delete. */
export default function CounterScreen() {
  const { id: rawId } = useLocalSearchParams<{ id: string }>();
  const id = rawId;

  const { data: counters = [] } = useCounters();
  const counter = counters.find((item) => item.id === id);
  const entriesQuery = useCounterEntries(id);
  const saveEntry = useSaveCounterEntry();
  const createEntries = useCreateCounterEntries();
  const deleteCounter = useDeleteCounter();
  const deleteEntries = useDeleteCounterEntries();
  const [actionError, setActionError] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isOptionsOpen, setIsOptionsOpen] = useState(false);
  const [selected, setSelected] = useState<DaySelection>(NO_DAYS);
  const isSelecting = selected.size > 0;
  const isSelectionBusy = createEntries.isPending || deleteEntries.isPending;

  // While days are selected, Android's back closes the selection first.
  useEffect(() => {
    if (!isSelecting) return;
    const subscription = BackHandler.addEventListener(
      "hardwareBackPress",
      () => {
        if (!isSelectionBusy) setSelected(NO_DAYS);
        return true;
      },
    );
    return () => subscription.remove();
  }, [isSelecting, isSelectionBusy]);

  const selectedEntries = useMemo(
    () =>
      (entriesQuery.data ?? []).filter((entry) =>
        selected.has(dayKeyOf(entry.occurredAt)),
      ),
    [entriesQuery.data, selected],
  );

  async function refresh() {
    setIsRefreshing(true);
    await entriesQuery.refetch();
    setIsRefreshing(false);
  }

  async function addOne() {
    setActionError("");
    try {
      await saveEntry.mutateAsync({ counterId: id, input: plusOneEntry() });
    } catch (error) {
      setActionError(await apiErrorMessage(error));
    }
  }

  /** A "+1" on each of the days selected in the calendar. */
  async function addOneToSelectedDays() {
    setActionError("");
    const now = new Date();
    const days = [...selected.values()].sort(
      (a, b) => a.getTime() - b.getTime(),
    );
    try {
      await createEntries.mutateAsync({
        counterId: id,
        inputs: days.map((day) => ({
          ...plusOneEntry(),
          occurredAt: atTimeOfDay(day, now),
        })),
      });
      setSelected(NO_DAYS);
    } catch (error) {
      setActionError(await apiErrorMessage(error));
    }
  }

  /** Delete the entries of the days selected in the calendar, once confirmed. */
  function confirmDeleteSelectedEntries() {
    const dayEntries = selectedEntries;
    Alert.alert(
      "Usunąć wpisy?",
      `Zaznaczone dni stracą ${entryCountLabel(dayEntries.length)}.`,
      [
        { text: "Anuluj", style: "cancel" },
        {
          text: "Usuń wpisy",
          style: "destructive",
          onPress: async () => {
            setActionError("");
            try {
              await deleteEntries.mutateAsync({
                counterId: id,
                entries: dayEntries,
              });
              setSelected(NO_DAYS);
            } catch (error) {
              setActionError(await apiErrorMessage(error));
            }
          },
        },
      ],
    );
  }

  /** The editor changes the name and the colour. */
  function openEditor() {
    router.push({ pathname: "/counter", params: { counterId: id } });
  }

  function confirmDelete() {
    if (!counter) return;
    Alert.alert(
      "Usunąć licznik?",
      `„${counter.name}” zostanie usunięty razem ze wszystkimi wpisami.`,
      [
        { text: "Anuluj", style: "cancel" },
        {
          text: "Usuń licznik",
          style: "destructive",
          onPress: async () => {
            try {
              await deleteCounter.mutateAsync(id);
              router.back();
            } catch (error) {
              setActionError(await apiErrorMessage(error));
            }
          },
        },
      ],
    );
  }

  if (!counter) {
    return (
      <View className={common.center}>
        <Text className={common.muted}>Nie znaleziono licznika.</Text>
      </View>
    );
  }

  const entries = entriesQuery.data ?? null;
  const entriesError = entriesQuery.isError ? COUNTER_ENTRIES_LOAD_ERROR : "";
  const errorMessage = actionError || entriesError;

  return (
    <>
      <Stack.Screen
        options={{
          header: () => (
            <ScreenHeader
              title={counter.name}
              actions={[
                {
                  icon: "settings-outline",
                  accessibilityLabel: "Opcje licznika",
                  onPress: () => setIsOptionsOpen(true),
                },
              ]}
            />
          ),
        }}
      />
      <View className={common.screen}>
        <FlatList
          data={entries ?? []}
          keyExtractor={(entry) => String(entry.id)}
          // Room under the list for the selection bar, so the last entry stays reachable.
          contentContainerClassName={isSelecting ? "pb-44" : "pb-8"}
          refreshControl={
            <RefreshControl
              refreshing={
                isRefreshing || (entries === null && entriesError === "")
              }
              onRefresh={() => void refresh()}
            />
          }
          ListHeaderComponent={
            <View className="gap-1 p-4">
              <Text
                className="text-center font-utility text-[44px] font-bold text-ink tabular-nums"
                accessibilityLabel={`Suma: ${counter.total}`}
              >
                {counter.total}
              </Text>
              <View className="flex-row items-center justify-center gap-2">
                <ColorDot color={counter.color} />
                <Text className={common.muted}>
                  {entryCountLabel(counter.entryCount)}
                </Text>
              </View>
              <View className="mt-3 flex-row gap-3">
                <Button
                  label="+1"
                  disabled={isSelecting}
                  onPress={() => void addOne()}
                />
                <Button
                  label="Nowy wpis"
                  variant="secondary"
                  disabled={isSelecting}
                  onPress={() =>
                    router.push({
                      pathname: "/counter-entry",
                      params: { counterId: id },
                    })
                  }
                />
              </View>
              {errorMessage !== "" && (
                <Text className="mt-2 text-danger">{errorMessage}</Text>
              )}
              {entries !== null && (
                <CounterCalendar
                  entries={entries}
                  selected={selected}
                  onSelectedChange={setSelected}
                  disabled={isSelectionBusy}
                />
              )}
              {entries !== null && entries.length > 0 && (
                <Text className="mt-5 font-utility text-[11px] font-semibold tracking-[0.9px] text-muted">
                  Wpisy
                </Text>
              )}
            </View>
          }
          ListEmptyComponent={
            entries !== null ? (
              <Text className="p-6 text-center text-xs text-muted">
                Brak wpisów. Dodaj pierwszy wpis.
              </Text>
            ) : undefined
          }
          renderItem={({ item }) => (
            <Pressable
              className={common.row}
              accessibilityRole="button"
              accessibilityLabel={`Edytuj wpis ${signedValue(item.value)} z ${formatEntryTime(item.occurredAt)}`}
              onPress={() =>
                router.push({
                  pathname: "/counter-entry",
                  params: { counterId: id, entryId: item.id },
                })
              }
            >
              <View className="flex-1">
                <Text className="text-sm font-medium text-ink">
                  {formatEntryTime(item.occurredAt)}
                </Text>
                {item.note !== "" && (
                  <Text className={common.muted}>{item.note}</Text>
                )}
              </View>
              <Text
                className={
                  item.value < 0
                    ? "font-utility text-sm font-semibold text-danger"
                    : "font-utility text-sm font-semibold text-ink"
                }
              >
                {signedValue(item.value)}
              </Text>
            </Pressable>
          )}
        />
      </View>
      {isSelecting && (
        <SelectionBar
          count={selected.size}
          canDelete={selectedEntries.length > 0}
          isBusy={isSelectionBusy}
          onClose={() => setSelected(NO_DAYS)}
          onAdd={() => void addOneToSelectedDays()}
          onDelete={confirmDeleteSelectedEntries}
        />
      )}
      {isOptionsOpen && (
        <Sheet title="Opcje licznika" onClose={() => setIsOptionsOpen(false)}>
          <SheetItem
            icon="pencil-outline"
            label="Edytuj licznik"
            onPress={() => {
              setIsOptionsOpen(false);
              openEditor();
            }}
          />
          <SheetItem
            icon="trash-outline"
            label="Usuń licznik"
            onPress={() => {
              setIsOptionsOpen(false);
              confirmDelete();
            }}
          />
        </Sheet>
      )}
    </>
  );
}
