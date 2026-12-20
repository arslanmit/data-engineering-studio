-- Databricks notebook source
-- Create a text parameter named schema with the same value used by the job.
DESCRIBE HISTORY IDENTIFIER(:schema || '.silver_events');

-- COMMAND ----------

-- Replace 0 with a retained version from DESCRIBE HISTORY.
SELECT COUNT(*) AS event_count
FROM IDENTIFIER(:schema || '.silver_events') VERSION AS OF 0;

-- COMMAND ----------

SELECT event_id, source_file, _rescued_data
FROM IDENTIFIER(:schema || '.bronze_events')
WHERE _rescued_data IS NOT NULL;
