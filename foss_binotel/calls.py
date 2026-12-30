"""What a user of the CRM does with Binotel: starts a call and listens to a recording."""

import re

import frappe
import phonenumbers
from crm.integrations import api as crm_api
from crm.utils import sales_user_only
from frappe import _

from foss_binotel.binotel_api.client import BinotelError
from foss_binotel.webhooks import ID_PREFIX, RECORDING_MARKER

RECORDING_CACHE_SECONDS = 10 * 60  # Binotel's address of a recording lives 15 minutes


@frappe.whitelist(methods=["POST"])
@sales_user_only
def make_call(phone: str):
	"""Binotel rings the user's phone, then the client. The call log comes with the "call completed" request."""
	settings = frappe.get_single("Binotel Settings")
	if not settings.enabled:
		frappe.throw(_("Binotel is switched off. An administrator switches it on in Binotel Settings."))
	internal_number = frappe.db.get_value(
		"CRM Telephony Agent", {"user": frappe.session.user}, "binotel_number"
	)
	if not internal_number:
		frappe.throw(
			_(
				"Your internal number of Binotel is not set. An administrator sets it in Desk, in your CRM Telephony Agent record."
			)
		)
	request(
		"calls/internal-number-to-external-number",
		internalNumber=internal_number,
		externalNumber=number_to_dial(phone),
	)


def number_to_dial(phone):
	"""As dialled from Ukraine, digits only: 0441234567, or 00 and the country code for another country."""
	try:
		number = phonenumbers.parse(phone, "UA")
	except phonenumbers.NumberParseException:
		number = None
	if not number or not phonenumbers.is_valid_number(number):
		frappe.throw(
			_("{0} is not a valid phone number.").format(frappe.bold(frappe.utils.escape_html(phone)))
		)
	return re.sub(r"\D", "", phonenumbers.format_out_of_country_calling_number(number, "UA"))


@frappe.whitelist()
def get_recording_url(call_log_name: str):
	"""Replaces the CRM's method of the same name: gives a Binotel call its fresh recording address, then lets the CRM's
	own method check, fetch and stream it. Every other call goes straight there."""
	marker = frappe.db.get_value("CRM Call Log", call_log_name, "recording_url") or ""
	if not call_log_name.startswith(ID_PREFIX) or not marker.startswith(RECORDING_MARKER):
		return crm_api.get_recording_url(call_log_name)

	frappe.has_permission("CRM Call Log", "read", call_log_name, throw=True)
	url = recording_url(call_log_name.removeprefix(ID_PREFIX))
	try:
		# for the CRM's method only, never committed
		frappe.db.set_value("CRM Call Log", call_log_name, "recording_url", url, update_modified=False)
		return crm_api.get_recording_url(call_log_name)
	finally:
		frappe.db.rollback()
		frappe.clear_document_cache("CRM Call Log", call_log_name)


def recording_url(call_id):
	"""The player sends several requests for one recording, so the address is kept for a while."""
	cache_key = f"binotel_recording:{call_id}"
	url = frappe.cache.get_value(cache_key)
	if not url:
		url = request("stats/call-record", generalCallID=call_id).get("url")
		if not url:
			frappe.throw(_("Binotel has no recording of this call."))
		frappe.cache.set_value(cache_key, url, expires_in_sec=RECORDING_CACHE_SECONDS)
	return url


def request(method, **params):
	try:
		return frappe.get_single("Binotel Settings").client().request(method, **params)
	except BinotelError as error:
		frappe.throw(_(error.message), title=_("Binotel"))
