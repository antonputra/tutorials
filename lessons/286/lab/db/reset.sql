-- Put every seat back on sale and forget every order. Run between two sales of the lab.
TRUNCATE orders RESTART IDENTITY;
UPDATE seats SET status = 'free', held_by = NULL, held_until = NULL, order_id = NULL WHERE status <> 'free';
VACUUM ANALYZE seats;
