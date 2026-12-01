"""Conservative matching for the native, provider-verified WhatsApp inbound pipeline."""

import frappe
from frappe import _

from crm.integrations.api import _leads_with_digits
from crm.kasih_kasmare.sales import canonical_match, normalize_phone, phone_matches


def resolve_sender(raw_number):
	"""Return (reference name, reference type, may create lead)."""
	try:
		phone = normalize_phone(raw_number)
	except ValueError:
		return None, None, False
	if not phone:
		return None, None, False
	contacts = phone_matches(phone)
	leads = {
		row.name
		for row in _leads_with_digits(phone[-7:])
		if any(canonical_match(candidate, phone) for candidate in (row.mobile_no, row.phone))
		and frappe.get_cached_value(
			"CRM Lead Status", frappe.db.get_value("CRM Lead", row.name, "status"), "type"
		)
		!= "Lost"
	}
	if len(contacts) == 1 and not leads:
		return next(iter(contacts)), "Contact", False
	if len(leads) == 1 and not contacts:
		return next(iter(leads)), "CRM Lead", False
	return None, None, not (contacts or leads)


def lead_values(profile):
	owner = frappe.conf.get("kasih_kasmare_whatsapp_owner")
	if not owner or not frappe.db.get_value("User", owner, "enabled"):
		frappe.throw(_("Configure an enabled default lead owner before enabling WhatsApp Lead creation."))
	if owner != "Administrator" and not {"Sales User", "Sales Manager", "System Manager"}.intersection(
		frappe.get_roles(owner)
	):
		frappe.throw(_("The default WhatsApp lead owner must have CRM access."))
	return {
		"first_name": profile.profile_name or _("WhatsApp Customer"),
		"mobile_no": normalize_phone(profile.phone_number),
		"source": "WhatsApp",
		"lead_owner": owner,
	}
