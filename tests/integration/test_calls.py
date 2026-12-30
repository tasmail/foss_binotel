import frappe
import pytest
from crm.integrations import api as crm_api
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from foss_binotel import calls
from foss_binotel.binotel_api.client import BinotelError
from tests.fakes import CALL_ID, FAKE_KEY, FAKE_SECRET, completed
from tests.integration.conftest import OUTSIDER, SELLER, http, webhook

MAKE_CALL = "/api/method/foss_binotel.calls.make_call"
PLAY = "/api/method/crm.integrations.api.get_recording_url?call_log_name="


# The call button


def test_a_call_starts_from_the_number_of_the_user(settings, agent, binotel):
	frappe.set_user(SELLER)
	calls.make_call("+380 67 000 00 01")
	url, body = binotel.requests[0]
	assert url.endswith("/calls/internal-number-to-external-number.json")
	assert body == {
		"internalNumber": "901",
		"externalNumber": "0670000001",
		"key": FAKE_KEY,
		"secret": FAKE_SECRET,
	}
	assert frappe.db.count("CRM Call Log") == 0  # the "call completed" request writes it


@pytest.mark.parametrize(
	("phone", "dialled"), [("067 000-00-01", "0670000001"), ("+49 30 000001", "004930000001")]
)
def test_the_number_is_dialled_as_from_ukraine(phone, dialled):
	assert calls.number_to_dial(phone) == dialled


def test_a_call_that_cannot_start_says_why(settings, binotel):
	frappe.set_user(SELLER)
	with pytest.raises(frappe.ValidationError, match="internal number of Binotel is not set"):
		calls.make_call("0670000001")
	with pytest.raises(frappe.ValidationError, match="not a valid phone number"):
		calls.number_to_dial("<b>12</b>")
	frappe.set_user("Administrator")
	settings.enabled = 0
	settings.save()
	with pytest.raises(frappe.ValidationError, match="switched off"):
		calls.make_call("0670000001")
	assert binotel.requests == []


def test_a_refusal_of_binotel_is_shown(settings, agent, binotel):
	binotel.answer = BinotelError("The line is not registered")
	frappe.set_user(SELLER)
	with pytest.raises(frappe.ValidationError, match="The line is not registered"):
		calls.make_call("0670000001")


def test_guests_and_other_users_cannot_call(settings, agent, binotel):
	form = {"phone": "0670000001"}
	assert http("POST", MAKE_CALL, data=form).status_code == 403
	assert http("POST", MAKE_CALL, data=form, user=OUTSIDER).status_code == 403
	assert http("GET", f"{MAKE_CALL}?phone=0670000001", user=SELLER).status_code == 403
	assert binotel.requests == []


# The recording


class Audio:
	status_code = 200
	headers = {"Content-Type": "audio/mpeg", "Content-Length": "5"}  # noqa: RUF012

	def raise_for_status(self):
		pass

	def iter_content(self, chunk_size):
		yield b"audio"

	def close(self):
		pass


@pytest.fixture
def fetched(monkeypatch):
	urls = []
	monkeypatch.setattr(crm_api, "_fetch_recording", lambda url, *args: urls.append(url) or Audio())
	return urls


@pytest.fixture
def recorded(settings, binotel):
	webhook(settings, "call_completed", completed())
	binotel.answer = {"status": "success", "url": "https://records.example.com/first.mp3"}
	return f"binotel-{CALL_ID}"


def test_the_player_gets_a_fresh_address_that_is_never_stored(recorded, binotel, fetched):
	for _request in range(2):
		response = http("GET", PLAY + recorded, user=SELLER)
		assert response.status_code == 200 and response.get_data() == b"audio"
	assert fetched == ["https://records.example.com/first.mp3"] * 2
	assert [body["generalCallID"] for _url, body in binotel.requests] == [CALL_ID]
	assert frappe.db.get_value("CRM Call Log", recorded, "recording_url") == f"binotel:{CALL_ID}"

	# Binotel's address lives 15 minutes, ours is forgotten earlier: a play 20 minutes later asks again
	key = frappe.cache.make_key(f"binotel_recording:{CALL_ID}")
	assert 0 < frappe.cache.ttl(key) <= 600
	frappe.cache.delete_value(f"binotel_recording:{CALL_ID}")
	binotel.answer = {"status": "success", "url": "https://records.example.com/second.mp3"}
	assert http("GET", PLAY + recorded, user=SELLER).status_code == 200
	assert fetched[-1] == "https://records.example.com/second.mp3"


def test_no_read_permission_no_recording(recorded, binotel, fetched):
	assert http("GET", PLAY + recorded).status_code == 403
	assert http("GET", PLAY + recorded, user=OUTSIDER).status_code == 403
	assert binotel.requests == [] and fetched == []


def test_a_call_without_a_recording_says_so(recorded, binotel, fetched):
	binotel.answer = {"status": "success"}
	frappe.set_user(SELLER)
	with pytest.raises(frappe.ValidationError, match="no recording"):
		calls.get_recording_url(recorded)
	assert fetched == []


@pytest.mark.parametrize("medium", ["Twilio", "Exotel", "Manual"])
def test_the_calls_of_others_go_straight_to_the_crm(settings, binotel, fetched, medium):
	log = frappe.get_doc(
		{
			"doctype": "CRM Call Log",
			"type": "Incoming",
			"status": "Completed",
			"from": "1",
			"to": "2",
			"telephony_medium": medium,
			"recording_url": "https://other.example.com/call.mp3",
		}
	).insert()
	frappe.db.commit()
	assert http("GET", PLAY + log.name, user=SELLER).status_code == 200
	assert fetched == ["https://other.example.com/call.mp3"] and binotel.requests == []


def test_without_the_app_the_crm_refuses_the_marker(recorded):
	frappe.set_user(SELLER)
	frappe.local.request = Request(EnvironBuilder().get_environ())
	with pytest.raises(frappe.ValidationError, match="Invalid recording URL"):
		crm_api.get_recording_url(recorded)
