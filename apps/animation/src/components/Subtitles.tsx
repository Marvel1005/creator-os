/**
 * Animated subtitles component.
 */

import { useVideoConfig } from "remotion";
import React from "react";

interface SubtitleEntry {
  start: number;
  end: number;
  text: string;
}

interface SubtitlesProps {
  subtitles: SubtitleEntry[];
  currentTime: number;
  styleName: "brainrot" | "story" | "explainer" | "rhymes" | "couple";
}

export const Subtitles: React.FC<SubtitlesProps> = ({
  subtitles,
  currentTime,
  styleName,
}) => {
  const { width, height } = useVideoConfig();

  const active = subtitles.find((s) => currentTime >= s.start && currentTime <= s.end);
  if (!active) return null;

  const progress = (currentTime - active.start) / Math.max(0.001, active.end - active.start);

  const styleMap: Record<string, { bg: string; color: string; size: number; y: number }> = {
    brainrot: { bg: "#FF0000", color: "#FFFFFF", size: 64, y: 0.85 },
    story: { bg: "#FFFFFF", color: "#2C3E50", size: 28, y: 0.88 },
    explainer: { bg: "#ECF0F1", color: "#2C3E50", size: 24, y: 0.9 },
    rhymes: { bg: "#FF6B9D", color: "#FFFFFF", size: 34, y: 0.82 },
    couple: { bg: "#EC4899", color: "#FFFFFF", size: 28, y: 0.85 },
  };

  const s = styleMap[styleName] ?? styleMap.story;

  const words = active.text.split(" ");
  const highlightCount = Math.min(words.length, Math.ceil(progress * words.length) + 1);
  const accentColor = s.styleName === "brainrot" ? "#00FF00" : s.color;

  return (
    <div
      style={{
        position: "absolute",
        bottom: Math.round(height * (1 - s.y)),
        left: "50%",
        transform: "translateX(-50%)",
        textAlign: "center",
        pointerEvents: "none",
        width: "100%",
      }}
    >
      <div
        style={{
          display: "inline-block",
          padding: "12px 24px",
          borderRadius: s.styleName === "brainrot" ? 8 : 20,
          background: s.bg,
          color: s.color,
          fontSize: s.size,
          fontWeight: "bold",
          fontFamily:
            s.styleName === "brainrot"
              ? "Impact, sans-serif"
              : s.styleName === "rhymes"
                ? '"Comic Sans MS", cursive'
                : '"Helvetica Neue", Arial, sans-serif',
          textShadow:
            s.styleName === "brainrot"
              ? "3px 3px 0px #000000"
              : "1px 1px 2px rgba(0,0,0,0.1)",
          whiteSpace: "nowrap",
        }}
      >
        {words.map((word, i) => (
          <span
            key={i}
            style={{
              color: i < highlightCount ? accentColor : s.color,
              fontWeight: i < highlightCount ? "900" : "normal",
              marginLeft: i === 0 ? 0 : 4,
            }}
          >
            {word}{i < words.length - 1 ? " " : ""}
          </span>
        ))}
      </div>
    </div>
  );
};
