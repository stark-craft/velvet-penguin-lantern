import copy
import unittest
from unittest.mock import patch

from news_scrapper.internal_content import service


class LeadershipPublishingTests(unittest.TestCase):
    def test_new_message_does_not_archive_existing_leadership(self):
        items = {
            "md": {"id": "md", "content_type": "leadership", "status": "published", "owner_id": "a"},
            "cto": {"id": "cto", "content_type": "leadership", "status": "submitted", "owner_id": "b"},
        }
        before = copy.deepcopy(items["md"])
        with patch.object(service.storage, "load_records", return_value=items), \
             patch.object(service.storage, "write_records") as write, \
             patch.object(service, "_add_owner_notification"):
            result = service.publish_record("cto")
        self.assertEqual(result["status"], "published")
        self.assertEqual(items["md"], before)
        write.assert_called_once_with(items)

    def test_non_leadership_draft_and_publication_cannot_use_hero(self):
        for kind in ("story", "announcement", "document_import"):
            self.assertEqual(service._base_record("a", kind, {"display_section": "hero"})["display_section"], "srid")
            items = {"news": {"id": "news", "content_type": kind, "status": "submitted",
                              "display_section": "hero", "owner_id": "a"}}
            with patch.object(service.storage, "load_records", return_value=items), \
                 patch.object(service.storage, "write_records"), \
                 patch.object(service, "_add_owner_notification"):
                self.assertEqual(service.publish_record("news")["display_section"], "srid")
