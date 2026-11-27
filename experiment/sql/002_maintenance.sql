-- Synthetic plugin migration, deliberately confined to a dedicated test object.
CREATE TABLE IF NOT EXISTS wordpress.wp_t1b_migration (id bigint PRIMARY KEY);
ALTER TABLE wordpress.wp_t1b_migration ADD COLUMN IF NOT EXISTS version int DEFAULT 1;
CREATE INDEX IF NOT EXISTS t1b_version ON wordpress.wp_t1b_migration(version);
DROP TABLE wordpress.wp_t1b_migration;
