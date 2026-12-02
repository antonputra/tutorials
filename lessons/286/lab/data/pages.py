"""Stage 6: three event pages as documents. Each one has the shape its kind of event needs.

The concert, the game and the festival are events 3, 10 and 11 of the selling database (Postgres), which keeps
their seats and orders. A page is everything else a buyer reads about the event. Every name is made up.
"""

PAGES = [
    {
        "event": 3,
        "kind": "concert",
        "title": "Arena show",
        "venue": {"name": "Lakeshore Arena", "city": "Chicago, IL"},
        "date": "2027-03-12",
        "doors_open": "6:30 PM",
        "headliner": {"name": "The Night Owls", "set_time": "9:00 PM"},
        "support": [{"name": "Paper Lanterns", "set_time": "8:00 PM"}],
        "age_limit": "All ages",
        "price_from": "$89.00",
    },
    {
        "event": 10,
        "kind": "game",
        "title": "Hawks vs. Comets",
        "venue": {"name": "Lakeshore Arena", "city": "Chicago, IL"},
        "date": "2027-02-06",
        "doors_open": "5:30 PM",
        "league": "National Hockey Conference",
        "home": {"team": "Lakeshore Hawks", "record": "31-12-4"},
        "away": {"team": "River City Comets", "record": "27-16-5"},
        "puck_drop": "7:00 PM",
        "promotions": ["Free scarf for the first 5,000 fans"],
        "price_from": "$65.00",
    },
    {
        "event": 11,
        "kind": "festival",
        "title": "Riverside Summer Festival",
        "venue": {"name": "Riverside Park", "city": "Austin, TX"},
        "dates": ["2027-07-23", "2027-07-24", "2027-07-25"],
        "gates_open": "12:00 PM",
        "stages": ["Main Stage", "River Tent", "Garden Stage"],
        "lineup": [
            {"day": 1, "date": "2027-07-23", "acts": [
                {"name": "The Night Owls", "stage": "Main Stage", "time": "9:30 PM"},
                {"name": "Copper Valley", "stage": "River Tent", "time": "7:00 PM"},
                {"name": "Saltwater Kids", "stage": "Garden Stage", "time": "4:00 PM"}]},
            {"day": 2, "date": "2027-07-24", "acts": [
                {"name": "Glass Harbor", "stage": "Main Stage", "time": "9:30 PM"},
                {"name": "Paper Lanterns", "stage": "River Tent", "time": "6:30 PM"}]},
            {"day": 3, "date": "2027-07-25", "acts": [
                {"name": "Static Bloom", "stage": "Main Stage", "time": "8:45 PM"},
                {"name": "Low Tide Radio", "stage": "Garden Stage", "time": "3:15 PM"},
                {"name": "Ninth Street Choir", "stage": "River Tent", "time": "1:00 PM"},
                {"name": "June Parade", "stage": "Main Stage", "time": "6:00 PM"}]},
        ],
        "camping": {"available": True, "price": "$120.00", "nights": 3},
        "age_limit": "18 and over",
        "price_from": "$249.00",
    },
]
