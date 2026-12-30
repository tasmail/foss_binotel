"""Every user-visible source string of the app: the settings form, the custom field, the `_()` strings of the Python
files, the `__()` strings of the form scripts and the texts shown through a variable."""

import ast
import csv
import json
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "foss_binotel"


def load(path):
	return json.loads((PACKAGE / path).read_text(encoding="utf-8"))


def python_strings():
	found = set()
	for path in sorted(PACKAGE.rglob("*.py")):
		for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
			if (
				isinstance(node, ast.Call)
				and isinstance(node.func, ast.Name)
				and node.func.id == "_"
				and isinstance(node.args[0], ast.Constant)
			):
				found.add(node.args[0].value)
	return found


def all_strings():
	from foss_binotel import hooks
	from foss_binotel.binotel_api.client import RETRY_MESSAGE

	settings = load("binotel/doctype/binotel_settings/binotel_settings.json")
	fields = settings["fields"] + load("fixtures/custom_field.json")
	found = {settings["name"], hooks.app_title, RETRY_MESSAGE} | python_strings()
	for field in fields:
		found |= {field.get("label"), field.get("description")}
	for row in load("fixtures/crm_form_script.json"):
		found |= set(re.findall(r"__\('([^']+)'\)", row["script"]))
	return found - {None}


def table(language):
	with open(PACKAGE / "translations" / f"{language}.csv", encoding="utf-8", newline="") as handle:
		return dict(csv.reader(handle))
