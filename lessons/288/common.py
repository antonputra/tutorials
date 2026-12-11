"""common.py: what every stage shares. Where the files are, how a conversation becomes tokens,
the engine that lets the model answer (with the calculator and the thinking switch),
the program that checks a total, the loop that trains on conversations, and one round of practice."""
import argparse
import hashlib
import json
import math
import platform
import re
import time
from collections import deque
from pathlib import Path

import torch
import torch.nn.functional as F

from data import FAQ
from model import GPT
from tokenizer import SPECIALS, Tokenizer

HERE = Path(__file__).parent
OUT, DATA, CKPT = HERE / "out", HERE / "out" / "data", HERE / "out" / "ckpt"
QUESTION = "How much are 3 tickets at $45 each?"
ASK = "How much are {q} tickets at ${p} each?"
FAQ_QUESTIONS = [ask for asks, _ in FAQ for ask in asks]      # the support desk's standing questions
MARK = re.compile("(" + "|".join(re.escape(s) for s in SPECIALS) + ")")


def arguments(seed, **more):
    """Every stage takes --device and --seed. The seed is printed at the top of every run."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    parser.add_argument("--seed", type=int, default=seed)
    for name, default in more.items():
        if isinstance(default, bool):
            parser.add_argument("--" + name.replace("_", "-"), action="store_true")
        else:
            parser.add_argument("--" + name.replace("_", "-"), type=type(default), default=default)
    args = parser.parse_args()
    threads = f", {torch.get_num_threads()} threads" if args.device == "cpu" else ""
    print(f"python {platform.python_version()}, torch {torch.__version__}, device {args.device}{threads}, seed {args.seed}")
    return args


def tokenizer():
    return Tokenizer.load(OUT / "tokenizer.json")


def problems():
    return json.loads((DATA / "problems.json").read_text())


def conversations(name):
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text().splitlines()]


def save(model, name):
    CKPT.mkdir(parents=True, exist_ok=True)
    torch.save({"config": model.config, "numbers": model.state_dict()}, CKPT / f"{name}.pt")


def load(name, device):
    saved = torch.load(CKPT / f"{name}.pt", map_location="cpu")
    model = GPT(**saved["config"])
    model.load_state_dict(saved["numbers"])
    return model.to(device).eval()


def size(model):
    c = model.config
    return f"{model.count():,} numbers, {c['layers']} layers, {c['width']} wide, a window of {c['window']} tokens"


def fingerprint(model):
    """A short code for all the numbers in a model. Change one number and the code changes."""
    digest = hashlib.sha256()
    for _, numbers in sorted(model.state_dict().items()):
        digest.update(numbers.detach().cpu().numpy().tobytes())
    return digest.hexdigest()[:12]


def schedule(step, steps, peak, warmup=100):
    """The size of a correction: it grows for the first steps, then shrinks slowly to a tenth."""
    if step < warmup:
        return peak * (step + 1) / warmup
    return peak * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * (step - warmup) / max(1, steps - warmup))))


# ---- a conversation as tokens ----

def answer_tokens(tok, text):
    """Our own training text may hold special tokens, written as <|name|>. What a buyer types never does."""
    ids = []
    for part in MARK.split(text):
        ids += [tok.special[part]] if part in tok.special else tok.encode(part)
    return ids


def render(tok, turns):
    """[[ask, answer], ...] as one row of tokens. An answer of None leaves the row open for the model."""
    s = tok.special
    ids = [s["<|start|>"]]
    for ask, answer in turns:
        ids += [s["<|user|>"]] + tok.encode(ask) + [s["<|assistant|>"]]
        if answer is not None:
            ids += answer_tokens(tok, answer) + [s["<|end|>"]]
    return ids


def readable(tok, ids):
    """Tokens as text on one line: a line end is shown as \\n, and a byte that prints nothing as its code."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in tok.decode(ids))


# ---- the engine: the model writes, and the calculator works out what it asks for ----

