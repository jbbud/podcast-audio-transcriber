import unittest
from pathlib import Path

from app.services.audio_download import infer_audio_extension, raw_audio_path
from app.services.audio_tools import resolve_storage_path, to_storage_path


class AudioServicesTest(unittest.TestCase):
    def test_infer_audio_extension_from_mime_type(self) -> None:
        extension = infer_audio_extension(
            "https://anchor.fm/s/example/podcast/play/1/file",
            "audio/x-m4a",
        )

        self.assertEqual(extension, ".m4a")

    def test_infer_audio_extension_from_encoded_url(self) -> None:
        extension = infer_audio_extension(
            "https://anchor.fm/s/example/podcast/play/1/"
            "https%3A%2F%2Fcdn.example.com%2Fepisode.mp3",
            None,
        )

        self.assertEqual(extension, ".mp3")

    def test_storage_paths_are_relative_to_project_root(self) -> None:
        data_dir = Path("C:/project/data")
        path = raw_audio_path(data_dir, 12, ".mp3")

        stored = to_storage_path(data_dir, path)
        resolved = resolve_storage_path(data_dir, stored)

        self.assertEqual(stored, "data/raw_audio/12.mp3")
        self.assertEqual(resolved, path)


if __name__ == "__main__":
    unittest.main()
