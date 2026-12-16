/**
 * Visual style definitions for each content type.
 * These define colors, fonts, motion parameters, and caption styling.
 */

export type ContentStyle = "brainrot" | "story" | "explainer" | "rhymes" | "couple";

export interface StyleDefinition {
  name: ContentStyle;
  bg_color: string;
  text_color: string;
  accent_color: string;
  caption_color: string;
  caption_bg: string;
  font_family: string;
  title_font_size: number;
  body_font_size: number;
  caption_font_size: number;
  camera_speed: number; // 0-1
  transition_duration: number; // seconds
  motion_blur: boolean;
  saturated: boolean;
}

export const CONTENT_STYLES: Record<ContentStyle, StyleDefinition> = {
  brainrot: {
    name: "brainrot",
    bg_color: "#0A0A0A",
    text_color: "#FFFFFF",
    accent_color: "#00FF00",
    caption_color: "#FFFFFF",
    caption_bg: "#FF0000",
    font_family: "Impact",
    title_font_size: 72,
    body_font_size: 48,
    caption_font_size: 64,
    camera_speed: 1.5,
    transition_duration: 0.2,
    motion_blur: true,
    saturated: true,
  },
  story: {
    name: "story",
    bg_color: "#F5F5F0",
    text_color: "#2C3E50",
    accent_color: "#E74C3C",
    caption_color: "#2C3E50",
    caption_bg: "#FFFFFF",
    font_family: "Georgia",
    title_font_size: 48,
    body_font_size: 32,
    caption_font_size: 28,
    camera_speed: 0.6,
    transition_duration: 0.8,
    motion_blur: false,
    saturated: false,
  },
  explainer: {
    name: "explainer",
    bg_color: "#FFFFFF",
    text_color: "#2C3E50",
    accent_color: "#3498DB",
    caption_color: "#2C3E50",
    caption_bg: "#ECF0F1",
    font_family: "Helvetica Neue",
    title_font_size: 44,
    body_font_size: 28,
    caption_font_size: 24,
    camera_speed: 0.8,
    transition_duration: 0.5,
    motion_blur: false,
    saturated: false,
  },
  rhymes: {
    name: "rhymes",
    bg_color: "#FFF0F5",
    text_color: "#8E44AD",
    accent_color: "#FF6B9D",
    caption_color: "#FFFFFF",
    caption_bg: "#FF6B9D",
    font_family: "Comic Sans MS",
    title_font_size: 52,
    body_font_size: 36,
    caption_font_size: 34,
    camera_speed: 0.7,
    transition_duration: 0.6,
    motion_blur: false,
    saturated: true,
  },
  couple: {
    name: "couple",
    bg_color: "#FDF2F8",
    text_color: "#831843",
    accent_color: "#EC4899",
    caption_color: "#FFFFFF",
    caption_bg: "#EC4899",
    font_family: "Georgia",
    title_font_size: 46,
    body_font_size: 30,
    caption_font_size: 28,
    camera_speed: 0.5,
    transition_duration: 0.7,
    motion_blur: false,
    saturated: false,
  },
};

export function getStyle(name: ContentStyle): StyleDefinition {
  return CONTENT_STYLES[name] ?? CONTENT_STYLES.story;
}

/**
 * Aspect ratio presets (matching Phase 6 FFmpeg renderer).
 */
export interface AspectPreset {
  name: "9:16" | "16:9" | "1:1";
  width: number;
  height: number;
}

export const ASPECT_PRESETS: Record<string, AspectPreset> = {
  "9:16": { name: "9:16", width: 1080, height: 1920 },
  "16:9": { name: "16:9", width: 1920, height: 1080 },
  "1:1": { name: "1:1", width: 1080, height: 1080 },
};

export function getAspectPreset(name: string): AspectPreset {
  return ASPECT_PRESETS[name] ?? ASPECT_PRESETS["9:16"];
}
