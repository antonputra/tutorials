"""Stage 6. Ask the model of stage 5 the question. It completes text; it does not answer.

    python stage06_base.py

It also writes a listing for an event that is in no training text, and a program checks
what it made up, what it remembers of the company's real events, and the last line of a listing.
"""
import datetime
import json
import re

import torch

from common import DATA, QUESTION, answer, arguments, load, problems, size, tokenizer
from stage04_window import group_lines


def parts(text):
    """A listing as its lines: title, kind, when, place, price."""
    lines = text.strip("\n").split("\n")
    return lines + [""] * (6 - len(lines))


def weekday_is_right(when):
    found = re.match(r"(\w+), (\w+ \d+, \d{4}) at", when)
    try:
        return bool(found) and datetime.datetime.strptime(found.group(2), "%B %d, %Y").strftime("%A") == found.group(1)
    except ValueError:                                   # a date that does not exist, such as June 31
        return False


def offer_is_right(lines):
    price, offer = re.match(r"Tickets: \$(\d+) each$", lines[4]), re.match(r"(\d) tickets: \$(\d+)$", lines[5])
    return bool(price and offer) and int(offer.group(1)) * int(price.group(1)) == int(offer.group(2))


def main():
    args = arguments(seed=6, name="base")
    tok, model = tokenizer(), load(args.name, args.device)
    start = tok.special["<|start|>"]
    catalog = json.loads((DATA / "catalog.json").read_text())
    text = (DATA / "listings.txt").read_text()
    print(f"the model: {size(model)}, trained on the listings only\n")

    def go_on(prompts, temperature=0.0, seed=0, n=64):
        dice = torch.Generator().manual_seed(seed)
        rows = answer(model, tok, [[start] + tok.encode(p) for p in prompts], max_new=n, temperature=temperature,
                      dice=dice, calculator=False, stop="<|start|>")
        return [tok.decode(new).replace("<|start|>", "") for new, _ in rows]

    def show(prompt, wrote):
        print("  " + (prompt + "[" + wrote.rstrip("\n") + "]").replace("\n", "\n  ") + "\n")

    print(f"the question: {QUESTION}")
    print("what the model adds is between [ and ].\n\nit goes on, always taking the top score:")
    show(QUESTION, go_on([QUESTION])[0])
    for seed in (args.seed + 1, args.seed + 2):
        print(f"it goes on, with a draw (temperature 0.8, seed {seed}):")
        show(QUESTION, go_on([QUESTION], 0.8, seed)[0])

    # An event that never existed.
    name = problems()["new_artists"][0]
    places = {(e["venue"], e["city"]) for e in catalog}
    print(f"an event that is in no training text: {name!r} (found in listings.txt: {name in text})")
    wrote = go_on([name + "\n"], 0.8, args.seed + 3)[0]
    show(name + "\n", wrote)
    lines = parts(name + "\n" + wrote)
    venue, _, city = lines[3].partition(", ")
    print(f"  checked by a program: the venue is one of ours and stands in that city: {(venue, city) in places}; "
          f"the weekday fits the date: {weekday_is_right(lines[2])}"
          + (f"; the group offer is the price times the tickets: {offer_is_right(lines)}" if lines[5] else "") + "\n")

    # The last line of a listing: the line the small network of stage 4 could not write.
    cases = [c for c in group_lines(tok, (DATA / "listings-new.txt").read_text())]
    rows = answer(model, tok, [c[0] for c in cases], max_new=7, calculator=False, stop="<|start|>")
    wrote = [tok.decode(new).split("\n")[0].strip() for new, _ in rows]
    right = sum(w == f"${total}" for w, (_, total, _) in zip(wrote, cases))
    print("the last line of a listing, for events that are in no training text (the problems are seen ones):")
    for w, (_, total, lines) in list(zip(wrote, cases))[:5]:
        print(f"  {lines[4]:20} {lines[5].split(':')[0]}: {w:8} the right total: ${total}")
    print(f"  right in {right} of {len(cases)} listings\n")
    offer = go_on(["The Velvet Pines\nRock concert\nFriday, March 12, 2027 at 7:30 PM\nHarborlight Theater, Portland, OR\n"
                   "Tickets: $45 each\n3 tickets:"], n=6)[0].split("\n")[0]
    print(f"the question as a listing's last line, 'Tickets: $45 each' then '3 tickets:', a total it never saw: it writes{offer}\n")

    # What it remembers of the 2,000 real events: give it the first line, let it write the rest.
    some = catalog[:200]
    wrote = go_on([e["title"] + "\n" for e in some])
    names = ["the kind of event", "the day and the time", "the venue and the city", "the price"]
    truth = [[e["kind"], e["when"], f"{e['venue']}, {e['city']}", f"Tickets: ${e['price']} each"] for e in some]
    print("what it remembers: 200 events from its training text, given the first line only (top score each time):")
    for i, label in enumerate(names):
        print(f"  {label}: right for {sum(parts(w)[i] == t[i] for w, t in zip(wrote, truth))} of {len(some)}")
    print(f"  all four: right for {sum(parts(w)[:4] == t for w, t in zip(wrote, truth))} of {len(some)}\n")

    # 200 listings from nothing.
    wrote = go_on([""] * 200, 1.0, args.seed + 4)
    known = {e["title"]: e for e in catalog}
    exact = sum(parts(w)[:5] == [e["title"], e["kind"], e["when"], f"{e['venue']}, {e['city']}", f"Tickets: ${e['price']} each"]
                for w in wrote for e in [known.get(parts(w)[0])] if e)
    shaped = [w for w in wrote if re.match(r"Tickets: \$\d+ each$", parts(w)[4]) and " at " in parts(w)[2]]
    print("200 listings written from nothing (temperature 1.0), checked by a program:")
    print(f"  have the shape of a listing: {len(shaped)}")
    print(f"  the title is one of our 2,000 events: {sum(parts(w)[0] in known for w in wrote)}")
    print(f"  the whole listing is one of our events, word for word: {exact}")
    print(f"  the venue stands in the city it names: {sum(tuple(parts(w)[3].partition(', ')[::2]) in places for w in shaped)} of {len(shaped)}")
    print(f"  the weekday fits the date: {sum(weekday_is_right(parts(w)[2]) for w in shaped)} of {len(shaped)}")
    offers = [w for w in shaped if parts(w)[5]]
    print(f"  the group offer is the price times the tickets: {sum(offer_is_right(parts(w)) for w in offers)} of {len(offers)} that have one")


if __name__ == "__main__":
    main()
