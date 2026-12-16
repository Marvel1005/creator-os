/**
 * Remotion entry point — defines and registers the storyboard composition.
 *
 * Wraps StoryboardComposition in <Composition> so that useVideoConfig()
 * works inside the component tree. Dimensions come from the storyboard props.
 */

import { Composition, registerRoot } from "remotion";
import { StoryboardComposition } from "./compositions/StoryboardComposition";
import { ASPECT_PRESETS } from "./lib/styles";

export function RootComposition(props: {
  storyboard: any;
  audio_duration: number;
}) {
  const { storyboard } = props;
  const aspect = ASPECT_PRESETS[storyboard?.preset ?? "16:9"];
  const fps = storyboard?.fps ?? 30;
  const durationInFrames = Math.round((storyboard?.duration_seconds ?? 5) * fps);

  return (
    <Composition
      id="StoryboardComposition"
      width={aspect.width}
      height={aspect.height}
      fps={fps}
      durationInFrames={durationInFrames}
      component={StoryboardComposition}
      storyboard={storyboard}
      audio_duration={props.audio_duration}
    />
  );
}

registerRoot(RootComposition as any);
