import re
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.utils import get_time, getdate

from crm.kasih_kasmare.setup import enabled

JAKARTA = ZoneInfo("Asia/Jakarta")


def today():
	return datetime.now(JAKARTA).date()


def now():
	return datetime.now(JAKARTA).replace(tzinfo=None, microsecond=0)


def normalize_phone(value):
	if not value:
		return ""
	value = str(value).strip()
	if not re.fullmatch(r"(?:\+|00)?[0-9 .()-]+", value):
		raise ValueError("Invalid phone number")
	digits = re.sub(r"[^0-9]", "", value)
	if value.startswith("00"):
		digits = digits[2:]
	elif digits.startswith("0"):
		digits = "62" + digits[1:]
	elif not value.startswith("+") and digits.startswith("8"):
		digits = "62" + digits
	if not re.fullmatch(r"[1-9][0-9]{6,14}", digits):
		raise ValueError("Invalid phone number")
	return "+" + digits


def clean_phone(value):
	try:
		return normalize_phone(value)
	except ValueError:
		frappe.throw(_("Enter a valid phone number with a country code."))


def canonical_match(candidate, phone):
	try:
		return normalize_phone(candidate) == phone
	except ValueError:
		return False


def phone_matches(phone):
	from crm.integrations.api import _contacts_with_digits

	if not phone:
		return set()
	return {
		row.name for row in _contacts_with_digits(phone[-7:]) if canonical_match(row.matched_phone, phone)
	}


def matching_contacts(email, mobile):
	by_email = (
		set(frappe.get_all("Contact Email", filters={"email_id": email}, pluck="parent")) if email else set()
	)
	return by_email | phone_matches(mobile)


def select_contact(email, mobile, selected=None):
	if selected:
		frappe.get_doc("Contact", selected).check_permission("read")
		return selected
	matches = matching_contacts(email, clean_phone(mobile))
	if len(matches) > 1:
		frappe.throw(
			_("More than one Contact matches these details. Select the intended Contact explicitly.")
		)
	contact = next(iter(matches), None)
	if contact:
		frappe.get_doc("Contact", contact).check_permission("read")
	return contact


def validate_lead(doc, method=None):
	if not enabled():
		return
	doc.mobile_no = clean_phone(doc.mobile_no)
	new = doc.is_new()
	if new:
		doc.status = doc.status or "New"
		doc.lead_owner = doc.lead_owner or frappe.session.user
		if not doc.first_name or not doc.source:
			frappe.throw(_("First Name and Lead Source are required."))
	if doc.source == "WhatsApp" and not doc.mobile_no:
		frappe.throw(_("A WhatsApp number is required for WhatsApp inquiries."))
	identity = {
		"mobile_no": doc.mobile_no,
		"email": doc.email,
		"kk_instagram": clean_handle(doc.kk_instagram),
		"kk_tiktok": clean_handle(doc.kk_tiktok),
	}
	doc.kk_instagram, doc.kk_tiktok = identity["kk_instagram"], identity["kk_tiktok"]
	changed = {key: value for key, value in identity.items() if value and (new or doc.has_value_changed(key))}
	if changed and (
		any(
			frappe.db.exists(
				"CRM Lead",
				{
					key: value,
					"name": ["!=", doc.name or ""],
					"converted": 0,
				},
			)
			for key, value in changed.items()
		)
		or matching_contacts(changed.get("email"), changed.get("mobile_no"))
		or any(
			frappe.db.exists("Contact", {key: changed[key]})
			for key in ("kk_instagram", "kk_tiktok")
			if key in changed
		)
	):
		frappe.msgprint(
			_("An existing customer or open inquiry has similar contact details. Review before converting."),
			indicator="orange",
		)


def clean_handle(value):
	return str(value).strip().lstrip("@") if value else None


def conversion_contact(lead, existing_contact):
	if lead.status != "Qualified":
		frappe.throw(_("Set the Lead status to Qualified before converting it."))
	if not (existing_contact or lead.mobile_no or lead.email or lead.kk_instagram or lead.kk_tiktok):
		frappe.throw(_("Add a reachable phone number, email, or social media handle before converting."))
	return select_contact(lead.email, lead.mobile_no, existing_contact)


