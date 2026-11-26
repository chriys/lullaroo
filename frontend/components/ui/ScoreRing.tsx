"use client";

import { motion, useReducedMotion } from "framer-motion";
import { useId } from "react";

import { cn } from "@/lib/format";

export function ScoreRing({
  score,
  size = 84,
  label = "score",
  className,
}: {
  score: number;
  size?: number;
  label?: string;
  className?: string;
}) {
  const reduce = useReducedMotion();
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const clamped = Math.max(0, Math.min(10, score));
  const ratio = clamped / 10;
  const stroke = 5;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const warm = clamped >= 8;
  const mid = clamped >= 6;
  const from = warm ? "#f6cf94" : mid ? "#e9b872" : "#d98a78";
  const to = warm ? "#e9b872" : mid ? "#c97a52" : "#b96350";

  return (
    <div
      className={cn("relative inline-flex items-center justify-center", className)}
      style={{ width: size, height: size }}
      title={`${clamped.toFixed(1)} out of 10`}
    >
      <svg width={size} height={size} className="-rotate-90">
        <defs>
          <linearGradient id={`ring-${id}`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={from} />
            <stop offset="100%" stopColor={to} />
          </linearGradient>
        </defs>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="rgba(245,237,225,0.08)"
          strokeWidth={stroke}
        />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={`url(#ring-${id})`}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: circumference * (1 - ratio) }}
          transition={
            reduce ? { duration: 0 } : { duration: 1.1, ease: [0.22, 0.8, 0.2, 1] }
          }
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-[1.55rem] leading-none text-cream">
          {clamped.toFixed(clamped % 1 === 0 ? 0 : 1)}
        </span>
        <span className="mt-1 font-mono text-[0.48rem] uppercase tracking-[0.18em] text-faint">
          {label}
        </span>
      </div>
    </div>
  );
}
