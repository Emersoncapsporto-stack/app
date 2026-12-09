import React, { useEffect, useRef, useState } from "react";
import { Modal, Pressable, StyleSheet, Text, View } from "react-native";
import Animated, { ZoomIn } from "react-native-reanimated";

import { api, fmt } from "@/src/api";
import { ErrorText, Icon, tap } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const PAYS: [string, string][] = [["Par na mão", "10x"], ["A-K do mesmo naipe", "25x"], ["Par de Ases", "30x"]];

type Bonus = { pending?: number | null; last?: { amt: number; win: number; label: string; hand_no: number } | null; max: number };

/** Side shortcut "Aposta bônus": bet fictitious chips on your next hole cards. */
export function BonusButton({ code, stake, bonus, onDone }: { code: string; stake: number; bonus?: Bonus; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [toast, setToast] = useState<Bonus["last"]>(null);
  const seen = useRef<number | null | undefined>(undefined);
  const last = bonus?.last;
  useEffect(() => {
    // first render: remember what was already settled so only new results pop a toast
    if (seen.current === undefined) { seen.current = last?.hand_no ?? null; return; }
    if (!last) return;
    if (last.hand_no !== seen.current) {
      seen.current = last.hand_no;
      setToast(last);
    }
  }, [last]);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(t);
  }, [toast]);
  if (!bonus) return null;
  const max = bonus.max;
  const amounts = Array.from(new Set([stake, stake * 2, max].map((v) => Math.max(1, Math.min(max, v)))));
  const place = async (amount: number) => {
    tap();
    setBusy(true);
    setErr(null);
    try {
      await api(`/rooms/${code}/bonus`, { body: { amount } });
      onDone();
      setOpen(false);
    } catch (e: any) {
      setErr(e?.message ?? "Não foi possível apostar");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Pressable testID="poker-bonus-btn" accessibilityLabel="Aposta bônus" onPress={() => { tap(); setOpen(true); }} style={[styles.btn, bonus.pending ? styles.btnOn : null]}>
        <Icon name="star-four-points" size={18} color={bonus.pending ? colors.onBrand : colors.gold} />
        <Text style={[styles.btnText, bonus.pending ? { color: colors.onBrand } : null]} numberOfLines={1}>Bônus</Text>
      </Pressable>
      {toast ? (
        <Animated.View entering={ZoomIn} style={[styles.toast, toast.win ? styles.toastWin : null]} testID="poker-bonus-toast" pointerEvents="none">
          <Text style={styles.toastText}>{toast.win ? `Bônus: ${toast.label}! +${fmt(toast.win)}` : "Bônus: sem prêmio"}</Text>
        </Animated.View>
      ) : null}
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)} supportedOrientations={["landscape", "portrait"]}>
        <Pressable style={styles.backdrop} onPress={() => setOpen(false)}>
          <Pressable style={styles.card} testID="poker-bonus-panel" onPress={() => undefined}>
            <Text style={styles.title}>Aposta bônus</Text>
            <Text style={styles.sub}>Aposte fichas nas suas 2 próximas cartas. Pago da carteira, só fichas virtuais.</Text>
            <View style={styles.pays}>
              {PAYS.map(([l, x]) => (
                <View key={l} style={styles.pay}><Text style={styles.payL}>{l}</Text><Text style={styles.payX}>{x}</Text></View>
              ))}
            </View>
            {bonus.pending ? (
              <Text style={styles.pending} testID="poker-bonus-pending">Aposta de {fmt(bonus.pending)} valendo para a próxima mão</Text>
            ) : (
              <View style={styles.row}>
                {amounts.map((a) => (
                  <Pressable key={a} testID={`poker-bonus-amt-${a}`} disabled={busy} onPress={() => place(a)} style={({ pressed }) => [styles.amt, pressed && { opacity: 0.7 }, busy && { opacity: 0.5 }]}>
                    <Text style={styles.amtText}>{fmt(a)}</Text>
                  </Pressable>
                ))}
              </View>
            )}
            <ErrorText message={err} testID="poker-bonus-error" />
            <Pressable testID="poker-bonus-close" onPress={() => setOpen(false)} style={styles.close}><Text style={styles.closeText}>Fechar</Text></Pressable>
          </Pressable>
        </Pressable>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  btn: { width: 48, minHeight: 48, borderRadius: radius.md, backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.gold, alignItems: "center", justifyContent: "center", paddingVertical: 2 },
  btnOn: { backgroundColor: colors.gold },
  btnText: { color: colors.gold, fontSize: 9, fontWeight: "900" },
  toast: { position: "absolute", left: 60, top: 60, width: 230, zIndex: 30, backgroundColor: colors.hudNavy, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.gold, paddingHorizontal: spacing.md, paddingVertical: 6 },
  toastWin: { backgroundColor: colors.gold },
  toastText: { color: colors.onSurface, fontWeight: "900", fontSize: 13 },
  backdrop: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.md },
  card: { width: "100%", maxWidth: 380, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold, padding: spacing.md, gap: spacing.sm },
  title: { color: colors.gold, fontSize: 18, fontWeight: "900", textAlign: "center" },
  sub: { color: colors.onSurfaceTertiary, fontSize: 12, textAlign: "center" },
  pays: { gap: 4 },
  pay: { flexDirection: "row", justifyContent: "space-between", backgroundColor: colors.navyBottom, borderRadius: radius.sm, paddingHorizontal: spacing.sm, paddingVertical: 4 },
  payL: { color: colors.onSurface, fontWeight: "700", fontSize: 13 },
  payX: { color: colors.gold, fontWeight: "900", fontSize: 13 },
  row: { flexDirection: "row", gap: spacing.sm, justifyContent: "center" },
  amt: { minWidth: 72, height: 44, borderRadius: radius.pill, backgroundColor: colors.gold, alignItems: "center", justifyContent: "center", paddingHorizontal: spacing.md },
  amtText: { color: colors.onBrand, fontWeight: "900", fontSize: 15 },
  pending: { color: colors.success, fontWeight: "800", textAlign: "center" },
  close: { height: 44, alignItems: "center", justifyContent: "center" },
  closeText: { color: colors.muted, fontWeight: "800" },
});
