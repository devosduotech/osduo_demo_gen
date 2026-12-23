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

**Limits:** native POS sessions and consolidation, multi-level BOMs, Job Cards, routing, Production Plans, subcontracting, serials, FEFO allocation, recipe wastage postings, project timesheets, asset/depreciation, maintenance visits and HRMS are incomplete or absent. Hotel reservations, housekeeping, table service, delivery platform connectors, advanced BOQ/retention, and calibration certificates require optional application adapters. Frappe CRM synchronization is not provided. Refer to [test results](TEST_RESULTS.md) for runtime evidence by pack.
