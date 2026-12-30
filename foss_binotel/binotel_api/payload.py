"""What Binotel posts to the site, read into plain values. This module never imports Frappe."""

import re

# Binotel's `disposition` of a call: the status of a CRM Call Log
CALL_STATUS = {
	"ANSWER": "Completed",
	"TRANSFER": "Completed",
	"ONLINE": "In Progress",
	"BUSY": "Busy",
	"NOANSWER": "No Answer",
	"VM": "No Answer",
	"VM-SUCCESS": "No Answer",
	"CANCEL": "Canceled",
	"CONGESTION": "Failed",
	"CHANUNAVAIL": "Failed",
}
RECORDED = ("ANSWER", "VM-SUCCESS")
CALL_TYPE = {"0": "Incoming", "1": "Outgoing"}


def nested(form):
	"""The form fields of a PHP client as nested dicts: `a[b][c]=1` is `{"a": {"b": {"c": "1"}}}`."""
	result = {}
	for field, value in form.items():
		*parents, name = re.findall(r"[^\[\]]+", field)
		node = result
		for parent in parents:
			node = node.setdefault(parent, {})
		node[name] = value
	return result


def is_message(disposition):
	"""An SMS or a fax: Binotel reports them through the same request."""
	return disposition.startswith("SMS-") or disposition in ("SUCCESS", "FAILED")


def read_call(details):
	"""The call in `callDetails`, None for an SMS or a fax. A call that cannot be read is a ValueError."""
	disposition = str(details.get("disposition") or "")
	if is_message(disposition):
		return None
	call_id = str(details.get("generalCallID") or "")
	if not re.fullmatch(r"[0-9]{1,20}", call_id):
		raise ValueError("generalCallID is not a number")
	call_type = CALL_TYPE.get(str(details.get("callType")))
	if not call_type:
		raise ValueError("callType is neither 0 nor 1")
	return {
		"id": call_id,
		"type": call_type,
		"disposition": disposition,
		"status": CALL_STATUS.get(disposition, "Failed"),
		"external_number": str(details.get("externalNumber") or ""),
		"internal_number": str(details.get("internalNumber") or ""),
		"started": int(details.get("startTime") or ""),
		"waited": int(details.get("waitsec") or 0),
		"talked": int(details.get("billsec") or 0),
		"recorded": disposition in RECORDED,
	}
