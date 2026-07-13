import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from app.db.models import Segment
from app.services.baseline_diarize import (
    DiarizationTurn,
    _apply_speaker_turns_to_segments,
    _load_waveform_input,
    _to_rttm,
)


class BaselineDiarizeTest(unittest.TestCase):
    def test_apply_speaker_turns_to_segments_uses_midpoint(self) -> None:
        segments = [
            Segment(
                episode_id=1,
                start_time=0.0,
                end_time=2.0,
                baseline_text="First",
                baseline_speaker="Unknown",
                provider="test",
                model_name="test",
            ),
            Segment(
                episode_id=1,
                start_time=2.0,
                end_time=4.0,
                baseline_text="Second",
                baseline_speaker="Unknown",
                provider="test",
                model_name="test",
            ),
        ]
        turns = [
            DiarizationTurn(0.0, 1.9, "SPEAKER_00", None, "pyannote", "model"),
            DiarizationTurn(1.9, 4.0, "SPEAKER_01", None, "pyannote", "model"),
        ]

        updated = _apply_speaker_turns_to_segments(segments, turns)

        self.assertEqual(updated, 2)
        self.assertEqual(segments[0].baseline_speaker, "SPEAKER_00")
        self.assertEqual(segments[1].baseline_speaker, "SPEAKER_01")

    def test_to_rttm_writes_speaker_turns(self) -> None:
        turns = [
            DiarizationTurn(1.0, 3.5, "SPEAKER_00", None, "pyannote", "model")
        ]

        rttm = _to_rttm(episode_id=25, turns=turns)

        self.assertEqual(
            rttm,
            "SPEAKER episode_25 1 1.000 2.500 <NA> <NA> SPEAKER_00 <NA> <NA>\n",
        )

    def test_load_waveform_input_reads_normalized_wav(self) -> None:
        with TemporaryDirectory() as tmpdir:
            audio_path = Path(tmpdir) / "sample.wav"
            with wave.open(str(audio_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(16000)
                wav_file.writeframes((0).to_bytes(2, "little", signed=True) * 160)

            payload = _load_waveform_input(audio_path)

        self.assertEqual(payload["sample_rate"], 16000)
        self.assertEqual(tuple(payload["waveform"].shape), (1, 160))


if __name__ == "__main__":
    unittest.main()
