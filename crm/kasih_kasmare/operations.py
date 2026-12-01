from datetime import datetime, timedelta

import frappe
from frappe.utils import get_datetime, get_time, getdate

from crm.kasih_kasmare.sales import primary_contact, today
from crm.kasih_kasmare.setup import enabled

OPEN_TASKS = ("Backlog", "Todo", "In Progress")


def setting_hours(key, default):
	return max(0, float(frappe.conf.get(f"kasih_kasmare_{key}_hours", default)))


def task(doc, key, title, due=None, owner=None, closed="Canceled"):
	task_key = f"{doc.doctype}:{doc.name}:{key}"
	name = frappe.db.get_value("CRM Task", {"kk_task_key": task_key}, "name")
	existing = frappe.get_doc("CRM Task", name) if name else None
	if due is None or not owner:
		if existing and existing.status in OPEN_TASKS:
			existing.status = closed
			existing.save(ignore_permissions=True)
		return
	if existing:
		if existing.status == "Done" or (
			existing.status in OPEN_TASKS
			and existing.assigned_to == owner
			and get_datetime(existing.due_date) == get_datetime(due)
		):
			return
		existing.update(
			{
				"assigned_to": owner,
				"due_date": due,
				"status": "Todo" if existing.status == "Canceled" else existing.status,
			}
		)
		existing.save(ignore_permissions=True)
	else:
		frappe.get_doc(
			dict(
				doctype="CRM Task",
				kk_task_key=task_key,
				title=title,
				status="Todo",
				assigned_to=owner,
				due_date=due,
				priority="Medium",
				reference_doctype=doc.doctype,
				reference_docname=doc.name,
			)
		).insert(ignore_permissions=True)


def update_lead(doc, method=None):
	if not enabled():
		return
	opened = not doc.converted and frappe.get_cached_value("CRM Lead Status", doc.status, "type") != "Lost"
	response_due = get_datetime(doc.creation) + timedelta(hours=setting_hours("lead_response", 2))
	task(
		doc,
		"respond",
		"Respond to Lead",
		response_due if opened and doc.status == "New" else None,
		doc.lead_owner,
		closed="Done" if opened else "Canceled",
	)
	follow_up = doc.kk_follow_up_at
	if not follow_up and doc.status == "Consultation":
		follow_up = get_datetime(doc.creation) + timedelta(hours=setting_hours("consultation_follow_up", 24))
	task(doc, "consultation", "Follow Up Consultation", follow_up if opened else None, doc.lead_owner)


def update_order(doc, method=None):
	if not enabled() or not doc.kk_is_order:
		return
	previous = doc.get_doc_before_save()
	owner = doc.deal_owner
	pic = doc.kk_production_pic or owner
	stage = doc.kk_fulfillment_status
	sales = frappe.get_cached_value("CRM Deal Status", doc.status, "type")
	active = sales == "Won" and stage not in ("Completed", "Cancelled")
	deadline = get_datetime(doc.kk_production_deadline) if doc.kk_production_deadline else None
	schedule = (
		datetime.combine(getdate(doc.kk_scheduled_date), get_time(doc.kk_scheduled_time))
		if active and doc.kk_scheduled_date and doc.kk_scheduled_time is not None
		else None
	)
	if schedule:
		ready_by = schedule - timedelta(hours=setting_hours("readiness", 24))
	else:
		ready_by = None
	order_due = deadline or ready_by
	task(
		doc,
		"confirm",
		"Confirm Order",
		get_datetime(doc.creation) + timedelta(hours=setting_hours("confirmation", 24))
		if doc.status == "Awaiting Confirmation"
		else None,
		owner,
		closed="Done" if sales == "Won" else "Canceled",
	)
	task(
		doc,
		"prepare",
		"Prepare Bouquet",
		order_due if active and stage in ("Pending", "In Production") else None,
		pic,
		closed="Done" if stage in ("Ready", "Out for Delivery", "Completed") else "Canceled",
	)
	task(
		doc,
		"verify",
		"Verify Payment",
		schedule if active and doc.kk_remaining > 0 else None,
		owner,
		closed="Done" if sales == "Won" and not doc.kk_remaining else "Canceled",
	)
	task(
		doc,
		"production",
		"Check Production Readiness",
		deadline - timedelta(hours=setting_hours("production_reminder", 2))
		if deadline and active and stage in ("Pending", "In Production")
		else None,
		pic,
		closed="Done" if stage in ("Ready", "Out for Delivery", "Completed") else "Canceled",
	)
	task(
		doc,
		"readiness",
		"Confirm Pickup or Delivery",
		ready_by if active else None,
		owner,
		closed="Done" if stage == "Completed" else "Canceled",
	)
	feedback_pending = stage == "Completed" and doc.kk_follow_up_status in ("Pending", "Contacted")
	feedback_due = (
		doc.kk_follow_up_at
		or (get_datetime(doc.kk_fulfilled_at) + timedelta(hours=setting_hours("feedback", 24)))
		if feedback_pending
		else None
	)
	task(
		doc,
		"feedback",
		"Request Customer Feedback",
		feedback_due,
		owner,
		closed="Done" if doc.kk_follow_up_status in ("Feedback Received", "Closed") else "Canceled",
	)

	contacts = {primary_contact(doc), primary_contact(previous) if previous else None} - {None}
	for contact in sorted(contacts):
		refresh_contact(contact)


