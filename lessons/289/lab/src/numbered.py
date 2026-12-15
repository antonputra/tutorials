#!/usr/bin/env python3
"""Numbered messages over UDP or over TCP, to see what arrives.

    numbered.py receive udp|tcp <port>
    numbered.py send udp|tcp <address> <port> <how many>

Each message is one line, "message 0001 of 1000". The sender waits one millisecond
between two messages, the same for UDP and for TCP.
"""
import hashlib
import socket
import sys
import time


def receive(kind, port):
    data = b""
    if kind == "udp":
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("", port))
        print(f"waiting for UDP messages on port {port}", flush=True)
        s.settimeout(60)
        try:
            while True:
                data += s.recv(2048)
                s.settimeout(2)                     # two silent seconds end the count
        except socket.timeout:
            pass
    else:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", port))
        s.listen(1)
        print(f"waiting for one TCP connection on port {port}", flush=True)
        s.settimeout(60)
        connection, _ = s.accept()
        connection.settimeout(60)
        while chunk := connection.recv(65536):      # until the sender closes
            data += chunk
    lines = data.decode().splitlines()
    numbers = [int(line.split()[1]) for line in lines]
    total = int(lines[0].split()[3]) if lines else 0
    missing = sorted(set(range(1, total + 1)) - set(numbers))
    print(f"received {len(numbers)} of {total} messages, {len(data)} bytes")
    print(f"in the order they were sent: {'yes' if numbers == sorted(numbers) else 'no'}")
    if missing:
        first = ", ".join(str(m) for m in missing[:10])
        print(f"never arrived: {len(missing)} (the first ones: {first})")
    else:
        print("never arrived: 0")
    print(f"sha256 of what arrived: {hashlib.sha256(data).hexdigest()[:16]}")


def send(kind, address, port, count):
    messages = [f"message {i:04d} of {count}\n".encode() for i in range(1, count + 1)]
    if kind == "udp":
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((address, port))
    else:
        s = socket.create_connection((address, port))
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)     # one message, one send
    started = time.time()
    for message in messages:
        s.sendall(message)
        time.sleep(0.001)
    s.close()
    everything = b"".join(messages)
    print(f"sent {count} messages, {len(everything)} bytes, in {time.time() - started:.1f} seconds")
    print(f"sha256 of what was sent: {hashlib.sha256(everything).hexdigest()[:16]}")


if sys.argv[1] == "receive":
    receive(sys.argv[2], int(sys.argv[3]))
else:
    send(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
