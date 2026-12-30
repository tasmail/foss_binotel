"""Requests and answers of Binotel, written by hand from its public samples: every number and id is fiction."""

FAKE_KEY = "fake-key"
FAKE_SECRET = "fake-secret"
CLIENT = "0670000001"
INTERNAL_NUMBER = "901"
CALL_ID = "1000001"


def completed(**details):
	"""The form fields of a "call completed" request, as a PHP client sends nested values."""
	call = {
		"generalCallID": CALL_ID,
		"callType": "0",
		"startTime": "1767085200",  # 2025-12-30 09:00:00 UTC
		"internalNumber": INTERNAL_NUMBER,
		"externalNumber": CLIENT,
		"waitsec": "10",
		"billsec": "65",
		"disposition": "ANSWER",
		**details,
	}
	return {"requestType": "apiCallCompleted", **{f"callDetails[{k}]": v for k, v in call.items()}}


class FakeBinotel:
	"""Stands in for `client.http_transport`: gives `answer`, records every request, sends nothing."""

	def __init__(self, answer=None):
		self.answer = answer or {"status": "success"}
		self.requests = []

	def __call__(self, url, body, timeout):
		self.requests.append((url, body))
		if isinstance(self.answer, Exception):
			raise self.answer
		return self.answer
