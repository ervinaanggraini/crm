import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from crm.kasih_kasmare.fields import CUSTOM_FIELDS, FULFILLMENT, LOST_REASONS, SOURCES

LEAD_COLUMNS = (
	"lead_name",
	"mobile_no",
	"source",
	"kk_occasion",
	"kk_budget",
	"kk_required_date",
	"status",
	"lead_owner",
)
DEAL_COLUMNS = (
	"name",
	"kk_customer_name",
	"kk_order_summary",
	"kk_scheduled_date",
	"kk_scheduled_time",
	"kk_grand_total",
	"status",
	"kk_payment_status",
	"kk_fulfillment_status",
	"deal_owner",
)
ACTIVE = ["not in", ["Completed", "Cancelled"]]


def enabled():
	return bool(frappe.conf.get("kasih_kasmare_enabled"))


def apply():
	if not enabled():
		return

	create_custom_fields({dt: [field.copy() for field in fields] for dt, fields in CUSTOM_FIELDS.items()})
	for doctype, key, values in (
		("CRM Lead Source", "source_name", SOURCES),
		("CRM Lost Reason", "lost_reason", LOST_REASONS),
	):
		for value in values:
			ensure(doctype, value, {key: value})

	for doctype, key, values in (
		("CRM Lead Status", "lead_status", ("Contacted", "Consultation", "Nurture", "Unqualified")),
		("CRM Deal Status", "deal_status", ("Consultation", "Quotation", "Awaiting Confirmation")),
	):
		for position, value in enumerate(values, start=2):
			data = {
				key: value,
				"type": "Lost" if value == "Unqualified" else "Open",
				"color": "blue",
				"position": position,
			}
			if doctype == "CRM Deal Status":
				data["probability"] = position * 15
			ensure(doctype, value, data)

	properties = (
		(
			"CRM Products",
			"product_code",
			"link_filters",
			json.dumps([["CRM Product", "disabled", "=", 0]]),
			"JSON",
		),
		("CRM Lead", "source", "label", "Lead Source", "Data"),
		("CRM Deal", "source", "label", "Lead Source", "Data"),
		("CRM Deal", "lead_name", "label", "Deal Name", "Data"),
	)
	for doctype, fieldname, property_name, value, property_type in properties:
		if not frappe.db.exists("Property Setter", f"{doctype}-{fieldname}-{property_name}"):
			make_property_setter(
				doctype, fieldname, property_name, value, property_type, validate_fields_for_doctype=False
			)

	apply_layouts()
	apply_views()
	apply_sidebar()
	if not frappe.defaults.get_global_default("kasih_kasmare_dashboard_applied"):
		from crm.kasih_kasmare.dashboard import seed

		seed()
		frappe.defaults.set_global_default("kasih_kasmare_dashboard_applied", "1")


def ensure(doctype, name, values):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


def section(name, label, *columns, **props):
	return dict(
		name=name,
		label=label,
		opened=True,
		columns=[dict(name=f"{name}_{idx}", fields=list(fields)) for idx, fields in enumerate(columns)],
		**props,
	)


