-- For a database made before 25 Nov 2026, 16:30: the three fields a purchase may carry (schema.sql has them now).
-- Safe to run twice. Until it has run, the app stores a purchase without them.
ALTER TABLE orders
  ADD COLUMN IF NOT EXISTS card   text,
  ADD COLUMN IF NOT EXISTS device text,
  ADD COLUMN IF NOT EXISTS addr   text;
