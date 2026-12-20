-- Databricks notebook source
SET TIME ZONE 'UTC';

-- COMMAND ----------

CREATE OR REPLACE TABLE IDENTIFIER(:schema || '.gold_daily') USING DELTA AS
SELECT CAST(event_time AS DATE) AS event_day,
       COUNT(*) AS events,
       COUNT(DISTINCT player_id) AS active_players,
       SUM(coins) AS earned_coins
FROM IDENTIFIER(:schema || '.silver_events')
GROUP BY CAST(event_time AS DATE);

-- COMMAND ----------

SELECT * FROM IDENTIFIER(:schema || '.gold_daily') ORDER BY event_day;
