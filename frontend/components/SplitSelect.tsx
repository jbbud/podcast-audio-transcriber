"use client";

import type { EpisodeSplit } from "@/types/episodes";

const SPLITS: EpisodeSplit[] = ["unset", "train", "validation", "test", "exclude"];

export function SplitSelect({
  value,
  onChange,
}: {
  value: EpisodeSplit;
  onChange: (split: EpisodeSplit) => void;
}) {
  return (
    <select
      aria-label="Episode split"
      className="split-select"
      value={value}
      onChange={(event) => onChange(event.target.value as EpisodeSplit)}
    >
      {SPLITS.map((split) => (
        <option key={split} value={split}>
          {split}
        </option>
      ))}
    </select>
  );
}
