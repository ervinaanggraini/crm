# Kasih Kasmare Florist CRM

Kasih Kasmare is a two-operator florist in Surabaya. Its CRM tracks inquiries, bouquet orders, pickup and delivery, payments, and feedback. The purchaser and recipient can be different people.

This customization uses Frappe CRM's Vue 3 and Frappe UI frontend, native Lead and Deal pipelines, shared Contacts, CRM Product, CRM Task, Calendar, and Manager Dashboard. It was developed against CRM `f48a4d6f`, Frappe develop `4fc6fb8d` (17 development), Node 24, Python 3.14, and Frappe UI 1.2.0.

## Install and migrate

Use an existing Bench with a compatible Frappe Framework and this CRM branch. Take a database backup before opting an existing site in. The first opt-in sets the CRM currency to IDR and the site's timezone and country to Asia/Jakarta and Indonesia. It initializes the florist form layouts, dashboard cards, and site navigation. Review the current site-specific layouts and dashboard before applying this to a site that has been customized already.

```sh
bench --site SITE set-config kasih_kasmare_enabled true
bench --site SITE migrate
bench build --app crm
bench --site SITE enable-scheduler
```

Restart the development or deployed web and worker processes after upgrading. Check that Frappe's worker and scheduler are running so task reminders and the daily inactivity update execute. In the Codex onboarding workspace, source `/workspace/crm-tools/runtime.sh` and use `crm_bench` as the `bench` equivalent. Build from `frontend` with `yarn build`.

The site migration installs Custom Fields, catalog availability metadata, statuses, sources, lost reasons, and public list and Kanban views. Initial layout, sidebar, and dashboard configuration run once. Existing Lead, Deal, Contact, and product records are retained. The native sidebar editor can show Organizations and Call Logs again. Assign the two operators the native **Sales Manager** role for shared CRM access. Keep System Manager access for users who manage site settings or integration secrets. The site flag should be set before the first migration for a new florist site. Disabling it later stops the runtime hooks and feature-specific UI, while the stored customization metadata remains.

## Fields and native records

The table lists the site-defined fields and their Frappe field types. Definitions, Select options, defaults, and conditional visibility are in `crm/kasih_kasmare/fields.py`.

| DocType | Internal field names and types |
|---|---|
| CRM Lead | Data — `kk_instagram`, `kk_tiktok`, `kk_preferred_color`<br>Select — `kk_order_type`, `kk_occasion`, `kk_flower_type`, `kk_bouquet_size`<br>Link → CRM Product — `kk_product_interest`<br>Currency — `kk_budget`<br>Attach Image — `kk_reference_image`<br>Small Text — `kk_requirements`<br>Date — `kk_required_date`<br>Datetime — `kk_follow_up_at` |
| CRM Deal | Check — `kk_is_order`, `kk_copy_customer`, `kk_testimonial_consent`<br>Data — `kk_customer_name`, `kk_preferred_color`, `kk_recipient_name`, `kk_delivery_url`, `kk_order_summary`<br>Select — `kk_order_type`, `kk_occasion`, `kk_flower_type`, `kk_bouquet_size`, `kk_fulfillment_method`, `kk_payment_status`, `kk_fulfillment_status`, `kk_follow_up_status`, `kk_quality`, `kk_timeliness`<br>Date — `kk_order_date`, `kk_scheduled_date`<br>Currency — `kk_budget`, `kk_custom_price`, `kk_delivery_fee`, `kk_discount`, `kk_grand_total`, `kk_amount_paid`, `kk_remaining`<br>Attach Image — `kk_reference_image`<br>Small Text — `kk_requirements`, `kk_letter_card`, `kk_delivery_address`, `kk_delivery_notes`, `kk_fulfillment_notes`<br>Phone — `kk_recipient_phone`<br>Time — `kk_scheduled_time`<br>Table → CRM Florist Payment — `kk_payments`<br>Link → User — `kk_production_pic`<br>Datetime — `kk_production_deadline`, `kk_production_completed_at`, `kk_fulfilled_at`, `kk_follow_up_at`<br>Int — `kk_rating`<br>Text — `kk_feedback` |
| Contact | Data — `kk_instagram`, `kk_tiktok`, `kk_preferred_color`, `kk_favorite_flower`, `kk_budget_range`, `kk_marketing_consent_source`<br>Select — `kk_flower_type`, `kk_bouquet_size`, `kk_segment`<br>Link → CRM Lead Source — `kk_first_source`<br>Text — `kk_notes`<br>Check — `kk_marketing_consent`, `kk_inactive`<br>Datetime — `kk_marketing_consent_at`<br>Date — `kk_first_purchase`, `kk_last_purchase`<br>Int — `kk_completed_orders`<br>Currency — `kk_spending`, `kk_average_order` |
| CRM Product | Select — `kk_category`, `kk_flower_type`, `kk_bouquet_size`<br>Currency — `kk_minimum_budget`<br>Float — `kk_production_hours`<br>Check — `kk_customizable` |
| CRM Task | Data — `kk_task_key` |

