"""Our files only fill gaps: no row gives a value for a text that Frappe or the CRM already translate (a translation
applies to the whole site), and the texts left to Frappe are really translated there."""

from pathlib import Path

import frappe
import pytest
from babel.messages.pofile import read_po

from tests.strings import table
from tests.test_translations import LANGUAGES, STANDARD


def catalogue(app, language):
	path = Path(frappe.get_app_path(app, "locale", f"{language}.po"))
	if not path.exists():  # the CRM has no Ukrainian
		return set()
	with open(path, "rb") as handle:
		return {message.id for message in read_po(handle) if message.string and not message.fuzzy}


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_row_overrides_a_standard_translation(language):
	standard = catalogue("frappe", language)
	assert set(table(language)) & (standard | catalogue("crm", language)) == set()
	assert STANDARD <= standard
