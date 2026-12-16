/**
 * Test render script for the procedural animation engine.
 * Renders three test videos: brainrot, animated story, explainer.
 */

import { execSync } from "child_process";
import { writeFileSync, existsSync, mkdirSync, statSync } from "fs";
import { join } from "path";

const OUT_DIR = join(process.cwd(), "test_renders");
mkdirSync(OUT_DIR, { recursive: true });

const character = {
  consistent_id: "char_hero",
  name: "Hero",
  style: "story",
  primary_color: "#4A90E2",
  secondary_color: "#F5A623",
  accent_color: "#7ED321",
  height_px: 180,
  head_radius_px: 40,
  body_width_px: 50,
  expressions: ["neutral", "happy", "surprised", "sad", "angry"],
  default_expression: "neutral",
  default_pose: "idle",
};

const subtitles = [
  { start: 0, end: 3, text: "Welcome to CreatorOS" },
  { start: 3, end: 6, text: "Procedural animation at zero cost" },
];

function makeStoryboard(style, scenes) {
  return {
    video_id: `test_${style}`,
    title: `Test ${style} video`,
    preset: "16:9",
    duration_seconds: scenes.reduce((sum, s) => sum + s.duration_seconds, 0),
    fps: 30,
    character,
    scenes,
    subtitles,
  };
}

function render(name, storyboard) {
  const propsPath = join(OUT_DIR, `${name}_props.json`);
  writeFileSync(propsPath, JSON.stringify({ storyboard, audio_duration: storyboard.duration_seconds }));

  const outPath = join(OUT_DIR, `${name}.mp4`);

  console.log(`\n=== Rendering ${name} ===`);
  console.log(`Preset: ${storyboard.preset}, Duration: ${storyboard.duration_seconds}s, Scenes: ${storyboard.scenes.length}`);

  const start = Date.now();
  try {
    execSync(
      `npx remotion render src/index.tsx StoryboardComposition "${outPath}" --props="${propsPath}"`,
      { cwd: process.cwd(), stdio: "inherit", timeout: 300000 }
    );
    const elapsed = ((Date.now() - start) / 1000).toFixed(1);
    const size = existsSync(outPath) ? (statSync(outPath).size / 1024).toFixed(1) : 0;
    console.log(`✓ ${name} rendered in ${elapsed}s (${size} KB)`);
    return outPath;
  } catch (err) {
    console.error(`✗ ${name} failed:`, err.message);
    return null;
  }
}

// Test 1: Brainrot animation
const brainrot = makeStoryboard("brainrot", [
  {
    scene_id: "brainrot_1",
    section_id: "sec_1",
    scene_number: 1,
    duration_seconds: 3,
    style: "brainrot",
    camera_effect: "zoom_in",
    transition: "cut",
    character_action: "wave",
    character_expression: "excited",
    overlay_text: "OMG WATCH THIS",
    narration_text: "You won't believe what happens next",
    image_path: null,
    diagram_text: null,
  },
  {
    scene_id: "brainrot_2",
    section_id: "sec_1",
    scene_number: 2,
    duration_seconds: 3,
    style: "brainrot",
    camera_effect: "pan_left",
    transition: "cut",
    character_action: "jump",
    character_expression: "surprised",
    overlay_text: "BRAINROT MAXIMUM",
    narration_text: "This is absolutely insane",
    image_path: null,
    diagram_text: null,
  },
]);

// Test 2: Animated story
const story = makeStoryboard("story", [
  {
    scene_id: "story_1",
    section_id: "sec_1",
    scene_number: 1,
    duration_seconds: 4,
    style: "story",
    camera_effect: "zoom_in",
    transition: "fade",
    character_action: "idle",
    character_expression: "neutral",
    overlay_text: "Once upon a time...",
    narration_text: "Once upon a time, there was a hero",
    image_path: null,
    diagram_text: null,
  },
  {
    scene_id: "story_2",
    section_id: "sec_2",
    scene_number: 2,
    duration_seconds: 4,
    style: "story",
    camera_effect: "pan_right",
    transition: "fade",
    character_action: "wave",
    character_expression: "happy",
    overlay_text: "And they lived happily ever after",
    narration_text: "And they lived happily ever after",
    image_path: null,
    diagram_text: null,
  },
]);

// Test 3: Explainer
const explainer = makeStoryboard("explainer", [
  {
    scene_id: "explainer_1",
    section_id: "sec_1",
    scene_number: 1,
    duration_seconds: 5,
    style: "explainer",
    camera_effect: "none",
    transition: "fade",
    character_action: "idle",
    character_expression: "neutral",
    overlay_text: "How CreatorOS Works",
    narration_text: "CreatorOS turns your ideas into videos automatically",
    image_path: null,
    diagram_text: "Step 1: Write a script",
  },
  {
    scene_id: "explainer_2",
    section_id: "sec_2",
    scene_number: 2,
    duration_seconds: 5,
    style: "explainer",
    camera_effect: "zoom_in",
    transition: "fade",
    character_action: "point",
    character_expression: "neutral",
    overlay_text: "AI-Powered Media Pipeline",
    narration_text: "With Edge-TTS voiceovers and FFmpeg rendering",
    image_path: null,
    diagram_text: "Step 2: Render and publish",
  },
]);

const results = [];
results.push(render("brainrot", brainrot));
results.push(render("story", story));
results.push(render("explainer", explainer));

console.log("\n=== Render Summary ===");
const names = ["brainrot", "story", "explainer"];
for (let i = 0; i < names.length; i++) {
  const outPath = join(OUT_DIR, `${names[i]}.mp4`);
  if (existsSync(outPath)) {
    const size = existsSync(outPath) ? statSync(outPath).size : 0;
    console.log(`✓ ${names[i]}: ${outPath} (${(size / 1024).toFixed(1)} KB)`);
  } else {
    console.log(`✗ ${names[i]}: failed`);
  }
}
