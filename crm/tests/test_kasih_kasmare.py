import unittest
from datetime import timedelta
from secrets import randbelow

import frappe
from frappe.tests import IntegrationTestCase

from crm.api.contact import get_linked_deals
from crm.api.florist import scheduled_orders
from crm.fcrm.doctype.crm_lead.crm_lead import convert_to_deal
from crm.kasih_kasmare.dashboard import calculate
from crm.kasih_kasmare.sales import normalize_phone, today
from crm.kasih_kasmare.setup import enabled
from crm.kasih_kasmare.whatsapp import resolve_sender


class TestFloristPhone(unittest.TestCase):
	def test_normalize_phone(self):
		self.assertEqual(normalize_phone("0812-3456-7890"), "+6281234567890")
		self.assertEqual(normalize_phone("+44 (20) 7123 4567"), "+442071234567")
		with self.assertRaises(ValueError):
			normalize_phone("+62foo")


class TestFloristWorkflow(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not enabled():
			raise unittest.SkipTest("Enable Kasih Kasmare on the test site and migrate first")

	def contact(self):
		return frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": f"Synthetic Florist {frappe.generate_hash(length=8)}",
				"email_ids": [
					{"email_id": f"{frappe.generate_hash(length=10)}@example.test", "is_primary": 1}
				],
			}
		).insert()

	def order(self, customer, **values):
		return frappe.get_doc(
			{
				"doctype": "CRM Deal",
				"source": "Referral",
				"contacts": [{"contact": customer.name, "is_primary": 1}],
				"kk_order_type": "Custom",
				"kk_requirements": "Synthetic ivory bouquet",
				"kk_custom_price": 165000,
				"kk_recipient_name": "Synthetic Recipient",
				"kk_fulfillment_method": "Self Pickup",
				"kk_scheduled_date": today(),
				"kk_scheduled_time": "14:00:00",
				**values,
			}
		).insert()

	def record_payment(self, order, amount, transaction="Payment"):
		order.append(
			"kk_payments",
			{
				"transaction_type": transaction,
				"payment_date": today(),
				"amount": amount,
				"payment_method": "Cash",
			},
		)
		order.save()

	def test_instagram_inquiry_and_retry_safe_conversion(self):
		lead = frappe.get_doc(
			{
				"doctype": "CRM Lead",
				"first_name": "Synthetic Student",
				"source": "Instagram",
				"kk_instagram": "synthetic_" + frappe.generate_hash(length=8),
				"kk_order_type": "Custom",
				"kk_required_date": today(),
				"kk_budget": 125000,
				"kk_occasion": "Graduation",
				"kk_requirements": "Synthetic bouquet",
				"kk_flower_type": "Artificial",
			}
		).insert()
		lead.status = "Consultation"
		lead.save()
		self.assertFalse(lead.mobile_no)
		with self.assertRaises(frappe.ValidationError):
			convert_to_deal(lead.name)
		lead.status = "Qualified"
		lead.save()
		name = convert_to_deal(lead.name)
		self.assertEqual(convert_to_deal(lead.name), name)
		deal = frappe.get_doc("CRM Deal", name)
		self.assertEqual(deal.lead, lead.name)
		self.assertEqual(deal.source, "Instagram")
		self.assertEqual(deal.kk_scheduled_date, today())
		self.assertEqual(deal.kk_budget, 125000)
		self.assertEqual(deal.kk_flower_type, "Artificial")
		customer = frappe.get_doc("Contact", deal.contacts[0].contact)
		self.assertEqual(customer.kk_instagram, lead.kk_instagram)

	def test_catalog_price_snapshot_and_repeat_customer(self):
		customer = self.contact()
		product = frappe.get_doc(
			{
				"doctype": "CRM Product",
				"product_code": "KK-" + frappe.generate_hash(length=8),
				"product_name": "Synthetic Catalog Bouquet",
				"standard_rate": 80000,
			}
		).insert()
		deal = self.order(
			customer,
			kk_order_type="Catalog",
			products=[{"product_code": product.name, "qty": 2}],
			kk_discount=5000,
			kk_fulfillment_method="Delivery",
			kk_delivery_fee=10000,
			kk_delivery_address="Synthetic address",
		)
		self.assertEqual(deal.kk_grand_total, 165000)
		product.standard_rate = 90000
		product.save()
		deal.reload().save()
		self.assertEqual(deal.products[0].rate, 80000)
		repeat = self.order(customer)
		names = {row.name for row in get_linked_deals(customer.name)}
		self.assertTrue({deal.name, repeat.name}.issubset(names))

	def test_payment_completion_feedback_and_cancellation(self):
		customer = self.contact()
		deal = self.order(customer, kk_delivery_fee=15000)
		self.assertEqual(deal.kk_delivery_fee, 0)
		deal.status = "Won"
		deal.save()
		self.record_payment(deal, 100000)
		self.assertEqual((deal.kk_payment_status, deal.kk_remaining), ("Partially Paid", 65000))
		self.record_payment(deal, 65000)
		self.assertEqual((deal.kk_payment_status, deal.kk_remaining), ("Paid", 0))
		for stage in ("In Production", "Ready", "Completed"):
			deal.kk_fulfillment_status = stage
			deal.save()
		self.assertTrue(deal.kk_production_completed_at)
		self.assertTrue(deal.kk_fulfilled_at)
		deal.save()
		followup = {"reference_docname": deal.name, "title": "Request Customer Feedback"}
		self.assertEqual(frappe.db.count("CRM Task", followup), 1)
		deal.kk_rating = 5
		deal.kk_feedback = "Synthetic feedback"
		deal.save()
		self.assertEqual(frappe.db.get_value("CRM Task", followup, "status"), "Done")
		self.assertEqual(frappe.db.get_value("Contact", customer.name, "kk_segment"), "New Customer")
		self.assertEqual(get_linked_deals(customer.name)[0].kk_feedback, "Synthetic feedback")
		deal.kk_fulfillment_status = "Cancelled"
		deal.save()
		self.record_payment(deal, 165000, transaction="Refund")
		self.assertEqual(deal.status, "Won")
		self.assertEqual(deal.kk_payment_status, "Refunded")
		self.assertEqual(len(deal.kk_payments), 3)
		self.assertEqual(frappe.db.get_value("Contact", customer.name, "kk_completed_orders"), 0)

	def test_confirmation_and_calendar(self):
		customer = self.contact()
		deal = self.order(customer, kk_fulfillment_method="Delivery", kk_delivery_fee=10000)
		deal.status = "Won"
		with self.assertRaises(frappe.ValidationError):
			deal.save()
		deal.reload()
		deal.status = "Won"
		deal.kk_delivery_address = "Synthetic address"
		deal.save()
		events = scheduled_orders(str(today()), str(today() + timedelta(days=1)), method="Delivery")
		event = next(row for row in events if row["id"] == deal.name)
		self.assertEqual(
			set(event),
			{"id", "title", "fromDate", "toDate", "fromTime", "toTime", "isFullDay", "color", "description"},
		)
		self.assertEqual(event["fromTime"], "14:00")
		self.assertIs(event["isFullDay"], False)
		deal.kk_rating = 6
		with self.assertRaises(frappe.ValidationError):
			deal.save()

	def test_dashboard_counts_cash_on_payment_date(self):
		customer = self.contact()
		deal = self.order(customer, kk_occasion="Anniversary")
		start = today()
		baseline = calculate(start, start, occasion="Anniversary")
		deal.status = "Won"
		deal.save()
		self.record_payment(deal, 100000)
		after = calculate(start, start, occasion="Anniversary")
		self.assertEqual(after["kk_revenue"] - baseline["kk_revenue"], 100000)
		self.assertEqual(after["kk_outstanding"] - baseline["kk_outstanding"], 65000)
		deal.kk_fulfillment_status = "Cancelled"
		deal.save()
		after_cancel = calculate(start, start, occasion="Anniversary")
		self.assertEqual(after_cancel["kk_active"], baseline["kk_active"])
		self.assertEqual(after_cancel["kk_completed"], baseline["kk_completed"])
		self.assertEqual(after_cancel["kk_revenue"] - baseline["kk_revenue"], 100000)

	def test_incoming_number_reuses_one_contact_and_refuses_ambiguous_match(self):
		phone = "+62812" + str(randbelow(10000000)).zfill(7)
		self.assertEqual(resolve_sender(phone), (None, None, True))
		customer = self.contact()
		customer.append("phone_nos", {"phone": "0" + phone[3:], "is_primary_mobile_no": 1})
		customer.save()
		self.assertEqual(customer.mobile_no, phone)
		self.assertEqual(resolve_sender(phone), (customer.name, "Contact", False))
		other = self.contact()
		other.append("phone_nos", {"phone": phone, "is_primary_mobile_no": 1})
		other.save()
		self.assertEqual(resolve_sender(phone), (None, None, False))
