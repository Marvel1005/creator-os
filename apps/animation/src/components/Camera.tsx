/**
 * Camera movement component.
 */

import { useVideoConfig } from "remotion";
import React from "react";

export type CameraEffect = "none" | "zoom_in" | "zoom_out" | "pan_left" | "pan_right" | "orbit";

interface CameraProps {
  effect: CameraEffect;
  duration: number;
  intensity: number;
  children: React.ReactNode;
}

export const Camera: React.FC<CameraProps> = ({ effect, duration, intensity, children }) => {
  const { width, height } = useVideoConfig();

  let scale = 1;
  let translateX = 0;
  let translateY = 0;
  let rotate = 0;

  if (effect === "zoom_in") {
    scale = 1 + intensity * 0.3;
  } else if (effect === "zoom_out") {
    scale = 1 - intensity * 0.2;
  } else if (effect === "pan_left") {
    translateX = -intensity * width * 0.15;
  } else if (effect === "pan_right") {
    translateX = intensity * width * 0.15;
  } else if (effect === "orbit") {
    rotate = intensity * 5;
  }

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width,
        height,
        overflow: "hidden",
        transform: `scale(${scale}) translate(${translateX}px, ${translateY}px) rotate(${rotate}deg)`,
        transformOrigin: "center center",
        pointerEvents: "none",
      }}
    >
      {children}
    </div>
  );
};