def copy_contact_preferences(lead, contact):
	from crm.kasih_kasmare.fields import PREFERENCES, SOCIAL

	for field in (*SOCIAL, *PREFERENCES):
		key = field["fieldname"]
		if not contact.get(key) and lead.get(key):
			contact.set(key, lead.get(key))
	if not contact.kk_first_source:
		contact.kk_first_source = lead.source


def validate_contact(doc, method=None):
	if not enabled():
		return
	doc.kk_instagram = clean_handle(doc.kk_instagram)
	doc.kk_tiktok = clean_handle(doc.kk_tiktok)
	if doc.is_new() and not doc.kk_segment:
		doc.kk_segment = "Prospect"
	if doc.kk_marketing_consent and not doc.kk_marketing_consent_source:
		frappe.throw(_("Record how the customer gave marketing consent."))
	if doc.has_value_changed("kk_marketing_consent"):
		doc.kk_marketing_consent_at = now() if doc.kk_marketing_consent else None
	previous = doc.get_doc_before_save()
	phones = {phone.name: phone.phone for phone in previous.phone_nos} if previous else {}
	for phone in doc.phone_nos:
		if phone.name in phones and phone.phone == phones[phone.name]:
			continue
		phone.phone = clean_phone(phone.phone)
		if phone_matches(phone.phone) - {doc.name}:
			frappe.msgprint(
				_("This number is shared with another Contact. Verify the customer identity."),
				indicator="orange",
			)
	doc.set_primary("phone")
	doc.set_primary("mobile_no")


def idr(value, label):
	try:
		amount = Decimal(str(value or 0))
		if amount.is_finite() and amount >= 0 and amount == amount.to_integral_value():
			return int(amount)
	except InvalidOperation:
		pass
	frappe.throw(_("{0} must be a nonnegative whole IDR amount.").format(_(label)))


def prepare_order(doc, method=None):
	if not enabled():
		return
	previous = doc.get_doc_before_save()
	if not (doc.is_new() or doc.kk_is_order or (previous and previous.kk_is_order)):
		return
	doc.kk_is_order = 1
	doc.status = doc.status or "Consultation"
	doc.deal_owner = doc.deal_owner or frappe.session.user
	doc.currency = "IDR"
	doc.kk_order_date = doc.kk_order_date or today()
	doc.kk_fulfillment_status = doc.kk_fulfillment_status or "Pending"
	if doc.kk_order_type == "Undecided":
		doc.kk_order_type = None

	contact = primary_contact(doc)
	customer = frappe.get_cached_doc("Contact", contact) if contact else None
	doc.kk_customer_name = customer.full_name if customer else doc.first_name
	if doc.kk_copy_customer:
		doc.kk_recipient_name = customer.full_name if customer else None
		doc.kk_recipient_phone = customer.mobile_no if customer else None
	doc.kk_recipient_phone = clean_phone(doc.kk_recipient_phone)
	if doc.kk_fulfillment_method == "Self Pickup":
		doc.kk_delivery_fee = 0

	set_pricing(doc)
	if not doc.lead_name:
		title_parts = [
			customer.full_name if customer else doc.first_name,
			doc.kk_order_summary or doc.kk_occasion,
		]
		doc.lead_name = " – ".join(part for part in title_parts if part) or _("Bouquet Inquiry")


def primary_contact(doc):
	return next((row.contact for row in doc.contacts if row.is_primary), None) or (
		doc.contacts[0].contact if doc.contacts else None
	)


