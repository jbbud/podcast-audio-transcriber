import json
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Base, Chunk, ChunkTurn, Episode
from app.services.exporter import export_reviewed_dataset


class DatasetExporterTest(unittest.TestCase):
    def test_export_reviewed_dataset_writes_split_jsonl(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session_factory = sessionmaker(bind=engine)

        with session_factory() as db, tempfile.TemporaryDirectory() as temp_dir:
            episode = Episode(
                rss_feed_url="https://example.test/feed.xml",
                rss_guid="episode-guid",
                title="Export Test",
                enclosure_url="https://example.test/audio.mp3",
                split="train",
                status="chunked",
                speaker_label_map={"SPEAKER_00": "Benjamin"},
            )
            db.add(episode)
            db.flush()

            reviewed_chunk = Chunk(
                episode_id=episode.id,
                start_time=1.0,
                end_time=6.0,
                audio_chunk_path="data/chunks/1/0001.wav",
                baseline_text="hello there",
                corrected_text="Hello there",
                baseline_speaker="SPEAKER_00",
                corrected_speaker="SPEAKER_00",
                review_status="reviewed",
            )
            unreviewed_chunk = Chunk(
                episode_id=episode.id,
                start_time=6.0,
                end_time=10.0,
                audio_chunk_path="data/chunks/1/0002.wav",
                baseline_text="skip me",
                baseline_speaker="SPEAKER_00",
                review_status="unreviewed",
            )
            db.add_all([reviewed_chunk, unreviewed_chunk])
            db.flush()

            db.add(
                ChunkTurn(
                    chunk_id=reviewed_chunk.id,
                    start_time=1.0,
                    end_time=6.0,
                    sort_order=1,
                    baseline_text="hello there",
                    corrected_text="Hello there",
                    baseline_speaker="SPEAKER_00",
                    corrected_speaker="SPEAKER_00",
                    review_status="reviewed",
                )
            )
            db.commit()

            result = export_reviewed_dataset(
                db=db,
                data_dir=Path(temp_dir),
                preview_limit=5,
            )

            self.assertEqual(result.total_count, 1)
            self.assertTrue(result.export_id.startswith("dataset_"))
            self.assertEqual(result.splits[0].split, "train")
            self.assertEqual(result.splits[0].count, 1)
            self.assertEqual(result.splits[1].count, 0)
            self.assertEqual(result.preview[0]["text"], "Hello there")

            train_path = Path(temp_dir) / result.splits[0].path
            self.assertTrue(train_path.exists())
            records = [
                json.loads(line)
                for line in train_path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["speaker"], "Benjamin")
            self.assertEqual(records[0]["speaker_turns"][0]["speaker"], "Benjamin")
            self.assertEqual(
                records[0]["speaker_turns"][0]["baseline_text"],
                "hello there",
            )
            self.assertTrue((Path(temp_dir) / result.manifest_path).exists())
            self.assertTrue((Path(temp_dir) / "exports" / "manifest.json").exists())

    def test_export_requires_all_turns_reviewed(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session_factory = sessionmaker(bind=engine)

        with session_factory() as db, tempfile.TemporaryDirectory() as temp_dir:
            episode = Episode(
                rss_feed_url="https://example.test/feed.xml",
                rss_guid="episode-guid",
                title="Export Test",
                enclosure_url="https://example.test/audio.mp3",
                split="train",
                status="chunked",
            )
            db.add(episode)
            db.flush()

            chunk = Chunk(
                episode_id=episode.id,
                start_time=1.0,
                end_time=6.0,
                audio_chunk_path="data/chunks/1/0001.wav",
                baseline_text="hello there",
                corrected_text="Hello there",
                baseline_speaker="SPEAKER_00",
                corrected_speaker="SPEAKER_00",
                review_status="reviewed",
            )
            db.add(chunk)
            db.flush()
            db.add(
                ChunkTurn(
                    chunk_id=chunk.id,
                    start_time=1.0,
                    end_time=6.0,
                    sort_order=1,
                    baseline_text="hello there",
                    corrected_text="Hello there",
                    baseline_speaker="SPEAKER_00",
                    corrected_speaker="SPEAKER_00",
                    review_status="needs_followup",
                )
            )
            db.commit()

            result = export_reviewed_dataset(db=db, data_dir=Path(temp_dir))

            self.assertEqual(result.total_count, 0)


if __name__ == "__main__":
    unittest.main()
