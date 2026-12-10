import Ionicons from "@expo/vector-icons/Ionicons";
import { ActivityIndicator, Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useTheme } from "@/theme";
import { dayCountLabel } from "@/features/counters/daySelection";

/**
 * The Counter screen's header while days are selected in its calendar, in
 * place of `ScreenHeader`: the signal colour says the screen is in another
 * mode, the actions act on the selected days, and ✕ closes the selection.
 */
export function SelectionHeader({
  count,
  canDelete,
  isBusy,
  onClose,
  onAdd,
  onDelete,
}: {
  count: number;
  /** Some selected day has entries to delete. */
  canDelete: boolean;
  isBusy: boolean;
  onClose: () => void;
  onAdd: () => void;
  onDelete: () => void;
}) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const days = dayCountLabel(count);

  return (
    <View className="bg-signal" style={{ paddingTop: insets.top }}>
      <View className="flex-row items-center gap-2 px-2 ios:h-11 android:h-14">
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Anuluj zaznaczenie"
          hitSlop={12}
          disabled={isBusy}
          onPress={onClose}
          className="size-10 items-center justify-center active:opacity-60"
        >
          <Ionicons name="close" size={24} color={colors.onSignal} />
        </Pressable>
        <Text
          accessibilityRole="header"
          accessibilityLiveRegion="polite"
          accessibilityLabel={`Zaznaczono: ${days}`}
          numberOfLines={1}
          className="mx-1 flex-1 text-[16px] font-bold text-on-signal"
        >
          {days}
        </Text>
        {isBusy ? (
          <ActivityIndicator
            colorClassName="accent-on-signal"
            className="mr-4"
          />
        ) : (
          <>
            {canDelete && (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Usuń wpisy z zaznaczonych dni: ${days}`}
                hitSlop={8}
                onPress={onDelete}
                className="min-h-9 flex-row items-center gap-1.5 rounded-md bg-signal-strong px-3 active:opacity-60"
              >
                <Ionicons
                  name="trash-outline"
                  size={16}
                  color={colors.onSignal}
                />
                <Text className="text-[13px] font-bold text-on-signal">
                  Usuń
                </Text>
              </Pressable>
            )}
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Dodaj +1 do zaznaczonych dni: ${days}`}
              hitSlop={8}
              onPress={onAdd}
              className="mr-2 min-h-9 items-center justify-center rounded-md bg-signal-strong px-4 active:opacity-60"
            >
              <Text className="text-[15px] font-bold text-on-signal">+1</Text>
            </Pressable>
          </>
        )}
      </View>
    </View>
  );
}
