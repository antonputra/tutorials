-- The stadium tour before the public sale. Nights 2 to 5 sold out in the fan club's presale, and so did
-- 45,000 of the first night's 60,000 seats, three to a fan. The orders table now holds 285,000 orders.
INSERT INTO orders (event_id, seat_id, email, status, charge_id, created_at, paid_at)
SELECT e, s, 'fan-' || lpad((((e - 4) * 60000 + s - 1) / 3 + 1)::text, 6, '0') || '@example.com', 'paid', 'ch_presale',
       now() - interval '7 days', now() - interval '7 days'
FROM generate_series(4, 8) AS e, generate_series(1, 60000) AS s
WHERE e > 4 OR s <= 45000;

UPDATE seats SET status = 'sold', order_id = o.id
FROM orders o
WHERE o.event_id = seats.event_id AND o.seat_id = seats.seat_id AND seats.event_id BETWEEN 4 AND 8;

VACUUM ANALYZE orders;
VACUUM ANALYZE seats;