`CRM Florist Payment` is a child table of CRM Deal. Fields are `transaction_type` (Select), `payment_date` (Date), `amount` (Currency), `payment_method` (Select), `payment_reference` (Data), `payment_proof` (Attach Image), and `recorded_by` (User Link). The server records the operator. Payment amounts must be positive whole IDR and dates cannot be in the future. Recorded rows are retained and read-only on the server. Record corrections as refunds and new payments. Reconciling a refund is an operational record in CRM.

Native fields and relationships include Lead `first_name`, `last_name`, `mobile_no`, `email`, `source`, `status`, and `lead_owner`; Deal `name` as order reference, `lead_name` as title, `lead`, `contacts`, `products`, `total`, `net_total`, `deal_value`, `currency`, `status`, `lost_reason`, `deal_owner`; Contact names, `phone_nos` and `email_ids`; and Product `product_code`, `product_name`, `standard_rate`, `image`, `description`, and `disabled`.

## Inquiry and order workflow

Create an inquiry with first name and source. WhatsApp inquiries need a phone. Instagram and TikTok can start with a handle and capture a phone later. Local numbers beginning with `08` normalize to `+628`. A potential shared number prompts a review. Choose the customer explicitly when the number or email is ambiguous. Customer name is never an identity key.

Use **New → Contacted → Consultation → Qualified** for an inquiry that progresses, or **Nurture** or **Unqualified**. Convert a Qualified Lead with a reachable phone, email, or social handle or an explicitly selected existing Contact. Conversion reuses the native Lead relationship and record lock. A retry returns the existing Deal.

| From Lead | To Deal or Contact |
|---|---|
| `source`, `lead_owner` | Deal `source`, `deal_owner` |
| Lead name and original link | Deal `lead_name`, `lead` |
| Name, email and phone | Native Contact identity and Deal Contacts relationship |
| `kk_instagram`, `kk_tiktok`, flower type, bouquet size and color | Preferences on new Contact, plus `kk_first_source` |
| `kk_order_type` | Order type, with Undecided left blank |
| `kk_product_interest` | First catalog item when the inquiry is Catalog |
| `kk_required_date` | `kk_scheduled_date` |
| `kk_occasion`, `kk_budget`, `kk_flower_type`, `kk_bouquet_size`, `kk_preferred_color`, `kk_reference_image`, `kk_requirements` | Same-name Deal fields |

Deal sales status progresses through **Consultation**, **Quotation**, **Awaiting Confirmation**, and **Won** or **Lost**. Native Won and Lost semantics remain in use. Marking Won requires a contactable customer, source, owner, priced catalog items or custom request, recipient, fulfillment method, schedule, and a delivery address for Delivery. Consultation drafts can be incomplete. A confirmed order can be cancelled using fulfillment status **Cancelled**. The Won event and payment ledger stay intact.

