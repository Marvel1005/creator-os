/**
 * Character library — reusable character rigs for consistent animation
 * across scenes and episodes.
 *
 * Each character has a stable `consistent_id` that ensures the same
 * visual identity (colors, proportions, accessories) is reused everywhere.
 */

export type ExpressionId = "neutral" | "happy" | "sad" | "angry" | "surprised" | "excited";
export type PoseId = "idle" | "wave" | "point" | "walk" | "sit" | "jump" | "nod" | "shake";
export type StyleId = "brainrot" | "story" | "explainer" | "rhymes" | "couple";

export interface CharacterDefinition {
  consistent_id: string;
  name: string;
  style: StyleId;
  primary_color: string;
  secondary_color: string;
  accent_color: string;
  height_px: number;
  head_radius_px: number;
  body_width_px: number;
  expressions: ExpressionId[];
  default_expression: ExpressionId;
  default_pose: PoseId;
}

export const CHARACTER_STYLES: Record<StyleId, Partial<CharacterDefinition>> = {
  brainrot: {
    primary_color: "#FF3B30",
    secondary_color: "#FFD60A",
    accent_color: "#00FF00",
    head_radius_px: 48,
    body_width_px: 60,
  },
  story: {
    primary_color: "#4A90E2",
    secondary_color: "#F5A623",
    accent_color: "#7ED321",
    head_radius_px: 40,
    body_width_px: 50,
  },
  explainer: {
    primary_color: "#2C3E50",
    secondary_color: "#3498DB",
    accent_color: "#E74C3C",
    head_radius_px: 36,
    body_width_px: 45,
  },
  rhymes: {
    primary_color: "#FF9FF3",
    secondary_color: "#FFA7C1",
    accent_color: "#FFD32A",
    head_radius_px: 44,
    body_width_px: 55,
  },
  couple: {
    primary_color: "#FF6B9D",
    secondary_color: "#C4E538",
    accent_color: "#7ED6DF",
    head_radius_px: 40,
    body_width_px: 50,
  },
};

export const DEFAULT_CHARACTER: CharacterDefinition = {
  consistent_id: "char_default",
  name: "Default",
  style: "story",
  primary_color: "#4A90E2",
  secondary_color: "#F5A623",
  accent_color: "#7ED321",
  height_px: 180,
  head_radius_px: 40,
  body_width_px: 50,
  expressions: ["neutral", "happy", "surprised"],
  default_expression: "neutral",
  default_pose: "idle",
};

export function getCharacterStyle(style: StyleId): Partial<CharacterDefinition> {
  return CHARACTER_STYLES[style] ?? CHARACTER_STYLES.story;
}

/**
 * Expression face configurations (eyes, mouth, eyebrows).
 * Used by the Character component to render consistent facial expressions.
 */
export const EXPRESSION_FACES: Record<ExpressionId, { eyes: string; mouth: string; brow: string }> = {
  neutral: { eyes: "o o", mouth: "—", brow: "— —" },
  happy: { eyes: "^ ^", mouth: "∪", brow: "— —" },
  sad: { eyes: "v v", mouth: "∩", brow: "‾ ‾" },
  angry: { eyes: "><", mouth: "—", brow: "∩ ∩" },
  surprised: { eyes: "o o", mouth: "O", brow: "^ ^" },
  excited: { eyes: "^ ^", mouth: "w", brow: "^ ^" },
};

/**
 * Pose configurations (body position, arm angle, leg position).
 */
export const POSE_CONFIGS: Record<PoseId, { body_rotation: number; arm_angle: number; leg_offset: number }> = {
  idle: { body_rotation: 0, arm_angle: 0, leg_offset: 0 },
  wave: { body_rotation: 0, arm_angle: -45, leg_offset: 0 },
  point: { body_rotation: 0, arm_angle: 0, leg_offset: 0 },
  walk: { body_rotation: 0, arm_angle: 30, leg_offset: 10 },
  sit: { body_rotation: 15, arm_angle: 0, leg_offset: -20 },
  jump: { body_rotation: 0, arm_angle: 45, leg_offset: -40 },
  nod: { body_rotation: 0, arm_angle: 0, leg_offset: 0 },
  shake: { body_rotation: 0, arm_angle: 0, leg_offset: 0 },
};
