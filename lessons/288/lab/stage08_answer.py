"""Stage 8. How an answer is made: the scores, a draw, one token; add it to the text and run again.

    python stage08_answer.py

Nothing is trained here. The model of stage 7 answers the question several times, and we look at
every token it picks, at what the draw changes, and at what the model keeps between two requests.
"""
import torch
import torch.nn.functional as F

from common import QUESTION, answer, arguments, fingerprint, load, readable, render, size, stated_total, tokenizer, visible


def main():
    args = arguments(seed=8, name="chat")
    tok, model = tokenizer(), load(args.name, args.device)
    code = fingerprint(model)
    print(f"the model: {size(model)}, after stage 7; the code for its numbers: {code}\n")
    prompt = render(tok, [[QUESTION, None]])
    print("what goes into the model:")
    print("  " + " | ".join(tok.piece(t) for t in prompt))
    print(f"  {prompt}\n")

    print("one token at a time, always the top score. For each token: its chance, and the next two candidates.")
    text, end = list(prompt), tok.special["<|end|>"]
    for n in range(1, 40):
        scores, _ = model(torch.tensor([text], device=args.device))
        chances = F.softmax(scores[0, -1], dim=-1)
        top = torch.topk(chances, 3)
        (c1, c2, c3), (t1, t2, t3) = top.values.tolist(), top.indices.tolist()
        print(f"  token {n:2d}: {tok.piece(t1)!r:14} {100 * c1:5.1f}%     then {tok.piece(t2)!r} {100 * c2:.1f}%, {tok.piece(t3)!r} {100 * c3:.1f}%")
        text.append(t1)
        if t1 == end:
            break
    print(f"  the answer: {visible(tok, text[len(prompt):])}\n")

    def run(turns, temperature=0.0, seed=0, times=1):
        rows = answer(model, tok, [render(tok, turns)] * times, temperature=temperature,
                      dice=torch.Generator().manual_seed(seed))
        return [visible(tok, new) for new, _ in rows]

    print("the same question with a draw: each token is drawn by its chance (temperature 1.0)")
    for seed in range(args.seed + 1, args.seed + 6):
        print(f"  seed {seed}: {run([[QUESTION, None]], 1.0, seed)[0]}")
    print("\nthe same question with no draw (temperature 0), twice:")
    for _ in range(2):
        print(f"  {run([[QUESTION, None]])[0]}")

    print("\nthe setting that makes the draw safer or bolder. 20 answers at each temperature:")
    for temperature in (0.5, 1.0, 1.5):
        got = run([[QUESTION, None]], temperature, args.seed + 10, times=20)
        totals = sorted({stated_total(g) for g in got} - {None})
        print(f"  temperature {temperature}: {len(set(got))} different answers; the totals they state: "
              + ", ".join(f"${t}" for t in totals))
        for g in list(dict.fromkeys(got))[:3]:
            print(f"    {g}")

    print("\nwhat the model keeps between two requests:")
    print(f"  the code for its numbers before all these requests: {code}   after them: {fingerprint(model)}")
    first = run([[QUESTION, None]])[0]
    follow = "And for 5 tickets?"
    alone, again = [[follow, None]], [[QUESTION, first], [follow, None]]
    print(f"  a second question, sent alone:\n    sent:  {readable(tok, render(tok, alone))}\n    model: {run(alone)[0]}")
    print(f"  the same question, with the whole conversation sent again:\n    sent:  {readable(tok, render(tok, again))}"
          f"\n    model: {run(again)[0]}")


if __name__ == "__main__":
    main()
