# DataPulse

[![Verify warehouse](https://github.com/mmprateek1/DataPulse/actions/workflows/verify.yml/badge.svg)](https://github.com/mmprateek1/DataPulse/actions/workflows/verify.yml)

**Turning Raw E-Commerce Data into Actionable Intelligence.**

DataPulse takes Olist's historical Brazilian e-commerce CSVs from source files to a queryable PostgreSQL warehouse. An analyst can trace a revenue figure back to order items, inspect payment discrepancies, and see which records changed in each import.

[Open the live DataPulse dashboard](https://mmprateek1-datapulse-streamlit-app-btglmc.streamlit.app/)

The sidebar offers three datasets. No sign-in is required.

- **Olist historical** explores 99,441 Brazilian orders. Choose BRL or INR on the overview. Each order uses the published purchase-day BRL/INR rate, carrying the latest preceding quote over weekends and holidays. Warehouse records and SQL tools retain source currency. [Frankfurter historical rate series](https://api.frankfurter.dev/v1/2016-08-25..2018-10-18?base=BRL&symbols=INR)
- **India payments** opens the UPI App Comparison. Select a month from January 2024 through November 2026 for PhonePe, Google Pay and Paytm transaction counts, payment value in ₹ crore, and each app’s share of all reported payer-app volume. The bundled snapshot uses the monthly figures compiled from NPCI by Payments Report (CC BY 4.0). [NPCI](https://www.npci.org.in/product/ecosystem-statistics/upi) · [Payments Report](https://payments.report/upi/apps)
  - **PhonePe Pulse** covers national transaction counts for retail, utility and person-to-person payments from Q1 2018 to Q3 2026. Select a quarter for its totals and trend. The app bundles the published national aggregates under CDLA-Permissive-2.0. [PhonePe Pulse data](https://github.com/PhonePe/pulse/tree/main/data/aggregated/transaction/country/india)
- **ONDC retail** shows Indian retail network coverage from the Economic Survey 2024–25 and a July 2024 snapshot of three retail categories. Each panel links to its source. [Economic Survey, chapter 8](https://www.indiabudget.gov.in/budget2025-26/economicsurvey/doc/eschapter/echap08.pdf#page=18)

Expand **Olist tools** for ingestion, ETL, data quality, the explorer, SQL reports and monitoring. Use the sun-and-moon switch to change the theme.

![Public commerce overview showing historical revenue, order totals, and the theme controls](docs/overview.png)

The public app runs on Streamlit Community Cloud and reads analytical data and import history from Neon PostgreSQL. CSV uploads and ETL execution are available in a local installation with a writer connection.

## Verified historical import

| Measure | Local PostgreSQL result |
|---|---:|
| Source rows checked across seven files | 550,688 |
| Orders | 99,441 |
| Distinct purchasing customers | 96,096 |
| Distinct products ordered | 32,951 |
| Delivered merchandise revenue, rounded to BRL | R$ 13,221,498 |
| Changed rows on an identical second import | 0 |

The dashboard computes these figures from SQL each time its data or filters change. The first import recorded 7,356 blank modeled fields. All were permitted by the source contract. Financial reconciliation flags are reported independently of row acceptance.

## How it works

```mermaid
flowchart LR
    CSV[Directory or CSV uploads] --> E[Extract and validate headers]
    E --> R[(Raw payloads and batch IDs)]
    E --> V[Clean types and check business keys]
    V --> Q[(Rejected records and reasons)]
    V --> S[(Staging with row fingerprints)]
    S --> W[(PostgreSQL dimensions and facts)]
    W --> SQL[Curated SQL analyses]
    SQL --> UI[Streamlit and Plotly]
    V --> H[(Execution and import history)]
    H --> UI
```

Python 3.12 runs the ETL. Psycopg streams bounded batches with PostgreSQL COPY. SQLAlchemy manages connections and transactions. Pandas returns query results to Streamlit, NumPy handles numeric display checks, and Plotly renders interactive charts.

## Run locally with Docker Compose

1. Clone this repository. Install Docker with Compose v2.
2. Copy `.env.example` to `.env`. Set `POSTGRES_PASSWORD` to a random URL-safe password. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`.
3. Download and extract the Olist archive into `data/raw/`. The CSV files must sit directly in that directory. Alternatively use the multi-file upload on **Data ingestion**. [Olist's dataset on Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
4. Run `docker compose up --build -d --wait` and open [DataPulse on localhost](http://localhost:8501).
5. Choose **Data ingestion → Import historical files**. The same operation is available as `docker compose exec app python -m datapulse.pipeline`.

The database uses a named volume. Only the application port is published, on loopback. Use `docker compose stop` to stop the services and `docker compose start` to resume.

**Try it without downloading data.** Start with an empty database and choose **Data ingestion → Synthetic demo**. This creates 18 fictional orders and runs them through the same ETL. Synthetic and historical runs use separate databases. To create a second Compose installation, choose a different project name and host application port.

## Run with local Python

Use Python 3.12 and a running PostgreSQL instance with an empty database. The local writer needs permission to create tables and temporary tables in its target database.

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS or Linux
# source .venv/bin/activate
python -m pip install -r requirements.txt
```

Set `DATABASE_URL` in a local `.env` or process environment. Use the form `postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE`. URL-encode reserved characters. `DATA_DIR` defaults to `data/raw`. Environment variables take precedence over the local file.

```bash
python -m datapulse.pipeline --directory data/raw
python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

For a CLI demo, generate fixtures with `python -m datapulse.demo`, then use `python -m datapulse.pipeline --directory data/demo --demo` against a separate empty database.

## Explore the product

| Workspace | What to inspect |
|---|---|
| Overview | Purchase-period and customer-state filters drive six KPIs and eight charts. |
| Data ingestion | Validate file headers, select a source, import CSVs and inspect per-file counts. |
| ETL pipeline | Execute a batch and inspect its ID, status, duration, accepted, changed and rejected rows. |
| Data quality | Review missing fields, duplicate keys and rejected rows by batch. Inspect current payment discrepancies. |
| Data explorer | Search a field, sort and page through records, then export the full filtered result. |
| SQL analytics | Read the business question, SQL and results for each report. |
| System monitoring | Check the database connection, row inventory, latest run and historical success rate. |

**See incremental loading in one minute.** Open **ETL pipeline → Incremental loading demo**. Three measured synthetic runs show 94 inserts, an unchanged replay, then a price correction and one new item. Delivered revenue moves from R$1,206 to R$1,221. The fixture runs independently of Olist and the integration suite reproduces the displayed results.

On **Data quality**, the payment reconciliation section shows the percentage of affected orders, the total absolute BRL difference, and counts by reason. Select an order to inspect its individual items, freight and payment records.

### Revenue and customer definitions

Revenue is the sum of item prices on **delivered orders**, grouped by purchase date. Freight is excluded. Average order value divides this revenue by delivered orders with at least one item. The orders KPI includes every status. Customers are distinct `customer_unique_id` values. Products are distinct product IDs present on items in the filtered cohort. The review average weights each review equally.

Payments can include freight and multiple tenders. Reconciliation first aggregates the payment and item tables independently by order. It then compares total payments with item prices plus freight and flags missing sides or differences exceeding R$0.01. A discrepancy warrants investigation and does not by itself invalidate an order.

### Execution history

![ETL execution history for two historical imports](docs/pipeline.png)

The warehouse preserves one raw snapshot per successful batch. Cleaned staging and analytical tables receive only new or changed records. A batch with rejected rows can succeed. A fatal error rolls back its source writes and records a failed execution. [Schema and ETL reference](docs/warehouse.md)

## Tests and deployment

Install `pytest` alongside the application requirements and run `python -m pytest -q`. Set `TEST_DATABASE_URL` to a disposable PostgreSQL database or use the local configured connection. Tests allocate a unique schema and remove it on completion. They exercise CSV validation, malformed fields, duplicate and foreign key rejection, rollback, repeated loads, modified and added items, filters, SQL metrics and reconciliation.

The verification workflow builds the Compose stack, waits for health checks, executes a synthetic import and runs the tests. Streamlit deploys application changes from `main`. Maintainers can publish a verified historical snapshot through **Actions → Refresh hosted warehouse → Run workflow** on `main`. The public dashboard uses a separate read-only account. **System monitoring** shows the last committed publication. [Deployment guide](docs/deployment.md)

## Scope and limitations

Olist is a historical dataset covering Brazilian marketplace activity. Its publisher lists the data under CC BY-NC-SA 4.0. Obtain the original files and review usage terms on the [dataset page](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). This repository contains application code, synthetic fixture generation and dashboard screenshots.

The seven core CSVs drive this release. City and state come from customer and seller files. Categories retain their source Portuguese names. The geolocation point cloud and English category lookup are outside the current warehouse model. Imports preserve records absent from subsequent files. Hard deletes, refunds, authentication for multiple operators, automatic recovery of a process killed mid-batch, and raw-history retention policies are future operational work.
