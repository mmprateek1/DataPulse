# Warehouse and pipeline reference

## Source contracts

The source catalog in `datapulse/catalog.py` defines filenames, column names, numeric and timestamp types, required fields, keys and load order. IDs and postal prefixes remain strings to preserve leading zeros. Olist's original `lenght` spelling is retained. Review free text is kept only in restricted raw payloads.

| Source | Staging | Analytical | Grain and key |
|---|---|---|---|
| Customers | stg_customers | dim_customers | One order-linked customer record per customer_id. customer_unique_id links repeat buyers. |
| Products | stg_products | dim_products | One product per product_id, with category, dimensions and weight. |
| Sellers | stg_sellers | dim_sellers | One seller per seller_id with city, state and postal prefix. |
| Orders | stg_orders | fact_orders | One order per order_id, referencing customer_id and purchase_day. |
| Items | stg_order_items | fact_order_items | One unit per (order_id, order_item_id), referencing product and seller. |
| Payments | stg_payments | fact_payments | One tender per (order_id, payment_sequential). |
| Reviews | stg_reviews | fact_reviews | One review association per (review_id, order_id). |
| Calendar | Derived from orders | dim_date | Date key with calendar year, month and ISO weekday. |

Natural keys preserve source lineage. The batch UUID independently identifies each run. Fact tables enforce parent foreign keys and primary keys. Purchase date, review order and customer identity have secondary indexes.

## Batch lifecycle

1. Create a durable Running execution. Acquire a transaction-scoped PostgreSQL advisory lock so concurrent writers serialize.
2. Check every required file and expected header. Extract CSVs using a quoting-aware UTF-8 reader that preserves multiline review comments.
3. Copy raw JSON payloads, source keys, source record ordinals and batch IDs in chunks. Optional blanks become SQL NULL in cleaned records. Normalize whitespace, state codes, decimals and local timestamps. Validate nonnegative numerics, sequence numbers, score ranges, statuses, delivery chronology, duplicate keys and foreign keys. The first valid occurrence of a duplicate key wins.
4. Quarantine invalid rows with their reasons. The raw layer preserves the original payload for authorized investigation. Source row ordinals start at one after the header and count logical CSV records.
5. Hash normalized fields and compare by key to the staging fingerprint. Upsert each changed record into staging and its dimension or fact. Preserve previous accepted rows when a replacement is invalid.
6. Commit raw rows, rejections, file counts, warehouse changes and terminal success together. Fatal errors roll back the transaction and record a failure separately.

`extracted` counts parsed rows in successful batches. `validated` equals extracted minus rejected. `loaded` counts new or changed accepted source rows once, regardless of the number of physical tables updated. Missing values count blank modeled cells, including optional ones. Failed batches publish zero committed counts. Reconciliation is evaluated against the current warehouse, separately from per-batch validation.

## Incremental demonstration

Run `python -m pytest -q tests/test_warehouse.py::test_incremental_and_sql`. The labeled demo loads 94 source records, repeats with zero changes, updates an existing item price and adds a second item to the same order. The next batch loads two records. The test asserts revenue, AOV, order count, customer count, date/state filters and payment reconciliation after that change.
