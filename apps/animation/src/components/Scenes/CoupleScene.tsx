/**
 * Couple scene — warm, intimate, relationship content style.
 * Features: soft colors, gentle camera movement, close framing,
 * warm caption styling, tender character acting.
 */

import { Style, useVideoConfig } from "remotion";
import React from "react";

import { Character } from "../Character";
import { Subtitles } from "../Subtitles";
import { getStyle, ContentStyle } from "../../lib/styles";
import { CharacterDefinition, ExpressionId, PoseId } from "../../lib/characters";

interface CoupleSceneProps {
  character: CharacterDefinition;
  expression: ExpressionId;
  pose: PoseId;
  overlay_text: string;
  image_path?: string;
  duration: number;
  currentTime: number;
  subtitles: { start: number; end: number; text: string }[];
}

export const CoupleScene: React.FC<CoupleSceneProps> = ({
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
  const style = getStyle("couple" as ContentStyle);

  // Very gentle sway for couple content
  const sway = Math.sin(currentTime * 3) * 2;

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
            opacity: 0.35,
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
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          pointerEvents: "none",
        }}
      >
        {/* Character - center stage with gentle sway */}
        <div
          style={{
            transform: `translateY(${sway}px)`,
            transition: "none",
          }}
        >
          <Character
            character={character}
            expression={expression}
            pose={pose}
            x={width / 2}
            y={height * 0.6}
            scale={0.75}
            frame={Math.round(currentTime * 30)}
          />
        </div>

        {/* Overlay text */}
        {overlay_text && (
          <div
            style={{
              position: "absolute",
              bottom: height * 0.18,
              left: "50%",
              transform: "translateX(-50%)",
              fontSize: style.body_font_size,
              fontWeight: "600",
              color: style.text_color,
              fontFamily: style.font_family,
              textAlign: "center",
              maxWidth: width * 0.8,
              pointerEvents: "none",
            }}
          >
            {overlay_text}
          </div>
        )}
      </div>

      {/* Subtitles */}
      <Subtitles
        subtitles={subtitles}
        currentTime={currentTime}
        styleName="couple"
      />
    </div>
  );
};
