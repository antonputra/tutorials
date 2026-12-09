"""Run a command in a terminal of its own, and type an answer when a text shows up. Python's standard library only.

    python3 stranger/in_terminal.py "<text to wait for>" "<keys>" [--then "<keys>"] -- <command...>

Some apps ask a person only when they run in a terminal. This gives the command a terminal, waits until the text
shows up, types the keys, and prints what the command printed, without the terminal's colour codes.
--then types more keys 25 seconds later: "/exit\\r" closes an app that waits for the next message.
In the keys, \\r is the Enter key. The command is stopped after 180 seconds.

It is how this lab's captures answer a question with nobody at the keyboard. In real use a person answers.
"""
import os
import pty
import re
import select
import sys
import time

CODES = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][0-9A-B]|\x1b[@-Z\\^_]|\r")


def keys_of(text: str) -> bytes:
    return text.replace("\\r", "\r").replace("\\x1b", "\x1b").encode()


def main():
    args = sys.argv[1:]
    if "--" not in args or len(args) < 4:
        sys.exit(__doc__)
    command = args[args.index("--") + 1:]
    wait_for, first = args[0].encode(), keys_of(args[1])
    later = keys_of(args[args.index("--then") + 1]) if "--then" in args else b""
    pid, terminal = pty.fork()
    if pid == 0:
        os.execvp(command[0], command)
    printed, typed_at, typed_later, start, stopped = b"", None, False, time.time(), False
    while True:
        if time.time() - start > 180:
            os.kill(pid, 15)
            stopped = True
            break
        ready, _, _ = select.select([terminal], [], [], 0.5)
        if ready:
            try:
                chunk = os.read(terminal, 65536)
            except OSError:
                break
            if not chunk:
                break
            printed += chunk
        if typed_at is None and wait_for in printed:
            time.sleep(1.5)
            os.write(terminal, first)
            typed_at = time.time()
        if later and typed_at and not typed_later and time.time() - typed_at > 25:
            os.write(terminal, later)
            typed_later = True
    _, status = os.waitpid(pid, 0)
    print(CODES.sub("", printed.decode("utf-8", "replace")).rstrip())
    print()
    print(f"[in_terminal.py: the text {args[0]!r} "
          f"{'showed up, and these keys were typed: ' + args[1] if typed_at else 'never showed up, and nothing was typed'}"
          f"{'; stopped after 180 seconds' if stopped else ''}]")
    sys.exit(os.waitstatus_to_exitcode(status) if not stopped else 1)


if __name__ == "__main__":
    main()
