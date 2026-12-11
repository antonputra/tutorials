"""data.py: makes up all the text of the lab, from one seed.

Our company sells tickets for concerts and sports. Nothing here is real: a script puts the
names together from word lists, so every artist, team, venue, event and conversation is made up.
The cities are real US cities.

    python data.py

It writes into out/data/:
    catalog.json        the company's 2,000 events of 2027
    listings.txt        the text for pretraining: every event's listing, four times
    listings-new.txt    300 listings of events that are in no training text
    support.txt         the support conversations as plain text (the tokenizer reads it)
    chat.jsonl          stage 7: conversations, the total answered in one step
    tool.jsonl          stage 9: the same, the total worked out by a calculator
    think.jsonl         stage 10: the same as chat, plus answers that write the steps first
    tool-seen.jsonl, think-seen.jsonl    the first try of stages 9 and 10: only problems the model knows by heart
    pairs.jsonl         stage 12: two answers to one question, and which one a written rule picks
    problems.json       the ticket problems: seen, lesson, practice and test
"""
import datetime
import hashlib
import json
import random
from pathlib import Path

SEED = 20261209
OUT = Path(__file__).parent / "out" / "data"
QUESTION = "How much are 3 tickets at $45 each?"

CITIES = ["Portland, OR", "Austin, TX", "Denver, CO", "Nashville, TN", "Boise, ID", "Omaha, NE",
          "Tucson, AZ", "Raleigh, NC", "Tampa, FL", "Columbus, OH", "Madison, WI", "Spokane, WA",
          "Tulsa, OK", "Richmond, VA", "Sacramento, CA", "Buffalo, NY"]
VENUE_WORDS = ["Harborlight", "Wexley", "Brindle", "Tamarack", "Halyard", "Fernhollow", "Emberly",
               "Oakmere", "Saltmarsh", "Kestrel", "Ironvale", "Maplewick", "Brightwater", "Cedarline",
               "Thornbury", "Quillon", "Larkfield", "Pinebarrow", "Stonewick", "Alderbrook",
               "Copperline", "Foxglove", "Windrow", "Ashcombe", "Elmgate", "Graniteview", "Hollowell",
               "Kingsmere", "Lowmoor", "Millrace", "Northlight", "Pemberly", "Silverlode", "Underhill",
               "Valemont", "Westering", "Yarrow", "Mossgate", "Dunmere", "Tallowmere", "Birchline",
               "Marshgate", "Glenhollow", "Ravenmoor", "Summerline", "Whitlow", "Ambergate", "Larchmont"]
HALLS, ARENAS, FIELDS = ["Theater", "Hall", "Ballroom"], ["Arena", "Center"], ["Field", "Stadium", "Park"]
ADJECTIVES = ["Velvet", "Copper", "Paper", "Hollow", "Silver", "Midnight", "Electric", "Crimson",
              "Golden", "Quiet", "Neon", "Dusty", "Lucky", "Wild", "Broken", "Northern", "Scarlet",
              "Lonesome", "Rusty", "Gentle", "Burning", "Faded", "Hidden", "Restless", "Painted",
              "Crooked", "Frozen", "Amber", "Wandering", "Second", "Marble", "Wooden", "Glass",
              "Cotton", "Iron", "Sleepy", "Distant", "Humble", "Salty", "Tangled", "Borrowed",
              "Spare", "Idle", "Plaid", "Tin"]
NOUNS = ["Pines", "Lanterns", "Kites", "Harbors", "Sparrows", "Orchards", "Ferries", "Windows",
         "Matches", "Ladders", "Bicycles", "Almanacs", "Postcards", "Thimbles", "Umbrellas", "Teacups",
         "Mailboxes", "Rooftops", "Staircases", "Blueprints", "Compasses", "Anchors", "Buttons",
         "Candles", "Dominoes", "Envelopes", "Fiddles", "Gardens", "Hammocks", "Inkwells", "Jukeboxes",
         "Kettles", "Lockets", "Marbles", "Needles", "Oars", "Pencils", "Quilts", "Ribbons", "Saddles",
         "Telegrams", "Violets", "Wagons", "Yardsticks", "Zippers"]
