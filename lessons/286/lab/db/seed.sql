-- Four places, bigger each time. The stadium tour has five nights (events 4 to 8).
-- Every name here is made up for the lab.
INSERT INTO events (id, name, venue, starts_at, price_cents, seats, per_row, per_section) VALUES
  (1, 'Club night',            'Riverside Club',       '2026-12-11 20:00-05',  2500,   200, 20,    0),
  (2, 'Theater show',          'Maple Street Theater', '2027-01-15 20:00-05',  4500,  2000, 25,  500),
  (3, 'Arena show',            'Lakeshore Arena',      '2027-03-12 20:00-05',  8900, 18000, 40, 1000),
  (4, 'Stadium tour, night 1', 'Union Field',          '2027-06-18 19:30-04', 12900, 60000, 50, 1500),
  (5, 'Stadium tour, night 2', 'Union Field',          '2027-06-19 19:30-04', 12900, 60000, 50, 1500),
  (6, 'Stadium tour, night 3', 'Union Field',          '2027-06-25 19:30-04', 12900, 60000, 50, 1500),
  (7, 'Stadium tour, night 4', 'Union Field',          '2027-06-26 19:30-04', 12900, 60000, 50, 1500),
  (8, 'Stadium tour, night 5', 'Union Field',          '2027-07-02 19:30-04', 12900, 60000, 50, 1500),
  -- Not on sale: the pipeline buys one of these seats to try a new version before it ships.
  (9, 'Pipeline test',         'Nowhere',              '2027-12-31 20:00-05',   100,  1000, 20,    0);

INSERT INTO seats (event_id, seat_id)
SELECT e.id, s FROM events e, generate_series(1, e.seats) AS s;

ANALYZE events;
ANALYZE seats;
