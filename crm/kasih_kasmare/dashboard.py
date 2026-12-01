from collections import Counter
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import getdate

from crm.kasih_kasmare.sales import now, today

NUMBERS = {
	"kk_active": "Active Orders",
	"kk_completed": "Completed Orders",
	"kk_revenue": "Collected Revenue",
	"kk_outstanding": "Outstanding Payment",
	"kk_average": "Average Order Value",
	"kk_today": "Today's Orders",
	"kk_upcoming": "Upcoming Orders",
	"kk_follow_up": "Pending Follow-up",
	"kk_repeat": "Repeat Customer Rate",
}
CHARTS = {
	"kk_occasions": "Orders by Occasion",
	"kk_products": "Best Selling Products",
	"kk_customers": "New vs Repeat Customers",
	"kk_fulfillment": "Fulfillment Status Distribution",
}


def get_orders(filters):
	return frappe.get_list(
		"CRM Deal",
		filters=filters,
		limit_page_length=0,
		fields=[
			"name",
			"kk_order_date",
			"kk_fulfilled_at",
			"kk_scheduled_date",
			"kk_grand_total",
			"kk_remaining",
			"kk_fulfillment_status",
			"kk_occasion",
			"kk_follow_up_status",
		],
	)


def children(names, doctype, parentfield, *fields):
	for offset in range(0, len(names), 500):
		rows = frappe.get_all(
			doctype,
			filters={
				"parenttype": "CRM Deal",
				"parentfield": parentfield,
				"parent": ["in", names[offset : offset + 500]],
			},
			fields=["parent", *fields],
			limit_page_length=0,
		)
		yield from rows


def calculate(start, end, owner=None, source=None, occasion=None, fulfillment=None):
	filters = {"kk_is_order": 1, "status": "Won"}
	for field, value in {
		"deal_owner": owner,
		"source": source,
		"kk_occasion": occasion,
		"kk_fulfillment_status": fulfillment,
	}.items():
		if value:
			filters[field] = value
	orders = get_orders(filters)
	active = [row for row in orders if row.kk_fulfillment_status not in ("Cancelled", "Completed")]
	completed = [
		row
		for row in orders
		if row.kk_fulfillment_status == "Completed"
		and row.kk_fulfilled_at
		and start <= getdate(row.kk_fulfilled_at) <= end
	]
	day = today()
	in_period = [row for row in orders if row.kk_order_date and start <= getdate(row.kk_order_date) <= end]
	paid = sum(
		row.amount if row.transaction_type == "Payment" else -row.amount
		for row in children(
			[order.name for order in orders],
			"CRM Florist Payment",
			"kk_payments",
			"amount",
			"payment_date",
			"transaction_type",
		)
		if start <= getdate(row.payment_date) <= end
	)
	follow_up = (
		frappe.get_list(
			"CRM Task",
			filters={
				"reference_doctype": "CRM Deal",
				"reference_docname": ["in", [row.name for row in completed]],
				"title": "Request Customer Feedback",
				"status": ["in", ["Todo", "In Progress", "Backlog"]],
				"due_date": ["<=", now()],
			},
			pluck="name",
			limit_page_length=0,
		)
		if completed and frappe.has_permission("CRM Task", "read")
		else []
	)

	contact_for_order = {
		row.parent: row.contact
		for row in children(
			[row.name for row in completed],
			"CRM Contacts",
			"contacts",
			"contact",
			"is_primary",
		)
		if row.is_primary
	}
	customers = set(contact_for_order.values())
	lifetime = Counter()
	if customers:
		visible_completed = get_orders(
			{"kk_is_order": 1, "status": "Won", "kk_fulfillment_status": "Completed"}
		)
		lifetime = Counter(
			row.contact
			for row in children(
				[order.name for order in visible_completed],
				"CRM Contacts",
				"contacts",
				"contact",
				"is_primary",
			)
			if row.is_primary and row.contact in customers
		)
	repeat_threshold = max(2, int(frappe.conf.get("kasih_kasmare_repeat_threshold", 2)))
	repeat = sum(lifetime[customer] >= repeat_threshold for customer in customers)
	products = Counter()
	for item in children(
		[row.name for row in completed], "CRM Products", "products", "product_name", "product_code", "qty"
	):
		products[item.product_name or item.product_code] += item.qty

	return {
		"kk_active": len(active),
		"kk_completed": len(completed),
		"kk_revenue": paid,
		"kk_outstanding": sum(row.kk_remaining for row in active + completed),
		"kk_average": round(sum(row.kk_grand_total for row in completed) / len(completed))
		if completed
		else 0,
		"kk_today": sum(row.kk_scheduled_date == day for row in active),
		"kk_upcoming": sum(
			day <= row.kk_scheduled_date <= day + timedelta(days=7) for row in active if row.kk_scheduled_date
		),
		"kk_follow_up": len(follow_up),
		"kk_repeat": round(100 * repeat / len(customers), 1) if customers else 0,
		"kk_occasions": Counter(
			row.kk_occasion or _("Unspecified")
			for row in in_period
			if row.kk_fulfillment_status != "Cancelled"
		),
		"kk_products": dict(products.most_common(12)),
		"kk_customers": {_("New"): len(customers) - repeat, _("Repeat"): repeat} if customers else {},
		"kk_fulfillment": Counter(row.kk_fulfillment_status for row in in_period),
	}


def chart_data(name, values):
	if name in NUMBERS:
		return {
			"title": _(NUMBERS[name]),
			"value": values[name],
			"prefix": "Rp " if name in ("kk_revenue", "kk_outstanding", "kk_average") else "",
			"suffix": "%" if name == "kk_repeat" else "",
		}
	return {
		"title": _(CHARTS[name]),
		"categoryColumn": "category",
		"valueColumn": "count",
		"data": [dict(category=label, count=count) for label, count in values[name].items() if count],
	}


def periods(from_date, to_date):
	if from_date and to_date:
		start, end = getdate(from_date), getdate(to_date)
	else:
		end = today()
		start = end.replace(day=1)
	if start > end:
		frappe.throw(_("The dashboard start date must precede its end date."))
	return start, end


def items():
	type_and_names = [("number_chart", NUMBERS), ("donut_chart", CHARTS)]
	return [dict(name=name, type=chart_type) for chart_type, names in type_and_names for name in names]


def seed():
	import json

	from crm.fcrm.doctype.crm_dashboard.crm_dashboard import create_default_manager_dashboard

	native = json.loads(create_default_manager_dashboard())
	new = []
	for idx, entry in enumerate(items()[: len(NUMBERS)]):
		new.append(dict(entry, layout=dict(i=entry["name"], x=(idx % 5) * 4, y=(idx // 5) * 3, w=4, h=3)))
	for idx, entry in enumerate(items()[len(NUMBERS) :]):
		new.append(
			dict(entry, layout=dict(i=entry["name"], x=(idx % 2) * 10, y=6 + (idx // 2) * 9, w=10, h=9))
		)
	keep = {
		"total_leads",
		"ongoing_deals",
		"won_deals",
		"sales_trend",
		"funnel_conversion",
		"leads_by_source",
		"lost_deal_reasons",
	}
	for entry in native:
		if entry["name"] in keep:
			entry["layout"]["y"] += 24
			new.append(entry)
	frappe.db.set_value("CRM Dashboard", "Manager Dashboard", "layout", json.dumps(new))
