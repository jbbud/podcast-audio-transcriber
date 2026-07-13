def speaker_for_segment_midpoint(
    start_time: float,
    end_time: float,
    speaker_turns: list[dict[str, float | str]],
) -> str:
    midpoint = (start_time + end_time) / 2
    for turn in speaker_turns:
        if float(turn["start_time"]) <= midpoint <= float(turn["end_time"]):
            return str(turn["speaker_label"])
    return "Unknown"
