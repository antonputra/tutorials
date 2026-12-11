# How LLMs Work: Try It Yourself

This is the exercise for my video about how LLMs work. You make the first two cards of the video on your own laptop. Card 1 is a model made of random numbers, and it answers with noise. Card 2 is the same model after 3,000 steps of training on ticket listings, and it writes a listing. In the video, I trained it on my Mac. Here, you train it yourself, because theory alone is not enough. It takes about 15 minutes. The page with the expected output of every step is https://antonputra.com/exercises/llms-from-scratch/.

You need Git and Python 3.12, 3.13, 3.14 or 3.15. I used 3.14.9. Check yours with `python3 --version`: the `python3` that comes with macOS is 3.9, and that's too old. The exercise puts two packages in a virtual environment: PyTorch 2.15.0 and NumPy 2.5.5. You need no account, no key and no data set: a script makes up all the text. It runs on a Mac with Apple silicon and macOS 14 or newer, on Linux, and on Windows in a WSL terminal, such as Ubuntu. PyTorch 2.15.0 has no build for a Mac with an Intel chip.

The folder has the video's code. `model.py` is the whole model, `tokenizer.py` cuts text into tokens, and `data.py` makes up the text. Each `stage` file runs one step. The numbers in their names are the full lab's, and the exercise skips some, so follow the steps here, not the numbers. Everything the scripts write goes into `out/`. The full lab, with all six cards and the two broken checkers, is in the `lab` folder next to this file, and on https://antonputra.com/labs/llms-from-scratch/.

## 1. Install PyTorch

Make a virtual environment in this folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

On Ubuntu and Debian, the first line needs one more package: `sudo apt install python3-venv`.

On a Mac, install the two packages:

```bash
pip install -r requirements.txt
```

It downloads about 155 MB, and the environment takes about 650 MB on disk.

On Linux, and in WSL on Windows, take PyTorch's CPU build first. It's a download of about 200 MB. Plain `pip` would download about 3 GB there, most of it NVIDIA's libraries, and this exercise doesn't use them:

```bash
pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

## 2. Make the text

```bash
python data.py
```

Our company sells tickets for concerts and sports, and it doesn't exist. The script makes up its 2,000 events and their 8,000 listings from one seed, in about 15 seconds. It prints a code for each file. The same seed gives the same files, so your codes match the page's. The video's question, how much are 3 tickets at $45 each, is in no file: the script checks that too.

## 3. Cut it into tokens

```bash
python stage03_tokens.py
```

A model reads numbers, not letters. This trains a tokenizer on our text: it starts from single bytes and merges the pair it sees most often, 502 times. Look at merge 9, `ickets`, and at the question: 35 characters become 9 tokens.

## 4. Card 1: random numbers

```bash
python stage01_random.py
```

The model has 908,032 numbers, and every one is random. It gives each of the 768 tokens a chance close to a blind guess, 0.13%, and it answers the question with noise. That's the first card.

## 5. One correction

```bash
python stage05_one_step.py
```

One example: a listing up to `Tickets:`, and the token that really came next, ` $9`. The model gives it a chance of 0.101%. Then every number moves a little, by one rule, and the chance is 0.566%. After 20 corrections on this one example, it's 70%.

## 6. Train: 3,000 steps

```bash
python stage05_pretrain.py
```

The same correction, 3,000 times, on 8,192 guesses each time. On my Mac mini (Apple M6, 16 GB), it took 144 seconds on the graphics chip and 338 seconds on the CPU. Yours will differ. Watch the loss fall from 6.7 to about 0.15, and watch what the model writes: noise at step 0, the shape of a listing at step 100, a whole listing at step 3,000.

With no Apple graphics chip, the scripts use the CPU by themselves. On a Mac, `--device cpu` at the end of a command does the same.

## 7. Card 2: ask the question

```bash
python stage06_base.py
```

The model doesn't answer. It goes on with the text, and the only text it knows is listings. That's the second card. Then it gets a band that is in no text, The Gentle Wagons, and writes a whole listing for it: a day, a venue and a price that nobody gave it. And for 3 tickets at $45, a total it never saw, it writes $125.

Your listing will not be mine. On the graphics chip, two runs with the same seed gave me two different models, and the CPU gave a third. The story is the same each time.

## Extra: a window of three tokens

```bash
python stage04_window.py
```

A smaller network that sees only the last three tokens. It learns the shape of a listing in seconds. But the price is six tokens back when it writes the total, so the total is right in 3 of 134 listings. The model of step 7 sees 128 tokens, and I got 133 of 134.

## 8. Clean up

Leave the virtual environment with `deactivate`. Then you can delete the `tutorials` folder. The environment, the text and the two saved models are all inside it. `pip` keeps what it downloaded in a cache of its own.

| Step | What you ask | What you get |
|---|---|---|
| 4. Card 1 | the question, to random numbers | noise |
| 5. One correction | the chance for the right token, ` $9` | from 0.101% to 0.566% |
| 6. Train | the loss, after 3,000 steps | from 6.7 to about 0.15 |
| 7. Card 2 | the question, to the trained model | no answer: one more listing |
| Extra | a listing's total, with a window of 3 tokens | right in 3 of 134 |
