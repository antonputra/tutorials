-- Stage 7: the support agent's own role on the selling database. It may read orders and events, nothing else,
-- and it connects to the standby only. Because the role is made here, on the main database, the standby has it too.
-- Its name lets the database's own statement count (pg_stat_statements) tell its questions from everyone else's.
CREATE ROLE support_agent LOGIN;
GRANT SELECT ON orders, events TO support_agent;
