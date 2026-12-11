"""tokenizer.py: a byte-pair tokenizer, trained on our own text.

It starts from the 256 possible bytes. Then, again and again, it finds the pair of pieces that
stands side by side most often and makes it one new piece. Two rules keep it simple:
  - the text is cut at spaces and line ends first, and a piece never crosses a cut;
  - nothing is ever merged onto the end of a digit, so a number stays a row of digits:
    "$45" is the two pieces " $4" and "5", and "135." is "1", "3", "5" and ".".
The special tokens are not text. They get the last ids, and no typed text can turn into one.
"""
import json
import re
from collections import Counter

SPECIALS = ["<|start|>", "<|user|>", "<|assistant|>", "<|end|>", "<|calc|>", "<|/calc|>",
            "<|result|>", "<|/result|>", "<|think|>", "<|/think|>"]
CUT = re.compile(r" ?[^ \n]+|\n| ")           # a word with the space before it, a line end, or a lone space


def after_digit(left, right):
    return left[-1:].isdigit()


def merge(pieces, pair):
    out, i = [], 0
    while i < len(pieces):
        if i + 1 < len(pieces) and (pieces[i], pieces[i + 1]) == pair:
            out.append(pieces[i] + pieces[i + 1])
            i += 2
        else:
            out.append(pieces[i])
            i += 1
    return out


def train(text, merges_wanted, report=None):
    """Returns the merges in the order they were learned: [(left, right, times seen), ...]."""
    words = [([bytes([b]) for b in word.encode()], n) for word, n in Counter(CUT.findall(text)).items()]
    merges = []
    for step in range(merges_wanted):
        pairs = Counter()
        for pieces, n in words:
            for pair in zip(pieces, pieces[1:]):
                if not after_digit(*pair):
                    pairs[pair] += n
        if not pairs:
            break
        pair, seen = max(pairs.items(), key=lambda item: (item[1], item[0]))
        merges.append((pair[0], pair[1], seen))
        words = [(merge(pieces, pair), n) for pieces, n in words]
        if report:
            report(step, pair, seen)
    return merges


class Tokenizer:
    def __init__(self, merges):
        self.merges = [(left, right) for left, right, *_ in merges]
        self.rank = {pair: i for i, pair in enumerate(self.merges)}
        self.pieces = [bytes([b]) for b in range(256)] + [left + right for left, right in self.merges]
        self.ids = {piece: i for i, piece in enumerate(self.pieces)}
        self.special = {name: len(self.pieces) + i for i, name in enumerate(SPECIALS)}
        self.size = len(self.pieces) + len(SPECIALS)
        self.cache = {}

    def encode_word(self, word):
        pieces = [bytes([b]) for b in word.encode()]
        while len(pieces) > 1:
            pair = min(zip(pieces, pieces[1:]), key=lambda p: self.rank.get(p, float("inf")))
            if pair not in self.rank:
                break
            pieces = merge(pieces, pair)
        return [self.ids[p] for p in pieces]

    def encode(self, text):
        ids = []
        for word in CUT.findall(text):
            if word not in self.cache:
                self.cache[word] = self.encode_word(word)
            ids += self.cache[word]
        return ids

    def piece(self, i):
        """One token as text a person can read."""
        return SPECIALS[i - len(self.pieces)] if i >= len(self.pieces) else self.pieces[i].decode(errors="replace")

    def decode(self, ids):
        out, run = [], b""
        for i in ids:
            if i >= len(self.pieces):
                out.append(run.decode(errors="replace") + SPECIALS[i - len(self.pieces)])
                run = b""
            else:
                run += self.pieces[i]
        return "".join(out) + run.decode(errors="replace")

    def save(self, path):
        with open(path, "w") as f:
            json.dump({"merges": [[left.hex(), right.hex()] for left, right in self.merges], "specials": SPECIALS}, f)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            return cls([(bytes.fromhex(left), bytes.fromhex(right)) for left, right in json.load(f)["merges"]])
