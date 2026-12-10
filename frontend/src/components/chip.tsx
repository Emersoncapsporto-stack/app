import React from "react";
import Svg, { Circle, Defs, Ellipse, G, LinearGradient, RadialGradient, Rect, Stop } from "react-native-svg";

/** Original casino-chip art: 3D edge, striped rim, inner ring and a soft shine. Colour follows the value
 * (fixed casino palette, identical in light and dark themes). */
const TIERS: [number, string, string][] = [
  [1000, "#1F1F2E", "#0B0B14"],   // black
  [100, "#7B3FE4", "#4B1FA0"],    // purple
  [25, "#1FA463", "#0E6B3D"],     // green
  [5, "#E23B3B", "#9E1C1C"],      // red
  [0, "#2F7DE1", "#18509E"],      // blue
];

export function Chip({ size = 18, value }: { size?: number; value?: number }) {
  const [, base, dark] = TIERS.find(([min]) => (value ?? 5) >= min) ?? TIERS[3];
  const id = `${base.slice(1)}${size}`;
  return (
    <Svg width={size} height={size} viewBox="0 0 40 40">
      <Defs>
        <LinearGradient id={`e${id}`} x1="0" y1="0" x2="0" y2="1">
          <Stop offset="0" stopColor={base} />
          <Stop offset="1" stopColor={dark} />
        </LinearGradient>
        <RadialGradient id={`f${id}`} cx="0.4" cy="0.35" r="0.7">
          <Stop offset="0" stopColor="#FFFFFF" stopOpacity="0.35" />
          <Stop offset="0.6" stopColor={base} stopOpacity="1" />
          <Stop offset="1" stopColor={dark} stopOpacity="1" />
        </RadialGradient>
      </Defs>
      {/* thickness (3D edge) */}
      <Ellipse cx="20" cy="22" rx="18.5" ry="17.5" fill={dark} />
      <Circle cx="20" cy="20" r="18" fill={`url(#e${id})`} />
      {/* rim stripes */}
      <G>
        {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
          <Rect key={a} x="17.6" y="2" width="4.8" height="6" rx="1" fill="#F4F1E8" transform={`rotate(${a} 20 20)`} />
        ))}
      </G>
      <Circle cx="20" cy="20" r="12.5" fill={`url(#f${id})`} stroke="#F4F1E8" strokeWidth="1.4" strokeDasharray="2.2 1.6" />
      <Circle cx="20" cy="20" r="8" fill="none" stroke="#FFD86B" strokeWidth="1.2" />
      {/* shine */}
      <Ellipse cx="15" cy="12" rx="7" ry="3" fill="#FFFFFF" opacity="0.28" transform="rotate(-25 15 12)" />
    </Svg>
  );
}
