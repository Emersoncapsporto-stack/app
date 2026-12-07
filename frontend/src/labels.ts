import { colors } from "@/src/theme";

export const T_LABEL: Record<string, string> = { paulista: "Truco Paulista", mineiro: "Truco Mineiro", holdem: "Texas Hold'em", omaha: "Omaha PL" };
export const T_STATUS: Record<string, { label: string; color: string }> = {
  registering: { label: "Inscrições abertas", color: colors.success },
  running: { label: "Em andamento", color: colors.brand },
  finished: { label: "Encerrado", color: colors.muted },
};
