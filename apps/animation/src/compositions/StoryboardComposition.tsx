/**
 * StoryboardComposition — main Remotion composition for procedural animation.
 */

import { useVideoConfig, useCurrentFrame } from "remotion";
import React, { useMemo } from "react";

import { BrainrotScene } from "../components/Scenes/BrainrotScene";
import { StoryScene } from "../components/Scenes/StoryScene";
import { ExplainerScene } from "../components/Scenes/ExplainerScene";
import { RhymesScene } from "../components/Scenes/RhymesScene";
import { CoupleScene } from "../components/Scenes/CoupleScene";
import { Transition } from "../components/Transitions";
import { getStyle, ContentStyle, ASPECT_PRESETS } from "../lib/styles";
import {
  CharacterDefinition,
  ExpressionId,
  PoseId,
  DEFAULT_CHARACTER,
} from "../lib/characters";
import { seriesRegistry, entryToCharacterDefinition } from "../lib/seriesMemory";

export interface StoryboardSceneInput {
  scene_id: string;
  section_id: string;
  scene_number: number;
  duration_seconds: number;
  style: ContentStyle;
  camera_effect: "none" | "zoom_in" | "zoom_out" | "pan_left" | "pan_right";
  transition: "fade" | "slide" | "wipe" | "cut";
  character_action: PoseId;
  character_expression: ExpressionId;
  overlay_text: string;
  narration_text: string;
  image_path?: string;
  diagram_text?: string;
}

export interface StoryboardInput {
  video_id: string;
  title: string;
  preset: "9:16" | "16:9" | "1:1";
  duration_seconds: number;
  fps: number;
  series_id?: string;           // series for character/series memory
  character_consistent_id?: string; // consistent character ID within series
  character?: CharacterDefinition;
  scenes: StoryboardSceneInput[];
  subtitles: { start: number; end: number; text: string }[];
}

interface StoryboardCompositionProps {
  storyboard: StoryboardInput;
  audio_duration: number;
}

export const StoryboardComposition: React.FC<StoryboardCompositionProps> = ({
  storyboard,
  audio_duration,
}) => {
  const { width, height, fps } = useVideoConfig();
  const frame = useCurrentFrame();
  const currentTime = frame / fps;

  const aspect = ASPECT_PRESETS[storyboard.preset];

  const sceneTimeline = useMemo(() => {
    const timeline: { scene: StoryboardSceneInput; start: number; end: number }[] = [];
    let cursor = 0;
    for (const scene of storyboard.scenes) {
      timeline.push({ scene, start: cursor, end: cursor + scene.duration_seconds });
      cursor += scene.duration_seconds;
    }
    return timeline;
  }, [storyboard.scenes]);

  const activeScene = sceneTimeline.find(
    (t) => currentTime >= t.start && currentTime < t.end
  );

  const transitionWindow = 0.3;
  let sceneProgress = 0;
  let prevScene: StoryboardSceneInput | undefined;

  if (activeScene) {
    sceneProgress = Math.min(1, Math.max(0, (currentTime - activeScene.start) / transitionWindow));
    const idx = sceneTimeline.findIndex((t) => t.scene.scene_id === activeScene.scene.scene_id);
    if (idx > 0) {
      prevScene = sceneTimeline[idx - 1].scene;
    }
  }

  const char = (() => {
    // Priority: explicit character > series memory > default
    if (storyboard.character) return storyboard.character;
    if (storyboard.series_id && storyboard.character_consistent_id) {
      const series = seriesRegistry.getSeries(storyboard.series_id);
      if (series) {
        const entry = series.characters.get(storyboard.character_consistent_id);
        if (entry) return entryToCharacterDefinition(entry);
      }
    }
    return DEFAULT_CHARACTER;
  })();

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width: aspect.width,
        height: aspect.height,
        background: getStyle(storyboard.scenes[0]?.style ?? "story").bg_color,
        overflow: "hidden",
      }}
    >
      {activeScene && (
        <>
          {prevScene && sceneProgress < 1 ? (
            <Transition type="fade" progress={1 - sceneProgress} duration={transitionWindow}>
              <StoryScene
                character={char}
                expression={prevScene.character_expression}
                pose={prevScene.character_action}
                overlay_text={prevScene.overlay_text}
                image_path={prevScene.image_path}
                duration={prevScene.duration_seconds}
                currentTime={Math.max(0, currentTime - prevScene.duration_seconds)}
                subtitles={storyboard.subtitles}
                cameraEffect={prevScene.camera_effect}
              />
            </Transition>
          ) : null}

          {activeScene.style === "brainrot" ? (
            <BrainrotScene
              character={char}
              expression={activeScene.character_expression}
              pose={activeScene.character_action}
              overlay_text={activeScene.overlay_text}
              image_path={activeScene.image_path}
              duration={activeScene.duration_seconds}
              currentTime={Math.max(0, currentTime - activeScene.start)}
              subtitles={storyboard.subtitles}
            />
          ) : activeScene.style === "explainer" ? (
            <ExplainerScene
              character={char}
              expression={activeScene.character_expression}
              pose={activeScene.character_action}
              overlay_text={activeScene.overlay_text}
              image_path={activeScene.image_path}
              duration={activeScene.duration_seconds}
              currentTime={Math.max(0, currentTime - activeScene.start)}
              subtitles={storyboard.subtitles}
              diagram_text={activeScene.diagram_text}
            />
          ) : activeScene.style === "rhymes" ? (
            <RhymesScene
              character={char}
              expression={activeScene.character_expression}
              pose={activeScene.character_action}
              overlay_text={activeScene.overlay_text}
              image_path={activeScene.image_path}
              duration={activeScene.duration_seconds}
              currentTime={Math.max(0, currentTime - activeScene.start)}
              subtitles={storyboard.subtitles}
            />
          ) : activeScene.style === "couple" ? (
            <CoupleScene
              character={char}
              expression={activeScene.character_expression}
              pose={activeScene.character_action}
              overlay_text={activeScene.overlay_text}
              image_path={activeScene.image_path}
              duration={activeScene.duration_seconds}
              currentTime={Math.max(0, currentTime - activeScene.start)}
              subtitles={storyboard.subtitles}
            />
          ) : (
            <StoryScene
              character={char}
              expression={activeScene.character_expression}
              pose={activeScene.character_action}
              overlay_text={activeScene.overlay_text}
              image_path={activeScene.image_path}
              duration={activeScene.duration_seconds}
              currentTime={Math.max(0, currentTime - activeScene.start)}
              subtitles={storyboard.subtitles}
              cameraEffect={activeScene.camera_effect}
            />
          )}
        </>
      )}
    </div>
  );
};
