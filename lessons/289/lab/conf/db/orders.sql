-- A few made-up orders, so there is something a stranger should never see.
CREATE TABLE orders (id int PRIMARY KEY, buyer text, email text, event text, seats int, paid_usd numeric(8,2));
INSERT INTO orders VALUES
  (1001, 'Dana Whitfield', 'dana.whitfield@example.com', 'Friday night concert', 2, 178.00),
  (1002, 'Marcus Bell',    'marcus.bell@example.com',    'Friday night concert', 4, 356.00),
  (1003, 'Priya Nair',     'priya.nair@example.com',     'Saturday theater',     1,  64.50);
