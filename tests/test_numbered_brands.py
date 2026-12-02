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

    def test_grocery_terminal_formats_only_match_leading_brands(self):
        matcher = MerchantMatcher([{'title': 'LIDL283FRIHEDEN', 'merchant': 'Lidl'},
                                   {'title': 'COOP KVICKLY Centrum', 'merchant': 'Kvickly'},
                                   {'title': 'FOETEX Centrum', 'merchant': 'Føtex'}])
        for text, expected in [('LIDL140NYBUTIK DK 123', 'Lidl'), ('COOP KVICKLY Nord 4', 'Kvickly'),
                               ('FOETEX Ny afdeling', 'Føtex'), ('Føtex Syd', 'Føtex'),
                               ('COOP Brugsen Nord', None), ('Lidlservice123', None),
                               ('Betaling ved FOETEX Nord', None)]:
            with self.subTest(text=text):
                self.assertEqual(matcher.match(text), expected)

    def test_paypal_spotify_recipient_and_variable_reference(self):
        matcher = MerchantMatcher([])
        self.assertEqual(matcher.match('MCD 05649 PAYPAL *SPOTIFY*P3FF0A'), 'Spotify')
        self.assertIsNone(matcher.match('MCD 05649 PAYPAL *OTHER*SPOTIFY'))
        self.assertIsNone(matcher.match('PAYPAL *SPOTIFYSHOP*P3FF0A'))
        matcher = MerchantMatcher([{'title': 'PAYPAL *SPOTIFY*ABC123', 'merchant': 'Musik'}])
        self.assertEqual(matcher.match('MCD 00001 PAYPAL *Spotify*NEW123'), 'Musik')
