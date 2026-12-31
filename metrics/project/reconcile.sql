-- Compare the SQL report with the exported file, number by number. Each row names a day or the total of a cohort, a metric
-- and what both reports say. No row means that they agree. It does not mean that they are right.
WITH reported AS (
    SELECT 'sql' AS report, cohort_day, day_number, players, awards, gross_points, refunded_points, net_points
    FROM rewards.cohort_day
    UNION ALL
    SELECT 'file', cohort_day, day_number, players, awards, gross_points, refunded_points, net_points
    FROM exported
),

summed AS (
    -- A row without a day number is the total of its cohort. Its players are those of day 0, because players of several
    -- days must not be added up.
    SELECT
        report,
        cohort_day,
        day_number,
        CASE WHEN grouping(day_number) = 1 THEN sum(players) FILTER (WHERE day_number = 0) ELSE sum(players) END AS players,
        sum(awards) AS awards,
        sum(gross_points) AS gross_points,
        sum(refunded_points) AS refunded_points,
        sum(net_points) AS net_points
    FROM reported
    GROUP BY GROUPING SETS ((report, cohort_day, day_number), (report, cohort_day))
),

number AS (
    SELECT report, cohort_day, day_number, metric, value
    FROM summed
    UNPIVOT (value FOR metric IN (players, awards, gross_points, refunded_points, net_points))
)

SELECT
    coalesce(sql.cohort_day, file.cohort_day)::VARCHAR AS cohort_day,
    coalesce(sql.day_number, file.day_number) AS day_number,
    coalesce(sql.metric, file.metric) AS metric,
    sql.value AS in_sql,
    file.value AS in_file
FROM (SELECT * FROM number WHERE report = 'sql') AS sql
FULL JOIN (SELECT * FROM number WHERE report = 'file') AS file
    ON sql.cohort_day = file.cohort_day
    AND sql.day_number IS NOT DISTINCT FROM file.day_number
    AND sql.metric = file.metric
WHERE sql.value IS DISTINCT FROM file.value
ORDER BY ALL
