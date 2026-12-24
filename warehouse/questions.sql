-- Questions for the page. Each one looks for rows that must not exist, except the last one.
-- The tables of a run lie in the schemas backfill and refresh, and its raw rows in ingestion.

-- name: Which awards does only one of the two builds hold?
WITH backfilled AS (SELECT * EXCLUDE (build) FROM backfill.fct_award),
     refreshed AS (SELECT * EXCLUDE (build) FROM refresh.fct_award)
SELECT 'backfill' AS only_in, * FROM (SELECT * FROM backfilled EXCEPT ALL SELECT * FROM refreshed)
UNION ALL
SELECT 'full refresh', * FROM (SELECT * FROM refreshed EXCEPT ALL SELECT * FROM backfilled)
ORDER BY ALL

-- name: Whose versions do not follow each other?
SELECT *
FROM (
    SELECT player, team, valid_from, valid_to,
           lag(valid_to, 1, TIMESTAMP '1900-01-01') OVER versions AS expected_from,
           lead(valid_from, 1, TIMESTAMP '9999-12-31') OVER versions AS expected_to
    FROM backfill.dim_player
    WINDOW versions AS (PARTITION BY player ORDER BY valid_from)
)
WHERE (valid_from < valid_to) IS NOT TRUE
   OR valid_from IS DISTINCT FROM expected_from
   OR valid_to IS DISTINCT FROM expected_to
ORDER BY ALL

-- name: Where do the versions not follow the moves?
WITH sure AS (
    SELECT move_id, any_value(player) AS player, any_value(team) AS team, any_value(moved_at) AS moved_at
    FROM ingestion.move
    GROUP BY move_id
    HAVING count(DISTINCT (player, team, moved_at)) = 1
),
latest AS (SELECT * FROM sure QUALIFY row_number() OVER (PARTITION BY player, moved_at ORDER BY move_id DESC) = 1)
SELECT latest.player, latest.moved_at AS moment, latest.team AS team_by_the_moves, version.team AS team_in_the_versions
FROM latest
LEFT JOIN backfill.dim_player AS version
    ON version.player = latest.player AND version.valid_from <= latest.moved_at AND latest.moved_at < version.valid_to
WHERE version.team IS DISTINCT FROM latest.team
UNION ALL
SELECT version.player, version.valid_from, latest.team, version.team
FROM backfill.dim_player AS version
LEFT JOIN latest ON latest.player = version.player AND latest.moved_at = version.valid_from
WHERE version.team IS DISTINCT FROM latest.team
  AND (version.team, version.valid_from) IS DISTINCT FROM ('Unknown', TIMESTAMP '1900-01-01')
ORDER BY ALL

-- name: Which awards do not fit their version?
SELECT award.event_id, award.event_time, version.team, version.valid_from, version.valid_to
FROM backfill.fct_award AS award
LEFT JOIN backfill.dim_player AS version USING (player_key)
WHERE version.player IS DISTINCT FROM award.player
   OR (award.event_time >= version.valid_from AND award.event_time < version.valid_to) IS NOT TRUE
ORDER BY ALL

-- name: Which players have other points than their deliveries give?
WITH accepted AS (
    SELECT event_id, any_value(player) AS player, any_value(points) AS points
    FROM ingestion.delivery
    GROUP BY event_id
    HAVING count(DISTINCT (player, points, event_time, schema_version, source_partition)) = 1
),
expected AS (SELECT player, count(*) AS awards, sum(points) AS points FROM accepted GROUP BY player),
stored AS (SELECT player, count(*) AS awards, sum(points) AS points FROM backfill.fct_award GROUP BY player)
SELECT player, expected.awards AS expected_awards, stored.awards, expected.points AS expected_points, stored.points
FROM expected
FULL JOIN stored USING (player)
WHERE (expected.awards, expected.points) IS DISTINCT FROM (stored.awards, stored.points)
ORDER BY ALL

-- name: What if the points followed the player into the current team?
SELECT version.team AS team_at_that_moment, latest.team AS current_team, sum(award.points) AS points
FROM refresh.fct_award AS award
JOIN refresh.dim_player AS version USING (player_key)
JOIN refresh.dim_player AS latest ON latest.player = award.player AND latest.valid_to = TIMESTAMP '9999-12-31'
GROUP BY ALL
ORDER BY ALL
