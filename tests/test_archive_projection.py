import unittest

from news_scrapper.archive_projection import project_archive_reader


class ArchiveReaderProjectionTests(unittest.TestCase):
    def test_reader_fields_preserved_without_raw_body(self):
        raw = {
            "title": "Example", "summary": "Summary", "summary_lead": "Lead",
            "summary_points": ["First", "Second"], "why_it_matters": "Impact",
            "image_url": "https://example.com/image.jpg", "article_id": "id-1",
            "source_count": 2, "sources": [
                {"name": "Publisher", "url": "https://example.com/story",
                 "title": "Original", "published": "2026-12-03", "content": "body"},
                "Another publisher",
            ],
            "full_contents": "Large body", "embedding": [0, 1], "private_key": "secret",
        }
        result = project_archive_reader(raw)
        self.assertIs(result["reader_ready"], True)
        for field in ("summary_lead", "summary_points", "why_it_matters",
                      "image_url", "article_id", "source_count"):
            self.assertEqual(result[field], raw[field])
        self.assertEqual(result["sources"][0]["url"], raw["sources"][0]["url"])
        self.assertEqual(result["sources"][1], "Another publisher")
        self.assertNotIn("content", result["sources"][0])
        for field in ("full_contents", "embedding", "private_key"):
            self.assertNotIn(field, result)

    def test_sparse_record_does_not_invent_metadata(self):
        self.assertEqual(project_archive_reader({"title": "Only title"}),
                         {"title": "Only title", "reader_ready": True})


if __name__ == "__main__":
    unittest.main()
