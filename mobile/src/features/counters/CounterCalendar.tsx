import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Pressable, Text, View } from "react-native";
import {
  GestureDetector,
  useCompetingGestures,
  usePanGesture,
  useTapGesture,
} from "react-native-gesture-handler";

import { entryCountLabel } from "@personal/shared/counterFormat";
import {
  daysInMonth,
  dayOfMonth,
  leadingBlankDays,
  monthKeyOf,
  monthLabel,
  shiftMonth,
  WEEKDAY_LABELS,
  type MonthKey,
} from "@personal/shared/expenseMonth";
import type { CounterEntryResponse } from "@personal/shared/generated/api";

import { useTheme } from "@/theme";
import { Button } from "@/ui/Button";
import { MonthSwipe } from "@/ui/MonthSwipe";
import { NamedIcon } from "@/ui/NamedIcon";
import { WEEK_CELL, WeekGrid } from "@/ui/WeekGrid";
import { dayAtPoint, dayCountLabel } from "@/features/counters/daySelection";

const dayName = new Intl.DateTimeFormat("pl-PL", {
  day: "numeric",
  month: "long",
});

/** How long a finger rests on a day before it starts selecting days. */
const HOLD_MS = 350;

/** A local calendar day as `yyyy-mm-d`, the key entries are grouped by. */
function dayKey(month: MonthKey, day: number) {
  return `${month}-${day}`;
}

function dayClass(marked: boolean, selected: boolean) {
  if (marked)
    return "aspect-square items-center justify-center rounded-md bg-accent";
  if (selected)
    return "aspect-square items-center justify-center rounded-md bg-signal-pale";
  return "aspect-square items-center justify-center rounded-md";
}

/**
 * A month of a Counter's entries, like the web's: days with at least one
 * entry are marked, today is ringed. Days are local, so an entry late in the
 * evening lands on the day the user saw it.
 *
 * Holding a day starts selecting days: dragging on selects every day the
 * finger crosses (or clears them, when the held day was already selected),
 * and while a selection is open a tap toggles a day. The selected days then
 * get a "+1" each (`onAdd`) or lose their entries (`onDelete`); both resolve
 * to `true` once done, which closes the selection.
 */
