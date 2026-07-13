import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Base, Chunk, Episode, Segment, SpeakerTurn
from app.services.chunker import (
    ChunkingConfig,
    ChunkingError,
    build_chunk_specs,
    build_chunk_turn_specs,
    generate_episode_chunks,
)


class ChunkerTest(unittest.TestCase):
    def test_build_chunk_specs_groups_to_target_duration(self) -> None:
        segments = [
            _segment(0, 8, "A", "one"),
            _segment(8, 16, "A", "two"),
            _segment(16, 25, "A", "three"),
            _segment(25, 33, "A", "four"),
            _segment(33, 42, "A", "five"),
        ]

        specs = build_chunk_specs(segments, ChunkingConfig())

        self.assertEqual(len(specs), 2)
        self.assertEqual((specs[0].start_time, specs[0].end_time), (0, 25))
        self.assertEqual(specs[0].baseline_speaker, "A")
        self.assertEqual(specs[0].baseline_text, "one two three")
        self.assertEqual((specs[1].start_time, specs[1].end_time), (25, 42))

    def test_build_chunk_specs_breaks_on_speaker_change_after_minimum(self) -> None:
        segments = [
            _segment(0, 6, "A", "one"),
            _segment(6, 12, "A", "two"),
            _segment(12, 18, "B", "three"),
        ]

        specs = build_chunk_specs(segments, ChunkingConfig())

        self.assertEqual(len(specs), 2)
        self.assertEqual(specs[0].baseline_speaker, "A")
        self.assertEqual(specs[1].baseline_speaker, "B")

    def test_build_chunk_specs_allows_mixed_short_speaker_change(self) -> None:
        segments = [
            _segment(0, 4, "A", "one"),
            _segment(4, 8, "B", "two"),
            _segment(8, 14, "B", "three"),
        ]

        specs = build_chunk_specs(segments, ChunkingConfig())

        self.assertEqual(len(specs), 1)
        self.assertEqual(specs[0].baseline_speaker, "Mixed")
        self.assertEqual(specs[0].baseline_text, "one two three")

    def test_build_chunk_turn_specs_splits_words_by_diarization_turns(self) -> None:
        segment = _segment(0, 4, "Unknown", "hello world there friend")
        segment.word_timestamps = [
            {"word": "hello", "start_time": 0.1, "end_time": 0.6},
            {"word": "world", "start_time": 0.7, "end_time": 1.4},
            {"word": "there", "start_time": 2.1, "end_time": 2.7},
            {"word": "friend", "start_time": 2.8, "end_time": 3.4},
        ]

        chunk = build_chunk_specs([segment], ChunkingConfig())[0]
        turns = build_chunk_turn_specs(
            chunk,
            [
                _speaker_turn(0, 2, "SPEAKER_00"),
                _speaker_turn(2, 4, "SPEAKER_01"),
            ],
        )

        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0].baseline_speaker, "SPEAKER_00")
        self.assertEqual(turns[0].baseline_text, "hello world")
        self.assertEqual(turns[1].baseline_speaker, "SPEAKER_01")
        self.assertEqual(turns[1].baseline_text, "there friend")

    def test_build_chunk_turn_specs_falls_back_to_segments(self) -> None:
        chunk = build_chunk_specs(
            [
                _segment(0, 4, "SPEAKER_00", "one"),
                _segment(4, 8, "SPEAKER_01", "two"),
            ],
            ChunkingConfig(),
        )[0]

        turns = build_chunk_turn_specs(chunk, [])

        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0].baseline_speaker, "SPEAKER_00")
        self.assertEqual(turns[0].baseline_text, "one")
        self.assertEqual(turns[1].baseline_speaker, "SPEAKER_01")
        self.assertEqual(turns[1].baseline_text, "two")

    def test_generate_episode_chunks_refuses_to_replace_reviewed_chunks(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session_factory = sessionmaker(bind=engine)

        with session_factory() as db:
            episode = Episode(
                rss_feed_url="https://example.test/feed.xml",
                title="Chunk Guard",
                enclosure_url="https://example.test/audio.mp3",
            )
            db.add(episode)
            db.flush()
            db.add(
                Segment(
                    episode_id=episode.id,
                    start_time=0.0,
                    end_time=12.0,
                    baseline_text="hello there",
                    baseline_speaker="SPEAKER_00",
                    provider="test",
                    model_name="test",
                )
            )
            db.add(
                Chunk(
                    episode_id=episode.id,
                    start_time=0.0,
                    end_time=12.0,
                    baseline_text="hello there",
                    baseline_speaker="SPEAKER_00",
                    corrected_text="Hello there",
                    review_status="reviewed",
                )
            )
            db.commit()

            with self.assertRaises(ChunkingError):
                generate_episode_chunks(
                    db=db,
                    episode=episode,
                    data_dir=Path("."),
                    ffmpeg_path="ffmpeg",
                    config=ChunkingConfig(write_audio=False),
                )

            result = generate_episode_chunks(
                db=db,
                episode=episode,
                data_dir=Path("."),
                ffmpeg_path="ffmpeg",
                config=ChunkingConfig(write_audio=False),
                force=True,
            )
            self.assertEqual(len(result.chunks), 1)


def _segment(start: float, end: float, speaker: str, text: str) -> Segment:
    return Segment(
        episode_id=1,
        start_time=start,
        end_time=end,
        baseline_text=text,
        baseline_speaker=speaker,
        provider="test",
        model_name="test",
    )


def _speaker_turn(start: float, end: float, speaker: str) -> SpeakerTurn:
    return SpeakerTurn(
        episode_id=1,
        start_time=start,
        end_time=end,
        speaker_label=speaker,
        provider="test",
        model_name="test",
    )


if __name__ == "__main__":
    unittest.main()
