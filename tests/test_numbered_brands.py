import unittest

from merchant_matching import MerchantMatcher


class NumberedBrandTests(unittest.TestCase):
    def test_exact_brand_token_and_conflicting_branch(self):
        rules = [{'title': 'REMA1000 Centrum', 'merchant': 'Rema 1000'},
                 {'title': 'REMA1000 Torvet', 'merchant': 'Anden butik'}]
        matcher = MerchantMatcher(rules)
        self.assertEqual(matcher.match('REMA1000 Nord 123'), 'Rema 1000')
        self.assertEqual(matcher.match('REMA1000 Torvet'), 'Anden butik')
        for description in ('REMA1000 Torvet 123 A', 'REMA10001 Nord', 'Køb ved REMA1000'):
            self.assertIsNone(matcher.match(description))
