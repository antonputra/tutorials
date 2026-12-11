"""Stage 1. Random numbers: the model before any training answers the question.

    python stage01_random.py

It needs the tokenizer of stage 3 (the model has one row of numbers for each token).
It saves out/ckpt/start.pt: the random numbers that stage 5 starts from.
"""
import torch
import torch.nn.functional as F

from common import QUESTION, arguments, fingerprint, readable, save, size, tokenizer
from model import GPT


def main():
    args = arguments(seed=1)
    tok = tokenizer()
    torch.manual_seed(args.seed)
    model = GPT(tok.size)
    save(model, "start")
    model.to(args.device).eval()
    print(f"the model: {size(model)}, every one a small random number")
    print(f"the code for all its numbers: {fingerprint(model)}")
    row = model.token_rows.weight[tok.encode(" tickets")[0]]
    print("the first six numbers of the row for the token ' tickets': " + ", ".join(f"{v:+.4f}" for v in row[:6].tolist()))

    prompt = torch.tensor([[tok.special["<|start|>"]] + tok.encode(QUESTION)], device=args.device)
    print(f"\nthe question: {QUESTION}")
    scores, _ = model(prompt)
    chances = F.softmax(scores[0, -1], dim=-1)
    top = torch.topk(chances, 5)
    print(f"its chances for the next token ({tok.size} tokens, so a blind guess is {100 / tok.size:.2f}% each):")
    for chance, i in zip(top.values.tolist(), top.indices.tolist()):
        print(f"  {100 * chance:.2f}%  {tok.piece(i)!r}")
    print(f"  the smallest chance of all: {100 * chances.min().item():.2f}%")
    for label, temperature, seed in (("it answers", 1.0, args.seed + 1), ("asked again", 1.0, args.seed + 2)):
        wrote = model.write(prompt, 30, temperature=temperature, dice=torch.Generator().manual_seed(seed))
        print(f"\n{label}: {readable(tok, wrote[0, prompt.size(1):].tolist())}")
    wrote = model.write(prompt, 30, temperature=0)
    print(f"\nalways taking the top score: {readable(tok, wrote[0, prompt.size(1):].tolist())}")


if __name__ == "__main__":
    main()