def set_pricing(doc):
	if doc.kk_order_type == "Custom" and doc.products:
		frappe.throw(_("Remove catalog items before using a custom bouquet price."))
	subtotal, names = 0, []
	previous = doc.get_doc_before_save()
	previous_items = {item.name: item for item in previous.products} if previous else {}
	for row in doc.products:
		old = previous_items.get(row.name)
		if not old or old.product_code != row.product_code:
			if not row.product_code:
				frappe.throw(_("Select a catalog product for each item."))
			product = frappe.get_cached_doc("CRM Product", row.product_code)
			if product.disabled:
				frappe.throw(_("An unavailable product cannot be added to a new order."))
			row.rate = product.standard_rate
			row.product_name = product.product_name
		qty = idr(row.qty, "Quantity")
		if not qty:
			frappe.throw(_("Bouquet quantities must be greater than zero."))
		row.amount = qty * idr(row.rate, "Unit Price")
		row.discount_amount = idr(row.discount_amount, "Item Discount")
		if row.discount_percentage or row.discount_amount:
			frappe.throw(_("Enter discounts in the order Discount field."))
		row.net_amount = row.amount
		subtotal += row.amount
		names.append(f"{row.product_name or row.product_code} × {qty}")
	if doc.kk_order_type == "Custom":
		subtotal = idr(doc.kk_custom_price, "Agreed Custom Price")
	discount = idr(doc.kk_discount, "Discount")
	fee = idr(doc.kk_delivery_fee, "Delivery Fee")
	if discount > subtotal:
		frappe.throw(_("Discount cannot exceed the subtotal."))
	doc.total = subtotal
	doc.net_total = subtotal - discount
	doc.deal_value = doc.kk_grand_total = doc.net_total + fee
	doc.kk_order_summary = (", ".join(names) or doc.kk_requirements or doc.kk_occasion or "")[:140]
	set_payments(doc)


def set_payments(doc):
	previous = doc.get_doc_before_save()
	saved = {row.name: row for row in previous.kk_payments} if previous else {}
	total_paid = total_refunds = 0
	references = set()
	for row in doc.kk_payments:
		old = saved.pop(row.name, None)
		if old and any(
			row.get(key) != old.get(key) and str(row.get(key)) != str(old.get(key))
			for key in (
				"transaction_type",
				"amount",
				"payment_date",
				"payment_method",
				"payment_reference",
				"payment_proof",
				"recorded_by",
			)
		):
			frappe.throw(
				_("Recorded payments cannot be edited. Record a refund or adjustment as a new entry.")
			)
		if not old:
			row.recorded_by = frappe.session.user
		amount = idr(row.amount, "Payment Amount")
		if not amount or not row.payment_date or not row.payment_method:
			frappe.throw(_("Payment entries require a positive amount, payment date and payment method."))
		if getdate(row.payment_date) > today():
			frappe.throw(_("Payment dates cannot be in the future."))
		if row.payment_reference:
			ref = (row.transaction_type, row.payment_method, row.payment_reference.strip().casefold())
			if ref in references:
				frappe.throw(_("This payment reference is already recorded for this order."))
			references.add(ref)
		if row.transaction_type == "Refund":
			total_refunds += amount
		elif row.transaction_type == "Payment":
			if not old and doc.kk_fulfillment_status == "Cancelled":
				frappe.throw(_("Only refunds can be added to a cancelled order."))
			total_paid += amount
		else:
			frappe.throw(_("Select Payment or Refund for each entry."))
	if saved:
		frappe.throw(_("Recorded payments cannot be removed."))
	net_paid = total_paid - total_refunds
	if net_paid < 0 or net_paid > doc.kk_grand_total:
		frappe.throw(_("Net payments cannot be negative or exceed the Grand Total."))
	doc.kk_amount_paid = net_paid
	doc.kk_remaining = doc.kk_grand_total - net_paid
	if total_refunds and net_paid < total_paid:
		doc.kk_payment_status = "Partially Refunded" if net_paid else "Refunded"
	elif not net_paid:
		doc.kk_payment_status = "Unpaid"
	else:
		doc.kk_payment_status = "Partially Paid" if doc.kk_remaining else "Paid"


