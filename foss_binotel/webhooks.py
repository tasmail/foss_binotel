"""The two addresses Binotel calls: who is calling, and a call that has ended.

They are open to guests, so `is_allowed` decides: the integration is on, the key of the address is right and the request
comes from a server of Binotel.
"""

import hmac
import json
from datetime import datetime, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo

import frappe
from crm.integrations.api import find_by_phone
from crm.utils import normalize_phone
from crm.utils.site_url import get_site_url
from frappe import _
from frappe.utils import get_system_timezone
from werkzeug.wrappers import Response

from foss_binotel.binotel_api.payload import CALL_STATUS, nested, read_call

ID_PREFIX = "binotel-"
# In `recording_url` of a call with a recording: Binotel's own address lives 15 minutes, see calls.py
RECORDING_MARKER = "binotel:"
NO_NUMBER = "-"  # the numbers of a CRM Call Log are mandatory; a caller may hide theirs
PAGES = {"CRM Deal": "deals", "CRM Lead": "leads", "Contact": "contacts"}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def call_settings():
	return answer("apiCallSettings", describe_caller)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def call_completed():
	return answer("apiCallCompleted", save_call)


def answer(request_type, handler):
	form = dict(frappe.form_dict)
	# An Error Log keeps `form_dict`: the key and the numbers of the caller stay out of it
	frappe.local.form_dict = frappe._dict()
	if not is_allowed(frappe.request.args.get("key")) or form.get("requestType") != request_type:
		return Response(status=403)
	try:
		result = handler(nested(form))
		# before the answer: after a "success" Binotel does not repeat the request
		frappe.db.commit()
	except Exception:  # noqa: BLE001 - Binotel must get an error, whatever failed
		frappe.db.rollback()
		call_id = form.get("callDetails[generalCallID]")
		frappe.log_error(
			title=f"Binotel: {request_type} failed", message=f"Call: {call_id}\n{frappe.get_traceback()}"
		)
		return Response(status=500)
	return Response(json.dumps(result), content_type="application/json")


def is_allowed(key):
	settings = frappe.get_single("Binotel Settings")
	if not settings.enabled:
		return False
	webhook_key = settings.get_password("webhook_key", raise_exception=False)
	if not key or not webhook_key or not hmac.compare_digest(key.encode(), webhook_key.encode()):
		return False
	if not settings.allows(frappe.local.request_ip):
		frappe.log_error(
			title="Binotel: request from an address that is not allowed",
			message=f"Address: {frappe.local.request_ip}",
		)
		return False
	return True


def describe_caller(payload):
	"""The name and the card of the client for Binotel's own notification. Creates nothing."""
	matches = find_by_phone(normalize_phone(payload.get("externalNumber"), "UA"))
	if not matches:
		customer = {"linkToCrmUrl": get_site_url("crm/leads"), "linkToCrmTitle": _("Create lead")}
	else:
		client = matches[0]
		page = f"crm/{PAGES[client['doctype']]}/{quote(client['docname'], safe='')}"
		customer = {
			"name": client["title"] or client["docname"],
			"linkToCrmUrl": get_site_url(page),
			"linkToCrmTitle": _("Open in CRM"),
		}
	return {"customerData": customer}


def save_call(payload):
	call = read_call(payload.get("callDetails") or {})
	if call:
		write_call_log(call)
	return {"status": "success"}


def write_call_log(call):
	if call["disposition"] not in CALL_STATUS:
		frappe.log_error(
			title="Binotel: unknown disposition", message=f"Call: {call['id']}\n{call['disposition']!r}"
		)
	name = ID_PREFIX + call["id"]
	if frappe.db.exists("CRM Call Log", name):
		log = frappe.get_doc("CRM Call Log", name)
	else:
		log = frappe.new_doc("CRM Call Log", id=name, medium="Binotel")

	incoming = call["type"] == "Incoming"
	client = normalize_phone(call["external_number"], "UA")
	employee = call["internal_number"]
	started = datetime.fromtimestamp(call["started"], ZoneInfo(get_system_timezone())).replace(tzinfo=None)
	log.update(
		{
			"type": call["type"],
			"status": call["status"],
			"from": (client if incoming else employee) or NO_NUMBER,
			"to": (employee if incoming else client) or NO_NUMBER,
			"receiver" if incoming else "caller": user_of(employee),
			"start_time": started,
			"end_time": started + timedelta(seconds=call["waited"] + call["talked"]),
			"duration": call["talked"],
			"recording_url": RECORDING_MARKER + call["id"] if call["recorded"] else None,
		}
	)
	if matches := find_by_phone(client):
		log.link_with_reference_doc(matches[0]["doctype"], matches[0]["docname"])
	frappe.flags.in_binotel_webhook = True  # see calls.validate_call_log
	try:
		log.save(ignore_permissions=True)
	finally:
		frappe.flags.in_binotel_webhook = False


def user_of(internal_number):
	if internal_number:
		return frappe.db.get_value("CRM Telephony Agent", {"binotel_number": internal_number}, "user")
