"""Stage 5, one step of training, slowly: one example, the loss as one number, one small correction.

    python stage05_one_step.py

The model has the random numbers of stage 1. It reads the start of our first listing and scores
every token for what comes next. We compare with the token that really came, and move every
number a little, each in the direction that makes that token more likely.
"""
import torch
import torch.nn.functional as F

from common import DATA, arguments, fingerprint, size, tokenizer
from model import GPT


def main():
    args = arguments(seed=1, rate=0.003)
    tok = tokenizer()
    torch.manual_seed(args.seed)
    model = GPT(tok.size).to(args.device)
    print(f"the model: {size(model)}, all random; the code for its numbers: {fingerprint(model)}")

    listing = (DATA / "listings.txt").read_text().split("\n\n")[0]
    ids = [tok.special["<|start|>"]] + tok.encode(listing)
    cut = ids.index(tok.encode("Tickets:")[0]) + 1
    text, came = torch.tensor([ids[:cut]], device=args.device), ids[cut]
    print("\nthe example, from our first listing:")
    print("  the text so far:  " + " | ".join(tok.piece(t).replace("\n", "\\n") for t in ids[:cut]))
    print(f"  the token that really came next: {tok.piece(came)!r}\n")

    def look(label):
        scores, _ = model(text)
        chances = F.softmax(scores[0, -1], dim=-1)
        top = torch.topk(chances, 3)
        guesses = ", ".join(f"{tok.piece(i)!r} {100 * c:.2f}%" for c, i in zip(top.values.tolist(), top.indices.tolist()))
        loss = F.cross_entropy(scores[0, -1:], torch.tensor([came], device=args.device))
        print(f"{label}: its top guesses: {guesses}")
        print(f"{' ' * len(label)}  its chance for {tok.piece(came)!r}: {100 * chances[came].item():.3f}%   "
              f"the loss, -ln(chance): {loss.item():.4f}")
        return loss

    loss = look("before")
    loss.backward()                                       # for every number: which way is down, and how steep
    name, numbers = "token_rows.weight", model.token_rows.weight
    before, slope = numbers[came, 0].item(), numbers.grad[came, 0].item()
    with torch.no_grad():
        moved = biggest = 0
        for p in model.parameters():
            p -= args.rate * p.grad                       # the correction: a small step down the slope
            moved += (p.grad != 0).sum().item()
            biggest = max(biggest, (args.rate * p.grad).abs().max().item())
            p.grad = None
    print(f"\none correction, the same rule for every number: number = number - {args.rate} * slope")
    print(f"  one of them, the first number in the row for {tok.piece(came)!r}: "
          f"{before:+.6f} - {args.rate} * ({slope:+.6f}) = {numbers[came, 0].item():+.6f}")
    print(f"  numbers that moved: {moved:,} of {model.count():,}; the largest move: {biggest:.6f}")
    print(f"  the code for its numbers now: {fingerprint(model)}\n")
    look("after ")

    for _ in range(19):                                   # the same correction, 19 more times
        scores, _ = model(text)
        F.cross_entropy(scores[0, -1:], torch.tensor([came], device=args.device)).backward()
        with torch.no_grad():
            for p in model.parameters():
                p -= args.rate * p.grad
                p.grad = None
    print()
    look("after 20 corrections on this one example")
    print("\ntraining is this step on a few thousand guesses at a time, a few thousand times: stage05_pretrain.py")


if __name__ == "__main__":
    main()
