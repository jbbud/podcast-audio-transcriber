import unittest

from pydantic import ValidationError

from app.schemas.transcription import ChunkTurnUpdate, ChunkUpdate


class ChunkUpdateSchemaTest(unittest.TestCase):
    def test_normalizes_empty_strings_to_none(self) -> None:
        payload = ChunkUpdate(
            corrected_text="  ",
            corrected_speaker=" SPEAKER_00 ",
            notes="",
        )

        self.assertIsNone(payload.corrected_text)
        self.assertEqual(payload.corrected_speaker, "SPEAKER_00")
        self.assertIsNone(payload.notes)

    def test_rejects_unknown_review_status(self) -> None:
        with self.assertRaises(ValidationError):
            ChunkUpdate(review_status="done")

    def test_rejects_unknown_turn_review_status(self) -> None:
        with self.assertRaises(ValidationError):
            ChunkTurnUpdate(id=1, review_status="done")

    def test_allows_new_turn_without_existing_id(self) -> None:
        payload = ChunkUpdate(
            replace_turns=True,
            turns=[
                ChunkTurnUpdate(
                    start_time=1.0,
                    end_time=2.0,
                    baseline_text="Hello",
                    baseline_speaker="SPEAKER_00",
                    corrected_text="Hello",
                    corrected_speaker="SPEAKER_00",
                    review_status="reviewed",
                )
            ],
        )

        self.assertTrue(payload.replace_turns)
        self.assertIsNone(payload.turns[0].id)


if __name__ == "__main__":
    unittest.main()
