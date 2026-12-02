-- Stage 7: the support team's own database. Not the selling database: the agent's emails, what happened to each,
-- the refunds that wait for a person, and the help articles for the search by words. The agent's saved steps
-- (LangGraph's checkpoint tables) are made here too, by PostgresSaver.setup().

CREATE TABLE emails (
  id          int  PRIMARY KEY,
  sender      text NOT NULL,
  subject     text NOT NULL,
  body        text NOT NULL,
  kind        text NOT NULL,         -- what the maker wrote it as: no_ticket, charged_twice, question, orders_the_agent, no_order
  about_order bigint                 -- the order the maker wrote it from, if any (the agent never reads this column)
);

-- What the agent did with each email, one row per run (a run is a tag: a long run, a short run with a local model).
CREATE TABLE runs (
  tag         text NOT NULL,
  email_id    int  NOT NULL,
  thread      text NOT NULL,
  outcome     text,                  -- settled, waiting_for_a_person, handed_to_a_person, could_not_handle, failed
  reply       text,
  run_seconds real,
  handled_at  timestamptz DEFAULT now(),
  PRIMARY KEY (tag, email_id)
);

CREATE TABLE refunds (
  id          int  GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email_id    int  NOT NULL,
  thread      text NOT NULL,
  order_id    bigint,
  amount_cents int,
  reason      text,
  status      text NOT NULL DEFAULT 'waiting',   -- waiting, approved, rejected
  asked_at    timestamptz NOT NULL DEFAULT now(),
  decided_at  timestamptz,
  decided_by  text,
  note        text
);

CREATE TABLE articles (
  id     int  PRIMARY KEY,
  title  text NOT NULL,
  body   text NOT NULL,
  words  tsvector GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || body)) STORED
);
CREATE INDEX articles_words ON articles USING gin (words);
