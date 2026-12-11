"""Stage 2. Counting letters: the simplest guesser there is.

    python stage02_letters.py

It counts, in our listings, which letter follows which. To write, it looks at one letter,
draws the next from the counts for that letter, and goes on. One letter back is its whole memory.
No network: a table of counts. The text sets them, and that is training in its simplest form.
"""
import platform
import random
from collections import Counter, defaultdict

from common import DATA, QUESTION

SEED = 2


def show(letter):
    return {"\n": "\\n", " ": "space"}.get(letter, letter)


def main():
    print(f"python {platform.python_version()}, seed {SEED}")
    text = (DATA / "listings.txt").read_text()
    follows = defaultdict(Counter)
    for a, b in zip(text, text[1:]):
        follows[a][b] += 1
    print(f"the text: {len(text):,} letters of listings, {len(follows)} different ones, "
          f"{sum(len(c) for c in follows.values()):,} different pairs seen")
    for letter in ("T", "$", "7", "\n"):
        total = sum(follows[letter].values())
        top = ", ".join(f"'{show(b)}' {100 * n / total:.0f}%" for b, n in follows[letter].most_common(5))
        print(f"  after '{show(letter)}' (seen {total:,} times) comes: {top}")

    def write(letter, n, dice):
        out = []
        for _ in range(n):
            if not follows[letter]:
                break
            letter = dice.choices(list(follows[letter]), weights=list(follows[letter].values()))[0]
            out.append(letter)
        return "".join(out)

    dice = random.Random(SEED)
    print("\nit writes, from the start of a line:\n")
    print("  " + write("\n", 260, dice).replace("\n", "\n  "))
    print(f"\nthe question: {QUESTION}")
    last = QUESTION[-1]
    if not follows[last]:
        print(f"  it sees only the last letter, {last!r}, and the listings never use it: it has no counts to draw from.")
        last = QUESTION[-2]
        print(f"  from the letter before it, {last!r}, it goes on:")
    print("  " + QUESTION + write(last, 90, dice).replace("\n", "\n  "))


if __name__ == "__main__":
    main()
