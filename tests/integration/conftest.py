"""Integration tests on a bench with Frappe CRM, against a fake Binotel (no request leaves the machine).

Run from a bench's `sites` folder: `BINOTEL_SITE=test_site python -m pytest ../apps/foss_binotel/tests/integration`. They
commit their own users, clients and calls and remove them again; the site must be a throwaway one.
"""

import os
from threading import Thread

import frappe
import pytest
from frappe.app import application
from werkzeug.test import Client

from foss_binotel.binotel_api import client as binotel_client
from tests.fakes import CLIENT, FAKE_KEY, FAKE_SECRET, INTERNAL_NUMBER, FakeBinotel

SITE = os.environ.get("BINOTEL_SITE", "test_site")
SERVER = "194.88.218.116"  # one of Binotel's
SELLER = "binotel-seller@example.com"
OUTSIDER = "binotel-outsider@example.com"
PASSWORD = "Binotel-tests-26!"


@pytest.fixture(scope="session", autouse=True)
def site():
	frappe.init(site=SITE, sites_path=".")
	frappe.connect()
	frappe.set_user("Administrator")
	frappe.db.set_single_value("System Settings", "country", "Ukraine")
	frappe.db.set_single_value("System Settings", "time_zone", "Europe/Kyiv")
	for email, roles in ((SELLER, ["Sales User"]), (OUTSIDER, [])):
		if not frappe.db.exists("User", email):
			user = frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": email, "send_welcome_email": 0}
			)
			user.flags.ignore_password_policy = True
			user.new_password = PASSWORD
			user.insert()
			user.add_roles(*roles)
	frappe.db.commit()
	yield
	frappe.destroy()


@pytest.fixture(autouse=True)
def clean():
	frappe.set_user("Administrator")
	yield
	frappe.set_user("Administrator")
	frappe.db.rollback()
	for doctype in ("CRM Call Log", "CRM Deal", "CRM Lead", "Contact", "CRM Telephony Agent", "Error Log"):
		for name in frappe.get_all(doctype, pluck="name"):
			frappe.delete_doc(doctype, name, force=True)
	frappe.db.commit()
	frappe.cache.delete_keys("binotel_recording")


@pytest.fixture
def settings():
	doc = frappe.get_single("Binotel Settings")
	doc.update({"enabled": 1, "api_key": FAKE_KEY, "api_secret": FAKE_SECRET, "allowed_addresses": SERVER})
	doc.webhook_key = ""  # a new one for every test
	doc.save()
	frappe.db.commit()
	return doc


@pytest.fixture
def binotel(monkeypatch):
	fake = FakeBinotel()
	monkeypatch.setattr(binotel_client, "http_transport", fake)
	return fake


@pytest.fixture
def agent():
	doc = frappe.get_doc(
		{"doctype": "CRM Telephony Agent", "user": SELLER, "binotel_number": INTERNAL_NUMBER}
	).insert()
	frappe.db.commit()
	return doc


def make_lead(phone=CLIENT):
	lead = frappe.get_doc({"doctype": "CRM Lead", "first_name": "Вигаданий Клієнт", "mobile_no": phone})
	lead.insert()
	frappe.db.commit()
	return lead


def http(method, path, *, sender=SERVER, forwarded=None, user=None, **kwargs):
	"""One request through the whole of Frappe, as nginx passes it on: `sender` connects to the proxy, which appends that
	address to the `X-Forwarded-For` of the request (`forwarded`)."""
	headers = {
		"X-Frappe-Site-Name": SITE,
		"X-Forwarded-For": ", ".join(filter(None, [forwarded, sender])),
	}
	result = []

	def run():
		browser = Client(application)
		if user:
			login = browser.post("/api/method/login", data={"usr": user, "pwd": PASSWORD}, headers=headers)
			assert login.status_code == 200
			login.close()
		response = browser.open(path, method=method, headers=headers, **kwargs)
		response.get_data()
		response.close()
		result.append(response)

	thread = Thread(target=run)  # Frappe keeps the request in thread locals, and so does this test
	thread.start()
	thread.join()
	frappe.db.rollback()  # see what the request committed
	return result[0]


def webhook(settings, method, form, **kwargs):
	key = settings.get_password("webhook_key")
	return http("POST", f"/api/method/foss_binotel.webhooks.{method}?key={key}", data=form, **kwargs)


def error_logs():
	return frappe.get_all("Error Log", fields=["method", "error", "metadata"])
