/**
 * Series Memory — character and series consistency across episodes.
 *
 * Inspired by the antigravity-animated-shorts STYLE_BIBLE pattern: a central
 * registry that tracks character appearance (colors, proportions, accessories),
 * voice assignment, personality traits, and relationships so the same character
 * looks, sounds and acts identically in every episode.
 *
 * Usage:
 *   const series = getSeriesMemory("my_series");
 *   const hero = series.getOrCreateCharacter("hero", { name: "Hero", style: "story", ... });
 *   hero.setVoice("en-US-AriaNeural");
 *   const charDef = hero.toCharacterDefinition();
 */

import {
  CharacterDefinition,
  ExpressionId,
  PoseId,
  StyleId,
} from "./characters";
import { StyleDefinition, ContentStyle } from "./styles";

export type VoiceId = string;

export interface CharacterPersonality {
  /** Short archetype label, e.g. "curious kid", "weary mentor", "chaotic trickster" */
  archetype: string;
  /** Keywords that describe how the character speaks and acts */
  traits: string[];
  /** Typical emotional range for this character */
  mood: "calm" | "energetic" | "anxious" | "cheerful" | "serious" | "playful";
}

export interface CharacterSeriesEntry {
  /** Stable ID reused across all episodes */
  consistent_id: string;
  name: string;
  style: StyleId;
  /** Visual appearance (colors, proportions) */
  primary_color: string;
  secondary_color: string;
  accent_color: string;
  height_px: number;
  head_radius_px: number;
  body_width_px: number;
  /** Voice assignment — same TTS voice across all episodes */
  voice_id?: VoiceId;
  /** Personality / acting notes */
  personality: CharacterPersonality;
  /** Default expression and pose */
  default_expression: ExpressionId;
  default_pose: PoseId;
  /** Available expressions and poses */
  expressions: ExpressionId[];
  poses: PoseId[];
  /** Reference image URL (optional, for image-to-video consistency) */
  reference_image_url?: string;
}

export interface SeriesMemory {
  series_id: string;
  title: string;
  content_style: ContentStyle;
  /** All characters in this series, keyed by consistent_id */
  characters: Map<string, CharacterSeriesEntry>;
  /** Relationships: character_id -> [related_character_id, ...] */
  relationships: Map<string, string[]>;
  /** Recurring visual motifs / accessory descriptions */
  visual_motifs: string[];
  /** Default voice for narration (if no per-character voice) */
  default_voice_id?: VoiceId;
}

export class SeriesRegistry {
  private series: Map<string, SeriesMemory> = new Map();

  /** Create or retrieve a series memory. */
  getOrCreateSeries(
    series_id: string,
    opts: {
      title: string;
      content_style: ContentStyle;
      default_voice_id?: VoiceId;
    },
  ): SeriesMemory {
    let series = this.series.get(series_id);
    if (!series) {
      series = {
        series_id,
        title: opts.title,
        content_style: opts.content_style,
        characters: new Map(),
        relationships: new Map(),
        visual_motifs: [],
        default_voice_id: opts.default_voice_id,
      };
      this.series.set(series_id, series);
    }
    return series;
  }

  getSeries(series_id: string): SeriesMemory | undefined {
    return this.series.get(series_id);
  }

  listSeries(): SeriesMemory[] {
    return Array.from(this.series.values());
  }
}

export const seriesRegistry = new SeriesRegistry();

/**
 * Convert a CharacterSeriesEntry into a CharacterDefinition for the renderer.
 */
export function entryToCharacterDefinition(
  entry: CharacterSeriesEntry,
): CharacterDefinition {
  return {
    consistent_id: entry.consistent_id,
    name: entry.name,
    style: entry.style,
    primary_color: entry.primary_color,
    secondary_color: entry.secondary_color,
    accent_color: entry.accent_color,
    height_px: entry.height_px,
    head_radius_px: entry.head_radius_px,
    body_width_px: entry.body_width_px,
    expressions: entry.expressions,
    default_expression: entry.default_expression,
    default_pose: entry.default_pose,
  };
}

/**
 * Helper to create a character entry with sensible defaults.
 */
export function createCharacterEntry(opts: {
  consistent_id: string;
  name: string;
  style: StyleId;
  primary_color: string;
  secondary_color: string;
  accent_color: string;
  height_px?: number;
  head_radius_px?: number;
  body_width_px?: number;
  voice_id?: VoiceId;
  personality: CharacterPersonality;
  default_expression?: ExpressionId;
  default_pose?: PoseId;
  expressions?: ExpressionId[];
  poses?: PoseId[];
  reference_image_url?: string;
}): CharacterSeriesEntry {
  return {
    consistent_id: opts.consistent_id,
    name: opts.name,
    style: opts.style,
    primary_color: opts.primary_color,
    secondary_color: opts.secondary_color,
    accent_color: opts.accent_color,
    height_px: opts.height_px ?? 180,
    head_radius_px: opts.head_radius_px ?? 40,
    body_width_px: opts.body_width_px ?? 50,
    voice_id: opts.voice_id,
    personality: opts.personality,
    default_expression: opts.default_expression ?? "neutral",
    default_pose: opts.default_pose ?? "idle",
    expressions: opts.expressions ?? ["neutral", "happy", "surprised"],
    poses: opts.poses ?? ["idle", "wave", "point"],
    reference_image_url: opts.reference_image_url,
  };
}

/**
 * Add a relationship between two characters in a series.
 */
export function addRelationship(
  series: SeriesMemory,
  char_a_id: string,
  char_b_id: string,
): void {
  const a = series.relationships.get(char_a_id) ?? [];
  const b = series.relationships.get(char_b_id) ?? [];
  if (!a.includes(char_b_id)) a.push(char_b_id);
  if (!b.includes(char_a_id)) b.push(char_a_id);
  series.relationships.set(char_a_id, a);
  series.relationships.set(char_b_id, b);
}

/**
 * Get related characters for a given character in a series.
 */
export function getRelatedCharacters(
  series: SeriesMemory,
  char_id: string,
): CharacterSeriesEntry[] {
  const related_ids = series.relationships.get(char_id) ?? [];
  return related_ids
    .map((id) => series.characters.get(id))
    .filter((e): e is CharacterSeriesEntry => e !== undefined);
}