def calculate(expression):
    """The calculator. It knows whole numbers with + - and *, and nothing else."""
    if not re.fullmatch(r"\d+([+\-*]\d+)*", expression):
        return "error"
    total = 0
    for sign, term in re.findall(r"([+\-]?)(\d+(?:\*\d+)*)", expression):
        value = math.prod(int(n) for n in term.split("*"))
        total += -value if sign == "-" else value
    return str(total)


@torch.no_grad()
def answer(model, tok, prompts, max_new=72, temperature=0.0, dice=None, calculator=True, think=None, stop="<|end|>"):
    """Lets the model go on from each prompt until it writes <|end|>.
    think=True puts <|think|> first, think=False never lets it think, None leaves it to the model.
    When the model closes a calculator request, the engine works it out and puts the result in the text.
    Returns, for each prompt, the new tokens and which of them the model picked itself."""
    s, device = tok.special, next(model.parameters()).device
    end, results = s[stop], [None] * len(prompts)
    lengths = sorted({len(p) for p in prompts})
    for length in lengths:                                   # prompts of one length run side by side
        rows = [i for i, p in enumerate(prompts) if len(p) == length]
        x = torch.tensor([prompts[i] for i in rows], device=device)
        forced = [deque([s["<|think|>"]] if think else []) for _ in rows]
        new, own, done = [[] for _ in rows], [[] for _ in rows], [False] * len(rows)
        for _ in range(max_new):
            scores = model(x[:, -model.window:])[0][:, -1, :]
            if think is False:
                scores[:, s["<|think|>"]] = float("-inf")
            if temperature == 0:
                picks = scores.argmax(dim=-1).tolist()
            else:
                chances = F.softmax(scores / temperature, dim=-1)
                picks = torch.multinomial(chances.cpu(), 1, generator=dice).squeeze(1).tolist()
            for b in range(len(rows)):
                if done[b]:
                    picks[b] = end
                    continue
                was_forced = bool(forced[b])
                if was_forced:
                    picks[b] = forced[b].popleft()
                new[b].append(picks[b])
                own[b].append(not was_forced)
                if picks[b] == end:
                    done[b] = True
                elif picks[b] == s["<|/calc|>"] and calculator and s["<|calc|>"] in new[b]:
                    opened = len(new[b]) - 1 - new[b][::-1].index(s["<|calc|>"])
                    result = calculate(tok.decode(new[b][opened + 1:-1]))
                    forced[b].extend([s["<|result|>"]] + tok.encode(result) + [s["<|/result|>"]])
            x = torch.cat([x, torch.tensor(picks, device=device).unsqueeze(1)], dim=1)
            if all(done):
                break
        for b, i in enumerate(rows):
            results[i] = (new[b], own[b])
    return results


def visible(tok, tokens):
    """What the buyer sees: the answer without the thinking and without the calculator's lines."""
    s, shown, hidden = tok.special, [], False
    for t in tokens:
        if t in (s["<|think|>"], s["<|calc|>"], s["<|result|>"]):
            hidden = True
        elif t in (s["<|/think|>"], s["<|/calc|>"], s["<|/result|>"]):
            hidden = False
        elif t == s["<|end|>"]:
            break
        elif not hidden:
            shown.append(t)
    return tok.decode(shown)


# ---- the program that checks a total ----

def stated_total(text):
    """The total an answer states: its last dollar amount."""
    amounts = re.findall(r"\$(\d+)", text)
    return int(amounts[-1]) if amounts else None


def is_right(text, q, p):
    return stated_total(text) == q * p


def count_right(model, tok, pairs, **how):
    """Asks every problem in the video's form and counts the right totals. Greedy unless told otherwise."""
    prompts = [render(tok, [[ASK.format(q=q, p=p), None]]) for q, p in pairs]
    answers = answer(model, tok, prompts, **how)
    texts = [visible(tok, new) for new, _ in answers]
    return sum(is_right(t, q, p) for t, (q, p) in zip(texts, pairs)), texts, answers


