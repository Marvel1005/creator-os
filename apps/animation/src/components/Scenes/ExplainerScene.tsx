/**
 * Explainer scene — clean motion graphics with diagrams.
 */

import { useVideoConfig } from "remotion";
import React from "react";

import { Character } from "../Character";
import { Subtitles } from "../Subtitles";
import { Camera } from "../Camera";
import { getStyle, ContentStyle } from "../../lib/styles";
import { CharacterDefinition, ExpressionId, PoseId } from "../../lib/characters";

interface ExplainerSceneProps {
  character: CharacterDefinition;
  expression: ExpressionId;
  pose: PoseId;
  overlay_text: string;
  image_path?: string;
  duration: number;
  currentTime: number;
  subtitles: { start: number; end: number; text: string }[];
  diagram_text?: string;
}

export const ExplainerScene: React.FC<ExplainerSceneProps> = ({
  character,
  expression,
  pose,
  overlay_text,
  image_path,
  duration,
  currentTime,
  subtitles,
  diagram_text,
}) => {
  const { width, height } = useVideoConfig();
  const style = getStyle("explainer" as ContentStyle);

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
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width: 8,
          height: "100%",
          background: style.accent_color,
        }}
      />

      {image_path ? (
        <img
          src={image_path}
          style={{
            position: "absolute",
            right: width * 0.05,
            bottom: height * 0.1,
            width: width * 0.35,
            height: height * 0.35,
            objectFit: "cover",
            opacity: 0.3,
            borderRadius: 12,
          }}
        />
      ) : null}

      <Camera effect="zoom_in" duration={duration} intensity={0.2}>
        <Character
          character={character}
          expression={expression}
          pose={pose}
          x={width * 0.2}
          y={height * 0.7}
          scale={0.6}
          frame={Math.round(currentTime * 30)}
        />

        {overlay_text && (
          <div
            style={{
              position: "absolute",
              top: height * 0.2,
              left: width * 0.15,
              width: width * 0.55,
              fontSize: style.body_font_size,
              fontWeight: "500",
              color: style.text_color,
              fontFamily: style.font_family,
              lineHeight: 1.4,
              pointerEvents: "none",
            }}
          >
            {overlay_text}
          </div>
        )}

        {diagram_text && (
          <div
            style={{
              position: "absolute",
              top: height * 0.55,
              left: width * 0.15,
              width: width * 0.55,
              fontSize: style.caption_font_size,
              fontWeight: "600",
              color: style.accent_color,
              fontFamily: style.font_family,
              background: style.caption_bg,
              padding: "16px 24px",
              borderRadius: 12,
              border: `2px solid ${style.accent_color}`,
              pointerEvents: "none",
            }}
          >
            {diagram_text}
          </div>
        )}
      </Camera>

      <Subtitles subtitles={subtitles} currentTime={currentTime} styleName="explainer" />
    </div>
  );
};
