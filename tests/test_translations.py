"""Every visible text of the app is translated into Ukrainian, Russian and German, by the app or by Frappe.

The app only fills gaps: a text of `STANDARD` has no row in our files (checked against the real catalogues in
`tests/integration/test_translations.py`)."""

import re

import pytest

from tests.strings import all_strings, table

LANGUAGES = ["uk", "ru", "de"]
STANDARD = {"Enabled", "Key"}
BRAND = {"Binotel"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_files_hold_exactly_the_texts_of_the_app(language):
	ours = table(language)
	assert set(ours) == all_strings() - STANDARD - BRAND
	assert all(value.strip() and value != key for key, value in ours.items())


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_placeholders_survive(language):
	for key, value in table(language).items():
		assert re.findall(r"\{\d\}", key) == re.findall(r"\{\d\}", value), key