def apply_layouts():
	customer = section(
		"customer",
		"Customer Information",
		("first_name", "last_name", "source"),
		("mobile_no", "email", "kk_instagram", "kk_tiktok"),
	)
	requirements = section(
		"requirements",
		"Customer Requirements",
		("kk_order_type", "kk_product_interest", "kk_occasion", "kk_budget", "kk_required_date"),
		("kk_flower_type", "kk_bouquet_size", "kk_preferred_color", "kk_reference_image", "kk_requirements"),
	)
	lead_management = section(
		"lead_management", "Lead Management", ("status", "lead_owner", "kk_follow_up_at")
	)
	lead = [customer, requirements, lead_management]
	contact_link = section("contact_section", "Existing Customer", ("contact",), hidden=True, editable=False)
	contact_new = section(
		"contact_details_section",
		"New Customer",
		("first_name", "last_name"),
		("mobile_no", "email"),
		editable=False,
	)
	order = section(
		"order",
		"Order Information",
		("lead_name", "source", "kk_order_date"),
		("status", "deal_owner", "kk_order_type", "kk_occasion"),
	)
	personalization = section(
		"personalization",
		"Product and Personalization",
		("kk_requirements", "kk_budget", "kk_custom_price", "kk_reference_image"),
		("kk_flower_type", "kk_bouquet_size", "kk_preferred_color", "kk_letter_card"),
	)
	schedule = section(
		"schedule",
		"Recipient and Fulfillment",
		("kk_copy_customer", "kk_recipient_name", "kk_recipient_phone", "kk_fulfillment_method"),
		(
			"kk_scheduled_date",
			"kk_scheduled_time",
			"kk_delivery_address",
			"kk_delivery_url",
			"kk_delivery_notes",
		),
	)
	price = section(
		"pricing",
		"Pricing",
		("total", "kk_discount", "kk_delivery_fee", "kk_grand_total"),
		("kk_amount_paid", "kk_remaining", "kk_payment_status"),
	)
	production = section(
		"production",
		"Production",
		("kk_fulfillment_status", "kk_production_pic", "kk_production_deadline"),
		("kk_production_completed_at", "kk_fulfilled_at", "kk_fulfillment_notes"),
	)
	feedback = section(
		"feedback",
		"After-sales and Feedback",
		("kk_follow_up_at", "kk_follow_up_status", "kk_rating", "kk_quality"),
		("kk_timeliness", "kk_feedback", "kk_testimonial_consent"),
	)
	contact = [
		section(
			"customer",
			"Customer Information",
			("first_name", "last_name", "email_id", "mobile_no"),
			("kk_instagram", "kk_tiktok", "kk_first_source"),
		),
		section(
			"preferences",
			"Preferences",
			("kk_flower_type", "kk_favorite_flower", "kk_preferred_color"),
			("kk_bouquet_size", "kk_budget_range", "kk_notes"),
		),
		section(
			"consent",
			"Marketing Consent",
			("kk_marketing_consent", "kk_marketing_consent_at", "kk_marketing_consent_source"),
		),
		section(
			"summary",
			"Purchase Summary",
			("kk_segment", "kk_completed_orders", "kk_first_purchase", "kk_last_purchase"),
			("kk_spending", "kk_average_order", "kk_inactive"),
		),
	]
	layouts = {
		("CRM Lead", "Quick Entry"): lead,
		("CRM Lead", "Data Fields"): lead,
		("CRM Lead", "Side Panel"): [customer, lead_management],
		("CRM Deal", "Quick Entry"): [
			contact_link,
			contact_new,
			order,
			personalization,
			section("items", "Products", ("products",)),
			schedule,
			price,
		],
		("CRM Deal", "Data Fields"): [
			order,
			personalization,
			section("items", "Products", ("products",)),
			schedule,
			price,
			section("payments", "Payments and Refunds", ("kk_payments",)),
			production,
			feedback,
		],
		("CRM Deal", "Side Panel"): [
			dict(name="contacts_section", label="Contacts", opened=True, editable=False, contacts=[]),
			schedule,
			price,
			production,
		],
		("Contact", "Quick Entry"): contact[:3],
		("Contact", "Side Panel"): contact,
		("CRM Product", "Quick Entry"): [
			section(
				"catalog",
				"Bouquet Catalog",
				(
					"product_code",
					"product_name",
					"kk_category",
					"standard_rate",
					"disabled",
					"image",
				),
				(
					"description",
					"kk_flower_type",
					"kk_bouquet_size",
					"kk_minimum_budget",
					"kk_production_hours",
					"kk_customizable",
				),
			)
		],
	}
	layouts[("CRM Product", "Data Fields")] = layouts[("CRM Product", "Quick Entry")]
	# Apply the initial florist layouts once. Administrators can then edit them in CRM.
	if frappe.defaults.get_global_default("kasih_kasmare_layouts_applied"):
		return
	for (doctype, layout_type), layout in layouts.items():
		name = f"{doctype}-{layout_type}"
		if frappe.db.exists("CRM Fields Layout", name):
			frappe.db.set_value("CRM Fields Layout", name, "layout", json.dumps(layout))
		else:
			ensure(
				"CRM Fields Layout", name, {"dt": doctype, "type": layout_type, "layout": json.dumps(layout)}
			)
	frappe.db.set_single_value("FCRM Settings", "currency", "IDR")
	frappe.db.set_single_value(
		"System Settings", {"time_zone": "Asia/Jakarta", "country": "Indonesia", "currency": "IDR"}
	)
	from crm.api.list_view import save_quick_filter_fieldnames

	save_quick_filter_fieldnames("CRM Lead", ["status", "source", "kk_occasion", "lead_owner"])
	save_quick_filter_fieldnames(
		"CRM Deal", ["status", "kk_fulfillment_status", "kk_payment_status", "deal_owner"]
	)
	save_quick_filter_fieldnames("Contact", ["kk_segment", "kk_inactive"])
	frappe.clear_cache(doctype="FCRM Settings")
	frappe.clear_cache(doctype="System Settings")
	frappe.defaults.set_global_default("kasih_kasmare_layouts_applied", "1")


def columns_for(doctype, names):
	meta = frappe.get_meta(doctype, cached=False)
	result = []
	for name in names:
		df = meta.get_field(name)
		if name == "name":
			result.append(dict(key=name, label="Order Reference", type="Data", width="11rem"))
		elif df:
			result.append(
				dict(key=name, label=df.label, type=df.fieldtype, options=df.options, width="10rem")
			)
	return result


