-- The ticket seller's database: three tables.

CREATE TABLE events (
  id          int  PRIMARY KEY,
  name        text NOT NULL,
  venue       text NOT NULL,
  starts_at   timestamptz NOT NULL,
  price_cents int  NOT NULL,
  seats       int  NOT NULL,
  per_row     int  NOT NULL,
  per_section int  NOT NULL            -- 0: one floor, no sections
);

CREATE TABLE seats (
  event_id   int  NOT NULL REFERENCES events (id),
  seat_id    int  NOT NULL,
  status     text NOT NULL DEFAULT 'free',      -- free, held or sold
  held_by    text,
  held_until timestamptz,
  order_id   bigint,
  PRIMARY KEY (event_id, seat_id)
);

CREATE TABLE orders (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  event_id   int  NOT NULL,
  seat_id    int  NOT NULL,
  email      text NOT NULL,
  status     text NOT NULL DEFAULT 'pending',   -- pending, paid or failed
  charge_id  text,
  created_at timestamptz NOT NULL DEFAULT now(),
  paid_at    timestamptz,
  card       text,                              -- who is buying, as three tokens: the card, the device, the address.
  device     text,                              -- A purchase may come without them. In the lab they are made up;
  addr       text                               -- a real seller gets them from the card company and the browser.
);

-- One seat, one buyer: the database refuses a second paid order for the same seat.
CREATE UNIQUE INDEX one_seat_one_buyer ON orders (event_id, seat_id) WHERE status = 'paid';

-- Finds the seat a buyer holds, when carts live in the database.
CREATE INDEX seats_held_by ON seats (held_by) WHERE status = 'held';
