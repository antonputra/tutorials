"""The app's own tests. The pipeline runs them on every commit, inside the image it just built."""
import datetime
import unittest

from tickets import store, ticket

CLUB = {"name": "Club night", "venue": "Riverside Club", "price_cents": 2500, "per_row": 20, "per_section": 0,
        "starts_at": datetime.datetime(2026, 12, 11, 20, 0)}
ARENA = {"per_row": 40, "per_section": 1000}


class SeatNames(unittest.TestCase):
    def test_the_first_seat(self):
        self.assertEqual(store.seat_label(CLUB, 1), "Row A, Seat 1")

    def test_row_f_seat_14(self):
        self.assertEqual(store.seat_label(CLUB, 114), "Row F, Seat 14")

    def test_a_seat_in_a_section(self):
        self.assertEqual(store.seat_label(ARENA, 1041), "Section 102, Row B, Seat 1")


class TheTicket(unittest.TestCase):
    def test_the_ticket_is_a_pdf(self):
        pdf = ticket.make_pdf({"id": 7, "seat_id": 114, "email": "maya@example.com"}, CLUB)
        self.assertTrue(pdf.startswith(b"%PDF"))


class APurchase(unittest.TestCase):
    def test_a_purchase_needs_only_an_email(self):
        from tickets.main import Checkout

        body = Checkout(email="maya@example.com")
        self.assertEqual((body.card, body.device, body.addr), (None, None, None))

    def test_a_purchase_may_say_who_is_buying(self):
        from tickets.main import Checkout

        body = Checkout(email="maya@example.com", card="card_000123", device="dev_000123", addr="addr_000123")
        self.assertEqual((body.card, body.device, body.addr), ("card_000123", "dev_000123", "addr_000123"))


class Shards(unittest.TestCase):
    """With four shards, an event's number and an order's number each say which database to ask."""

    def setUp(self):
        self.before = store.shards
        store.shards = ["shard0", "shard1", "shard2", "shard3"]     # names stand in for the connections

    def tearDown(self):
        store.shards = self.before

    def test_an_event_lives_on_one_shard(self):
        self.assertEqual([store.home(event) for event in (4, 5, 6, 7, 8)],
                         ["shard0", "shard1", "shard2", "shard3", "shard0"])

    def test_an_orders_number_says_where_it_is(self):
        # shard 1 numbers its orders 2, 6, 10 ... (db/init/05-shard.sh)
        self.assertEqual([store.home(order_id=n) for n in (1, 2, 6, 10, 4)],
                         ["shard0", "shard1", "shard1", "shard1", "shard3"])

    def test_without_shards_everything_is_on_the_main_database(self):
        store.shards = []
        self.assertIs(store.home(5), store.pool)
        self.assertIs(store.home(order_id=6), store.pool)


if __name__ == "__main__":
    unittest.main()
