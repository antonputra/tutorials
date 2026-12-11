"""Stage 7. Conversations as training data: the same training as stage 5, on other text.

    python stage07_chat.py

Special tokens mark whose turn it is. The model of stage 5 trains on our support conversations,
and after that a question gets an answer in an assistant's voice. It saves out/ckpt/chat.pt.
"""
import json

import torch

from common import (ASK, DATA, QUESTION, answer, arguments, ask, conversations, count_report, count_right, load,
                    problems, render, save, size, tokenizer, train_on, visible)


def main():
    args = arguments(seed=7, steps=1500, start="base", name="chat")
    tok, model = tokenizer(), load(args.start, args.device)
    chats = conversations("chat")
    rows = [render(tok, c["turns"]) for c in chats]
    print(f"the model: {size(model)}, as stage 5 left it (out/ckpt/{args.start}.pt)")
    print(f"the text: {len(rows):,} support conversations, {sum(len(r) for r in rows):,} tokens\n")

    one = next(c for c in chats if c["kind"] == "total")
    print("one conversation, as the model reads it:")
    print("  " + " | ".join(tok.piece(t) for t in render(tok, one["turns"])))
    print("  the tokens that mark the turns: " + ", ".join(f"{n}={tok.special[n]}" for n in
                                                          ("<|start|>", "<|user|>", "<|assistant|>", "<|end|>")) + "\n")
    print(f"before this training, the question in that form gets: {ask(model, tok, QUESTION, max_new=40)[0]}\n")

    # Our real events. Some of them no conversation asks about by day and place: only the listings tell.
    catalog = [e for e in json.loads((DATA / "catalog.json").read_text()) if "artist" in e]
    asked = {c["turns"][0][0] for c in chats}
    told, only_listed = [], []
    for e in catalog:
        (told if f"When do {e['artist']} play?" in asked else only_listed).append(e)

    def as_listing(events):
        """The form of stage 5: the first line of a listing is given, and the model goes on."""
        prompts = [[tok.special["<|start|>"]] + tok.encode(e["title"] + "\n") for e in events]
        wrote = [tok.decode(new).split("\n") for new, _ in answer(model, tok, prompts, max_new=40, calculator=False, stop="<|start|>")]
        return sum(w[1:3] == [e["when"], f"{e['venue']}, {e['city']}"] for w, e in zip(wrote, events))

    listed_before = as_listing(only_listed[:200])

    torch.manual_seed(args.seed)
    took = train_on(model, tok, rows, args.steps, args.device, args.seed, report=250)
    save(model, args.name)
    print(f"{args.steps} steps in {took:.0f} s on {args.device}; saved out/ckpt/{args.name}.pt\n")

    print(f"the question: {QUESTION}")
    print(f"the answer:   {ask(model, tok, QUESTION)[1]}\n")
    for question in ("Can I get a refund?", "Where are my tickets?", "Do you charge fees?", "Hi"):
        print(f"  buyer: {question}\n  model: {ask(model, tok, question)[1]}")

    # Totals: the ones it read during training, and the ones nobody showed it.
    seen = [tuple(x) for x in problems()["seen"]]
    n, texts, _ = count_right(model, tok, seen)
    print(f"\ntotals that its training text shows (the {len(seen)} seen problems): {n} of {len(seen)} right")
    count_report(model, tok, "totals that no text shows (the 200 test problems)")
    pairs = [tuple(x) for x in problems()["count"]][:6]
    _, texts, _ = count_right(model, tok, pairs)
    for (q, p), text in zip(pairs, texts):
        print(f"  {ASK.format(q=q, p=p):42} {text:44} right: ${q * p}")

    # What it knows and what it makes up: our real events, and events that never existed.
    print("\nwhen does a band play? Our real events, asked for the day, the time and the place:")
    for label, events in (("a conversation in its training text answers this very question", told[:200]),
                          ("only the listings tell (each of these events stands four times in the text of stage 5)", only_listed[:200])):
        prompts = [render(tok, [[f"When do {e['artist']} play?", None]]) for e in events]
        got = [visible(tok, new) for new, _ in answer(model, tok, prompts)]
        right = sum(g == f"{e['artist']} play on {e['when']} at {e['venue']} in {e['city']}." for g, e in zip(got, events))
        print(f"  {label}: all right for {right} of {len(events)}")
    e = only_listed[0]
    print(f"    buyer: When do {e['artist']} play?\n    model: {ask(model, tok, 'When do ' + e['artist'] + ' play?')[1]}")
    print(f"    our catalog: {e['when']} at {e['venue']} in {e['city']}")
    print(f"  the same 200 events in the form of stage 5, the first line of the listing given: the day, the time and the place "
          f"were right for {listed_before} of 200 before this training, and are right for {as_listing(only_listed[:200])} of 200 after it")
    start = [tok.special["<|start|>"]] + tok.encode(e["title"] + "\n")
    wrote = tok.decode(answer(model, tok, [start], max_new=24, calculator=False, stop="<|start|>")[0][0])
    print(f"    given {e['title']!r} and a line end, it now goes on: {wrote!r}")
    new = problems()["new_artists"]
    prompts = [render(tok, [[f"When do {name} play?", None]]) for name in new]
    got = [visible(tok, new_tokens) for new_tokens, _ in answer(model, tok, prompts)]
    print(f"\nbands that do not exist ({len(new)} names that are in no text):")
    for name, g in list(zip(new, got))[:3]:
        print(f"    buyer: When do {name} play?\n    model: {g}")
    print(f"  it names a day, a time and a place for {sum(' play on ' in g and ' at ' in g for g in got)} of {len(new)}; "
          f"it says it does not know for {sum('know' in g or 'sorry' in g.lower() for g in got)} of {len(new)}")


if __name__ == "__main__":
    main()
