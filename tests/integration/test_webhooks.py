from datetime import datetime

import frappe
import pytest

from tests.fakes import CALL_ID, CLIENT, completed
from tests.integration.conftest import SELLER, SERVER, error_logs, http, make_lead, webhook

URL = "/api/method/foss_binotel.webhooks.call_completed"
CALLER = {
	"requestType": "apiCallSettings",
	"externalNumber": CLIENT,
	"callType": "0",
	"pbxNumber": "0440000001",
}


def calls():
	return frappe.get_all("CRM Call Log", pluck="name")


def the_call():
	return frappe.get_doc("CRM Call Log", f"binotel-{CALL_ID}")


def refused(response):
	return response.status_code == 403 and response.get_data() == b"" and calls() == []


# Who may send


def test_a_wrong_or_missing_key_is_refused(settings):
	assert refused(http("POST", URL, data=completed()))
	assert refused(http("POST", f"{URL}?key=", data=completed()))
	assert refused(http("POST", f"{URL}?key=wrong", data=completed()))
	key = settings.get_password("webhook_key")
	assert refused(http("POST", URL, data={**completed(), "key": key}))  # only in the address
	assert error_logs() == []


def test_an_empty_stored_key_refuses_everybody(settings):
	frappe.db.delete("__Auth", {"doctype": "Binotel Settings", "fieldname": "webhook_key"})
	frappe.db.commit()
	assert refused(http("POST", f"{URL}?key=", data=completed()))
	assert refused(http("POST", f"{URL}?key=None", data=completed()))


def test_a_switched_off_integration_refuses(settings):
	settings.enabled = 0
	settings.save()
	frappe.db.commit()
	assert refused(webhook(settings, "call_completed", completed()))


def test_another_address_is_refused_and_logged_without_the_key_and_the_numbers(settings):
	assert refused(webhook(settings, "call_completed", completed(), sender="203.0.113.7"))
	assert refused(webhook(settings, "call_completed", completed(), sender="8.8.8.8"))
	logs = error_logs()
	assert {log.error for log in logs} == {"Address: 203.0.113.7", "Address: 8.8.8.8"}
	text = frappe.as_json(logs)
	assert settings.get_password("webhook_key") not in text and CLIENT not in text


def test_a_forged_forwarded_address_does_not_help(settings):
	assert refused(webhook(settings, "call_completed", completed(), sender="8.8.8.8", forwarded=SERVER))


def test_a_private_address_is_refused_even_when_it_is_listed(settings):
	frappe.db.set_single_value("Binotel Settings", "allowed_addresses", f"{SERVER}\n10.0.0.5")
	frappe.db.commit()
	assert refused(webhook(settings, "call_completed", completed(), sender="10.0.0.5"))
	# a proxy that hides the client behind itself
	assert refused(webhook(settings, "call_completed", completed(), sender="10.0.0.5", forwarded="10.0.0.5"))


def test_an_empty_list_refuses_everybody(settings):
	settings.allowed_addresses = ""
	settings.save()
	frappe.db.commit()
	assert refused(webhook(settings, "call_completed", completed()))


def test_get_and_a_wrong_request_type_are_refused(settings):
	key = settings.get_password("webhook_key")
	assert http("GET", f"{URL}?key={key}", query_string=None).status_code == 403
	assert refused(webhook(settings, "call_completed", CALLER))
	assert refused(webhook(settings, "call_settings", completed()))


# Who is calling


def customer(response):
	assert response.status_code == 200 and response.content_type == "application/json"
	return response.get_json()["customerData"]


@pytest.mark.parametrize("call_type", ["0", "1"])
@pytest.mark.parametrize("stored", ["067 000 00 01", "380670000001", "+380 67 000 0001"])
def test_a_known_number_gets_the_name_and_the_card(settings, stored, call_type):
	lead = make_lead(stored)
	found = customer(webhook(settings, "call_settings", {**CALLER, "callType": call_type}))
	assert found["name"] == "Вигаданий Клієнт"
	assert found["linkToCrmUrl"].endswith(f"/crm/leads/{lead.name}")
	assert calls() == []


def test_a_contact_name_is_quoted_in_the_link(settings):
	contact = frappe.get_doc({"doctype": "Contact", "first_name": "Вигадана Особа/2"})
	contact.append("phone_nos", {"phone": "+380670000001", "is_primary_mobile_no": 1})
	contact.insert()
	frappe.db.commit()
	link = customer(webhook(settings, "call_settings", CALLER))["linkToCrmUrl"]
	assert "/crm/contacts/%D0%92" in link and link.endswith("%2F2")