def order_deleted(doc, method=None):
	if enabled() and doc.kk_is_order:
		contact = primary_contact(doc)
		if contact and frappe.db.exists("Contact", contact):
			refresh_contact(contact)


def refresh_contact(contact):
	# Order updates touching the same customer serialize summary writes.
	frappe.db.get_value("Contact", contact, "name", for_update=True)
	deal = frappe.qb.DocType("CRM Deal")
	link = frappe.qb.DocType("CRM Contacts")
	rows = (
		frappe.qb.from_(deal)
		.join(link)
		.on((link.parent == deal.name) & (link.parenttype == "CRM Deal"))
		.select(deal.kk_grand_total, deal.kk_fulfilled_at)
		.where(
			(link.contact == contact)
			& (link.is_primary == 1)
			& (deal.kk_is_order == 1)
			& (deal.kk_fulfillment_status == "Completed")
		)
		.orderby(deal.kk_fulfilled_at)
		.for_update()
		.run(as_dict=True)
	)
	count = len(rows)
	total = sum(row.kk_grand_total for row in rows)
	repeat_threshold = max(2, int(frappe.conf.get("kasih_kasmare_repeat_threshold", 2)))
	loyal_threshold = max(repeat_threshold + 1, int(frappe.conf.get("kasih_kasmare_loyal_threshold", 4)))
	segment = (
		"Loyal Customer"
		if count >= loyal_threshold
		else "Repeat Customer"
		if count >= repeat_threshold
		else "New Customer"
		if count
		else "Prospect"
	)
	frappe.db.set_value(
		"Contact",
		contact,
		{
			"kk_segment": segment,
			"kk_first_purchase": rows[0].kk_fulfilled_at.date() if rows else None,
			"kk_last_purchase": rows[-1].kk_fulfilled_at.date() if rows else None,
			"kk_completed_orders": count,
			"kk_spending": total,
			"kk_average_order": round(total / count) if count else 0,
			"kk_inactive": int(bool(rows and rows[-1].kk_fulfilled_at.date() <= inactivity_cutoff())),
		},
		update_modified=False,
	)


def inactivity_cutoff():
	days = max(1, int(frappe.conf.get("kasih_kasmare_inactivity_days", 180)))
	return today() - timedelta(days=days)


def refresh_inactivity():
	if not enabled():
		return
	cutoff = inactivity_cutoff()
	contact = frappe.qb.DocType("Contact")
	condition = contact.kk_last_purchase.isnotnull() & (contact.kk_last_purchase <= cutoff)
	frappe.qb.update(contact).set(contact.kk_inactive, 1).where(condition & (contact.kk_inactive == 0)).run()
	frappe.qb.update(contact).set(contact.kk_inactive, 0).where(
		(contact.kk_last_purchase.isnull() | (contact.kk_last_purchase > cutoff)) & (contact.kk_inactive == 1)
	).run()
