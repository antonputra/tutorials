"""A wire tap for a stdio MCP server. Python's standard library only.

    python3 by_hand/tap.py -- python3 by_hand/server.py

Put it in front of any server's command. The app starts the tap, and the tap starts the server.
Every line the app sends goes on to the server, and every line the server answers goes back to the app, unchanged.
The tap writes a copy of each line on standard error: → for a line from the app, ← for a line from the server.
With TAP_LOG=<file> the copy goes to that file, for an app that hides what its servers print.
"""
import os
import subprocess
import sys
import threading

NOTES = open(os.environ["TAP_LOG"], "a") if os.environ.get("TAP_LOG") else sys.stderr


def copy(source, target, mark: str):
    """Pass every line on, and note it on standard error."""
    try:
        for line in source:
            NOTES.write(f"{mark} {line.rstrip(chr(10))}\n")
            NOTES.flush()
            target.write(line)
            target.flush()
        target.close()
    except (BrokenPipeError, ValueError):
        pass  # the other side is gone


def main():
    if "--" not in sys.argv:
        sys.exit(__doc__)
    command = sys.argv[sys.argv.index("--") + 1:]
    server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    threading.Thread(target=copy, args=(sys.stdin, server.stdin, "→"), daemon=True).start()
    copy(server.stdout, sys.stdout, "←")
    sys.exit(server.wait())


if __name__ == "__main__":
    main()
