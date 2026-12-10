import React, { useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { brToMs } from "@/src/api";
import { Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const BR_OFFSET_MS = 3 * 3600 * 1000;
const WEEK = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];

export type BrDateTime = { y: number; mo: number; d: number; h: number; mi: number } | null;

/** Brasília wall clock "now" read through UTC getters */
const brNow = () => new Date(Date.now() - BR_OFFSET_MS);

/** Today in Brasília + the next full hour (rolls to tomorrow after 23:00). */
export function defaultBrStart(): BrDateTime {
  const n = brNow();
  const next = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate(), n.getUTCHours() + 1, 0));
  return { y: next.getUTCFullYear(), mo: next.getUTCMonth() + 1, d: next.getUTCDate(), h: next.getUTCHours(), mi: 0 };
}

export const brValueMs = (v: BrDateTime) => (v ? brToMs(v.y, v.mo, v.d, v.h, v.mi) : null);

const pad = (n: number) => String(n).padStart(2, "0");

export function BrDateTimePicker({ value, onChange }: { value: BrDateTime; onChange: (v: BrDateTime) => void }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 30000); return () => clearInterval(id); }, []);
  const n = new Date(now - BR_OFFSET_MS);
  const days = Array.from({ length: 14 }, (_, i) => new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate() + i)));
  const ms = brValueMs(value);
  const past = ms !== null && ms <= now;
  const step = (dh: number, dm: number) => {
    if (!value) return;
    const total = (((value.h * 60 + value.mi + dh * 60 + dm) % 1440) + 1440) % 1440;
    onChange({ ...value, h: Math.floor(total / 60), mi: total % 60 });
  };
  return (
    <View style={{ gap: spacing.sm }} testID="t-start-picker">
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.row}>
        <Pressable testID="t-start-none" onPress={() => onChange(null)} style={[styles.day, !value && styles.on]}>
          <Text style={[styles.dayTop, !value && styles.onText]}>Sem hora</Text>
          <Text style={styles.daySub}>início manual</Text>
        </Pressable>
        {days.map((dt, i) => {
          const on = !!value && value.y === dt.getUTCFullYear() && value.mo === dt.getUTCMonth() + 1 && value.d === dt.getUTCDate();
          return (
            <Pressable key={i} testID={`t-start-day-${i}`} style={[styles.day, on && styles.on]}
              onPress={() => onChange({ ...(value ?? defaultBrStart()!), y: dt.getUTCFullYear(), mo: dt.getUTCMonth() + 1, d: dt.getUTCDate() })}>
              <Text style={[styles.dayTop, on && styles.onText]}>{i === 0 ? "Hoje" : i === 1 ? "Amanhã" : WEEK[dt.getUTCDay()]}</Text>
              <Text style={styles.daySub}>{pad(dt.getUTCDate())}/{pad(dt.getUTCMonth() + 1)}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
      {value ? (
        <View style={styles.timeRow}>
          <Stepper testID="t-start-hour" label="Hora" text={pad(value.h)} onMinus={() => step(-1, 0)} onPlus={() => step(1, 0)} />
          <Text style={styles.colon}>:</Text>
          <Stepper testID="t-start-min" label="Min" text={pad(value.mi)} onMinus={() => step(0, -5)} onPlus={() => step(0, 5)} />
          <View style={{ flex: 1 }}>
            <Text style={[styles.summary, past && { color: colors.error }]} testID="t-start-summary">
              {pad(value.d)}/{pad(value.mo)}/{value.y} às {pad(value.h)}:{pad(value.mi)}
            </Text>
            <Text style={styles.daySub}>{past ? "Esse horário já passou — escolha um horário futuro" : "horário de Brasília"}</Text>
          </View>
        </View>
      ) : null}
    </View>
  );
}

function Stepper({ label, text, onMinus, onPlus, testID }: { label: string; text: string; onMinus: () => void; onPlus: () => void; testID: string }) {
  return (
    <View style={styles.stepper}>
      <Pressable testID={`${testID}-minus`} onPress={onMinus} style={styles.stepBtn} accessibilityLabel={`${label} menos`}>
        <Icon name="minus" size={18} color={colors.onSurface} />
      </Pressable>
      <Text style={styles.stepText} testID={testID}>{text}</Text>
      <Pressable testID={`${testID}-plus`} onPress={onPlus} style={styles.stepBtn} accessibilityLabel={`${label} mais`}>
        <Icon name="plus" size={18} color={colors.onSurface} />
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { gap: spacing.sm, alignItems: "center" },
  day: { minWidth: 64, height: 52, paddingHorizontal: spacing.sm, borderRadius: radius.md, backgroundColor: colors.surfaceTertiary, borderWidth: 1, borderColor: colors.border, alignItems: "center", justifyContent: "center" },
  on: { backgroundColor: colors.brandTertiary, borderColor: colors.brand },
  onText: { color: colors.brand },
  dayTop: { color: colors.onSurface, fontWeight: "800", fontSize: 13 },
  daySub: { color: colors.muted, fontSize: 11 },
  timeRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  colon: { color: colors.onSurface, fontSize: 20, fontWeight: "900" },
  stepper: { flexDirection: "row", alignItems: "center", backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border },
  stepBtn: { width: 44, height: 48, alignItems: "center", justifyContent: "center" },
  stepText: { color: colors.onSurface, fontSize: 20, fontWeight: "900", minWidth: 30, textAlign: "center", fontVariant: ["tabular-nums"] },
  summary: { color: colors.onSurface, fontWeight: "800", fontSize: 14 },
});
