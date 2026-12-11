"""judge.py: the second model of stage 12. It reads a question and one answer and gives one number, a score.

It is the same kind of model as the first, smaller, with one change at the end: where the first model
turns its last row of numbers into a score for every token, this one turns it into a single score.
"""
import torch
import torch.nn as nn

from common import CKPT, render
from model import GPT


class Judge(nn.Module):
    def __init__(self, vocab, window=128, width=64, layers=2, heads=4):
        super().__init__()
        self.config = dict(vocab=vocab, window=window, width=width, layers=layers, heads=heads)
        self.body = GPT(vocab, window, width, layers, heads)
        self.to_score = nn.Linear(width, 1)

    def count(self):
        return sum(p.numel() for p in self.parameters())

    def forward(self, tokens, last):
        """tokens: one row for each conversation, padded. last: where each conversation ends."""
        read = self.body.read(tokens)
        return self.to_score(read[torch.arange(tokens.size(0), device=tokens.device), last]).squeeze(1)


def scores(judge, tok, conversations):
    """A score for each [question, answer]."""
    device = next(judge.parameters()).device
    rows = [render(tok, [[ask, answer]]) for ask, answer in conversations]
    tokens = torch.full((len(rows), max(len(r) for r in rows)), tok.special["<|end|>"])
    for i, r in enumerate(rows):
        tokens[i, :len(r)] = torch.tensor(r)
    return judge(tokens.to(device), torch.tensor([len(r) - 1 for r in rows], device=device))


def save_judge(judge, name="judge"):
    torch.save({"config": judge.config, "numbers": judge.state_dict()}, CKPT / f"{name}.pt")


def load_judge(device, name="judge"):
    saved = torch.load(CKPT / f"{name}.pt", map_location="cpu")
    judge = Judge(**saved["config"])
    judge.load_state_dict(saved["numbers"])
    return judge.to(device).eval()
