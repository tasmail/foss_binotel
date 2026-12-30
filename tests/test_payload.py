import pytest

from foss_binotel.binotel_api.payload import nested, read_call
from tests.fakes import completed


def details(**changes):
	return nested(completed(**changes))["callDetails"]


def test_the_form_fields_of_php_become_nested_values():
	form = {"requestType": "x", "a[b]": "1", "a[c][0][d]": "2"}
	assert nested(form) == {"requestType": "x", "a": {"b": "1", "c": {"0": {"d": "2"}}}}


def test_a_call():
	assert read_call(details()) == {
		"id": "1000001",
		"type": "Incoming",
		"disposition": "ANSWER",
		"status": "Completed",
		"external_number": "0670000001",
		"internal_number": "901",
		"started": 1767085200,
		"waited": 10,
		"talked": 65,
		"recorded": True,
	}


@pytest.mark.parametrize(
	("disposition", "status", "recorded"),
	[
		("ANSWER", "Completed", True),
		("TRANSFER", "Completed", False),
		("ONLINE", "In Progress", False),
		("BUSY", "Busy", False),
		("NOANSWER", "No Answer", False),
		("VM", "No Answer", False),
		("VM-SUCCESS", "No Answer", True),
		("CANCEL", "Canceled", False),
		("CONGESTION", "Failed", False),
		("CHANUNAVAIL", "Failed", False),
		("NEW-VALUE", "Failed", False),
	],
)
def test_the_status_of_a_call(disposition, status, recorded):
	call = read_call(details(disposition=disposition, callType="1"))
	assert (call["type"], call["status"], call["recorded"]) == ("Outgoing", status, recorded)


@pytest.mark.parametrize("disposition", ["SMS-SENT", "SUCCESS", "FAILED"])
def test_a_message_is_not_a_call(disposition):
	assert read_call(details(disposition=disposition)) is None


@pytest.mark.parametrize(
	"changes",
	[
		{"generalCallID": "12a"},
		{"generalCallID": ""},
		{"generalCallID": "1" * 21},
		{"generalCallID": "١٢"},
		{"callType": "7"},
		{"startTime": ""},
	],
)
def test_a_call_that_cannot_be_read_is_an_error(changes):
	with pytest.raises(ValueError):
		read_call(details(**changes))
