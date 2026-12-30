"""The call button of the CRM: three standard CRM Form Scripts (a fixture), on while the integration is on."""

import frappe

BUTTON_SCRIPTS = {"name": ("like", "Binotel call button - %")}


def show_call_button():
	"""Also after every migrate: it imports the fixture again, where the scripts are off."""
	enabled = frappe.db.get_single_value("Binotel Settings", "enabled")
	frappe.db.set_value("CRM Form Script", BUTTON_SCRIPTS, "enabled", enabled)


def before_uninstall():
	"""The settings and the custom field go with the module of the app; the call logs stay."""
	frappe.db.delete("CRM Form Script", BUTTON_SCRIPTS)
