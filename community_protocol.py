"""Versioned, conservative wire format shared by the app and standalone server."""
import unicodedata

CONSENT_VERSION = '2026-12-02'


def key(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def merchant_key(value):
    return ''.join(char for char in key(value) if char.isalnum())


def safe_pair(bank_text, merchant):
    """Validate the saved pair, allowing ordinary bank text without a card prefix."""
    if not isinstance(bank_text, str) or not isinstance(merchant, str):
        raise ValueError('Banktekst og forhandlernavn skal være tekst.')
    text = key(bank_text)
    name = ' '.join(merchant.split())
    if not 1 <= len(text) <= 1000 or not 1 <= len(name) <= 100:
        raise ValueError('Ugyldig længde på banktekst eller forhandlernavn.')
    if any(unicodedata.category(c).startswith('C') for c in text + name):
        raise ValueError('Ugyldigt kontroltegn.')
    return text, name
