# How LLMs work: the full lab

The full lab for my video about how LLMs work. You take one tiny model, 908,032 numbers, from random numbers to all six cards of the video: noise, a listing, a wrong total, a calculator, the steps first, and a warning about fees. Then you break the checker twice. Nine missions, about 90 minutes, on your own computer.

Every step, with its commands and what I got, is on the lab's page: https://antonputra.com/labs/llms-from-scratch/

Short on time? The 15-minute exercise is one folder up, in [../README.md](../README.md). It makes cards 1 and 2.

Nothing here is real. Our company sells tickets, it has no name, and `data.py` makes up every band, team, venue and conversation from word lists. Only the cities are real.

## What you need

- A Mac with Apple silicon and macOS 14 or newer, or Linux, or Windows with a WSL terminal, such as Ubuntu. PyTorch 2.15.0 has no build for a Mac with an Intel chip.
- Git, and Python 3.12, 3.13, 3.14 or 3.15 (I used 3.14.9), with a virtual environment for the two packages in `requirements.txt`: PyTorch 2.15.0 and NumPy 2.5.5. On Ubuntu and Debian, the virtual environment needs `python3-venv` too: `sudo apt install python3-venv`.
- About 700 MB of disk: about 650 MB for the environment, and 50 MB for what the lab writes, 7 MB of text and the models it saves.
- Nothing else. No data set, no model to download, no account, no key, and nothing to rent.

On a Mac:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Linux and in WSL, take PyTorch's CPU build first. Plain `pip` would download about 3 GB there, most of it NVIDIA's libraries, and the lab doesn't use them:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

Then make the text. Every mission needs it:

```bash
python data.py
```

A Mac with Apple silicon runs every stage on its graphics chip. Without one, every stage runs on the CPU by itself, and `--device cpu` does the same on a Mac. Everything the lab writes goes into `out/`.

## The missions

Run them in this order: each training loads the model that an earlier one saved.

| Mission | What you do | Commands |
|---|---|---|
| 1. Card 1: random numbers | Train the tokenizer, and ask a model of random numbers | `python stage03_tokens.py`, `python stage01_random.py` |
| 2. Two guessers that fall short | Count letters, then give a small network a window of three tokens | `python stage02_letters.py`, `python stage04_window.py` |
| 3. Card 2: pretraining | One correction, then 3,000 steps on the listings. Look where attention looks, and ask | `python stage05_one_step.py`, `python stage05_pretrain.py`, `python stage05_attention.py`, `python stage06_base.py` |
| 4. Card 3: conversations | Train on support conversations, and watch an answer being made, token by token | `python stage07_chat.py`, `python stage08_answer.py` |
| 5. Card 4: a calculator | A first try that fails, then the lessons that work | `python stage09_tool.py --data tool-seen --name tool-first-try`, `python stage09_tool.py` |
| 6. Card 5: the steps first, then practice | Teach it to write its steps, then let it practice with a checker | `python stage10_think.py`, `python stage11_practice.py` |
| 7. Card 6: a judge | Train a judge, practice against it alone, then with the checker kept | `python stage12_judge.py`, `python stage12_practice.py`, `python stage12_practice.py --checker --name judged-checked` |
| 8. Break the checker twice | Practice with a bug in the checker, two ways | `python stage13_loophole.py`, `python stage13_loophole.py --bug anywhere --name loophole-anywhere` |
| 9. One straight line | Teach the steps to the model that has the calculator | `python stage10_think.py --start tool --name think-chain` |

Every stage takes `--device cpu` and `--seed N`. A stage that trains takes `--name` for the model it saves and `--start` for the one it begins from.

## How the stages hang together

```text
random numbers --5--> base --7--> chat --9--> tool
                                      \--10--> think --11--> practice --12--> judged
                                                    \--13--> loophole
```

It's one model all the way. A stage loads the numbers that an earlier stage saved, trains them a little more, and saves them under a new name. The calculator, stage 9, and the steps, stage 10, are two fixes tried from the same chat model. Mission 9 puts them in one line.

## The files

| File | What it is |
|---|---|
| `model.py` | The whole model: a row of numbers for each token and each place, four layers of look, then compute, and a score for every token. Every stage trains this one file |
| `tokenizer.py` | The tokenizer: how it is trained, how text becomes token ids and back, and the ten special tokens |
| `data.py` | Makes up all the text. It also holds the written rule that stands in for people's picks in stage 12 |
| `common.py` | What the stages share: how a conversation becomes tokens, the engine that lets the model answer, with the calculator and the switch for the steps, the program that checks a total, the training loop, and one round of practice |
| `judge.py` | The second model of stage 12: the same kind of model, smaller, ending in one score |
| `stage01` to `stage13` | One stage each. Stage 3 runs before stage 1, because the model needs the tokenizer's list of tokens |
| `requirements.txt` | The two packages |

## Your digits will differ

The text files and the tokenizer are the same on every computer. The trained models are not. On my Mac mini's graphics chip, two runs with the same seed gave two different models, and the CPU gave a third. A model this small shows it in its answers: after stage 7, mine said $185 in two runs on the graphics chip, $195 in a third, and $155 on the CPU. So you get the same story, and not the same digits.

## Credits

The code here is my own, written for this video, under the repository's MIT license. The path as a whole follows [nanochat](https://github.com/karpathy/nanochat) by Andrej Karpathy, MIT license: a tokenizer, pretraining, chat fine-tuning with special tokens for the turns, an engine that works out a calculator request and puts the result into the text, and practice with a reward of 1 or 0. The lab's page lists the papers behind each idea.
