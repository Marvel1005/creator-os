/**
 * Story scene — narrative animated story with smooth transitions.
 */

import { useVideoConfig } from "remotion";
import React from "react";

import { Character } from "../Character";
import { Subtitles } from "../Subtitles";
import { Camera } from "../Camera";
import { getStyle, ContentStyle } from "../../lib/styles";
import { CharacterDefinition, ExpressionId, PoseId } from "../../lib/characters";

interface StorySceneProps {
  character: CharacterDefinition;
  expression: ExpressionId;
  pose: PoseId;
  overlay_text: string;
  image_path?: string;
  duration: number;
  currentTime: number;
  subtitles: { start: number; end: number; text: string }[];
  cameraEffect: "none" | "zoom_in" | "zoom_out" | "pan_left" | "pan_right";
}

export const StoryScene: React.FC<StorySceneProps> = ({
  character,
  expression,
  pose,
  overlay_text,
  image_path,
  duration,
  currentTime,
  subtitles,
  cameraEffect,
}) => {
  const { width, height } = useVideoConfig();
  const style = getStyle("story" as ContentStyle);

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
            opacity: 0.5,
          }}
        />
      ) : null}

      <Camera effect={cameraEffect} duration={duration} intensity={0.5}>
        <Character
          character={character}
          expression={expression}
          pose={pose}
          x={width / 2}
          y={height * 0.65}
          scale={0.8}
          frame={Math.round(currentTime * 30)}
        />

        {overlay_text && (
          <div
            style={{
              position: "absolute",
              bottom: height * 0.25,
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
      </Camera>

      <Subtitles subtitles={subtitles} currentTime={currentTime} styleName="story" />
    </div>
  );
};
