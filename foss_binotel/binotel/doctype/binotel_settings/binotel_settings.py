import re
import secrets
from ipaddress import ip_address

import frappe
from crm.utils.site_url import get_site_url
from frappe import _
from frappe.model.document import Document
from frappe.utils.ip_network import TRUSTED_PROXY_NETWORKS, is_ip_in_networks, parse_ip_network

from foss_binotel.binotel_api.client import BinotelError, Client
from foss_binotel.setup import show_call_button


class BinotelSettings(Document):
	@property
	def call_settings_url(self):
		return self.webhook_url("call_settings")

	@property
	def call_completed_url(self):
		return self.webhook_url("call_completed")

	def webhook_url(self, method):
		key = self.get_password("webhook_key", raise_exception=False)
		return get_site_url(f"api/method/foss_binotel.webhooks.{method}?key={key}") if key else None

	def validate(self):
		if not self.webhook_key:
			self.webhook_key = secrets.token_urlsafe(32)
		for network in self.allowed_networks():
			if any(network.overlaps(private) for private in TRUSTED_PROXY_NETWORKS):
				frappe.throw(
					_(
						"{0} covers private addresses. A request from a private address hides its real sender, so it is never accepted."
					).format(frappe.bold(network))
				)

	def on_update(self):
		show_call_button()

	def allowed_networks(self):
		return [
			parse_ip_network(entry) for entry in re.split(r"[\s,]+", self.allowed_addresses or "") if entry
		]

	def allows(self, ip):
		"""Whether a webhook request may come from this address: a public one that is in the list."""
		if not is_ip_in_networks(ip, self.allowed_networks()):
			return False
		address = ip_address(ip)
		return (getattr(address, "ipv4_mapped", None) or address).is_global

	def client(self):
		secret = self.get_password("api_secret", raise_exception=False)
		if not self.api_key or not secret:
			frappe.throw(_("Enter the key and the secret of Binotel first."))
		return Client(self.api_key, secret)

	@frappe.whitelist()
	def check_connection(self):
		try:
			self.client().employees()
		except BinotelError as error:
			frappe.throw(_(error.message), title=_("Binotel"))
		frappe.msgprint(_("The connection to Binotel works."), title=_("Binotel"), indicator="green")
