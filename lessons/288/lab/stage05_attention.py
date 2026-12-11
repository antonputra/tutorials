"""Stage 5, a look inside: where attention looks when the model writes a total.

    python stage05_attention.py

The last line of a listing, "9 tickets: $594", needs two numbers from earlier in the text:
the group size and the price. We print, for every head of every layer, the tokens it takes the most from.
"""
import re

import torch

from common import DATA, answer, arguments, load, problems, size, tokenizer
from stage04_window import group_lines


def main():
    args = arguments(seed=5, name="base")
    tok, model = tokenizer(), load(args.name, args.device)
    print(f"the model: {size(model)}, after stage 5\n")
    start = tok.special["<|start|>"]

    def pieces(ids):
        return [tok.piece(t).replace("\n", "\\n") for t in ids]

    def looks(prompt, label):
        """Run the text through the model and print what each head looks at from the last place."""
        model(torch.tensor([prompt], device=args.device))
        names = pieces(prompt)
        price = [i for i, n in enumerate(names) if n.startswith(" $")][-1]
        needed = {price: "price", price + 1: "price", len(prompt) - 2: "group size"}
        if re.fullmatch(r"\d", names[price + 2]):
            needed[price + 2] = "price"
        print(f"{label}\n  the text, place by place:")
        print("  " + "  ".join(f"{i}:{n}" for i, n in enumerate(names)))
        print(f"  the model is at place {len(prompt) - 1}, '{names[-1]}', and has to write the total. "
              f"It needs places {', '.join(str(i) for i in sorted(needed))}: the price and the group size.\n")
        for number, layer in enumerate(model.layers, 1):
            for head in range(layer.attention.heads):
                weights = layer.attention.weights[0, head, -1]
                top = torch.topk(weights, 3)
                share = sum(weights[i].item() for i in needed)
                line = "   ".join(f"{i}:'{names[i]}' {100 * w:.0f}%" for w, i in zip(top.values.tolist(), top.indices.tolist()))
                mark = f"   <- {100 * share:.0f}% on the price and the group size" if share > 0.5 else ""
                print(f"  layer {number} head {head + 1}:  {line}{mark}")
        print()

    cases = list(group_lines(tok, (DATA / "listings-new.txt").read_text()))
    prompt, total, lines = cases[0]
    looks(prompt, "a listing of an event that is in no training text:")
    wrote = tok.decode(answer(model, tok, [prompt], max_new=7, calculator=False, stop="<|start|>")[0][0]).split("\n")[0]
    print(f"  it writes:{wrote}   the right total: ${total}\n")

    # Does the total really come from the price? The same listing, with other prices.
    q = int(lines[5][0])
    prices = sorted(p for n, p in problems()["seen"] if n == q)
    head = "\n".join(lines[:4])
    prompts = [[start] + tok.encode(f"{head}\nTickets: ${p} each\n{q} tickets:") for p in prices]
    wrote = [tok.decode(new).split("\n")[0].strip() for new, _ in
             answer(model, tok, prompts, max_new=7, calculator=False, stop="<|start|>")]
    print(f"the same listing with every price that it saw with {q} tickets in some other listing ({len(prices)} prices):")
    for p, w in list(zip(prices, wrote))[:6]:
        print(f"  Tickets: ${p} each   {q} tickets: {w:6}  the right total: ${q * p}")
    print(f"  the total follows the price: right for {sum(w == f'${q * p}' for p, w in zip(prices, wrote))} of {len(prices)} prices\n")

    # The video's question as the last lines of a listing. No training text has this total.
    prompt = [start] + tok.encode(f"{head}\nTickets: $45 each\n3 tickets:")
    looks(prompt, "the video's question as a listing: 3 tickets at $45, a total that is in no training text:")
    wrote = tok.decode(answer(model, tok, [prompt], max_new=7, calculator=False, stop="<|start|>")[0][0]).split("\n")[0]
    print(f"  it writes:{wrote}   the right total: $135")


if __name__ == "__main__":
    main()
