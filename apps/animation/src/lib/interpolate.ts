/**
 * Linear interpolation helper — replaces Remotion's interpolate() in v4.
 * Maps a value from one range to another.
 */

export function interpolate(
  value: number,
  inputRange: [number, number],
  outputRange: [number, number]
): number {
  const [inMin, inMax] = inputRange;
  const [outMin, outMax] = outputRange;
  const t = (value - inMin) / (inMax - inMin);
  return outMin + t * (outMax - outMin);
}
