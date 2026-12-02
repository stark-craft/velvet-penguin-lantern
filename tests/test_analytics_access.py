import os
import unittest
from unittest.mock import patch

from news_scrapper.access_control import service
from news_scrapper.access_control.router import ROLE_CAPABILITIES


class AnalyticsAccessTests(unittest.TestCase):
    def test_aggregate_grant_does_not_grant_individual(self):
        cap = service.INDIVIDUAL_ANALYTICS_CAPABILITY
        with patch.dict(os.environ, {"FULL_ACCESS_ALLOWED_IPS":"127.0.0.1"}, clear=False):
            self.assertIn("analytics.view", service.bootstrap_capabilities_for_ip("127.0.0.1"))
            self.assertNotIn(cap, service.bootstrap_capabilities_for_ip("127.0.0.1"))
        self.assertTrue(all(cap not in values for values in ROLE_CAPABILITIES.values()))

    def test_individual_is_not_inherited_from_ip(self):
        cap = service.INDIVIDUAL_ANALYTICS_CAPABILITY
        records = {"principals": {"browser-a":{"grant_by_ip":True, "known_ips":["127.0.0.1"],
                    "capabilities":["analytics.view",cap]}}}
        with patch.object(service,"_normalized_store",return_value=records):
            self.assertEqual(service.network_capabilities("127.0.0.1"),{"analytics.view"})
            self.assertIn(cap,service.dynamic_capabilities("browser-a"))
            self.assertNotIn(cap,service.dynamic_capabilities("browser-b"))


if __name__ == "__main__":
    unittest.main()
