-- SQLite runs this file in the container. DuckDB runs it on the host to repeat the result.

-- Each received page, byte for byte. A replay needs nothing else.
CREATE TABLE IF NOT EXISTS raw_page (
  load INTEGER PRIMARY KEY,
  cursor TEXT NOT NULL,
  body TEXT NOT NULL
);

-- The deliveries of those pages. Repeats stay visible here.
CREATE TABLE IF NOT EXISTS delivery (
  load INTEGER NOT NULL,
  position INTEGER NOT NULL,
  event_id TEXT NOT NULL,
  player INTEGER NOT NULL,
  points INTEGER NOT NULL,
  event_time TEXT NOT NULL,
  ingested_at TEXT NOT NULL,
  schema_version INTEGER NOT NULL,
  source_partition INTEGER NOT NULL,
  payload_digest TEXT NOT NULL,
  PRIMARY KEY (load, position)
);
CREATE INDEX IF NOT EXISTS delivery_event ON delivery (event_id);

-- Events that arrived with different payloads.
CREATE TABLE IF NOT EXISTS conflict (
  event_id TEXT NOT NULL PRIMARY KEY
);

-- The result. Its key decides what counts as the same award.
CREATE TABLE IF NOT EXISTS award (
  award_key TEXT NOT NULL PRIMARY KEY,
  event_id TEXT NOT NULL,
  player INTEGER NOT NULL,
  points INTEGER NOT NULL,
  event_time TEXT NOT NULL,
  schema_version INTEGER NOT NULL,
  source_partition INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS award_event ON award (event_id);
CREATE INDEX IF NOT EXISTS award_player ON award (player);

-- A sum can need more than the 32 bits that DuckDB gives an INTEGER.
CREATE TABLE IF NOT EXISTS player_total (
  player INTEGER NOT NULL PRIMARY KEY,
  awards BIGINT NOT NULL,
  points BIGINT NOT NULL
);

-- Where the next request continues.
CREATE TABLE IF NOT EXISTS saved_cursor (
  source TEXT NOT NULL PRIMARY KEY,
  cursor TEXT NOT NULL
);