def count_report(model, tok, label, **how):
    """The count that every stage reports: right totals on the 200 test problems. Returns the number."""
    pairs = [tuple(x) for x in problems()["count"]]
    n, texts, _ = count_right(model, tok, pairs, **how)
    small = sum(is_right(t, q, p) for t, (q, p) in zip(texts, pairs) if p < 100)
    print(f"{label}: {n} of {len(pairs)} right   (price under $100: {small} of 100; from $100 up: {n - small} of 100)", flush=True)
    return n


def ask(model, tok, question, **how):
    """One question, one answer: everything the model wrote, and what the buyer sees."""
    new, _ = answer(model, tok, [render(tok, [[question, None]])], **how)[0]
    return readable(tok, new), visible(tok, new)


# ---- training on conversations: the same loop as pretraining, on other text ----

def train_on(model, tok, rows, steps, device, seed, batch=64, peak=1e-3, report=100, label=""):
    """rows: conversations as token rows. Every token is a target, as in pretraining."""
    dice = torch.Generator().manual_seed(seed)
    optimizer = torch.optim.AdamW(model.parameters(), lr=peak, betas=(0.9, 0.95), weight_decay=0.01)
    end, started = tok.special["<|end|>"], time.time()
    model.train()
    for step in range(steps + 1):
        chosen = [rows[i] for i in torch.randint(len(rows), (batch,), generator=dice).tolist()]
        longest = max(len(r) for r in chosen) - 1
        x = torch.full((batch, longest), end)
        y = torch.full((batch, longest), -1)
        for b, r in enumerate(chosen):
            x[b, :len(r) - 1] = torch.tensor(r[:-1])
            y[b, :len(r) - 1] = torch.tensor(r[1:])
        for group in optimizer.param_groups:
            group["lr"] = schedule(step, steps, peak)
        _, loss = model(x.to(device), y.to(device))
        if step % report == 0 or step == steps:
            print(f"{label}step {step:5d}   loss {loss.item():.3f}   {time.time() - started:6.1f} s", flush=True)
        if step < steps:
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
    model.eval()
    return time.time() - started


# ---- practice: nobody shows the answer; a reward says how good each try was ----

def practice_round(model, tok, optimizer, questions, reward, tries, dice, device, think=True, max_new=96, baseline=True):
    """Every question gets several tries, each with a draw. reward(all the tries) gives each try a number.
    Tries that did better than the average for their question are made more likely, tries that did
    worse less likely. Returns the rewards, one row for each question, and the tries."""
    prompts = [q for q in questions for _ in range(tries)]
    answers = answer(model, tok, prompts, max_new=max_new, temperature=1.0, dice=dice, think=think)
    rewards = torch.tensor([float(r) for r in reward(answers)]).view(-1, tries)
    better = (rewards - rewards.mean(dim=1, keepdim=True)).flatten() if baseline else rewards.flatten()
    # The tries become training text. Only the tokens the model picked itself count.
    longest = max(len(p) + len(new) for p, (new, _) in zip(prompts, answers)) - 1
    x = torch.full((len(prompts), longest), tok.special["<|end|>"])
    y = torch.full((len(prompts), longest), -1)
    for b, (p, (new, own)) in enumerate(zip(prompts, answers)):
        row = p + new
        x[b, :len(row) - 1] = torch.tensor(row[:-1])
        y[b, len(p) - 1:len(row) - 1] = torch.tensor([t if mine else -1 for t, mine in zip(new, own)])
    model.train()
    scores, _ = model(x.to(device))
    surprise = F.cross_entropy(scores.transpose(1, 2), y.to(device), ignore_index=-1, reduction="none").sum(dim=1)
    loss = (surprise * better.to(device)).sum() / len(prompts)     # less surprise at good tries, more at bad ones
    optimizer.zero_grad(set_to_none=True)
    loss.backward()
    optimizer.step()
    model.eval()
    return rewards, answers
