"""model.py: the whole model. Tokens go in, and a score for every token in the vocabulary comes out.

Every stage of the lab trains this one model. Only the text it is trained on changes.
"""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F


class Attention(nn.Module):
    """Each token asks the earlier tokens a question and takes what it needs from them."""

    def __init__(self, width, heads):
        super().__init__()
        self.heads = heads
        self.query = nn.Linear(width, width)    # what this token is looking for
        self.key = nn.Linear(width, width)      # what each token offers
        self.value = nn.Linear(width, width)    # what each token hands over
        self.out = nn.Linear(width, width)
        self.weights = None                     # the last weights, kept so we can look at them

    def forward(self, x):
        batch, length, width = x.shape

        def split(t):                           # one copy of the question for each head
            return t.view(batch, length, self.heads, width // self.heads).transpose(1, 2)

        query, key, value = split(self.query(x)), split(self.key(x)), split(self.value(x))
        match = query @ key.transpose(-2, -1) / math.sqrt(width // self.heads)
        later = torch.triu(torch.ones(length, length, dtype=torch.bool, device=x.device), 1)
        match = match.masked_fill(later, float("-inf"))      # a token never looks at what comes after it
        weights = match.softmax(dim=-1)                      # how much to take from each earlier token
        self.weights = weights.detach()
        taken = (weights @ value).transpose(1, 2).reshape(batch, length, width)
        return self.out(taken)


class Layer(nn.Module):
    """Look, then compute."""

    def __init__(self, width, heads):
        super().__init__()
        self.norm1 = nn.LayerNorm(width)
        self.attention = Attention(width, heads)
        self.norm2 = nn.LayerNorm(width)
        self.compute = nn.Sequential(nn.Linear(width, 4 * width), nn.GELU(), nn.Linear(4 * width, width))

    def forward(self, x):
        x = x + self.attention(self.norm1(x))
        x = x + self.compute(self.norm2(x))
        return x


class GPT(nn.Module):
    def __init__(self, vocab, window=128, width=128, layers=4, heads=4):
        super().__init__()
        self.config = dict(vocab=vocab, window=window, width=width, layers=layers, heads=heads)
        self.window = window
        self.token_rows = nn.Embedding(vocab, width)        # a row of numbers for each token
        self.place_rows = nn.Embedding(window, width)       # a row of numbers for each place in the window
        self.layers = nn.ModuleList([Layer(width, heads) for _ in range(layers)])
        self.norm = nn.LayerNorm(width)
        self.to_scores = nn.Linear(width, vocab, bias=False)
        self.to_scores.weight = self.token_rows.weight      # one table reads tokens and scores them
        self.apply(self.start_random)

    @staticmethod
    def start_random(part):
        """Before training, every number in the model is a small random number."""
        if isinstance(part, (nn.Linear, nn.Embedding)):
            nn.init.normal_(part.weight, mean=0.0, std=0.02)
        if isinstance(part, nn.Linear) and part.bias is not None:
            nn.init.zeros_(part.bias)

    def count(self):
        return sum(p.numel() for p in self.parameters())

    def read(self, tokens):
        """What the model has worked out at each place, before it turns that into scores."""
        places = torch.arange(tokens.size(1), device=tokens.device)
        x = self.token_rows(tokens) + self.place_rows(places)
        for layer in self.layers:
            x = layer(x)
        return self.norm(x)

    def forward(self, tokens, targets=None):
        scores = self.to_scores(self.read(tokens))          # at each place: a score for every token
        if targets is None:
            return scores, None
        # The loss: how surprised the model was by the token that really came next. -1 marks "do not count".
        loss = F.cross_entropy(scores.view(-1, scores.size(-1)), targets.reshape(-1), ignore_index=-1)
        return scores, loss

    @torch.no_grad()
    def write(self, tokens, n, temperature=1.0, stop=None, dice=None):
        """Guess the next token, add it to the text, and run again. n times."""
        for _ in range(n):
            scores, _ = self(tokens[:, -self.window:])
            scores = scores[:, -1, :]                       # only the scores for the next token
            if temperature == 0:
                nxt = scores.argmax(dim=-1, keepdim=True)   # always the top score
            else:
                chances = F.softmax(scores / temperature, dim=-1)
                nxt = torch.multinomial(chances.cpu(), 1, generator=dice).to(tokens.device)   # a draw
            tokens = torch.cat([tokens, nxt], dim=1)
            if stop is not None and nxt.item() == stop:
                break
        return tokens
