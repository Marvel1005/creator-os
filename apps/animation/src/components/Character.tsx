/**
 * Character component — reusable character rig with consistent identity.
 */

import { Canvas, useVideoConfig, useCurrentFrame } from "remotion";
import { useEffect, useRef } from "react";

import {
  CharacterDefinition,
  ExpressionId,
  PoseId,
  EXPRESSION_FACES,
  POSE_CONFIGS,
} from "../lib/characters";

interface CharacterProps {
  character: CharacterDefinition;
  expression: ExpressionId;
  pose: PoseId;
  x: number;
  y: number;
  scale: number;
  frame: number;
}

export const Character: React.FC<CharacterProps> = ({
  character,
  expression,
  pose,
  x,
  y,
  scale,
  frame,
}) => {
  const { width, height } = useVideoConfig();
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, width, height);

    const styleDef = character;
    const poseCfg = POSE_CONFIGS[pose] ?? POSE_CONFIGS.idle;

    const bounce = Math.sin((frame / 30) * Math.PI * 2) * 5 * scale;

    ctx.save();
    ctx.translate(x, y + bounce);
    ctx.scale(scale, scale);

    // Shadow
    ctx.fillStyle = "rgba(0, 0, 0, 0.15)";
    ctx.beginPath();
    ctx.ellipse(0, 85 * scale, 45 * scale, 12 * scale, 0, 0, Math.PI * 2);
    ctx.fill();

    // Body
    ctx.fillStyle = styleDef.secondary_color;
    ctx.beginPath();
    ctx.moveTo(-30 * scale, 20 * scale);
    ctx.lineTo(30 * scale, 20 * scale);
    ctx.lineTo(20 * scale, 75 * scale);
    ctx.lineTo(-20 * scale, 75 * scale);
    ctx.closePath();
    ctx.fill();

    // Arms
    const armAngle = (poseCfg.arm_angle * Math.PI) / 180;
    ctx.strokeStyle = styleDef.secondary_color;
    ctx.lineWidth = 10 * scale;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(-15 * scale, 30 * scale);
    ctx.lineTo(
      -15 * scale + Math.cos(armAngle) * 35 * scale,
      30 * scale + Math.sin(armAngle) * 35 * scale
    );
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(15 * scale, 30 * scale);
    ctx.lineTo(
      15 * scale + Math.cos(-armAngle) * 35 * scale,
      30 * scale + Math.sin(-armAngle) * 35 * scale
    );
    ctx.stroke();

    // Legs
    ctx.beginPath();
    ctx.moveTo(-15 * scale, 75 * scale);
    ctx.lineTo(-15 * scale, 95 * scale + poseCfg.leg_offset * scale);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(15 * scale, 75 * scale);
    ctx.lineTo(15 * scale, 95 * scale + poseCfg.leg_offset * scale);
    ctx.stroke();

    // Head
    ctx.fillStyle = styleDef.primary_color;
    ctx.beginPath();
    ctx.arc(0, -10 * scale, styleDef.head_radius_px * scale, 0, Math.PI * 2);
    ctx.fill();

    // Hair
    ctx.fillStyle = "#2C3E50";
    ctx.beginPath();
    ctx.arc(0, -15 * scale, styleDef.head_radius_px * scale, 0, Math.PI);
    ctx.fill();

    // Eyes
    ctx.fillStyle = "#FFFFFF";
    const eyeY = -15 * scale;
    const eyeOffset = 12 * scale;
    ctx.beginPath();
    ctx.arc(-eyeOffset, eyeY, 5 * scale, 0, Math.PI * 2);
    ctx.arc(eyeOffset, eyeY, 5 * scale, 0, Math.PI * 2);
    ctx.fill();

    // Pupils
    ctx.fillStyle = "#000000";
    ctx.beginPath();
    ctx.arc(-eyeOffset, eyeY, 2.5 * scale, 0, Math.PI * 2);
    ctx.arc(eyeOffset, eyeY, 2.5 * scale, 0, Math.PI * 2);
    ctx.fill();

    // Mouth
    ctx.strokeStyle = "#000000";
    ctx.lineWidth = 3 * scale;
    ctx.lineCap = "round";
    const mouthY = 5 * scale;
    if (expression === "happy" || expression === "excited") {
      ctx.beginPath();
      ctx.arc(0, mouthY + 3 * scale, 7 * scale, 0, Math.PI);
      ctx.stroke();
    } else if (expression === "sad") {
      ctx.beginPath();
      ctx.arc(0, mouthY - 3 * scale, 7 * scale, Math.PI, 2 * Math.PI);
      ctx.stroke();
    } else if (expression === "surprised") {
      ctx.beginPath();
      ctx.arc(0, mouthY, 5 * scale, 0, Math.PI * 2);
      ctx.stroke();
    } else if (expression === "angry") {
      ctx.beginPath();
      ctx.moveTo(-6 * scale, mouthY + 2 * scale);
      ctx.lineTo(6 * scale, mouthY + 2 * scale);
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.moveTo(-6 * scale, mouthY);
      ctx.lineTo(6 * scale, mouthY);
      ctx.stroke();
    }

    ctx.restore();
  }, [character, expression, pose, x, y, scale, frame, width, height]);

  return (
    <canvas
      ref={canvasRef}
      width={Math.round(width)}
      height={Math.round(height)}
      style={{ position: "absolute", top: 0, left: 0, pointerEvents: "none" }}
    />
  );
};
