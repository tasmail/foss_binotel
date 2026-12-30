# foss_binotel

Binotel Telephony («Телефонія Binotel»): connects the telephone exchange of Binotel with Frappe CRM v16. It is not made or
endorsed by Binotel.

## What it does

- **Who is calling.** While the phone rings, Binotel asks the site about the number and shows the client's name with a link
  to the deal, lead or contact in its own notification. For an unknown number the link "Create lead" opens the lead list.
  This request creates nothing.
- **Call log.** Every finished call, incoming or outgoing, becomes a standard `CRM Call Log`: both numbers, the user, the
  start, the end, the talking time, the result, linked to the matching deal, lead or contact. "Create Lead" on a call,
  notes and tasks are those of the CRM. SMS and fax reports are accepted and not kept.
- **Call button.** "Call via Binotel" among the quick actions of a lead, a deal and a contact (on a phone, in the header
  menu of a lead and a deal): Binotel rings the user's phone, then the client. The button shows while the integration is on.
- **Recordings** play in the CRM's own player. The address of a recording is asked from Binotel at that moment and never
  stored.

Not included: a popup inside the CRM, a softphone, call transfer, routing, statistics, SMS, fax, more than one Binotel
account per site.

## Setup

1. Set the country of the site (System Settings) to Ukraine. Phone numbers saved without the country code (`067…`) are read
   as numbers of that country; on a site of another country only clients saved as `+380…` are found.
2. Ask Binotel support (`support@binotel.ua`) for the API key and secret of your company, type them into **Binotel
   Settings**, tick "Enabled", save, press "Check connection".
3. Send both addresses of the form to Binotel support and ask to register them as API CALL SETTINGS and API CALL COMPLETED.
4. In Desk, open or create the **CRM Telephony Agent** record of each user and fill in "Binotel internal number".

A request from a server that is not in "Allowed server addresses" is refused and named in the Error Log. Add the address
only after Binotel confirmed that it is theirs; Binotel repeats the report of a call for about 38 hours, so no call is lost
meanwhile.

If the Error Log names a **private** address (`10.…`, `172.16.…`, `192.168.…`), the proxy in front of the site hides who sends
the request. Correct the `X-Forwarded-For` header of the proxy; the app never accepts such an address.

## Security decisions

- Two guest methods, POST only. Each request must carry the webhook key in its address, compared in constant time, and
  come from a public address of the list. Otherwise the answer is a bare 403. The key alone is not enough on purpose: an
  address with its key reaches the access logs of the web servers.
- The client address is Frappe's `request_ip`: the right-most public hop of `X-Forwarded-For`, so a sender cannot forge it.
- The key and the numbers are taken out of the request before anything can fail, because an Error Log keeps the fields of
  the request. An Error Log entry names the call id or the refused address.
- A call is committed before Binotel hears "success"; a failure is answered with an error, and Binotel repeats the request.
- The secret is a Password field, sent only in the body of a request to `api.binotel.com`, never in a URL, a log or an error.
- Only the webhook makes a call log named `binotel-…` and marks its recording; a user can neither create nor rename one to
  such a name nor set the marker, so no one can ask for the recording of a call they invented.
- Recordings go through the CRM's own proxy with its permission check and its protection against internal addresses.

## Not confirmed yet

Written from Binotel's public samples and a 2024 copy of its API reference, not yet tried with a real account: the exact
form of the fields in the "call completed" request, that Binotel accepts a key in the address and an answer without a
client name, the timeout of the "call settings" request, the format of a foreign number for the call button, and whether
the list of servers is current.

## Development

Unit tests need no bench: `pip install ruff==0.17.3 pytest==9.2.0 pytest-cov==7.1.0 requests`, then `ruff check . && ruff
format --check . && pytest --cov`. `tests/integration` runs in CI on a real bench (Frappe and CRM 16, MariaDB, Redis) against
a fake Binotel; on your own throwaway site, from the `sites` folder: `BINOTEL_SITE=<site> ../env/bin/python -m pytest
../apps/foss_binotel/tests/integration`. Rules for contributors: `AGENTS.md`.

## Licence

Copyright (c) 2026 Andrii Tkachenko. Licensed under the GNU AGPL-3.0-or-later. See `LICENSE`. No code is copied from other
projects.
