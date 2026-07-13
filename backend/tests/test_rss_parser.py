import unittest

from app.services.rss_parser import parse_datetime, parse_rss


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Sample Podcast</title>
    <item>
      <title>Week One Preview</title>
      <description>Opening episode</description>
      <pubDate>Fri, 05 Jul 2024 10:00:00 GMT</pubDate>
      <guid>episode-1</guid>
      <link>https://example.com/episodes/1</link>
      <enclosure url="https://cdn.example.com/ep1.mp3" length="12345" type="audio/mpeg" />
    </item>
  </channel>
</rss>
"""


class RssParserTest(unittest.TestCase):
    def test_parse_rss_enclosure(self) -> None:
        episodes = parse_rss(SAMPLE_RSS)

        self.assertEqual(len(episodes), 1)
        self.assertEqual(episodes[0].rss_guid, "episode-1")
        self.assertEqual(episodes[0].title, "Week One Preview")
        self.assertEqual(episodes[0].enclosure_url, "https://cdn.example.com/ep1.mp3")
        self.assertEqual(episodes[0].enclosure_type, "audio/mpeg")
        self.assertEqual(episodes[0].enclosure_length, 12345)

    def test_parse_datetime_to_utc(self) -> None:
        parsed = parse_datetime("Fri, 05 Jul 2024 10:00:00 GMT")

        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.isoformat(), "2024-07-05T10:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