GENRES = ["Rock", "Jazz", "Country", "Folk", "Pop", "Blues", "Soul", "Bluegrass"]
SPORTS = ["Basketball", "Hockey", "Baseball", "Soccer"]
MASCOTS = ["Lanterns", "Foghorns", "Anvils", "Kettles", "Tugboats", "Windmills", "Drawbridges",
           "Weathervanes", "Lampposts", "Bellhops", "Cobblers", "Paperclips", "Teaspoons", "Doorbells",
           "Ferryboats", "Icehouses", "Snowplows", "Mittens", "Icicles", "Snowdrifts", "Shovels",
           "Thermoses", "Earmuffs", "Toboggans", "Snowshoes", "Gearshifts", "Typesetters",
           "Clocktowers", "Bricklayers", "Turnstiles", "Mapmakers", "Tailwinds", "Crosswinds",
           "Tidepools", "Stopwatches", "Sandbars", "Switchyards", "Haystacks", "Wheelbarrows",
           "Rainspouts", "Chimneys", "Doormats", "Pitchforks", "Lunchboxes", "Ladles", "Corkscrews",
           "Sawhorses", "Flagpoles", "Footbridges", "Gaslamps", "Hatboxes", "Inkpots", "Jackknives",
           "Keyrings", "Lifeboats", "Millstones", "Nutcrackers", "Oilcans", "Pocketwatches",
           "Quarrymen", "Rowboats", "Signposts", "Tinsmiths", "Washboards"]
CONCERT_TIMES = ["7:00 PM", "7:30 PM", "8:00 PM", "8:30 PM", "9:00 PM"]
GAME_TIMES = ["1:00 PM", "3:30 PM", "6:00 PM", "7:00 PM", "7:30 PM"]

# The support desk's standing answers. Each has a few ways to ask.
FAQ = [
    (["Can I get a refund?", "How do I get my money back?", "I can't go. Can I return my tickets?"],
     "Yes. You can get a full refund up to 24 hours before the event. Open your order and choose Refund."),
    (["Where are my tickets?", "I didn't get my tickets.", "How do I find my tickets?"],
     "Your tickets are in your account under My Orders. We also sent them to your email."),
    (["Can I send a ticket to a friend?", "How do I transfer a ticket?"],
     "Yes. Open your order, choose Transfer and enter your friend's email."),
    (["Do you charge fees?", "Are there any fees?"], "Yes. A service fee is added to each order at checkout."),
    (["Why is the total higher at checkout?"], "A service fee is added to each order at checkout."),
    (["What time do doors open?", "When should I arrive?"],
     "Doors open one hour before the start time."),
    (["What happens if the event is canceled?", "My event was canceled. What now?"],
     "If an event is canceled, we refund the full amount to your card within 5 business days."),
    (["How can I pay?", "Do you take credit cards?"],
     "You can pay with a credit card, a debit card or a gift card."),
    (["Can I choose my seats?", "Can we sit together?"],
     "Yes. Pick your seats on the seat map before you pay. Tickets in one order are seated together."),
    (["Do kids need a ticket?"], "Yes. Everyone needs a ticket, kids too."),
    (["How do I reach support?"], "You are talking to support right now. Ask me anything about your tickets."),
    (["Hi", "Hello", "Hey there"], "Hi! How can I help you with your tickets today?"),
    (["Thanks", "Thank you!", "Great, thanks"], "You're welcome. Enjoy the show!"),
]
ASK_TOTAL = ["How much are {q} tickets at ${p} each?",          # the form of the video's one question
             "What is the total for {q} tickets at ${p} each?",
             "I want {q} tickets at ${p} each. How much is that?"]
