"""Stage 5. Attention and the training loop: the model learns our listings from random numbers.

    python stage05_pretrain.py                  (the graphics chip, if there is one)
    python stage05_pretrain.py --device cpu --name base-cpu

Guess the next token, compare with the token that really came, nudge every number. A few thousand times.
It begins with the random numbers of stage 1 (the same seed) and saves out/ckpt/base.pt.
"""
import time

import torch

from common import DATA, arguments, fingerprint, save, schedule, size, tokenizer
from model import GPT

BATCH, PEAK = 64, 2e-3
LOOK_AT = [0, 20, 100, 300, 1000, 3000]            # steps at which the model writes a listing for us


def stream(tok, text):
    """All listings as one long row of tokens, each listing after a <|start|>."""
    ids = []
    for one in text.split("\n\n"):
        ids += [tok.special["<|start|>"]] + tok.encode(one.strip("\n") + "\n")
    return torch.tensor(ids)


def batch_of(tokens, window, dice):
    at = torch.randint(len(tokens) - window - 1, (BATCH,), generator=dice)
    x = torch.stack([tokens[i:i + window] for i in at])
    y = torch.stack([tokens[i + 1:i + window + 1] for i in at])      # the same text, one token later
    return x, y


@torch.no_grad()
def loss_on(model, tokens, device, seed, batches=10):
    dice, total = torch.Generator().manual_seed(seed), 0.0
    for _ in range(batches):
        x, y = batch_of(tokens, model.window, dice)
        total += model(x.to(device), y.to(device))[1].item()
    return total / batches


def main():
    args = arguments(seed=1, steps=3000, width=128, layers=4, heads=4, name="base")
    tok = tokenizer()
    train, new = stream(tok, (DATA / "listings.txt").read_text()), stream(tok, (DATA / "listings-new.txt").read_text())
    torch.manual_seed(args.seed)
    model = GPT(tok.size, window=128, width=args.width, layers=args.layers, heads=args.heads)
    print(f"the model: {size(model)}")
    print(f"the code for its random numbers: {fingerprint(model)}   (seed {args.seed}; stage 1 prints the same code)")
    model.to(args.device)
    print(f"the text: {len(train):,} tokens of listings; {len(new):,} tokens of listings it never trains on")
    print(f"one step: {BATCH} pieces of text, {model.window} tokens each = {BATCH * model.window:,} guesses; "
          f"one pass over the text is {len(train) // (BATCH * model.window)} steps")
    print(f"a blind guess among {tok.size} tokens has a loss of {torch.log(torch.tensor(float(tok.size))).item():.2f}\n")

    optimizer = torch.optim.AdamW(model.parameters(), lr=PEAK, betas=(0.9, 0.95), weight_decay=0.01)
    dice, started, training = torch.Generator().manual_seed(args.seed), time.time(), 0.0
    for step in range(args.steps + 1):
        if step in LOOK_AT or step == args.steps or step % 250 == 0:
            model.eval()
            line = (f"step {step:5d}   loss on the training text {loss_on(model, train, args.device, 7):.3f}   "
                    f"on listings it never saw {loss_on(model, new, args.device, 7):.3f}   {time.time() - started:6.1f} s")
            print(line, flush=True)
            if step in LOOK_AT or step == args.steps:
                begin = torch.tensor([[tok.special["<|start|>"]]], device=args.device)
                wrote = model.write(begin, 60, temperature=0.8, stop=tok.special["<|start|>"],
                                    dice=torch.Generator().manual_seed(args.seed + 1))
                text = tok.decode(wrote[0, 1:].tolist()).replace("<|start|>", "").rstrip("\n")
                print("  it writes:  " + text.replace("\n", "\n              ") + "\n", flush=True)
            model.train()
        if step == args.steps:
            break
        tick = time.time()
        x, y = batch_of(train, model.window, dice)
        for group in optimizer.param_groups:
            group["lr"] = schedule(step, args.steps, PEAK)
        _, loss = model(x.to(args.device), y.to(args.device))
        optimizer.zero_grad(set_to_none=True)
        loss.backward()                                  # which way to nudge each number, and by how much
        optimizer.step()                                 # the nudge
        if step % 50 == 0:
            loss.item()                                  # wait for the chip, so the clock is honest
        training += time.time() - tick
    loss.item()
    took = time.time() - started
    save(model, args.name)
    print(f"{args.steps} steps in {took:.0f} s ({took / 60:.1f} minutes) on {args.device}; "
          f"{args.steps * BATCH * model.window / took:,.0f} tokens a second; saved out/ckpt/{args.name}.pt")
    print(f"the code for its numbers now: {fingerprint(model)}")


if __name__ == "__main__":
    main()