@pytest.mark.parametrize("number", ["0670000002", "", "anonymous"])
def test_an_unknown_number_gets_the_lead_list_and_creates_nothing(settings, number):
	make_lead()
	found = customer(webhook(settings, "call_settings", {**CALLER, "externalNumber": number}))
	assert set(found) == {"linkToCrmUrl", "linkToCrmTitle"}
	assert found["linkToCrmUrl"].endswith("/crm/leads")
	assert frappe.db.count("CRM Lead") == 1


def test_on_a_site_of_another_country_only_full_numbers_are_found(settings):
	frappe.db.set_single_value("System Settings", "country", "Germany")
	try:
		national = make_lead("067 000 00 01")
		assert "name" not in customer(webhook(settings, "call_settings", CALLER))
		national.delete()
		make_lead("+380670000001")
		assert "name" in customer(webhook(settings, "call_settings", CALLER))
	finally:
		frappe.db.set_single_value("System Settings", "country", "Ukraine")
		frappe.db.commit()


# A call that has ended


def test_an_incoming_call_is_written_once(settings, agent):
	lead = make_lead()
	for talked in ("0", "65"):
		response = webhook(settings, "call_completed", completed(billsec=talked))
		assert response.status_code == 200 and response.get_json() == {"status": "success"}
	assert calls() == [f"binotel-{CALL_ID}"]
	call = the_call()
	assert (call.type, call.status, call.medium) == ("Incoming", "Completed", "Binotel")
	assert (call.get("from"), call.to, call.receiver, call.caller) == ("+380670000001", "901", SELLER, None)
	assert call.start_time == datetime(2025, 12, 30, 11, 0)  # Kyiv
	assert call.end_time == datetime(2025, 12, 30, 11, 1, 15) and call.duration == 65
	assert [(row.link_doctype, row.link_name) for row in call.links] == [("CRM Lead", lead.name)]
	assert call.recording_url == f"binotel:{CALL_ID}"


def test_an_outgoing_call(settings, agent):
	webhook(settings, "call_completed", completed(callType="1", disposition="BUSY", billsec="0"))
	call = the_call()
	assert (call.type, call.status) == ("Outgoing", "Busy")
	assert (call.get("from"), call.to, call.caller, call.receiver) == ("901", "+380670000001", SELLER, None)
	assert not call.recording_url and call.links == []


def test_a_missed_call_of_a_hidden_number(settings):
	form = completed(externalNumber="anonymous", internalNumber="", disposition="CANCEL")
	assert webhook(settings, "call_completed", form).status_code == 200
	call = the_call()
	assert (call.get("from"), call.to, call.status, call.receiver) == ("-", "-", "Canceled", None)


def test_a_message_is_accepted_and_not_written(settings):
	response = webhook(settings, "call_completed", completed(disposition="SMS-DELIVERED"))
	assert response.get_json() == {"status": "success"}
	assert calls() == [] and error_logs() == []


def test_an_unknown_disposition_is_written_as_failed_and_logged(settings):
	webhook(settings, "call_completed", completed(disposition="NEW-VALUE"))
	assert the_call().status == "Failed"
	assert "NEW-VALUE" in error_logs()[0].error


def test_a_call_id_that_is_not_a_number_is_an_error(settings):
	response = webhook(settings, "call_completed", completed(generalCallID="1-x"))
	assert response.status_code == 500 and calls() == []


def test_a_failed_write_answers_an_error_and_the_repeat_succeeds(settings, monkeypatch):
	from crm.fcrm.doctype.crm_call_log.crm_call_log import CRMCallLog

	def fail(self):
		raise RuntimeError("the database is away")

	with monkeypatch.context() as broken:
		broken.setattr(CRMCallLog, "on_update", fail)  # after the row is inserted
		response = webhook(settings, "call_completed", completed())
	assert response.status_code == 500 and response.get_data() == b"" and calls() == []
	log = error_logs()[0]
	assert CALL_ID in log.error and "the database is away" in log.error
	text = frappe.as_json(log)
	assert settings.get_password("webhook_key") not in text and CLIENT not in text

	assert webhook(settings, "call_completed", completed()).status_code == 200
	assert calls() == [f"binotel-{CALL_ID}"]
