"""Site-level florist schema. Prefixes keep these fields distinct from upstream fields."""

OCCASIONS = "Graduation\nSeminar Proposal\nSeminar Hasil\nFarewell\nBirthday\nAnniversary\nOther"
FLOWER_TYPES = "Artificial\nFresh\nMixed\nUndecided"
SIZES = "Small\nMedium\nOther\nUndecided"
FULFILLMENT = "Pending\nIn Production\nReady\nOut for Delivery\nCompleted\nCancelled"
SOURCES = ("WhatsApp", "Instagram", "TikTok", "Referral", "Walk-in", "Other")
LOST_REASONS = (
	"Price Mismatch",
	"Product Unavailable",
	"Schedule Unavailable",
	"Customer No Response",
	"Customer Cancelled",
	"Delivery Limitation",
	"Other",
)


def field(name, label, fieldtype="Data", options=None, **properties):
	return dict(fieldname=f"kk_{name}", label=label, fieldtype=fieldtype, options=options, **properties)


def select(name, label, options, **properties):
	return field(name, label, "Select", options, **properties)


def money(name, label, **properties):
	return field(name, label, "Currency", precision="0", **properties)


SOCIAL = [field("instagram", "Instagram Username"), field("tiktok", "TikTok Username")]
PREFERENCES = [
	select("flower_type", "Flower Type", FLOWER_TYPES),
	select("bouquet_size", "Bouquet Size", SIZES),
	field("preferred_color", "Preferred Color"),
]
REQUIREMENTS = [
	select("occasion", "Occasion", OCCASIONS),
	money("budget", "Estimated Budget"),
	*PREFERENCES,
	field("reference_image", "Reference Image", "Attach Image"),
	field("requirements", "Customer Requirements", "Small Text"),
]
DELIVERY_ONLY = 'eval:doc.kk_fulfillment_method == "Delivery"'

CUSTOM_FIELDS = {
	"CRM Lead": [
		*SOCIAL,
		select("order_type", "Order Type", "Catalog\nCustom\nUndecided"),
		field(
			"product_interest",
			"Product Interest",
			"Link",
			"CRM Product",
			link_filters='[["CRM Product","disabled","=",0]]',
		),
		*REQUIREMENTS,
		field("required_date", "Required Date", "Date"),
		field("follow_up_at", "Follow-up Date", "Datetime"),
	],
	"CRM Deal": [
		field("is_order", "Florist Order", "Check", hidden=1),
		field("customer_name", "Customer Name", read_only=1),
		select("order_type", "Order Type", "Catalog\nCustom"),
		field("order_date", "Order Date", "Date", default="Today"),
		*REQUIREMENTS,
		field("letter_card", "Letter Card Message", "Small Text"),
		money("custom_price", "Agreed Custom Price", depends_on='eval:doc.kk_order_type == "Custom"'),
		field("recipient_name", "Recipient Name"),
		field("recipient_phone", "Recipient Phone", "Phone"),
		field("copy_customer", "Use Customer as Recipient", "Check"),
		select("fulfillment_method", "Fulfillment Method", "Self Pickup\nDelivery"),
		field("delivery_address", "Delivery Address", "Small Text", depends_on=DELIVERY_ONLY),
		field("delivery_url", "Delivery Location URL", depends_on=DELIVERY_ONLY),
		field("delivery_notes", "Delivery Notes", "Small Text", depends_on=DELIVERY_ONLY),
		field("scheduled_date", "Scheduled Date", "Date"),
		field("scheduled_time", "Scheduled Time", "Time"),
		money("delivery_fee", "Delivery Fee", depends_on=DELIVERY_ONLY),
		money("discount", "Discount"),
		money("grand_total", "Grand Total", read_only=1),
		field("payments", "Payments and Refunds", "Table", "CRM Florist Payment"),
		money("amount_paid", "Net Amount Paid", read_only=1),
		money("remaining", "Remaining Payment", read_only=1),
		select(
			"payment_status",
			"Payment Status",
			"Unpaid\nPartially Paid\nPaid\nPartially Refunded\nRefunded",
			read_only=1,
		),
		select("fulfillment_status", "Fulfillment Status", FULFILLMENT, default="Pending"),
		field("production_pic", "Production PIC", "Link", "User"),
		field("production_deadline", "Production Deadline", "Datetime"),
		field("production_completed_at", "Actual Production Completion", "Datetime", read_only=1),
		field("fulfilled_at", "Fulfilled At", "Datetime", read_only=1),
		field("fulfillment_notes", "Fulfillment Notes", "Small Text"),
		field("order_summary", "Order Summary", read_only=1),
		field("follow_up_at", "Follow-up Date", "Datetime"),
		select(
			"follow_up_status",
			"Follow-up Status",
			"Not Scheduled\nPending\nContacted\nFeedback Received\nClosed",
			default="Not Scheduled",
		),
		field("rating", "Customer Rating", "Int"),
		select("quality", "Product Quality Feedback", "Poor\nFair\nGood\nExcellent"),
		select("timeliness", "Delivery Timeliness", "On Time\nLate\nNot Applicable"),
		field("feedback", "Customer Feedback", "Text"),
		field("testimonial_consent", "Testimonial Consent", "Check"),
	],
	"Contact": [
		*SOCIAL,
		*PREFERENCES,
		field("first_source", "First Acquisition Channel", "Link", "CRM Lead Source"),
		field("favorite_flower", "Favorite Flower"),
		field("budget_range", "Preferred Budget Range"),
		field("notes", "Customer Notes", "Text"),
		field("marketing_consent", "Marketing Consent", "Check", default="0"),
		field("marketing_consent_at", "Marketing Consent Date", "Datetime", read_only=1),
		field("marketing_consent_source", "Marketing Consent Source"),
		select(
			"segment",
			"Customer Segment",
			"Prospect\nNew Customer\nRepeat Customer\nLoyal Customer",
			read_only=1,
		),
		field("first_purchase", "First Purchase Date", "Date", read_only=1),
		field("last_purchase", "Last Purchase Date", "Date", read_only=1),
		field("completed_orders", "Total Completed Orders", "Int", read_only=1),
		field("inactive", "Inactive Customer", "Check", read_only=1),
		money("spending", "Total Spending", read_only=1),
		money("average_order", "Average Order Value", read_only=1),
	],
	"CRM Product": [
		select(
			"category", "Product Category", "Artificial Bouquet\nFresh Flower Bouquet\nCustom Bouquet\nOther"
		),
		*PREFERENCES[:2],
		money("minimum_budget", "Minimum Custom Budget"),
		field("production_hours", "Estimated Production Hours", "Float", non_negative=1),
		field("customizable", "Customizable", "Check"),
	],
	"CRM Task": [field("task_key", "Florist Task Key", hidden=1, read_only=1, unique=1)],
}
