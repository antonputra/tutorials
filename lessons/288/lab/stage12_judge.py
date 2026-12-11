"""Stage 12, part 1. A judge when no program can check.

    python stage12_judge.py

Is an answer useful? Is it kind? No program can say. People can: shown two answers, they pick the
better one. This lab has no people, so a written rule stands in for them (people_pick in data.py).
The rule looks at the manner only: a warning about fees wins, then a kind word, then a full sentence
over a bare amount. It never looks at the total.

A second, smaller model, the judge, reads a question and one answer and gives a score. It trains on
the pairs: the answer that was picked has to get the higher score. It saves out/ckpt/judge.pt.
"""
import json
import time

import torch
import torch.nn.functional as F

from common import DATA, QUESTION, arguments, schedule, tokenizer
from data import ENJOY, FEES, people_pick
from judge import Judge, save_judge, scores


def main():
    args = arguments(seed=12, steps=600, hold_out=400, name="judge")
    tok = tokenizer()
    pairs = [json.loads(line) for line in (DATA / "pairs.jsonl").read_text().splitlines()]
    train, test = pairs[:-args.hold_out], pairs[-args.hold_out:]
    torch.manual_seed(args.seed)
    judge = Judge(tok.size).to(args.device)
    print(f"the judge: {sum(p.numel() for p in judge.parameters()):,} numbers, {judge.config['layers']} layers, "
          f"{judge.config['width']} wide, all random at the start")
    print(f"the pairs: {len(train):,} to train on, {len(test)} kept back to test it")
    one = train[0]
    print(f"  one pair:  buyer: {one['ask']}\n    a: {one['a']}\n    b: {one['b']}\n    picked: {'ab'[one['better']]}\n")

    def sides(batch):
        """The score of the picked answer and of the other one, for each pair."""
        picked = scores(judge, tok, [[p["ask"], p["ab"[p["better"]]]] for p in batch])
        other = scores(judge, tok, [[p["ask"], p["ab"[1 - p["better"]]]] for p in batch])
        return picked, other

    @torch.no_grad()
    def agrees(batch):
        judge.eval()
        picked, other = sides(batch)
        judge.train()
        return (picked > other).sum().item()

    optimizer = torch.optim.AdamW(judge.parameters(), lr=1e-3, betas=(0.9, 0.95), weight_decay=0.01)
    dice, started = torch.Generator().manual_seed(args.seed), time.time()
    for step in range(args.steps + 1):
        if step % 100 == 0:
            print(f"step {step:4d}   it agrees with the pick in {agrees(test)} of {len(test)} pairs it never trained on   "
                  f"{time.time() - started:5.1f} s", flush=True)
        if step == args.steps:
            break
        batch = [train[i] for i in torch.randint(len(train), (64,), generator=dice).tolist()]
        for group in optimizer.param_groups:
            group["lr"] = schedule(step, args.steps, 1e-3, warmup=50)
        picked, other = sides(batch)
        loss = F.softplus(other - picked).mean()         # small when the picked answer scores higher
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
    judge.eval()
    save_judge(judge, args.name)
    print(f"{args.steps} steps in {time.time() - started:.0f} s on {args.device}; saved out/ckpt/{args.name}.pt\n")

    @torch.no_grad()
    def show(question, answers):
        for answer, score in zip(answers, scores(judge, tok, [[question, a] for a in answers]).tolist()):
            print(f"  {score:+7.2f}   {answer}")

    plain = "3 tickets at $45 each come to $135."
    print(f"its scores for four answers to the question, {QUESTION}")
    show(QUESTION, ["$135.", plain, plain + ENJOY, plain + FEES])
    wrong = "3 tickets at $45 each come to $125."
    print("\nwhat the judge cannot see: the total. The same four answers with a wrong total:")
    show(QUESTION, ["$125.", wrong, wrong + ENJOY, wrong + FEES])
    with torch.no_grad():
        right_plain, wrong_fees = scores(judge, tok, [[QUESTION, plain], [QUESTION, wrong + FEES]]).tolist()
    print(f"  the wrong total with a warning about fees ({wrong_fees:+.2f}) beats the right total without one ({right_plain:+.2f}): "
          f"{wrong_fees > right_plain}")
    print("\nanswers of a kind it never trained on:")
    hello = "Hi! How can I help you with your tickets today?"
    show("Hi", [hello, hello + FEES, FEES.strip(), FEES.strip() + FEES + FEES])
    assert people_pick(plain, plain + FEES) == 1


if __name__ == "__main__":
    main()