def apply_views():
	deals = {
		"Active Orders": {"status": "Won", "kk_fulfillment_status": ACTIVE},
		"Awaiting Confirmation": {"status": "Awaiting Confirmation"},
		"Awaiting Payment": {
			"status": "Won",
			"kk_fulfillment_status": ["!=", "Cancelled"],
			"kk_remaining": [">", 0],
		},
		"Partially Paid": {"kk_payment_status": "Partially Paid"},
		"In Production": {"kk_fulfillment_status": "In Production"},
		"Ready for Pickup": {"kk_fulfillment_status": "Ready", "kk_fulfillment_method": "Self Pickup"},
		"Ready for Delivery": {"kk_fulfillment_status": "Ready", "kk_fulfillment_method": "Delivery"},
		"Today's Orders": {
			"status": "Won",
			"kk_scheduled_date": ["timespan", "today"],
			"kk_fulfillment_status": ACTIVE,
		},
		"Upcoming Orders": {
			"status": "Won",
			"kk_scheduled_date": ["timespan", "next 7 days"],
			"kk_fulfillment_status": ACTIVE,
		},
		"Completed Orders": {"kk_fulfillment_status": "Completed"},
		"Cancelled Orders": {"kk_fulfillment_status": "Cancelled"},
		"Lost Deals": {"status": "Lost"},
		"Follow-up Required": {
			"kk_fulfillment_status": "Completed",
			"kk_follow_up_status": ["in", ["Pending", "Contacted"]],
		},
	}
	leads = {
		"New Inquiries": {"status": "New"},
		"Consultation": {"status": "Consultation"},
		"Qualified": {"status": "Qualified"},
		"Instagram Inquiries": {"source": "Instagram"},
		"WhatsApp Inquiries": {"source": "WhatsApp"},
		"Leads by Occasion": {"kk_occasion": ["is", "set"]},
		"Assigned to Me": {"lead_owner": "@me"},
		"Upcoming Requirements": {"kk_required_date": ["timespan", "next 7 days"]},
		"Follow-up Due": {"kk_follow_up_at": ["timespan", "today"]},
	}
	for doctype, route, views, columns in (
		("CRM Deal", "Deals", deals, DEAL_COLUMNS),
		("CRM Lead", "Leads", leads, LEAD_COLUMNS),
	):
		for label, filters in views.items():
			if doctype == "CRM Deal":
				filters = {"kk_is_order": 1, **filters}
			add_view(
				doctype,
				route,
				label,
				filters,
				columns,
				order_by="kk_scheduled_date asc, kk_scheduled_time asc"
				if doctype == "CRM Deal"
				else "modified desc",
			)
	for segment in ("Prospect", "New Customer", "Repeat Customer", "Loyal Customer", "Inactive Customer"):
		filters = {"kk_inactive": 1} if segment == "Inactive Customer" else {"kk_segment": segment}
		add_view(
			"Contact",
			"Contacts",
			segment,
			filters,
			(
				"full_name",
				"mobile_no",
				"kk_segment",
				"kk_completed_orders",
				"kk_last_purchase",
				"kk_inactive",
			),
		)
	add_view(
		"CRM Deal",
		"Deals",
		"Fulfillment Board",
		{"kk_is_order": 1, "status": "Won"},
		DEAL_COLUMNS,
		type="kanban",
		column_field="kk_fulfillment_status",
		title_field="kk_customer_name",
		kanban_columns=json.dumps([dict(name=status) for status in FULFILLMENT.splitlines()]),
		kanban_fields=json.dumps(
			["kk_order_summary", "kk_scheduled_date", "kk_grand_total", "kk_payment_status", "deal_owner"]
		),
	)


def add_view(doctype, route, label, filters, columns, **properties):
	if frappe.db.exists("CRM View Settings", {"dt": doctype, "label": label, "public": 1}):
		return
	frappe.get_doc(
		dict(
			doctype="CRM View Settings",
			dt=doctype,
			label=label,
			route_name=route,
			public=1,
			filters=json.dumps(filters),
			columns=json.dumps(columns_for(doctype, columns)),
			rows=json.dumps(columns),
			**properties,
		)
	).insert(ignore_permissions=True)


def apply_sidebar():
	if frappe.defaults.get_global_default("kasih_kasmare_sidebar_applied") or not frappe.db.exists(
		"Sidebar", "Frappe CRM"
	):
		return
	from crm.fcrm import sidebar

	state = sidebar.get_layer("site")
	rows = state["items"]
	for row in rows:
		if row.get("link_to") in ("Organizations", "Call Logs"):
			row["hidden"] = 1
	if not any(row.get("link_to") == "CRM Product" for row in rows):
		index = next((i + 1 for i, row in enumerate(rows) if row.get("link_to") == "Contacts"), len(rows))
		rows.insert(index, dict(type="DocType", label="Products", link_to="CRM Product", icon="box", added=1))
	sidebar.save("site", rows, state.get("modified"), None)
	frappe.defaults.set_global_default("kasih_kasmare_sidebar_applied", "1")
