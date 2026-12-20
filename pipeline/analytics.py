"""Build runnable analytics exercises and their isolated DuckDB answer key."""

import csv
import json
from contextlib import closing
from pathlib import Path

import duckdb


SEEDS = Path(__file__).resolve().parents[1] / "analytics_dbt" / "seeds"
TABLES = {
    "players": (("player_id", "VARCHAR"), ("signup_date", "DATE"), ("variant", "VARCHAR"), ("country", "VARCHAR")),
    "events": (
        ("event_id", "VARCHAR"), ("player_id", "VARCHAR"), ("event_at", "TIMESTAMP"),
        ("event_type", "VARCHAR"), ("amount_cents", "INTEGER"), ("coins", "INTEGER"),
    ),
}

EXERCISES = (
    {
        "id": "windows",
        "title": "Purchase rankings with window functions",
        "question": "For each player with a purchase, return total cents, revenue rank and the difference from the previous player in the ranking. Rank equal totals together and sort ties by player ID.",
        "hint": "Aggregate at player grain first. Use DENSE_RANK for rank and add player_id only to the LAG order.",
        "explanation": "Window functions preserve the player rows produced by GROUP BY. DENSE_RANK uses revenue alone, while the secondary key makes the previous row deterministic.",
        "starter": """SELECT player_id, SUM(amount_cents) AS revenue_cents
FROM events
WHERE event_type = 'purchase'
GROUP BY player_id
ORDER BY revenue_cents DESC, player_id""",
        "solution": """WITH revenue AS (
  SELECT player_id, SUM(amount_cents) AS revenue_cents
  FROM events
  WHERE event_type = 'purchase'
  GROUP BY player_id
)
SELECT player_id, revenue_cents,
       DENSE_RANK() OVER (ORDER BY revenue_cents DESC) AS revenue_rank,
       revenue_cents - LAG(revenue_cents) OVER (
         ORDER BY revenue_cents DESC, player_id
       ) AS delta_from_previous
FROM revenue
ORDER BY revenue_cents DESC, player_id""",
    },
    {
        "id": "sessions",
        "title": "Build sessions from an event stream",
        "question": "Start a new session at each player's first event or after more than 30 minutes of inactivity. Return player_id, session_number and event_count ordered by player and session.",
        "hint": "Use LAG within each player's ordered events. Then turn the boundary flag into a session number with a cumulative SUM.",
        "explanation": "The session boundary is measured against the preceding event. A gap of exactly 30 minutes stays within the current session. event_id breaks timestamp ties, and a ROWS frame counts boundaries one row at a time.",
        "starter": """SELECT player_id, event_at,
       LAG(event_at) OVER (
         PARTITION BY player_id ORDER BY event_at, event_id
       ) AS previous_at
FROM events
ORDER BY player_id, event_at, event_id
LIMIT 50""",
        "solution": """WITH ordered_events AS (
  SELECT player_id, event_id, event_at,
         LAG(event_at) OVER (
           PARTITION BY player_id ORDER BY event_at, event_id
         ) AS previous_at
  FROM events
), labeled_events AS (
  SELECT player_id,
         SUM(CASE WHEN previous_at IS NULL
                    OR event_at - previous_at > INTERVAL '30 minutes'
                  THEN 1 ELSE 0 END)
           OVER (PARTITION BY player_id ORDER BY event_at, event_id
                 ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS session_number
  FROM ordered_events
)
SELECT player_id, session_number, COUNT(*) AS event_count
FROM labeled_events
GROUP BY player_id, session_number
ORDER BY player_id, session_number""",
    },
    {
        "id": "retention",
        "title": "Day 1, 7 and 30 signup retention",
        "question": "For signup cohorts by ISO week, report eligible, returned and retained percentage for days 1, 7 and 30. Count any event on the exact target UTC date as a return. Use February 15, 2026 as the last observed date and omit cohort/day pairs without eligible players.",
        "hint": "Cross join the day offsets, then discard each player/offset pair whose target date is beyond the observation cutoff.",
        "explanation": "Retention uses distinct eligible players as the denominator. Deduplicating activity by player and date prevents repeated events from inflating return counts. Censoring each player by target day keeps incomplete observation windows out of the denominator.",
        "starter": """SELECT p.player_id, p.signup_date,
       CAST(e.event_at AS DATE) - p.signup_date AS days_since_signup
FROM players p
JOIN events e USING (player_id)
ORDER BY p.player_id, days_since_signup
LIMIT 50""",
        "solution": """WITH activity AS (
  SELECT DISTINCT player_id, CAST(event_at AS DATE) AS event_day
  FROM events
), eligible AS (
  SELECT p.player_id, CAST(DATE_TRUNC('week', p.signup_date) AS DATE) AS cohort_week,
         offsets.day_offset, p.signup_date + offsets.day_offset AS target_day
  FROM players p
  CROSS JOIN (VALUES (1), (7), (30)) AS offsets(day_offset)
  WHERE p.signup_date + offsets.day_offset <= DATE '2026-02-15'
)
SELECT CAST(cohort_week AS VARCHAR) AS cohort_week, day_offset,
       COUNT(*) AS eligible_players, COUNT(a.player_id) AS returned_players,
       ROUND(100.0 * COUNT(a.player_id) / COUNT(*), 2) AS retained_pct
FROM eligible e
LEFT JOIN activity a ON a.player_id = e.player_id AND a.event_day = e.target_day
GROUP BY cohort_week, day_offset
ORDER BY cohort_week, day_offset""",
    },
    {
        "id": "funnel",
        "title": "Ordered onboarding funnel",
        "question": "Count distinct players at four ordered steps of a first-session funnel. Start with each player's earliest session_start, then require level_start, level_complete and purchase in order within 30 minutes of that opening event. Require strictly later timestamps for each next step.",
        "hint": "Build one CTE for each step. Carry the opening timestamp forward so all steps share the same 30-minute horizon.",
        "explanation": "An ordered funnel uses the earliest qualifying timestamp at each step. Joining directly over all events can include events before the prior step or purchases from a later session.",
        "starter": """SELECT event_type, COUNT(DISTINCT player_id) AS players
FROM events
WHERE event_type IN ('session_start', 'level_start', 'level_complete')
GROUP BY event_type
ORDER BY event_type""",
        "solution": """WITH joined AS (
  SELECT player_id, MIN(event_at) AS joined_at
  FROM events WHERE event_type = 'session_start'
  GROUP BY player_id
), started AS (
  SELECT e.player_id, j.joined_at, MIN(e.event_at) AS started_at
  FROM events e JOIN joined j
    ON e.player_id = j.player_id AND e.event_at > j.joined_at
    AND e.event_at <= j.joined_at + INTERVAL '30 minutes'
  WHERE e.event_type = 'level_start'
  GROUP BY e.player_id, j.joined_at
), completed AS (
  SELECT e.player_id, s.joined_at, MIN(e.event_at) AS completed_at
  FROM events e JOIN started s
    ON e.player_id = s.player_id AND e.event_at > s.started_at
    AND e.event_at <= s.joined_at + INTERVAL '30 minutes'
  WHERE e.event_type = 'level_complete'
  GROUP BY e.player_id, s.joined_at
), paid AS (
  SELECT DISTINCT e.player_id
  FROM events e JOIN completed c
    ON e.player_id = c.player_id AND e.event_at > c.completed_at
    AND e.event_at <= c.joined_at + INTERVAL '30 minutes'
  WHERE e.event_type = 'purchase'
)
SELECT (SELECT COUNT(*) FROM joined) AS session_players,
       (SELECT COUNT(*) FROM started) AS starters,
       (SELECT COUNT(*) FROM completed) AS completers,
       (SELECT COUNT(*) FROM paid) AS payers""",
    },
    {
        "id": "actives",
        "title": "Rolling DAU, WAU and MAU",
        "question": "As of February 15, 2026 UTC, return active players on that date, in the trailing 7 calendar days and in the trailing 30 calendar days. Include the anchor date in every window.",
        "hint": "Use distinct player counts with FILTER. The trailing 7-day window starts on February 9.",
        "explanation": "DAU, WAU and MAU count distinct players over different intervals. Adding daily counts would count returning players multiple times. The exclusive next-day boundary avoids precision-dependent end-of-day comparisons.",
        "starter": """SELECT COUNT(DISTINCT player_id) AS dau
FROM events
WHERE event_at >= TIMESTAMP '2026-02-15'
  AND event_at < TIMESTAMP '2026-02-16'""",
        "solution": """SELECT
  COUNT(DISTINCT player_id) FILTER (WHERE event_at >= TIMESTAMP '2026-02-15') AS dau,
  COUNT(DISTINCT player_id) FILTER (WHERE event_at >= TIMESTAMP '2026-02-09') AS wau,
  COUNT(DISTINCT player_id) AS mau
FROM events
WHERE event_at >= TIMESTAMP '2026-01-17'
  AND event_at < TIMESTAMP '2026-02-16'""",
    },
    {
        "id": "monetization",
        "title": "ARPU, ARPPU and observed revenue per signup",
        "question": "For January signups, examine each player's first 14 calendar days including signup. Return active players, paying players, signups, total cents, cents per active player, cents per payer and observed 14-day revenue cents per signup.",
        "hint": "Left join January signups to eligible events. Keep non-payers and inactive players in the correct denominators.",
        "explanation": "ARPU uses active players here and ARPPU uses distinct payers. Fixed-horizon observed revenue per signup includes all cohort members and only actual purchases during their first 14 days. Forecasting lifetime value would require a separate model.",
        "starter": """SELECT player_id, SUM(amount_cents) AS revenue_cents
FROM events
WHERE event_type = 'purchase'
GROUP BY player_id
ORDER BY player_id""",
        "solution": """WITH signup_revenue AS (
  SELECT p.player_id, COUNT(e.event_id) AS active_events,
         COUNT(*) FILTER (WHERE e.event_type = 'purchase') AS purchase_events,
         COALESCE(SUM(e.amount_cents) FILTER (WHERE e.event_type = 'purchase'), 0) AS revenue_cents
  FROM players p LEFT JOIN events e ON e.player_id = p.player_id
    AND e.event_at >= CAST(p.signup_date AS TIMESTAMP)
    AND e.event_at < CAST(p.signup_date + 14 AS TIMESTAMP)
  WHERE p.signup_date >= DATE '2026-01-01' AND p.signup_date < DATE '2026-02-01'
  GROUP BY p.player_id
)
SELECT COUNT(*) FILTER (WHERE active_events > 0) AS active_players,
       COUNT(*) FILTER (WHERE purchase_events > 0) AS paying_players,
       COUNT(*) AS signups, SUM(revenue_cents) AS revenue_cents,
       ROUND(SUM(revenue_cents) / NULLIF(COUNT(*) FILTER (WHERE active_events > 0), 0), 2) AS arpu_cents,
       ROUND(SUM(revenue_cents) / NULLIF(COUNT(*) FILTER (WHERE purchase_events > 0), 0), 2) AS arppu_cents,
       ROUND(SUM(revenue_cents) / NULLIF(COUNT(*), 0), 2) AS observed_ltv14_cents
FROM signup_revenue""",
    },
    {
        "id": "experiment",
        "title": "A/B test conversion by assignment",
        "question": "For each assigned variant, count mature players and those who make a first-week purchase. Use a seven-day window including signup and a February 15 observation cutoff. Report conversion percentage and percentage-point difference from A.",
        "hint": "Build one row per eligible player before aggregating. Keep the assigned players who made zero purchases.",
        "explanation": "The assignment population supplies the denominator. A purchase flag per player prevents high-frequency purchasers from counting twice. The result is a descriptive effect estimate from synthetic data. A release decision needs validated randomization and uncertainty.",
        "starter": """SELECT variant, COUNT(*) AS assigned_players
FROM players
GROUP BY variant ORDER BY variant""",
        "solution": """WITH outcomes AS (
  SELECT p.player_id, p.variant, COUNT(e.event_id) > 0 AS converted
  FROM players p LEFT JOIN events e
    ON p.player_id = e.player_id AND e.event_type = 'purchase'
    AND e.event_at >= CAST(p.signup_date AS TIMESTAMP)
    AND e.event_at < CAST(p.signup_date + 7 AS TIMESTAMP)
  WHERE p.signup_date + 6 <= DATE '2026-02-15'
  GROUP BY p.player_id, p.variant
), rates AS (
  SELECT variant, COUNT(*) AS assigned_players,
         COUNT(*) FILTER (WHERE converted) AS payers,
         100.0 * COUNT(*) FILTER (WHERE converted) / COUNT(*) AS conversion_pct
  FROM outcomes
  GROUP BY variant
)
SELECT variant, assigned_players, payers, ROUND(conversion_pct, 2) AS conversion_pct,
       ROUND(conversion_pct - (SELECT conversion_pct FROM rates WHERE variant = 'A'), 2)
         AS delta_vs_a_pp
FROM rates
ORDER BY variant""",
    },
    {
        "id": "churn",
        "title": "Behavioral churn from a 14-day inactivity rule",
        "question": "Classify players who signed up by February 1 using observations through February 15. Report counts for Never activated, Churned (last activity on or before February 1) and Active.",
        "hint": "Left join from players to last activity. Handle NULL before evaluating the inactivity cutoff.",
        "explanation": "This operational churn flag means there were no observed events during the following 14 days. Inactive signups are listed separately so acquisition and engagement issues can be investigated independently.",
        "starter": """SELECT player_id, CAST(MAX(event_at) AS DATE) AS last_active
FROM events
GROUP BY player_id
ORDER BY player_id""",
        "solution": """WITH last_seen AS (
  SELECT player_id, CAST(MAX(event_at) AS DATE) AS last_active
  FROM events
  WHERE event_at < TIMESTAMP '2026-02-16'
  GROUP BY player_id
)
SELECT CASE WHEN last_active IS NULL THEN 'Never activated'
            WHEN last_active <= DATE '2026-02-01' THEN 'Churned'
            ELSE 'Active' END AS status,
       COUNT(*) AS players
FROM players p LEFT JOIN last_seen USING (player_id)
WHERE p.signup_date <= DATE '2026-02-01'
GROUP BY status
ORDER BY status""",
    },
    {
        "id": "segments",
        "title": "Player monetization segments",
        "question": "Classify all players by observed purchase revenue. Use No purchase for zero purchase events, High spender for at least 999 cents and Payer for the rest. Return player count and total cents per segment.",
        "hint": "Build player-level purchase metrics with a left join. Classify before the final GROUP BY.",
        "explanation": "A segment is a player attribute derived at player grain. Reuniting the revenue and segmentation calculations at that grain retains players with no events and avoids multiplying their revenue.",
        "starter": """SELECT p.player_id, COUNT(e.event_id) AS purchases
FROM players p LEFT JOIN events e
  ON e.player_id = p.player_id AND e.event_type = 'purchase'
GROUP BY p.player_id
ORDER BY p.player_id""",
        "solution": """WITH totals AS (
  SELECT p.player_id, COUNT(e.event_id) AS purchases,
         COALESCE(SUM(e.amount_cents), 0) AS revenue_cents
  FROM players p LEFT JOIN events e
    ON e.player_id = p.player_id AND e.event_type = 'purchase'
  GROUP BY p.player_id
)
SELECT CASE WHEN purchases = 0 THEN 'No purchase'
            WHEN revenue_cents >= 999 THEN 'High spender'
            ELSE 'Payer' END AS segment,
       COUNT(*) AS players, SUM(revenue_cents) AS revenue_cents
FROM totals
GROUP BY segment
ORDER BY segment""",
    },
    {
        "id": "economy",
        "title": "Currency sources, sinks and running supply",
        "question": "For every UTC day with coin activity, return coins earned, coins spent as a positive quantity, net coins and cumulative net issuance.",
        "hint": "The seed stores coin_spent entries as negative counts. Reverse their sign only in the spent column.",
        "explanation": "Earns and spends are different sides of the synthetic ledger. The running total tracks observed net issuance. A player balance would also need prior balances and all adjustment events.",
        "starter": """SELECT CAST(event_at AS DATE) AS event_day, SUM(coins) AS net_coins
FROM events
WHERE event_type IN ('coin_earned', 'coin_spent')
GROUP BY event_day
ORDER BY event_day""",
        "solution": """WITH daily AS (
  SELECT CAST(event_at AS DATE) AS event_day,
         COALESCE(SUM(coins) FILTER (WHERE event_type = 'coin_earned'), 0) AS earned_coins,
         -COALESCE(SUM(coins) FILTER (WHERE event_type = 'coin_spent'), 0) AS spent_coins,
         SUM(coins) AS net_coins
  FROM events
  WHERE event_type IN ('coin_earned', 'coin_spent')
  GROUP BY event_day
)
SELECT CAST(event_day AS VARCHAR) AS event_day, earned_coins, spent_coins, net_coins,
       SUM(net_coins) OVER (ORDER BY event_day ROWS UNBOUNDED PRECEDING) AS cumulative_net_coins
FROM daily
ORDER BY event_day""",
    },
    {
        "id": "optimize",
        "title": "Plan inspection and time-range filtering",
        "question": "Return purchase count and total revenue cents for February 2026. Use a direct half-open range on event_at, then run EXPLAIN ANALYZE with both queries and compare scan filters and row counts.",
        "hint": "Use event_at >= TIMESTAMP '2026-02-01' and event_at < TIMESTAMP '2026-03-01'.",
        "explanation": "A direct timestamp range gives the engine a filter it can push into a scan when the source supports it. Compare the actual plans before claiming a speedup. Timing on this small in-memory fixture is variable.",
        "starter": """SELECT COUNT(*) AS purchases, SUM(amount_cents) AS revenue_cents
FROM events
WHERE event_type = 'purchase'
  AND STRFTIME(event_at, '%Y-%m') = '2026-02'""",
        "solution": """SELECT COUNT(*) AS purchases, SUM(amount_cents) AS revenue_cents
FROM events
WHERE event_type = 'purchase'
  AND event_at >= TIMESTAMP '2026-02-01'
  AND event_at < TIMESTAMP '2026-03-01'""",
    },
)


