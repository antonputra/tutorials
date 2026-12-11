"""Stage 11. Practice with a checker.

    python stage11_practice.py

Nobody shows the model an answer here. It gets a thousand ticket problems that are in no text, and
tries each one several times, with a draw. A program checks the total that each try states: the
reward is 1 when the total is right and 0 when it is not. Tries that did better than the average
for their problem are made more likely, the others less likely. It saves out/ckpt/practice.pt.
"""
import time

import torch

from common import (ASK, QUESTION, arguments, ask, count_report, is_right, load, practice_round, problems, readable,
                    render, save, size, tokenizer, visible)


def main():
    args = arguments(seed=11, rounds=150, problems=64, tries=4, rate=1e-4, start="think", name="practice", plain=False)
    tok, model = tokenizer(), load(args.start, args.device)
    practice = [tuple(x) for x in problems()["practice_1000"]]
    print(f"the model: {size(model)}, as stage 10 left it (out/ckpt/{args.start}.pt)")
    print(f"the problems to practice on: {len(practice):,}, in no training text; no answer is written anywhere, a program works out q * p")
    print(f"one round: {args.problems} problems, {args.tries} tries each, the steps first; {args.rounds} rounds\n")
    before = count_report(model, tok, "before practice, on the 200 test problems (the steps first)", think=True, max_new=96)
    print(f"  the question: {ask(model, tok, QUESTION, think=True, max_new=96)[0]}\n")

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.rate, betas=(0.9, 0.95), weight_decay=0.0)
    dice, started, recent = torch.Generator().manual_seed(args.seed), time.time(), []
    for number in range(1, args.rounds + 1):
        chosen = [practice[i] for i in torch.randperm(len(practice), generator=dice)[:args.problems].tolist()]
        questions = [render(tok, [[ASK.format(q=q, p=p), None]]) for q, p in chosen]
        def checker(answers):                             # the program that checks: 1 for a right total, 0 for any other
            return [is_right(visible(tok, new), *chosen[i // args.tries]) for i, (new, _) in enumerate(answers)]

        rewards, tries = practice_round(model, tok, optimizer, questions, checker, args.tries, dice, args.device,
                                        baseline=not args.plain)
        recent.append(rewards.mean().item())
        if number == 1:
            q, p = chosen[0]
            print(f"round 1, the first problem: {ASK.format(q=q, p=p)}   (the checker knows: ${q * p})")
            for (new, _), reward in zip(tries[:args.tries], rewards[0].tolist()):
                print(f"  reward {reward:.0f}   {readable(tok, new)}")
            mixed = ((rewards.sum(dim=1) > 0) & (rewards.sum(dim=1) < args.tries)).sum().item()
            print(f"  in this round, {mixed} of {args.problems} problems had right and wrong tries: these teach the most\n")
        if number % 10 == 0:
            print(f"round {number:3d}   tries with reward 1 in the last 10 rounds: {100 * sum(recent[-10:]) / 10:.0f}%   "
                  f"{time.time() - started:5.0f} s", flush=True)
    took = time.time() - started
    save(model, args.name)
    print(f"\n{args.rounds} rounds, {args.rounds * args.problems * args.tries:,} tries, in {took:.0f} s on {args.device}; "
          f"saved out/ckpt/{args.name}.pt\n")
    after = count_report(model, tok, "after practice, on the 200 test problems (the steps first)", think=True, max_new=96)
    print(f"  the question: {ask(model, tok, QUESTION, think=True, max_new=96)[0]}")
    count_report(model, tok, "after practice, in one step (practice never used this way to answer)", think=False)
    print(f"\nright totals on the 200 test problems, the steps first: {before} before practice, {after} after")


if __name__ == "__main__":
    main()