def validate_order(doc, method=None):
	if not enabled() or not doc.kk_is_order:
		return
	sales_type = frappe.get_cached_value("CRM Deal Status", doc.status, "type")
	previous = doc.get_doc_before_save()
	if (
		previous
		and frappe.get_cached_value("CRM Deal Status", previous.status, "type") == "Won"
		and sales_type != "Won"
	):
		frappe.throw(
			_("Use Cancelled fulfillment to cancel a confirmed order and preserve its sales history.")
		)
	if sales_type == "Won":
		validate_confirmation(doc)
		if doc.kk_scheduled_time is not None:
			validate_clock(doc.kk_scheduled_time)
	elif doc.kk_fulfillment_status != "Pending":
		frappe.throw(_("Confirm the Deal before changing its fulfillment status."))
	if doc.kk_fulfillment_status == "Out for Delivery" and doc.kk_fulfillment_method != "Delivery":
		frappe.throw(_("Only delivery orders can be marked Out for Delivery."))
	if doc.kk_rating and not 1 <= doc.kk_rating <= 5:
		frappe.throw(_("Customer Rating must be between 1 and 5."))
	if doc.kk_fulfillment_status == "Completed":
		imported_completion = doc.kk_fulfilled_at if frappe.flags.in_import else None
		if frappe.flags.in_import and not imported_completion and not (previous and previous.kk_fulfilled_at):
			frappe.throw(_("Import the actual Fulfilled At timestamp for completed orders."))
		doc.kk_fulfilled_at = (previous.kk_fulfilled_at if previous else None) or imported_completion or now()
		doc.kk_follow_up_status = (
			"Pending" if doc.kk_follow_up_status == "Not Scheduled" else doc.kk_follow_up_status
		)
		if doc.kk_feedback or doc.kk_rating:
			doc.kk_follow_up_status = "Feedback Received"
	elif doc.kk_fulfillment_status != "Cancelled":
		doc.kk_fulfilled_at = None
	if doc.kk_fulfillment_status in ("Ready", "Out for Delivery", "Completed"):
		imported_completion = doc.kk_production_completed_at if frappe.flags.in_import else None
		doc.kk_production_completed_at = (
			(previous.kk_production_completed_at if previous else None) or imported_completion or now()
		)


def validate_clock(value):
	try:
		if isinstance(value, timedelta):
			if not timedelta() <= value < timedelta(days=1):
				raise ValueError
		elif isinstance(value, str):
			time.fromisoformat(value)
		get_time(value)
	except (ValueError, TypeError, OverflowError):
		frappe.throw(_("Scheduled Time must be a time between 00:00 and 23:59."))


def validate_confirmation(doc):
	missing = []
	contact = primary_contact(doc)
	if not contact:
		missing.append(_("Contact"))
	else:
		customer = frappe.get_cached_doc("Contact", contact)
		if not (customer.mobile_no or customer.email_id or customer.kk_instagram or customer.kk_tiktok):
			missing.append(_("Customer phone, email, or social media handle"))
	for key in (
		"source",
		"deal_owner",
		"kk_recipient_name",
		"kk_fulfillment_method",
		"kk_scheduled_date",
		"kk_scheduled_time",
	):
		if doc.get(key) is None or doc.get(key) == "":
			missing.append(_(doc.meta.get_label(key)))
	if doc.kk_fulfillment_method == "Delivery" and not (doc.kk_delivery_address or "").strip():
		missing.append(_("Delivery Address"))
	has_bouquet = (doc.kk_order_type == "Catalog" and doc.products) or (
		doc.kk_order_type == "Custom" and (doc.kk_requirements or "").strip() and doc.kk_custom_price
	)
	if not has_bouquet or not doc.kk_grand_total:
		missing.append(_("Catalog items or custom request with agreed price"))
	if missing:
		frappe.throw(_("Complete these fields before confirming: {0}").format(", ".join(missing)))


def guard_order_delete(doc, method=None):
	if enabled() and doc.kk_is_order and doc.kk_payments:
		frappe.throw(
			_("Orders with recorded payments cannot be deleted. Cancel the order and record any refund.")
		)
