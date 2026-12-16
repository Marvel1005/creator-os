/**
 * Scene transition component.
 */

import { useVideoConfig } from "remotion";
import React from "react";

export type TransitionType = "fade" | "slide" | "wipe" | "cut";

interface TransitionProps {
  type: TransitionType;
  progress: number;
  duration: number;
  children: React.ReactNode;
}

export const Transition: React.FC<TransitionProps> = ({
  type,
  progress,
  duration,
  children,
}) => {
  const { width, height } = useVideoConfig();

  let opacity = 1;
  let transform = "none";
  let clipPath = "none";

  if (type === "fade") {
    opacity = 1 - progress;
  } else if (type === "slide") {
    transform = `translateX(${progress * width * -1}px)`;
  } else if (type === "wipe") {
    clipPath = `inset(0 ${100 - progress * 100}% 0 0)`;
  }

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width,
        height,
        opacity,
        transform,
        clipPath,
        overflow: "hidden",
      }}
    >
      {children}
    </div>
  );
};
