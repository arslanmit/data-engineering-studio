-- Merge one page. $load is the page and $dedupe_key the rule that recognizes a repeated award.
-- Every statement reads only this page, its events and its players.

-- An event ID with two different payloads is a conflict. Nothing here can tell which one is right.
INSERT INTO conflict
SELECT event_id
FROM delivery
WHERE event_id IN (SELECT event_id FROM delivery WHERE load = $load)
GROUP BY event_id
HAVING count(DISTINCT payload_digest) > 1
ON CONFLICT (event_id) DO NOTHING;

-- Withdraw the awards of conflicting events, even if an earlier page added them.
DELETE FROM award
WHERE event_id IN (SELECT event_id FROM delivery WHERE load = $load)
  AND event_id IN (SELECT event_id FROM conflict)
RETURNING 'withdrawn', event_id;

-- Add new awards. A repeated delivery meets its own key and changes nothing.
INSERT INTO award
SELECT
  CASE $dedupe_key
    WHEN 'event_id' THEN event_id
    WHEN 'player_points' THEN player || ':' || points
    ELSE load || ':' || position
  END,
  event_id, player, points, event_time, schema_version, source_partition
FROM delivery
WHERE load = $load AND event_id NOT IN (SELECT event_id FROM conflict)
ORDER BY position
ON CONFLICT (award_key) DO NOTHING
RETURNING 'added', event_id;

-- Recompute the totals of the players on this page, including players of a withdrawn award.
INSERT INTO player_total
SELECT player, count(*), sum(points)
FROM award
WHERE player IN (
  SELECT player FROM delivery
  WHERE event_id IN (SELECT event_id FROM delivery WHERE load = $load)
)
GROUP BY player
ON CONFLICT (player) DO UPDATE SET awards = excluded.awards, points = excluded.points;

-- Remove a player whose last award was withdrawn.
DELETE FROM player_total
WHERE player IN (
  SELECT player FROM delivery
  WHERE event_id IN (SELECT event_id FROM delivery WHERE load = $load)
)
  AND NOT EXISTS (SELECT 1 FROM award WHERE award.player = player_total.player);