export function CounterCalendar({
  entries,
  onAdd,
  onDelete,
}: {
  entries: CounterEntryResponse[];
  /** Local midnights of the selected days, oldest first. */
  onAdd: (days: Date[]) => Promise<boolean>;
  /** Every entry that falls on a selected day. */
  onDelete: (entries: CounterEntryResponse[]) => Promise<boolean>;
}) {
  const { colors } = useTheme();
  // Read the clock once, on mount: it picks the starting month and the day to ring.
  const [today] = useState(() => new Date());
  const [month, setMonth] = useState(() => monthKeyOf(today));
  const [selected, setSelected] = useState<ReadonlyMap<string, Date>>(
    () => new Map(),
  );
  const [isBusy, setIsBusy] = useState(false);
  const [gridWidth, setGridWidth] = useState(0);

  // The gesture callbacks read these through refs, so a drag sees the
  // current month and grid even between renders.
  const latest = useRef({ month, gridWidth, selected });
  useLayoutEffect(() => {
    latest.current = { month, gridWidth, selected };
  });
  const drag = useRef<{ select: boolean; lastKey: string | null }>({
    select: true,
    lastKey: null,
  });

  const entriesByDay = useMemo(() => {
    const byDay = new Map<string, CounterEntryResponse[]>();
    for (const entry of entries) {
      const at = entry.occurredAt;
      const key = dayKey(monthKeyOf(at), at.getDate());
      const list = byDay.get(key);
      if (list) list.push(entry);
      else byDay.set(key, [entry]);
    }
    return byDay;
  }, [entries]);

  const isSelecting = selected.size > 0;

  function setDay(day: number, select: boolean) {
    const shown = latest.current.month;
    const key = dayKey(shown, day);
    setSelected((current) => {
      if (current.has(key) === select) return current;
      const next = new Map(current);
      if (select) next.set(key, dayOfMonth(shown, day));
      else next.delete(key);
      return next;
    });
  }

  function dayAt(x: number, y: number) {
    const { month: shown, gridWidth: width } = latest.current;
    return dayAtPoint(x, y, width, shown);
  }

  const hold = usePanGesture({
    runOnJS: true,
    activateAfterLongPress: HOLD_MS,
    onActivate: (event) => {
      const day = dayAt(event.x, event.y);
      if (day === null) return;
      const key = dayKey(latest.current.month, day);
      // Holding a selected day clears days instead of selecting them.
      drag.current = {
        select: !latest.current.selected.has(key),
        lastKey: key,
      };
      setDay(day, drag.current.select);
    },
    onUpdate: (event) => {
      const day = dayAt(event.x, event.y);
      if (day === null) return;
      const key = dayKey(latest.current.month, day);
      if (key === drag.current.lastKey) return;
      drag.current.lastKey = key;
      setDay(day, drag.current.select);
    },
    onFinalize: () => {
      drag.current.lastKey = null;
    },
  });
  const tap = useTapGesture({
    runOnJS: true,
    enabled: isSelecting && !isBusy,
    onActivate: (event) => {
      const day = dayAt(event.x, event.y);
      if (day === null) return;
      const { month: shown, selected: current } = latest.current;
      setDay(day, !current.has(dayKey(shown, day)));
    },
  });
  const dayGestures = useCompetingGestures(hold, tap);

  const selectedEntries = useMemo(
    () => [...selected.keys()].flatMap((key) => entriesByDay.get(key) ?? []),
    [selected, entriesByDay],
  );

  async function run(action: () => Promise<boolean>) {
    setIsBusy(true);
    const done = await action();
    setIsBusy(false);
    if (done) setSelected(new Map());
  }

  const todayKey = dayKey(monthKeyOf(today), today.getDate());
  const days = Array.from({ length: daysInMonth(month) }, (_, i) => i + 1);

  return (
    <View className="mt-5">
      <MonthSwipe
        onShift={(delta) => setMonth((shown) => shiftMonth(shown, delta))}
      >
        <View accessibilityLabel="Kalendarz wpisów">
          <View className="mb-2 flex-row items-center">
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Poprzedni miesiąc"
              hitSlop={8}
              onPress={() => setMonth((shown) => shiftMonth(shown, -1))}
              className="px-3 py-2 active:opacity-60"
            >
              <NamedIcon
                name="chevron-left"
                fallback="chevron-left"
                size={18}
                color={colors.inkSoft}
              />
            </Pressable>
            <Text
              accessibilityLiveRegion="polite"
              className="flex-1 text-center text-[15px] font-semibold text-ink"
            >
              {monthLabel(month)}
            </Text>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Następny miesiąc"
              hitSlop={8}
              onPress={() => setMonth((shown) => shiftMonth(shown, 1))}
              className="px-3 py-2 active:opacity-60"
            >
              <NamedIcon
                name="chevron-right"
                fallback="chevron-right"
                size={18}
                color={colors.inkSoft}
              />
            </Pressable>
          </View>
          <WeekGrid>
            {WEEKDAY_LABELS.map((label) => (
              <View key={label} className={WEEK_CELL}>
                <Text className="text-center font-utility text-[10px] font-semibold text-muted">
                  {label.toUpperCase()}
                </Text>
              </View>
            ))}
          </WeekGrid>
          <GestureDetector gesture={dayGestures}>
            <View
              onLayout={(event) => setGridWidth(event.nativeEvent.layout.width)}
            >
              <WeekGrid>
                {Array.from({ length: leadingBlankDays(month) }, (_, index) => (
                  <View key={`blank-${index}`} className={WEEK_CELL} />
                ))}
                {days.map((day) => {
                  const key = dayKey(month, day);
                  const count = entriesByDay.get(key)?.length ?? 0;
                  const marked = count > 0;
                  const isSelected = selected.has(key);
                  const ring = isSelected
                    ? colors.ink
                    : key === todayKey
                      ? colors.signal
                      : null;
                  return (
                    <View key={key} className={WEEK_CELL}>
                      <View
                        accessible
                        accessibilityLabel={`${dayName.format(dayOfMonth(month, day))}: ${
                          marked ? entryCountLabel(count) : "brak wpisów"
                        }`}
                        accessibilityState={{ selected: isSelected }}
                        accessibilityHint={
                          isSelecting
                            ? undefined
                            : "Przytrzymaj, aby zaznaczyć dni"
                        }
                        accessibilityActions={[
                          { name: "activate" },
                          { name: "longpress" },
                        ]}
                        onAccessibilityAction={(event) => {
                          if (isBusy) return;
                          const name = event.nativeEvent.actionName;
                          if (name === "longpress" || isSelecting) {
                            setDay(day, !isSelected);
                          }
                        }}
                        className={dayClass(marked, isSelected)}
                        style={
                          ring
                            ? { borderWidth: 2, borderColor: ring }
                            : undefined
                        }
                      >
                        <Text
                          className={
                            marked
                              ? "text-[13px] font-semibold text-paper"
                              : "text-[13px] text-ink-soft"
                          }
                        >
                          {day}
                        </Text>
                      </View>
                    </View>
                  );
                })}
              </WeekGrid>
            </View>
          </GestureDetector>
        </View>
      </MonthSwipe>
      {isSelecting && (
        <View className="mt-3 gap-2" accessibilityLiveRegion="polite">
          <Text className="text-center text-xs text-muted">
            Zaznaczono: {dayCountLabel(selected.size)}
          </Text>
          <View className="flex-row gap-2">
            <Button
              label="+1"
              accessibilityLabel={`Dodaj +1 do zaznaczonych dni: ${dayCountLabel(selected.size)}`}
              isBusy={isBusy}
              onPress={() =>
                void run(() =>
                  onAdd(
                    [...selected.values()].sort(
                      (a, b) => a.getTime() - b.getTime(),
                    ),
                  ),
                )
              }
            />
            {selectedEntries.length > 0 && (
              <Button
                label="Usuń wpisy"
                variant="secondary"
                disabled={isBusy}
                onPress={() => void run(() => onDelete(selectedEntries))}
              />
            )}
            <Button
              label="Anuluj"
              variant="secondary"
              disabled={isBusy}
              onPress={() => setSelected(new Map())}
            />
          </View>
        </View>
      )}
    </View>
  );
}
