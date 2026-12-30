"""The Binotel REST API client. This module never imports Frappe.

Binotel takes the key and the secret in the JSON body of every request. They never appear in an error, a log line, a
URL or the `repr` of the client.
"""

API_URL = "https://api.binotel.com/api/4.0"
TIMEOUT = 10  # seconds

RETRY_MESSAGE = "Binotel does not answer now. Try again in a few minutes."


class BinotelError(Exception):
	"""An error to show as it is: Binotel's own text or `RETRY_MESSAGE`."""

	def __init__(self, message):
		super().__init__(message)
		self.message = message


def http_transport(url, body, timeout):
	"""Send one request and return the decoded answer, None when it is not JSON."""
	import requests

	try:
		# no redirects: the body holds the secret
		return requests.post(url, json=body, timeout=timeout, allow_redirects=False).json()
	except ValueError:
		return None
	except requests.RequestException:
		raise BinotelError(RETRY_MESSAGE) from None


class Client:
	def __init__(self, key, secret):
		self._key = key
		self._secret = secret

	def __repr__(self):
		return "Client(<key and secret hidden>)"

	def request(self, method, **params):
		body = {**params, "key": self._key, "secret": self._secret}
		answer = http_transport(f"{API_URL}/{method}.json", body, TIMEOUT)
		if not isinstance(answer, dict):
			raise BinotelError(RETRY_MESSAGE)
		if answer.get("status") != "success":
			message = str(answer.get("message") or RETRY_MESSAGE)
			raise BinotelError(message.replace(self._secret, "***").replace(self._key, "***"))
		return answer

	def employees(self):
		return self.request("settings/list-of-employees").get("listOfEmployees")