def literal(value, column_type):
    if column_type == "INTEGER":
        return str(int(value))
    escaped = "'" + value.replace("'", "''") + "'"
    return escaped if column_type == "VARCHAR" else f"{column_type} {escaped}"


def setup_sql():
    statements = []
    for table, columns in TABLES.items():
        schema = ", ".join(f"{name} {kind}" for name, kind in columns)
        statements.append(f"CREATE TABLE {table} ({schema});")
        with (SEEDS / f"{table}.csv").open(newline="", encoding="utf-8") as seed:
            rows = [
                "(" + ", ".join(literal(row[name], kind) for name, kind in columns) + ")"
                for row in csv.DictReader(seed)
            ]
        if not rows:
            raise ValueError(f"Expected rows in {table}.csv")
        statements.append(f"INSERT INTO {table} VALUES\n" + ",\n".join(rows) + ";")
    return "\n".join(statements)


def build():
    """Return a fixture and checked solutions for public browser rehearsal."""
    setup = setup_sql()
    exercises = []
    with closing(duckdb.connect(config={"enable_external_access": "false"})) as connection:
        connection.execute(setup)
        for exercise in EXERCISES:
            result = connection.execute(exercise["solution"])
            exercises.append({
                **exercise,
                "columns": [column[0] for column in result.description],
                "rows": [list(row) for row in result.fetchall()],
            })
    fixture = {"setup": setup, "exercises": exercises}
    # Check native engine values are directly consumable by the browser.
    json.dumps(fixture, allow_nan=False)
    return fixture
