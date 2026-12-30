import pytest
import requests

from foss_binotel.binotel_api import client
from tests.fakes import FAKE_KEY, FAKE_SECRET, FakeBinotel


@pytest.fixture
def api():
	return client.Client(FAKE_KEY, FAKE_SECRET)


def test_a_request_carries_the_key_and_the_secret_in_the_body_only(api, monkeypatch):
	fake = FakeBinotel({"status": "success", "listOfEmployees": {}})
	monkeypatch.setattr(client, "http_transport", fake)
	assert api.employees() == {}
	assert fake.requests == [
		(
			"https://api.binotel.com/api/4.0/settings/list-of-employees.json",
			{"key": FAKE_KEY, "secret": FAKE_SECRET},
		)
	]
	assert FAKE_KEY not in repr(api) and FAKE_SECRET not in repr(api)


def test_the_text_of_binotel_is_shown_without_the_secrets(api, monkeypatch):
	answer = {"status": "error", "code": 1, "message": f"Wrong key {FAKE_KEY} or secret {FAKE_SECRET}"}
	monkeypatch.setattr(client, "http_transport", FakeBinotel(answer))
	with pytest.raises(client.BinotelError) as error:
		api.employees()
	assert error.value.message == "Wrong key *** or secret ***"


@pytest.mark.parametrize("answer", [None, [], {}, {"status": "error"}])
def test_an_answer_that_says_nothing_asks_to_try_again(api, monkeypatch, answer):
	monkeypatch.setattr(client, "http_transport", lambda *args: answer)
	with pytest.raises(client.BinotelError, match="does not answer"):
		api.employees()


def test_a_network_failure_does_not_quote_the_request(monkeypatch):
	def fail(url, **kwargs):
		raise requests.ConnectionError(f"cannot send {kwargs['json']}")

	monkeypatch.setattr(requests, "post", fail)
	with pytest.raises(client.BinotelError) as error:
		client.http_transport("https://example.com", {"secret": FAKE_SECRET}, 1)
	assert str(error.value) == client.RETRY_MESSAGE
	assert error.value.__suppress_context__


def test_the_transport_follows_no_redirect_and_reads_json_only(monkeypatch):
	class Page:
		def json(self):
			raise ValueError

	sent = {}
	monkeypatch.setattr(requests, "post", lambda url, **kwargs: sent.update(kwargs) or Page())
	assert client.http_transport("https://example.com", {}, 5) is None
	assert sent["allow_redirects"] is False and sent["timeout"] == 5
