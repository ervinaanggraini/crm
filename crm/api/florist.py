"""Calendar data for the florist workflow."""

from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import get_time, getdate

from crm.kasih_kasmare.setup import enabled

STATUS_COLORS = {
	"Pending": "blue",
	"In Production": "orange",
	"Ready": "green",
	"Out for Delivery": "purple",
	"Completed": "green",
	"Cancelled": "red",
}


@frappe.whitelist(methods=["GET"])
def scheduled_orders(
	start_date: str,
	end_date: str,
	owner: str | None = None,
	method: str | None = None,
	status: str | None = None,
) -> list[dict]:
	"""Return native calendar event dictionaries for readable order Deals in the date range."""
	if not enabled():
		return []
	start, end = getdate(start_date), getdate(end_date)
	if not start_date or not end_date or not 0 <= (end - start).days <= 93:
		frappe.throw(_("Select a valid calendar range of up to 94 days."))
	filters = {
		"kk_is_order": 1,
		"status": "Won",
		"kk_scheduled_date": ["between", [start, end]],
		"kk_fulfillment_status": status or ["not in", ["Completed", "Cancelled"]],
	}
	if owner:
		filters["deal_owner"] = owner
	if method:
		filters["kk_fulfillment_method"] = method
	rows = frappe.get_list(
		"CRM Deal",
		filters=filters,
		limit_page_length=0,
		fields=[
			"name",
			"lead_name",
			"kk_customer_name",
			"kk_order_summary",
			"kk_scheduled_date",
			"kk_scheduled_time",
			"kk_fulfillment_status",
			"kk_fulfillment_method",
		],
		order_by="kk_scheduled_date asc, kk_scheduled_time asc",
	)
	result = []
	for order in rows:
		if order.kk_scheduled_time is None:
			continue
		starts = datetime.combine(order.kk_scheduled_date, get_time(order.kk_scheduled_time))
		ends = starts + timedelta(minutes=30)
		label = order.kk_customer_name or order.lead_name or order.name
		if order.kk_order_summary and order.kk_order_summary not in label:
			label = f"{label} · {order.kk_order_summary}"
		result.append(
			dict(
				id=order.name,
				title=label,
				fromDate=starts.date().isoformat(),
				toDate=ends.date().isoformat(),
				fromTime=starts.strftime("%H:%M"),
				toTime=ends.strftime("%H:%M"),
				isFullDay=False,
				color=STATUS_COLORS.get(order.kk_fulfillment_status, "blue"),
				description=f"{_(order.kk_fulfillment_method)} · {_(order.kk_fulfillment_status)}",
			)
		)
	return result