Use native **Products** for catalogs and **Agreed Custom Price** for custom bouquets. A new item copies the catalog rate. Later catalog changes do not rewrite the existing order row. Unavailable catalog products are filtered from selection and rejected on new order rows. `total` is subtotal, `net_total` is subtotal less order discount, and `deal_value` and `kk_grand_total` are net subtotal plus delivery fee. Discounts cannot exceed subtotal, quantity must be positive, and Self Pickup always has a zero delivery fee. Net payments are receipts less refunds. The remaining amount equals grand total less net payments. The server prevents overpayment and over-refund. The payment status is **Unpaid**, **Partially Paid**, **Paid**, **Partially Refunded**, or **Refunded**.

Use **Pending**, **In Production**, **Ready**, **Out for Delivery** (Delivery only), **Completed**, or **Cancelled** for fulfillment. Ready records production completion and Completed records actual fulfillment. Calendar → **Order Calendar** shows scheduled Deals in native Month, Week, or Day view and opens the original Deal. **Upcoming Orders** and the **Fulfillment Board** are available from the native views. The Contact's native Deals tab shows history, including purchases and recorded feedback. The Contact side panel has lifetime summary fields. Ratings are 1–5. Marketing and testimonial consent are explicit and independent.

## Tasks and settings

The native CRM Task receives one item per record and rule, using `kk_task_key`. Awaiting Confirmation creates Confirm Order. Won creates Prepare Bouquet, Verify Payment when there is an outstanding balance, and readiness tasks when the relevant deadlines exist. Completion creates Request Customer Feedback and recording feedback closes it. Cancellation stops obsolete open operational tasks. Existing assigned CRM notifications, task due reminders and audit apply.

| Site config key suffix after `kasih_kasmare_` | Default |
|---|---|
| `lead_response_hours` | 2 |
| `consultation_follow_up_hours` | 24 |
| `confirmation_hours` | 24 |
| `production_reminder_hours` | 2 before production deadline |
| `readiness_hours` | 24 before fulfillment |
| `feedback_hours` | 24 |
| `repeat_threshold` and `loyal_threshold` | 2 and 4 completed purchases |
| `inactivity_days` | 180 since latest completed purchase |

Prospects have no completed purchases, new customers have one by default, repeat customers have two or three, and loyal customers have at least four. Inactivity is a separate flag. Confirm the scheduling defaults and seasonal inactivity threshold with the owners.

## Dashboard

The Manager Dashboard uses the native CRM grid, cards, and charts. Date controls use inclusive business dates. Assigned admin, lead source, occasion, and fulfillment status narrow the florist calculations.

| Metric | Definition |
|---|---|
| Active Orders | Won orders that are neither Completed nor Cancelled |
| Completed Orders | Completed in the selected period by `kk_fulfilled_at` |
| Collected Revenue | Payment entries less refund entries by payment date, including realized ledger activity on subsequently cancelled orders |
| Outstanding Payment | Remaining balance on active orders and orders completed during the selected period |
| Average Order Value | Completed-period grand totals divided by number completed |
| Today's and Upcoming Orders | Active schedules today or through seven days ahead in Jakarta |
| Pending Follow-up | Open feedback tasks already due for orders completed in the selected period |
| Repeat Customer Rate | Share of distinct completed-period customers who qualify as repeat based on lifetime visible completed purchases |

Native Lead, ongoing and Won counts, Sales Trend, conversion funnel, lost reasons and source chart remain. Florist charts use the order occasion, completed item quantities, customer repeat classification and fulfillment distribution. Lead-side dimensions remain scoped to their native date and owner filters.

## Import existing data

Use the native **Data Import** tool. Export its templates from the target site after migrating and validate the import preview on a backup or staging site. Import or deduplicate Contacts first using normalized phone and email. Confirm shared numbers manually. Use the resulting Contact IDs in Deal Contacts. Import Lead Source, product codes, occasion, scheduled date/time, recipient, fulfillment method/address, and agreed price or catalog item quantities. Use the Deal Payments child rows to preserve actual payment/refund dates and amounts. Totals and payment status are derived. Import the actual Fulfilled At timestamp for completed orders. Historical scheduled dates are permitted. Do not put a recipient's phone in place of the purchaser's.

