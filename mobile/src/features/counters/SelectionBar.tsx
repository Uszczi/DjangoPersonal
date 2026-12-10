import Ionicons from "@expo/vector-icons/Ionicons";
import { Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useTheme } from "@/theme";
import { Button } from "@/ui/Button";
import { dayCountLabel } from "@/features/counters/daySelection";

/**
 * The bar pinned to the bottom of the Counter screen while days are selected
 * in its calendar: wherever the screen is scrolled, the actions for the
 * selected days stay in reach of the thumb, with "+1" the largest target.
 */
export function SelectionBar({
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
    <View
      className="absolute right-0 bottom-0 left-0 gap-2.5 border-t border-line bg-paper px-4 pt-3"
      // A theme-coloured shadow has no Uniwind class; the inset clears the
      // gesture bar.
      style={{
        paddingBottom: insets.bottom + 14,
        elevation: 12,
        shadowColor: colors.deepInk,
        shadowOpacity: 0.16,
        shadowRadius: 12,
        shadowOffset: { width: 0, height: -4 },
      }}
    >
      <View className="flex-row items-center">
        <Text
          accessibilityLiveRegion="polite"
          className="flex-1 text-[13px] font-semibold text-ink"
        >
          Zaznaczono: {days}
        </Text>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Anuluj zaznaczenie"
          hitSlop={10}
          disabled={isBusy}
          onPress={onClose}
          className="flex-row items-center gap-1 active:opacity-60"
        >
          <Ionicons name="close" size={16} color={colors.muted} />
          <Text className="text-[13px] text-muted">Anuluj</Text>
        </Pressable>
      </View>
      <View className="flex-row gap-2.5">
        <Button
          label={`+1 do ${days}`}
          accessibilityLabel={`Dodaj +1 do zaznaczonych dni: ${days}`}
          isBusy={isBusy}
          onPress={onAdd}
          className="flex-[2]"
        />
        {canDelete && (
          <Button
            label="Usuń wpisy"
            variant="secondary"
            disabled={isBusy}
            onPress={onDelete}
          />
        )}
      </View>
    </View>
  );
}
