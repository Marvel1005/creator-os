/**
 * Brainrot scene — fast-paced, high-energy vertical video style.
 */

import { useVideoConfig } from "remotion";
import React from "react";

import { Character } from "../Character";
import { Subtitles } from "../Subtitles";
import { getStyle, ContentStyle } from "../../lib/styles";
import { CharacterDefinition, ExpressionId, PoseId } from "../../lib/characters";

interface BrainrotSceneProps {
  character: CharacterDefinition;
  expression: ExpressionId;
  pose: PoseId;
  overlay_text: string;
  image_path?: string;
  duration: number;
  currentTime: number;
  subtitles: { start: number; end: number; text: string }[];
}

export const BrainrotScene: React.FC<BrainrotSceneProps> = ({
  character,
  expression,
  pose,
  overlay_text,
  image_path,
  duration,
  currentTime,
  subtitles,
}) => {
  const { width, height } = useVideoConfig();
  const style = getStyle("brainrot" as ContentStyle);

  const flash = Math.sin(currentTime * 40) > 0.9 ? "rgba(255,255,255,0.3)" : "transparent";

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width,
        height,
        background: style.bg_color,
        overflow: "hidden",
      }}
    >
      {image_path ? (
        <img
          src={image_path}
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            width: "100%",
            height: "100%",
            objectFit: "cover",
            opacity: 0.4,
            filter: "saturate(1.5) contrast(1.2)",
          }}
        />
      ) : null}

      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width: "100%",
          height: "100%",
          background: flash,
          pointerEvents: "none",
        }}
      />

      <Character
        character={character}
        expression={expression}
        pose={pose}
        x={width / 2}
        y={height * 0.7}
        scale={0.6}
        frame={Math.round(currentTime * 30)}
      />

      {overlay_text && (
        <div
          style={{
            position: "absolute",
            top: height * 0.15,
            left: "50%",
            transform: "translateX(-50%)",
            fontSize: style.caption_font_size,
            fontWeight: "900",
            color: style.caption_color,
            fontFamily: style.font_family,
            textAlign: "center",
            textTransform: "uppercase",
            textShadow: "4px 4px 0px #000000",
            letterSpacing: -2,
            pointerEvents: "none",
            whiteSpace: "nowrap",
          }}
        >
          {overlay_text}
        </div>
      )}

      <Subtitles subtitles={subtitles} currentTime={currentTime} styleName="brainrot" />
    </div>
  );
};
