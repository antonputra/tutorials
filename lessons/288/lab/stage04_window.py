"""Stage 4. A small network with a short window: it reads the last 3 tokens and scores the next one.

    python stage04_window.py

It learns the shape of a listing. It cannot learn the last line: "5 tickets: $145" depends on the
price, and the price stands further back than the network can see.
"""
import re
import time

import torch
import torch.nn as nn
import torch.nn.functional as F

from common import DATA, arguments, schedule, tokenizer
from stage05_pretrain import stream

WINDOW, STEPS, BATCH, PEAK = 3, 3000, 512, 2e-3


class WindowNet(nn.Module):
    def __init__(self, vocab, window=WINDOW, width=64, hidden=256):
        super().__init__()
        self.rows = nn.Embedding(vocab, width)                       # a row of numbers for each token
        self.compute = nn.Sequential(nn.Linear(window * width, hidden), nn.Tanh(), nn.Linear(hidden, vocab))

    def forward(self, last_tokens):                                  # only the last few tokens come in
        return self.compute(self.rows(last_tokens).flatten(1))       # a score for every token


@torch.no_grad()
def write(net, tok, context, n, temperature, dice, stop):
    context, out = list(context), []
    for _ in range(n):
        scores = net(torch.tensor([context[-WINDOW:]], device=next(net.parameters()).device))[0]
        if temperature == 0:
            nxt = scores.argmax().item()
        else:
            nxt = torch.multinomial(F.softmax(scores / temperature, dim=-1).cpu(), 1, generator=dice).item()
        if nxt == stop:
            break
        out.append(nxt)
        context.append(nxt)
    return out


def group_lines(tok, text):
    """For each listing: its tokens up to ' tickets:', and the true total."""
    for one in text.split("\n\n"):
        lines = one.strip("\n").split("\n")
        if len(lines) < 6:                                           # tickets from $100 up have no group offer
            continue
        q, total = re.match(r"(\d) tickets: \$(\d+)", lines[5]).groups()
        yield [tok.special["<|start|>"]] + tok.encode("\n".join(lines[:5]) + f"\n{q} tickets:"), int(total), lines


def main():
    args = arguments(seed=4)
    tok = tokenizer()
    train = stream(tok, (DATA / "listings.txt").read_text())
    torch.manual_seed(args.seed)
    net = WindowNet(tok.size).to(args.device)
    print(f"the network: {sum(p.numel() for p in net.parameters()):,} numbers; it reads the last {WINDOW} tokens")
    print(f"the text: {len(train):,} tokens of listings\n")

    # Every place in the text is an example: the 3 tokens before it, and the token that really came.
    windows = train.unfold(0, WINDOW + 1, 1)
    optimizer = torch.optim.AdamW(net.parameters(), lr=PEAK)
    dice, started = torch.Generator().manual_seed(args.seed), time.time()
    for step in range(STEPS + 1):
        rows = windows[torch.randint(len(windows), (BATCH,), generator=dice)].to(args.device)
        loss = F.cross_entropy(net(rows[:, :WINDOW]), rows[:, WINDOW])
        if step % 500 == 0:
            print(f"step {step:5d}   loss {loss.item():.3f}   {time.time() - started:5.1f} s", flush=True)
        if step < STEPS:
            for group in optimizer.param_groups:
                group["lr"] = schedule(step, STEPS, PEAK)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
    net.eval()

    start, newline = tok.special["<|start|>"], tok.encode("\n")[0]
    print("\nit writes two listings:\n")
    for seed in (41, 42):
        wrote = write(net, tok, [newline, newline, start], 60, 0.8, torch.Generator().manual_seed(seed), start)
        print("  " + tok.decode(wrote).rstrip("\n").replace("\n", "\n  ") + "\n")

    # The last line of a listing. 200 listings of events that are in no training text.
    cases = list(group_lines(tok, (DATA / "listings-new.txt").read_text()))
    prompt, total, lines = cases[0]
    print("the last line needs the price. When the network writes the total, this is what it can see:")
    print("  the listing so far: " + " | ".join(tok.piece(t).replace("\n", "\\n") for t in prompt[-12:]))
    print("  its window:         " + " | ".join(tok.piece(t).replace("\n", "\\n") for t in prompt[-WINDOW:]))
    price_at = max(i for i, t in enumerate(prompt) if tok.piece(t).startswith(" $"))
    print(f"  the price starts {len(prompt) - price_at} tokens back\n")
    right = 0
    for i, (prompt, total, lines) in enumerate(cases):
        wrote = tok.decode(write(net, tok, prompt, 7, 0, None, newline)).strip()
        right += wrote == f"${total}"
        if i < 5:
            print(f"  {lines[4]:20} {lines[5].split(':')[0]}: {wrote:8} the right total: ${total}")
    print(f"\nthe total in the last line is right in {right} of {len(cases)} listings")


if __name__ == "__main__":
    main()
