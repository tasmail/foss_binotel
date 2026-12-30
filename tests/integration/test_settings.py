import frappe
import pytest

from foss_binotel import setup
from foss_binotel.binotel_api.client import BinotelError
from tests.fakes import FAKE_KEY, FAKE_SECRET
from tests.integration.conftest import SELLER


def buttons():
	return frappe.get_all("CRM Form Script", setup.BUTTON_SCRIPTS, ["dt", "enabled"])


def test_the_custom_field_and_the_scripts_are_installed():
	assert frappe.get_meta("CRM Telephony Agent").has_field("binotel_number")
	assert {row.dt for row in buttons()} == {"CRM Lead", "CRM Deal", "Contact"}


def test_the_button_follows_the_switch(settings):
	assert {row.enabled for row in buttons()} == {1}
	settings.enabled = 0
	settings.save()
	assert {row.enabled for row in buttons()} == {0}


def test_only_a_system_manager_reads_the_settings(settings):
	assert settings.has_permission("read")
	assert not frappe.has_permission("Binotel Settings", "read", user=SELLER)


def test_both_addresses_carry_the_webhook_key_and_a_cleared_key_is_replaced(settings):
	key = settings.get_password("webhook_key")
	assert len(key) >= 32
	assert settings.call_settings_url.endswith(f"/api/method/foss_binotel.webhooks.call_settings?key={key}")
	assert settings.as_dict()["call_completed_url"].endswith(f"call_completed?key={key}")
	assert not frappe.db.exists("Singles", {"doctype": "Binotel Settings", "value": ("like", f"%{key}%")})

	settings.save()
	assert settings.get_password("webhook_key") == key
	settings.webhook_key = ""
	settings.save()
	assert settings.get_password("webhook_key") not in ("", key)


@pytest.mark.parametrize(
	"entry", ["10.0.0.5", "192.168.0.0/16", "127.0.0.1", "169.254.1.1", "fe80::1", "0.0.0.0/0", "::/0"]
)
def test_a_private_range_is_refused_in_the_list(settings, entry):
	settings.allowed_addresses = f"194.88.218.116\n{entry}"
	with pytest.raises(frappe.ValidationError, match="private addresses"):
		settings.save()


def test_the_list_takes_addresses_and_networks_and_refuses_rubbish(settings):
	settings.allowed_addresses = "194.88.218.0/24\n185.100.66.145"
	settings.save()
	assert settings.allows("194.88.218.7") and settings.allows("185.100.66.145")
	assert not settings.allows("185.100.66.146")
	settings.allowed_addresses = "sip1.binotel.com"
	with pytest.raises(frappe.ValidationError):
		settings.save()


def test_the_default_list_holds_the_servers_of_binotel():
	assert len(frappe.new_doc("Binotel Settings").allowed_networks()) == 26


def test_check_connection(settings, binotel):
	settings.check_connection()
	assert binotel.requests[0][1] == {"key": FAKE_KEY, "secret": FAKE_SECRET}

	binotel.answer = BinotelError("Access denied")
	with pytest.raises(frappe.ValidationError, match="Access denied"):
		settings.check_connection()

	settings.api_key = ""
	with pytest.raises(frappe.ValidationError, match="Enter the key"):
		settings.check_connection()