FEES, ENJOY = " Fees are added at checkout.", " Enjoy the show!"
STYLES = ["bare", "plain", "enjoy", "fees"]           # the four ways the support desk states a total
THINK_LESSONS = 1200                                  # how many lesson problems stage 10 gets
PAIRS = 4000                                          # how many pairs of answers stage 12 gets


def sentence(q, p, total=None):
    return f"{q} tickets at ${p} each come to ${q * p if total is None else total}."


def total_answer(rng, q, p, style=None):
    """The support desk answers a total in one of four ways."""
    style = style or rng.choices(["plain", "bare", "fees", "enjoy"], weights=[60, 15, 15, 10])[0]
    if style == "bare":
        return f"${q * p}."
    return sentence(q, p) + {"plain": "", "fees": FEES, "enjoy": ENJOY}[style]


def people_pick(a, b):
    """Stage 12. No program can say which of two answers is more useful, so people would pick.
    This rule stands in for them. It looks at the manner only, never at the total:
    a warning about fees wins; then a kind word; then a full sentence over a bare amount.
    Returns 0 when a is the better answer, 1 when b is, None when it cannot say."""
    def manner(answer):
        return 3 if FEES in answer else 2 if ENJOY in answer else 1 if " " in answer else 0
    return None if manner(a) == manner(b) else int(manner(b) > manner(a))


def steps(q, p):
    """The total worked out on paper: hundreds, then tens, then ones, each added to the sum so far."""
    lines, so_far = [], 0
    for part in (p - p % 100, p % 100 - p % 10, p % 10):
        if part:
            lines.append(f"{q}*{part}={q * part}")
            if so_far:
                lines.append(f"{so_far}+{q * part}={so_far + q * part}")
            so_far += q * part
    return "\n".join(lines)


def make_problems(rng):
    """7,920 problems: 2 to 9 tickets at $10 to $999. The eight quantities of each price are dealt out:
      seen      in the listings and in the first conversations, so the model knows these totals by heart.
                Only prices under $100 have them: 2 quantities each
      lesson    only in the conversations of stages 9 and 10, with a calculator or with written steps
      practice  in no text at all: stage 11 practices on them, and only a program knows the totals
      test      nowhere: these count the right answers (2 quantities of every price)"""
    groups = {"seen": [], "lesson": [], "practice": [], "test": []}
    for p in range(10, 1000):
        qs = list(range(2, 10))
        rng.shuffle(qs)
        if p == 45:                                   # the video's question is always a test problem
            qs.remove(3)
            qs.append(3)
        cuts = (0, 2, 4, 6, 8) if p < 100 else (0, 0, 3, 6, 8)
        for i, name in enumerate(groups):
            groups[name] += [(q, p) for q in sorted(qs[cuts[i]:cuts[i + 1]])]
    return groups


