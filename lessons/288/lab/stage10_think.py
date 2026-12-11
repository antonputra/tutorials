"""Stage 10. Tokens to think with: the total in one step, or the steps first.

    python stage10_think.py --data think-seen --name think-first-try     (the first try)
    python stage10_think.py                                                (the lessons that work)
    python stage10_think.py --start tool --name think-chain                (the same, after stage 9)

The model learns a second way to answer: between <|think|> and <|/think|> it writes the steps,
tens first, then ones, then the sum, and only then the answer. The buyer never sees the steps.
The engine can switch the thinking on (it puts <|think|> first) or off (it never lets the model pick it).
"""
import re

import torch

from common import (QUESTION, arguments, ask, conversations, count_report, count_right, load, problems, readable,
                    render, save, size, stated_total, tokenizer, train_on)


def main():
    args = arguments(seed=10, steps=1500, start="chat", data="think", name="think")
    tok, model = tokenizer(), load(args.start, args.device)
    chats = conversations(args.data)
    rows = [render(tok, c["turns"]) for c in chats]
    lessons = sum(c["kind"] == "total-think-lesson" for c in chats)
    chain = args.start != "chat"                      # started from the model of stage 9, which knows the calculator
    print(f"the model: {size(model)}, as stage {9 if chain else 7} left it (out/ckpt/{args.start}.pt)")
    print(f"the text: out/data/{args.data}.jsonl, {len(rows):,} conversations: those of stage 7, and totals with the steps written out")
    print(f"  totals the model already knows by heart, with steps: {sum(c['kind'] == 'total-think' for c in chats):,} conversations")
    print(f"  totals it has never seen: {lessons:,} problems, each one answered once in one step and once with steps")
    for kind in ("total-think", "total-think-lesson"):
        for c in [c for c in chats if c["kind"] == kind][:1]:
            print(f"  one of them: {c['turns'][0][0]}  ->  " + c["turns"][0][1].replace("\n", "\\n"))
    print()
    before = count_report(model, tok, "before (the model of stage 9, with its calculator)" if chain else "before (the model of stage 7, one step)")

    torch.manual_seed(args.seed)
    took = train_on(model, tok, rows, args.steps, args.device, args.seed, report=250)
    save(model, args.name)
    print(f"{args.steps} steps in {took:.0f} s on {args.device}; saved out/ckpt/{args.name}.pt\n")

    print(f"the question: {QUESTION}")
    for label, think in (("in one step", False), ("the steps first", True)):
        wrote, sees = ask(model, tok, QUESTION, think=think, max_new=96)
        print(f"  {label}:\n    the model wrote: {wrote}\n    the buyer sees:  {sees}")
    print()
    one_step = count_report(model, tok, "after, in one step", think=False)
    steps = count_report(model, tok, "after, the steps first", think=True, max_new=96)

    pairs = [tuple(x) for x in problems()["count"]]
    _, texts, rows = count_right(model, tok, pairs, think=True, max_new=96)
    worked = follows = 0
    for (q, p), text, (new, _) in zip(pairs, texts, rows):
        numbers = re.findall(r"=(\d+)", tok.decode(new))
        worked += bool(numbers) and int(numbers[-1]) == q * p
        follows += bool(numbers) and stated_total(text) == int(numbers[-1])
    print(f"  of the {len(pairs)} answers with steps: the steps end on the right total in {worked}; "
          f"the answer states the last number of its steps in {follows}")
    wrong = [(q, p, new) for (q, p), text, (new, _) in zip(pairs, texts, rows) if stated_total(text) != q * p]
    for q, p, new in wrong[:3]:
        print(f"    a wrong one, {q} tickets at ${p}: {readable(tok, new)}")
    _, _, short = count_right(model, tok, pairs, think=False)
    print(f"  what the steps cost: {sum(len(new) for new, _ in rows) / len(rows):.0f} tokens an answer with steps, "
          f"{sum(len(new) for new, _ in short) / len(short):.0f} in one step")
    _, _, free = count_right(model, tok, pairs, max_new=96)
    print(f"  left to choose for itself, the model writes steps in {sum(tok.special['<|think|>'] in new for new, _ in free)} of {len(pairs)} answers")
    if chain:
        calc = tok.special["<|calc|>"]
        print(f"  the calculator of stage 9: it still asks for it in {sum(calc in new for new, _ in short)} of {len(pairs)} answers in one step, "
              f"in {sum(calc in new for new, _ in rows)} with the steps first, in {sum(calc in new for new, _ in free)} left to choose")
    seen = [tuple(x) for x in problems()["seen"]]
    print(f"  the {len(seen)} seen problems, in one step: {count_right(model, tok, seen, think=False)[0]} of {len(seen)} right")
    print(f"\nright totals on the 200 test problems: {before} before{' (with the calculator)' if chain else ''}, "
          f"{one_step} in one step, {steps} with the steps first")


if __name__ == "__main__":
    main()
