# Urban Pulse — Service Requests Data Pipeline (TiDB Cloud)

An end-to-end SQL data engineering workflow built on **TiDB Cloud** for ingesting, validating, publishing, and analyzing urban service request records (`urban_pulse_db.service_requests`).

---

## Project Overview

This project implements a reliable **staging-to-production load pattern** designed for data quality and retry safety:
- **Database:** `urban_pulse_db`
- **Target Table:** `service_requests` (primary key: `unique_key`)
- **Staging Table:** `service_requests_staging`
- **Key Features:** Schema parity, batched retry-safe upserts (`INSERT ... ON DUPLICATE KEY UPDATE`), pre-publish data quality validation, and transactional publishing.

---

## Repository Structure

```text
urban_pulse_project/
├── README.md
├── sql/
│   ├── 01_schema_setup.sql         # Final and staging table definitions
│   ├── 02_batch_load_upsert.sql    # Batched retry-safe upsert into staging
│   ├── 03_staging_validation.sql   # Row count, duplicate, null, and flag checks
│   ├── 04_publish_to_prod.sql      # Transactional publish + post-load verification
│   └── 05_analytics_queries.sql    # Volume, duration, and distribution analytics
└── screenshots/
    ├── validation_results.png      # Staged validation output before publish
    └── final_counts.png            # Post-publish row and distinct key counts