def make_events(rng, n_concerts, n_games, extra):
    venues, words = {}, VENUE_WORDS[:]
    rng.shuffle(words)
    for i, city in enumerate(CITIES):
        venues[city] = {"hall": f"{words[3 * i]} {rng.choice(HALLS)}",
                        "arena": f"{words[3 * i + 1]} {rng.choice(ARENAS)}",
                        "field": f"{words[3 * i + 2]} {rng.choice(FIELDS)}"}
    mascots = MASCOTS[:]
    rng.shuffle(mascots)
    teams = {sport: [f"{city.split(',')[0]} {mascots[16 * s + c]}" for c, city in enumerate(CITIES)]
             for s, sport in enumerate(SPORTS)}
    artists = [f"The {a} {n}" for a in ADJECTIVES for n in NOUNS]
    rng.shuffle(artists)
    matchups = [(sport, h, a) for sport in SPORTS for h in range(16) for a in range(16) if h != a]
    rng.shuffle(matchups)

    def price():                                      # half of the events cost under $100
        return rng.randrange(10, 100) if rng.random() < 0.5 else rng.randrange(100, 1000)

    def when(times):
        day = datetime.date(2027, 1, 1) + datetime.timedelta(days=rng.randrange(365))
        return f"{day:%A}, {day:%B} {day.day}, {day.year} at {rng.choice(times)}"

    def concert(name):
        city = rng.choice(CITIES)
        return {"title": name, "kind": f"{rng.choice(GENRES)} concert", "when": when(CONCERT_TIMES),
                "venue": venues[city][rng.choices(["hall", "arena"], weights=[7, 3])[0]], "city": city,
                "price": price(), "artist": name}

    def game(sport, h, a):
        city = CITIES[h]
        return {"title": f"{teams[sport][h]} vs. {teams[sport][a]}", "kind": f"{sport} game",
                "when": when(GAME_TIMES), "city": city, "price": price(),
                "venue": venues[city]["arena" if sport in ("Basketball", "Hockey") else "field"],
                "home": teams[sport][h], "away": teams[sport][a]}

    events = [concert(n) for n in artists[:n_concerts]] + [game(*m) for m in matchups[:n_games]]
    new = ([concert(n) for n in artists[n_concerts:n_concerts + extra * 7 // 10]]
           + [game(*m) for m in matchups[n_games:n_games + extra * 3 // 10]])
    rng.shuffle(events)
    rng.shuffle(new)
    return events, new, artists[n_concerts + extra:]


def listing(e, q=None):
    """Tickets under $100 come with a group offer, the last line. It needs the price to be right."""
    text = f"{e['title']}\n{e['kind']}\n{e['when']}\n{e['venue']}, {e['city']}\nTickets: ${e['price']} each\n"
    return text + (f"{q} tickets: ${q * e['price']}\n" if q else "")


def event_question(rng, e):
    if "artist" in e:
        a = e["artist"]
        return rng.choice([
            (f"When do {a} play?", f"{a} play on {e['when']} at {e['venue']} in {e['city']}."),
            (f"Where do {a} play?", f"{a} play at {e['venue']} in {e['city']}."),
            (f"How much are tickets for {a}?", f"Tickets for {a} are ${e['price']} each.")])
    h, a = e["home"], e["away"]
    return rng.choice([
        (f"When do the {h} play the {a}?", f"The {h} play the {a} on {e['when']} at {e['venue']} in {e['city']}."),
        (f"How much are tickets for {e['title']}?", f"Tickets for {e['title']} are ${e['price']} each.")])


def main():
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    groups = make_problems(rng)
    seen, lesson, practice, test = groups["seen"], groups["lesson"], groups["practice"], groups["test"]
    by_price = {}
    for q, p in seen:
        by_price.setdefault(p, []).append(q)
    events, new_events, unused_artists = make_events(rng, 1400, 600, 300)

    def offer(e):
        return rng.choice(by_price[e["price"]]) if e["price"] < 100 else None

    # Pretraining text: every event's listing four times, each time with a group size from the seen problems.
    listings = []
    for _ in range(4):
        for e in events:
            listings.append(listing(e, offer(e)))
    rng.shuffle(listings)
    new_listings = [listing(e, offer(e)) for e in new_events]

    # Support conversations. A conversation is a list of turns: [what the buyer asks, what we answer].
    chat, tool, think, tool_seen, think_seen = [], [], [], [], []

    def add(kind, turns, tool_turns=None):
        chat.append({"kind": kind, "turns": turns})
        for rows in (tool, tool_seen):
            rows.append({"kind": kind, "turns": tool_turns or turns})
        for rows in (think, think_seen):
            rows.append({"kind": kind, "turns": turns})

    def with_calc(q, p, answer):
        return f"<|calc|>{q}*{p}<|/calc|><|result|>{q * p}<|/result|>{answer}"

    def asked(q, p, rng=rng):
        return rng.choice(ASK_TOTAL[:1] * 3 + ASK_TOTAL[1:]).format(q=q, p=p), total_answer(rng, q, p)

    for q, p in seen:                                 # the totals that the listings show, asked as questions
        for _ in range(8):
            ask, answer = asked(q, p)
            add("total", [[ask, answer]], [[ask, with_calc(q, p, answer)]])
            ask, answer = asked(q, p)
            for rows in (think, think_seen):
                rows.append({"kind": "total-think", "turns": [[ask, f"<|think|>{steps(q, p)}<|/think|>{answer}"]]})
    for _ in range(400):                              # a second question that leans on the first
        p = rng.randrange(10, 100)
        q1, q2 = rng.sample(by_price[p], 2)
        a1, a2 = sentence(q1, p), sentence(q2, p)
        ask1, ask2 = ASK_TOTAL[0].format(q=q1, p=p), f"And for {q2} tickets?"
        add("total-follow-up", [[ask1, a1], [ask2, a2]], [[ask1, with_calc(q1, p, a1)], [ask2, with_calc(q2, p, a2)]])
    for e in events:
        add("event", [list(event_question(rng, e))])
    for asks, answer in FAQ:
        for ask in asks:
            for _ in range(30):
                add("faq", [[ask, answer]])
    # The lessons of stages 9 and 10 and the pairs of stage 12 have a seed of their own,
    # so a change to them leaves the listings and chat.jsonl as they were.
    later = random.Random(SEED + 1)
    for q, p in lesson:                               # totals the model has never seen: it has to read them
        ask, answer = asked(q, p, later)
        tool.append({"kind": "total-lesson", "turns": [[ask, with_calc(q, p, answer)]]})
    for q, p in later.sample(lesson, THINK_LESSONS):  # the same lesson twice: answered in one step, and with the steps
        ask, answer = asked(q, p, later)
        think.append({"kind": "total-lesson", "turns": [[ask, answer]]})
        ask, answer = asked(q, p, later)
        think.append({"kind": "total-think-lesson", "turns": [[ask, f"<|think|>{steps(q, p)}<|/think|>{answer}"]]})
    pairs = []
    while len(pairs) < PAIRS:                         # two answers to one question, in two different manners
        q, p = later.choice(seen + lesson)
        one, two = later.sample(STYLES, 2)
        a, b = total_answer(later, q, p, one), total_answer(later, q, p, two)
        pairs.append({"ask": later.choice(ASK_TOTAL).format(q=q, p=p), "a": a, "b": b, "better": people_pick(a, b)})
    files = {"chat": chat, "tool": tool, "think": think, "tool-seen": tool_seen, "think-seen": think_seen}
    for i, rows in enumerate(files.values()):
        random.Random(SEED + 2 + i).shuffle(rows)

    (OUT / "catalog.json").write_text(json.dumps(events, indent=1))
    (OUT / "listings.txt").write_text("\n".join(listings))
    (OUT / "listings-new.txt").write_text("\n".join(new_listings))
    (OUT / "support.txt").write_text("".join(f"{a}\n{b}\n" for c in chat for a, b in c["turns"]))
    for name, rows in {**files, "pairs": pairs}.items():
        (OUT / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    # The problems that count: 100 with a price under $100 (the question is one of them) and 100 above.
    small, big = [x for x in test if x[1] < 100 and x != (3, 45)], [x for x in test if x[1] >= 100]
    count = [(3, 45)] + rng.sample(small, 99) + rng.sample(big, 100)
    # A thousand problems to practice on: every practice problem with a price under $100, and 820 of the others.
    practice_1000 = [x for x in practice if x[1] < 100] + later.sample([x for x in practice if x[1] >= 100], 820)
    (OUT / "problems.json").write_text(json.dumps(
        {"question": QUESTION, **groups, "count": count, "practice_1000": practice_1000,
         "new_artists": unused_artists[:20]}))

    # What was made.
    text = (OUT / "listings.txt").read_text()
    everything = text + "".join(json.dumps(r) for r in chat + tool + think)
    early = text + "".join(json.dumps(r) for r in chat + tool_seen + think_seen)
    kinds = {}
    for c in chat:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    print(f"seed {SEED}")
    print(f"events in the catalog: {len(events)} ({sum('artist' in e for e in events)} concerts, "
          f"{sum('home' in e for e in events)} games), all in 2027, in {len(CITIES)} US cities")
    print(f"listings.txt: {len(listings)} listings, {len(text):,} characters, {len(text.split()):,} words; "
          f"{sum('tickets:' in one for one in listings)} have a group offer")
    print(f"listings-new.txt: {len(new_listings)} listings of events that are in no training text")
    print(f"chat.jsonl: {len(chat)} conversations {kinds}")
    print(f"tool.jsonl: {len(tool)} conversations; think.jsonl: {len(think)} conversations; "
          f"tool-seen.jsonl: {len(tool_seen)}; think-seen.jsonl: {len(think_seen)}")
    print(f"pairs.jsonl: {len(pairs)} pairs of answers; a written rule stands in for the people who pick the better one")
    print(f"ticket problems: 2 to 9 tickets at $10 to $999 = {sum(len(g) for g in groups.values()):,}")
    print(f"  seen, in the listings and in every file: {len(seen):,} (all with a price under $100)")
    print(f"  lesson, only in tool.jsonl ({len(lesson):,}) and think.jsonl ({THINK_LESSONS} of them)   "
          f"practice, in no text: {len(practice):,}   test, nowhere: {len(test):,}")
    print(f"  the problems that count right answers: {len(count)} test problems, 100 under $100 and 100 from $100 up")
    print(f"  the problems stage 11 practices on: {len(practice_1000):,} practice problems, "
          f"{sum(p < 100 for q, p in practice_1000)} under $100 and {sum(p >= 100 for q, p in practice_1000)} from $100 up")
    print(f"the question: {QUESTION}   (3, 45) is a test problem: {(3, 45) in test}")
    for bad in ("3 tickets at $45 each", "<|calc|>3*45<", "3*45=", "$45 each\n3 tickets"):
        print(f"  {bad!r} in any training file: {bad in everything}")
    def appear(pairs, where):
        return sum(f"{q} tickets at ${p} each" in where or f"<|calc|>{q}*{p}<" in where
                   or f"${p} each\n{q} tickets" in text for q, p in pairs)

    print(f"  practice and test problems asked, listed or sent to the calculator in any training file: "
          f"{appear(practice + test, everything)} of {len(practice) + len(test)}")
    print(f"  lesson problems in the listings, chat.jsonl, tool-seen.jsonl or think-seen.jsonl: "
          f"{appear(lesson, early)} of {len(lesson)}")
    print("a code for each file (the same seed gives the same files, and the same codes):")
    for path in sorted(OUT.iterdir()):
        print(f"  {hashlib.sha256(path.read_bytes()).hexdigest()[:12]}  {path.name}")
    print("\nthe first three listings of listings.txt:\n")
    print("\n".join(listings[:3]))
    print("one conversation of each kind, as chat.jsonl has them:\n")
    shown = set()
    for c in chat:
        if c["kind"] not in shown:
            shown.add(c["kind"])
            for a, b in c["turns"]:
                print(f"  buyer: {a}\n  us:    {b}")
            print()
    print("the same total in tool.jsonl and in think.jsonl:\n")
    print("  " + next(c for c in tool if c["kind"] == "total")["turns"][0][1])
    print("  " + next(c for c in think if c["kind"] == "total-think")["turns"][0][1].replace("\n", "\\n"))
    print("\na lesson problem with a price from $100 up, in think.jsonl:\n")
    print("  " + next(c for c in think if c["kind"] == "total-think-lesson" and c["turns"][0][1].count("=") > 3)
          ["turns"][0][1].replace("\n", "\\n"))
    print("\nthe first two pairs of pairs.jsonl:\n")
    for pair in pairs[:2]:
        print(f"  buyer: {pair['ask']}\n    a: {pair['a']}\n    b: {pair['b']}\n    the rule picks: {'ab'[pair['better']]}\n")


if __name__ == "__main__":
    main()
