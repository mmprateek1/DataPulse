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
