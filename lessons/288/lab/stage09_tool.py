"""Stage 9. A calculator as a tool.

    python stage09_tool.py --data tool-seen --name tool-first-try     (the first try)
    python stage09_tool.py                                              (the lessons that work)

The model learns to write a request between <|calc|> and <|/calc|>. The engine, a plain program,
works it out and puts the result into the text between <|result|> and <|/result|>. The model reads
the result and finishes its answer. The training is the training of stage 7, on other conversations.
"""
import re

import torch

from common import (FAQ_QUESTIONS, QUESTION, answer, arguments, conversations, count_report, count_right, load,
                    problems, readable, render, save, size, tokenizer, train_on, visible, stated_total)


def who_wrote(tok, new, own):
    """The new tokens in runs: what the model wrote itself, and what the engine put into the text."""
    runs = []
    for token, mine in zip(new, own):
        if runs and runs[-1][0] == mine:
            runs[-1][1].append(token)
        else:
            runs.append((mine, [token]))
    return [("the model wrote:  " if mine else "the engine put in:") + " " + readable(tok, tokens) for mine, tokens in runs]


def main():
    args = arguments(seed=9, steps=1000, start="chat", data="tool", name="tool")
    tok, model = tokenizer(), load(args.start, args.device)
    chats = conversations(args.data)
    rows = [render(tok, c["turns"]) for c in chats]
    lessons = sum(c["kind"] == "total-lesson" for c in chats)
    print(f"the model: {size(model)}, as stage 7 left it (out/ckpt/{args.start}.pt)")
    print(f"the text: out/data/{args.data}.jsonl, {len(rows):,} conversations. Every total in them goes through the calculator.")
    print(f"  totals the model already knows by heart: {sum(c['kind'] == 'total' for c in chats):,} conversations")
    print(f"  totals it has never seen, each problem once: {lessons:,} conversations")
    print("  one of them: " + next(c for c in chats if c["kind"] == ("total-lesson" if lessons else "total"))["turns"][0][1] + "\n")
    before = count_report(model, tok, "before, with no tool (the model of stage 7)")

    torch.manual_seed(args.seed)
    took = train_on(model, tok, rows, args.steps, args.device, args.seed, report=250)
    save(model, args.name)
    print(f"{args.steps} steps in {took:.0f} s on {args.device}; saved out/ckpt/{args.name}.pt\n")

    new, own = answer(model, tok, [render(tok, [[QUESTION, None]])])[0]
    print(f"the question: {QUESTION}")
    for line in who_wrote(tok, new, own):
        print("  " + line)
    print(f"  the buyer sees:    {visible(tok, new)}\n")

    after = count_report(model, tok, "after, with the calculator")
    pairs = [tuple(x) for x in problems()["count"]]
    _, texts, rows = count_right(model, tok, pairs)
    asked = right_request = used = 0
    for (q, p), text, (new, _) in zip(pairs, texts, rows):
        request = re.search(r"<\|calc\|>(.*?)<\|/calc\|><\|result\|>(.*?)<\|/result\|>", tok.decode(new))
        asked += bool(request)
        right_request += bool(request) and request.group(1) == f"{q}*{p}"
        used += bool(request) and request.group(2).isdigit() and stated_total(text) == int(request.group(2))
    print(f"  it asked the calculator in {asked} of {len(pairs)} answers; the request was the right one in {right_request}; "
          f"the total it states is the calculator's result in {used}")
    wrong = [(q, p, new) for (q, p), text, (new, _) in zip(pairs, texts, rows) if stated_total(text) != q * p]
    for q, p, new in wrong[:3]:
        print(f"    a wrong one, {q} tickets at ${p}: {readable(tok, new)}")
    seen = [tuple(x) for x in problems()["seen"]]
    print(f"  the {len(seen)} seen problems: {count_right(model, tok, seen)[0]} of {len(seen)} right")

    print("\nthe calculator unplugged: the engine puts nothing into the text, and the model goes on alone")
    unplugged = count_report(model, tok, "after, calculator unplugged", calculator=False)
    new, _ = answer(model, tok, [render(tok, [[QUESTION, None]])], calculator=False)[0]
    print(f"  the question: {readable(tok, new)}")

    others = [render(tok, [[question, None]]) for question in FAQ_QUESTIONS]
    calls = sum(tok.special["<|calc|>"] in new for new, _ in answer(model, tok, others))
    print(f"\nother questions (refunds, fees, seats and so on): it asks the calculator in {calls} of {len(others)}")
    print(f"\nright totals on the 200 test problems: {before} before, {after} with the calculator, {unplugged} with it unplugged")


if __name__ == "__main__":
    main()
