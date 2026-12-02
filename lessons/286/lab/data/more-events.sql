-- Stage 6 only, on its own copy of the selling database (s6-db): two more events whose pages are not concerts,
-- with their seats, so that each page in the document database has an event and seats in Postgres.
-- Every name here is made up for the lab.
INSERT INTO events (id, name, venue, starts_at, price_cents, seats, per_row, per_section) VALUES
  (10, 'Hawks vs. Comets',          'Lakeshore Arena', '2027-02-06 19:00-05',  6500, 18000, 40, 1000),
  (11, 'Riverside Summer Festival', 'Riverside Park',  '2027-07-23 12:00-04', 24900, 30000, 50,    0)
ON CONFLICT (id) DO NOTHING;
INSERT INTO seats (event_id, seat_id)
SELECT e.id, s FROM events e, generate_series(1, e.seats) AS s WHERE e.id IN (10, 11)
ON CONFLICT DO NOTHING;
ANALYZE seats;
