# Deploying a read-only dashboard

Use a persistent PostgreSQL service accessible from both a trusted ETL machine and Streamlit Community Cloud. Use TLS. Keep the database credentials in the platform's secret store. Run imports from the trusted machine with a separate writer identity.

1. Load the warehouse using the README instructions. Check the historical dataset label and pipeline counts.
2. Create a dedicated non-owner login role (shown as `datapulse_reader` below). Set its password through your provider's secret-management interface. From the warehouse database, grant schema usage and SELECT access only to the tables and columns used by the UI.
3. In Streamlit Community Cloud, select this repository and branch, set the entry point to `streamlit_app.py` and choose Python 3.12. Add the following top-level TOML values under app secrets. Streamlit exports root-level scalar secrets to the process environment.

```toml
DATABASE_URL = "postgresql+psycopg://datapulse_reader:ENCODED_PASSWORD@HOST:5432/datapulse?sslmode=require"
READ_ONLY = "true"
```

4. Confirm Overview and SQL analytics return expected results. The sidebar should say **Read-only workspace**. Ingestion and execution controls are hidden, and startup skips schema initialization. Use PostgreSQL privileges as the enforcement boundary.

Example grants for an existing role in a dedicated database with the default public schema:

```sql
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE datapulse TO datapulse_reader;
GRANT USAGE ON SCHEMA public TO datapulse_reader;
GRANT SELECT ON pipeline_runs, imports, rejected_records, dim_date,
  dim_products, fact_orders, fact_order_items, fact_payments, fact_reviews TO datapulse_reader;
GRANT SELECT (customer_id,customer_unique_id,customer_city,customer_state)
  ON dim_customers TO datapulse_reader;
GRANT SELECT (seller_id,seller_city,seller_state) ON dim_sellers TO datapulse_reader;
```

The inventory page uses row counts. Test all seven pages with the actual reader credentials. The reader should inherit no writer roles or public write grants. Raw payloads, review text and staging tables remain restricted to operators. The application does not use the cloud filesystem for warehouse persistence.

For local development use the loopback-bound Compose stack. A remote ETL host requires its own connection, backups, retention policy and monitoring. For managed providers, use their recommended certificate verification and network access settings.

## Manual hosted refresh

In the repository Actions tab, choose **Refresh hosted warehouse**, choose **Run workflow**, and select the main branch. The workflow downloads the official Olist archive and checks its SHA-256 against the reviewed version before extraction. A disposable PostgreSQL service imports and validates the seven CSV files. Only the publish step receives the hosted publisher connection. No raw data artifacts are uploaded.

The publication reads a repeatable source snapshot, takes a PostgreSQL advisory lock, and merges explicitly listed analytical fields using natural keys. It also copies the associated successful ETL audit row and per-file counts. Existing run history is retained. Postal prefixes publish as empty strings. Review text, rejected payloads, raw JSON and staging records stay on the ETL side. The transaction checks seven table counts and R$13,221,498.11 in delivered merchandise revenue on both databases. A failure rolls back the hosted transaction. GitHub records failed jobs, and System monitoring displays the latest successful publication. Rerunning the publisher for the same source batch preserves a single publication receipt.

The snapshot gates intentionally match the reviewed historical release. When adopting a new archive, review the source and release-specific checks before changing the digest, counts or revenue baseline.

### Setting up another deployment

Run `initialize(conn)` from `datapulse.database` inside an owner-managed SQLAlchemy transaction on the target database. It creates the baseline and applies outstanding ordered migrations from `datapulse/migrations.py`. The migration ledger and PostgreSQL lock make retries safe. Apply migrations before deploying reader code that depends on new objects. Grant the dashboard reader SELECT on `warehouse_refreshes`.

Create a separate publisher login with schema USAGE and database TEMP privileges. Grant SELECT and INSERT on the columns listed in `datapulse.refresh.TABLES` and UPDATE on the listed non-key columns. Grant INSERT on `warehouse_refreshes(batch_id,orders,revenue)` and SELECT on its batch_id. The publisher requires no schema ownership, persistent table creation, deletion, raw access or role administration. Save its TLS PostgreSQL URL as the encrypted environment secret `HOSTED_REFRESH_URL` in the `datapulse-publication` GitHub environment and restrict that environment to the main branch. The Streamlit secret continues to use the reader login.

To reproduce the three-run synthetic walkthrough, point DATABASE_URL at an empty disposable PostgreSQL database and run `python -m datapulse.incremental_demo`. The integration test compares the resulting figures with the read-only preview packaged in the dashboard.