## WhatsApp preparation

The pinned frontend matches the official `frappe/whatsapp` v1.4.0 release, which declares compatibility with Python 3.14 and Frappe 16 through 17 development. Install that release on a staging Bench with `bench get-app --branch v1.4.0 https://github.com/frappe/whatsapp`, install the `whatsapp` app on the site, migrate, and rebuild CRM assets. Follow the app's official setup for a dedicated Meta test number. Put the system-user token, App Secret, and Webhook Verify Token in the native secure account fields. Use the HTTPS webhook URL supplied by the WhatsApp app and subscribe to the Meta messages events. The provider app accepts and validates signed webhook requests and deduplicates provider message IDs. Native app settings and permissions control sending, media, chat history, and account access.

The florist matching logic links an unambiguous inbound number to one existing Contact or Lead. Shared numbers and multiple matching open inquiries require manual review. Existing customers with multiple Deals are not assigned an arbitrary order conversation. To allow a new sender to become a Lead, set `kasih_kasmare_whatsapp_owner` to an enabled CRM user and enable the native incoming Lead append action. Creation of Deals from an inbound message is disabled for the florist site. Test incoming, outgoing, retry, media, and ambiguous sender behavior with Meta test credentials before enabling automation in production.

Prepare these Meta utility templates with the site administrator where approval is required. Placeholders should match the approved template variables, with no payment details in notifications.

| Template | Indonesian starter text |
|---|---|
| Welcome | Halo {{1}}, terima kasih sudah menghubungi Kasih Kasmare. Buket seperti apa yang Anda cari? |
| Request order details | Mohon kirim pilihan buket, nama penerima, serta tanggal dan metode pengambilan atau pengiriman. |
| Order confirmed | Pesanan {{1}} dikonfirmasi untuk {{2}}. |
| Payment reminder | Halo {{1}}, pembayaran pesanan {{2}} masih menunggu konfirmasi. |
| Payment confirmation | Pembayaran untuk pesanan {{1}} sudah kami terima. |
| Order ready | Buket untuk pesanan {{1}} sudah siap. |
| Delivery | Pesanan {{1}} sedang diantar. |
| Feedback | Apakah Anda berkenan memberi masukan untuk pesanan {{1}}? |
| Graduation announcement (marketing) | Pemesanan buket wisuda sudah dibuka. Balas pesan ini untuk melihat katalog. |

Marketing requires recorded consent and a separately approved marketing template. No promotional messages are sent automatically.

## Development and verification

Backend additions are in `crm/kasih_kasmare`, plus `crm.api.florist.scheduled_orders` for permission-scoped Calendar data. The native dashboard accepts optional florist dimensions, Contact Deals returns additional history columns in florist mode, and the native WhatsApp hook uses safer identity matching. Native Lead conversion and Deal creation have florist-specific branches. The changed Vue pages are Calendar, Dashboard, Contact, MobileContact, Deal, MobileDeal, and the Create Deal modal. Field layouts, list views, and Kanban configurations are site records.

```sh
bench --site SITE run-tests --module crm.tests.test_kasih_kasmare
cd frontend
yarn test:run
yarn build
```

Verified locally on the enabled test site. The migration and frontend production build completed. Seven florist tests, six native password-setup integration tests, and all 971 frontend unit tests passed. Chromium smoke checks covered login, the Lead and Deal creation modals, IDR formatting, the sales Kanban, Dashboard, Order Calendar, and the mobile Deals view.

Use a disposable enabled test site. Test examples are synthetic. If upstream changes CRM Deal customer relationships, product pricing, layout contracts, sales status semantics, or the WhatsApp message model, rerun the integration suite and manually verify modals, navigation, and reports before upgrading. WhatsApp live verification and production deployment depend on owner-provided Meta credentials and test numbers. Review real records and translations with the owners before launch.
