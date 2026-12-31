-- Compare the SQL report with the exported file, number by number. Each row names a day or the total of a cohort, a metric
-- and what both reports say. No row means that they agree. It does not mean that they are right.
WITH reported AS (
    SELECT 'sql' AS report, cohort_day, day_number, players, awards, gross_points, refunded_points, net_points
    FROM rewards.cohort_day

    UNION ALL

    -- A row without a day number is the total of its cohort. SQL reports its totals itself.
    SELECT 'sql', cohort_day, NULL, players, awards, gross_points, refunded_points, net_points
    FROM rewards.cohort_total

    UNION ALL

    -- Each row of the file counts for itself. A day that stands in two rows is not what SQL says, even if they add up to it.
    SELECT 'file', cohort_day, day_number, players, awards, gross_points, refunded_points, net_points
    FROM exported

    UNION ALL

    -- The file holds no totals, so its readers add up the days. The players of a cohort are those of day 0, because players
    -- of several days must not be added up.
    SELECT
        'file',
        cohort_day,
        NULL,
        sum(players) FILTER (WHERE day_number = 0),
        sum(awards),
        sum(gross_points),
        sum(refunded_points),
        sum(net_points)
    FROM exported
    GROUP BY cohort_day
),

number AS (
    SELECT report, cohort_day, day_number, metric, value
    FROM reported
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
