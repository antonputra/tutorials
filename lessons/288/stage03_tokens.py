"""Stage 3. Tokens: a byte-pair tokenizer trained on our own text.

    python stage03_tokens.py

It reads the listings and the support conversations, learns 502 merges, and saves out/tokenizer.json.
Nothing here is random: the same text always gives the same tokenizer.
"""
import platform
import time

from common import DATA, OUT, QUESTION
from tokenizer import CUT, SPECIALS, Tokenizer, train

MERGES = 502                                   # 256 bytes + 502 merges + 10 special tokens = 768


def show(piece):
    return repr(piece.decode(errors="replace"))


def main():
    print(f"python {platform.python_version()}, no random numbers in this stage")
    listings, support = (DATA / "listings.txt").read_text(), (DATA / "support.txt").read_text()
    text = listings + "\n" + support
    words = set(CUT.findall(text))
    print(f"text: {len(listings):,} characters of listings and {len(support):,} of support conversations, "
          f"{len(CUT.findall(text)):,} words, {len(words):,} different ones")

    watch = {b" PM", b" $4", b" Theater,", b" tickets", b"Tickets:", b" concert", b" each", b" Portland,"}
    found, started = {}, time.time()

    def report(step, pair, seen):
        if step < 12 or step % 100 == 99:
            print(f"  merge {step + 1:3d}: {show(pair[0]):>10} + {show(pair[1]):<10} -> {show(pair[0] + pair[1]):<14} seen {seen:,} times")
        if pair[0] + pair[1] in watch:
            found[pair[0] + pair[1]] = step + 1

    print("\nthe merges, in the order they are learned (the first 12, then every hundredth):")
    merges = train(text, MERGES, report)
    took = time.time() - started
    tok = Tokenizer(merges)
    tok.save(OUT / "tokenizer.json")
    print(f"\n{len(merges)} merges in {took:.1f} s")
    print(f"vocabulary: 256 bytes + {len(merges)} merges + {len(SPECIALS)} special tokens = {tok.size} tokens")
    print("pieces a person can read, and the merge that made each: "
          + ", ".join(f"{show(p)} ({n})" for p, n in sorted(found.items(), key=lambda item: item[1])))
    longest = sorted(tok.pieces[256:], key=len, reverse=True)[:8]
    print("the longest pieces: " + ", ".join(show(p) for p in longest))
    print("pieces that end in a digit: " + " ".join(show(p) for p in tok.pieces[256:] if p[-1:].isdigit()))
    print("the special tokens: " + " ".join(f"{name}={tok.special[name]}" for name in SPECIALS))

    ids = tok.encode(QUESTION)
    print(f"\nthe question: {QUESTION}")
    print(f"  as pieces: {' | '.join(tok.piece(i) for i in ids)}")
    print(f"  as token ids: {ids}   ({len(QUESTION)} characters, {len(ids)} tokens)")
    first = listings.split("\n\n")[0]
    ids = tok.encode(first)
    print("\nthe first listing:")
    print("  " + first.replace("\n", "\n  "))
    print("  as pieces: " + " | ".join(tok.piece(i).replace("\n", "\\n") for i in ids))
    print(f"  as token ids: {ids}   ({len(first)} characters, {len(ids)} tokens)")
    assert tok.decode(ids) == first
    all_ids = tok.encode(listings)
    print(f"\nall the listings: {len(listings):,} characters -> {len(all_ids):,} tokens "
          f"({len(listings) / len(all_ids):.1f} characters a token)")
    print("a word the tokenizer saw rarely is spelled in small pieces: "
          + " | ".join(tok.piece(i) for i in tok.encode("Can I get a refund?")))


if __name__ == "__main__":
    main()
