from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from .search_utils import search_variants
from .validation import positive_int


class SearchVariantTests(SimpleTestCase):
    def test_preserves_original_and_normalizes_persian_letters(self):
        self.assertEqual(search_variants("  كليد  "), ("كليد", "کلید"))

    def test_empty_and_duplicate_variants(self):
        self.assertEqual(search_variants(" "), ())
        self.assertEqual(search_variants("memory"), ("memory",))


class PositiveIntegerTests(SimpleTestCase):
    def test_valid_values(self):
        self.assertEqual(positive_int(" 12 ", field="limit", maximum=12), 12)
        self.assertEqual(positive_int(1, field="limit"), 1)

    def test_rejects_invalid_values(self):
        for value in (True, False, 0, -1, 1.5, "", "۱۲", "9" * 13, "13"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                positive_int(value, field="limit", maximum=12)
