# Industry packs

All packs include the trading workflow. New India profiles use curated customers, suppliers, catalogue, warehouse roles and the additional scenarios below.

| Sector | Packs | Additional planned workflows |
| --- | --- | --- |
| Manufacturing | Engineering Manufacturing, Metal Fabrication, Equipment Assembly, Food Processing, Spice Manufacturing, Plastic Moulding, Electronics Assembly | Raw material purchase/receipt/bill → BOM → open and completed Work Orders → transfer and manufacture → Quality Inspection. Food and spice include produced batches and expiry dates. |
| Hospitality | Restaurant, Hotel, Catering, Cloud Kitchen | Restaurant/cloud kitchen: food preparation and counter billing. Catering: event projects and recipe production. Hotel: guest supplies, banquet project and service billing. |
| Construction | Civil Construction, Interior Construction, MEP Contracting | Ordered project tasks, site procurement and material issues, milestone service orders and invoices. |
| EPC | Industrial EPC, Solar EPC, Water Treatment EPC | Engineering/procurement/installation/commissioning task sequences; site costs and milestone billing. |
| Retail | Supermarket, Multi-outlet Retail, Furniture Store | The new packs transfer stock into outlet warehouses and bill against those warehouses with ordinary Sales Invoices and Payment Entries. Furniture Store preserves the existing retail/trade mix. |
| Distribution | Electrical Distributor, Industrial Distributor | Electrical retains the dealer, project and counter channels. Industrial adds maintenance-spares pipeline and replenishment to a counter warehouse. |
| Sales and Services | Equipment Sales and Service, Calibration Laboratory, IT Services | Service quotation, order and invoice; installation/calibration/IT task chains. Equipment includes a Warranty Claim example. |

The base records are in [`packs/industries.yml`](../osduo_demo_gen/packs/industries.yml); older Furniture Store and Electrical Distributor packs keep their own YAML and golden plans. `furniture_store` also supports US/USD, UAE/AED and Germany/EUR, on sites without India Compliance.

The retail POS scenarios use ERPNext POS Profiles, openings, invoices, returns, pricing rules, settlement and consolidated ledger vouchers. Manufacturing scenarios use stocked intermediates, routing, Production Plans and Job Cards. Metal Fabrication adds recoverable scrap and subcontract receipt process loss. Electronics Assembly and IT Services add serialized stock scenarios. Equipment Sales & Service includes asset depreciation, maintenance visits and spare consumption.

Hotel reservations, housekeeping, table service, delivery platform connectors, advanced BOQ/retention, and calibration certificates need application-specific support. HRMS and Frappe CRM do not have validated generation adapters in this candidate. See [test results](TEST_RESULTS.md) for runtime evidence by pack.
