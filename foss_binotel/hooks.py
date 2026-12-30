app_name = "foss_binotel"
app_title = "Binotel Telephony"
app_publisher = "Andrii Tkachenko"
app_description = (
	"Binotel telephony for Frappe CRM: who is calling, the call log, the call button and recordings"
)
app_email = "foss@foss.ua"
app_license = "AGPL-3.0-or-later"

required_apps = ["crm"]
require_type_annotated_api_methods = True

fixtures = [
	{"dt": "Custom Field", "filters": [["module", "=", "Binotel"]]},
	{"dt": "CRM Form Script", "filters": [["name", "like", "Binotel call button - %"]]},
]

after_migrate = "foss_binotel.setup.show_call_button"
before_uninstall = "foss_binotel.setup.before_uninstall"

# The name and the marker of a call decide which recording is asked from Binotel: users cannot write them
doc_events = {
	"CRM Call Log": {
		"validate": "foss_binotel.calls.validate_call_log",
		"before_rename": "foss_binotel.calls.before_rename_call_log",
	},
}

override_whitelisted_methods = {
	"crm.integrations.api.get_recording_url": "foss_binotel.calls.get_recording_url",
}
