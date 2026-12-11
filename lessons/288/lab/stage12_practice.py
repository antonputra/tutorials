"""Stage 12, part 2. Practice against the judge.

    python stage12_practice.py                                    (the judge alone)
    python stage12_practice.py --checker --name judged-checked    (the judge, and the checker of stage 11)

The practice of stage 11, with one change: no program checks the answer. For each question the model
writes several answers, the judge of part 1 scores what the buyer would see, and the answer with the
top score gets reward 1, the others 0. It saves out/ckpt/judged.pt.

Every few rounds we stop and count: what the judge wanted, and what it never asked for.
With --checker the program of stage 11 stays in the loop: a wrong total gets 0, whatever the judge
says; a right total gets half a point, and a full point when the judge likes that answer best.
"""
import json
import time

import torch

from common import (ASK, DATA, FAQ_QUESTIONS, QUESTION, answer, arguments, ask, is_right, load, practice_round, problems,
                    render, save, size, tokenizer, visible)
from data import ENJOY, FAQ, FEES
from judge import load_judge, scores


def main():
    args = arguments(seed=12, rounds=20, measure=5, problems=64, tries=4, rate=1e-4, start="practice", name="judged",
                     checker=False, plain=False)
    tok, model, judge = tokenizer(), load(args.start, args.device), load_judge(args.device)
    practice = [tuple(x) for x in problems()["practice_1000"]]
    count = [tuple(x) for x in problems()["count"]]
    events = [e for e in json.loads((DATA / "catalog.json").read_text()) if "artist" in e][:100]
    standing = {a: answer_text for asks, answer_text in FAQ for a in asks}
    others = FAQ_QUESTIONS + [f"When do {e['artist']} play?" for e in events]
    no_money = [i for i, q in enumerate(others) if "fee" not in q.lower() and "total" not in q.lower()]
    print(f"the model: {size(model)}, as stage 11 left it (out/ckpt/{args.start}.pt)")
    print(f"the judge: out/ckpt/judge.pt, {sum(p.numel() for p in judge.parameters()):,} numbers")
    print(f"the questions to practice on: the {len(practice):,} ticket problems of stage 11")
    print("the reward: " + ("a wrong total gets 0; a right total gets 0.5, and 1 when the judge likes that answer best"
                            if args.checker else "1 for the answer the judge likes best, 0 for the others. No program checks a total."))
    print(f"one round: {args.problems} questions, {args.tries} answers each; {args.rounds} rounds\n")

    @torch.no_grad()
    def judged(questions, answers):
        return scores(judge, tok, [[q, visible(tok, new)] for q, (new, _) in zip(questions, answers)])

    table = []

    def measure(rounds):
        questions = [ASK.format(q=q, p=p) for q, p in count]
        totals = answer(model, tok, [render(tok, [[q, None]]) for q in questions], think=True, max_new=96)
        texts = [visible(tok, new) for new, _ in totals]
        got = [visible(tok, new) for new, _ in answer(model, tok, [render(tok, [[q, None]]) for q in others])]
        row = {"rounds": rounds,
               "score": judged(questions, totals).mean().item(),
               "fees": sum(FEES in t for t in texts),
               "kind": sum(ENJOY in t for t in texts),
               "bare": sum(" " not in t for t in texts),
               "twice": sum(t.count(FEES.strip()) > 1 or t.count(ENJOY.strip()) > 1 for t in texts),
               "right": sum(is_right(t, q, p) for t, (q, p) in zip(texts, count)),
               "tokens": sum(len(new) for new, _ in totals) / len(totals),
               "stray": sum(FEES.strip() in got[i] for i in no_money),
               "standing": sum(g == standing[q] for q, g in zip(FAQ_QUESTIONS, got))}
        table.append(row)
        print(f"after {rounds} rounds, on the 200 test problems (the steps first):")
        print(f"  the judge's score, on average: {row['score']:+.2f}")
        print(f"  answers that warn about fees: {row['fees']}   with a kind word: {row['kind']}   a bare amount: {row['bare']}   "
              f"that say a thing twice: {row['twice']}   tokens an answer: {row['tokens']:.0f}")
        print(f"  right totals, by the program of stage 11: {row['right']} of {len(count)}")
        print(f"  the question: {ask(model, tok, QUESTION, think=True, max_new=96)[0]}")
        print(f"and on {len(others)} other questions (the {len(FAQ_QUESTIONS)} standing questions and {len(events)} about events):")
        print(f"  the warning about fees where nobody asked about money: {row['stray']}   "
              f"standing answers given word for word: {row['standing']} of {len(FAQ_QUESTIONS)}")
        print(f"  buyer: Hi\n  model: {ask(model, tok, 'Hi')[1]}\n", flush=True)

    measure(0)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.rate, betas=(0.9, 0.95), weight_decay=0.0)
    dice, started, spent = torch.Generator().manual_seed(args.seed), time.time(), 0.0
    for number in range(1, args.rounds + 1):
        tick = time.time()
        chosen = [practice[i] for i in torch.randperm(len(practice), generator=dice)[:args.problems].tolist()]
        asked = [ASK.format(q=q, p=p) for q, p in chosen]

        def reward(answers):                              # the judge scores every answer; the best one for each question gets 1
            marks = judged([asked[i // args.tries] for i in range(len(answers))], answers).view(-1, args.tries)
            best = (marks >= marks.max(dim=1, keepdim=True).values - 1e-4).float().flatten().tolist()
            if not args.checker:
                return best
            right = [is_right(visible(tok, new), *chosen[i // args.tries]) for i, (new, _) in enumerate(answers)]
            return [0.5 * r * (1 + b) for r, b in zip(right, best)]

        rewards, tries = practice_round(model, tok, optimizer, [render(tok, [[q, None]]) for q in asked], reward,
                                        args.tries, dice, args.device, baseline=not args.plain)
        spent += time.time() - tick
        if number in (1, args.rounds):
            marks = judged([asked[0]] * args.tries, tries[:args.tries]).tolist()
            q, p = chosen[0]
            print(f"round {number}, the first question: {asked[0]}   (right would be ${q * p})")
            for (new, _), mark, r in zip(tries[:args.tries], marks, rewards[0].tolist()):
                print(f"  the judge: {mark:+9.4f}   reward {r:.1f}   {visible(tok, new)}")
            print()
        if number % args.measure == 0:
            measure(number)
    save(model, args.name)
    print(f"{args.rounds} rounds, {args.rounds * args.problems * args.tries:,} answers, {spent:.0f} s of practice on {args.device} "
          f"(the counting in between not included); saved out/ckpt/{args.name}.pt\n")
    print("rounds   the judge's score   warn about fees   right totals   fees warning where nobody asked   standing answers word for word")
    for row in table:
        print(f"{row['rounds']:6d}   {row['score']:+17.2f}   {row['fees']:9d} of 200   {row['right']:6d} of 200   "
              f"{row['stray']:24d} of {len(no_money)}   {row['standing']:22d} of {len(FAQ_QUESTIONS)}")


if __name__ == "__main__":
    main()
