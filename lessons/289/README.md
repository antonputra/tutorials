# Networking Explained: Try It Yourself

The start of the small internet from my video: two computers and one cable, a frame sent by hand, a switch that fills its table, and the first router.

The steps are on the exercise page: https://antonputra.com/exercises/networking/

```bash
docker compose up -d --build
docker compose exec netlab bash
```

Every computer, the switch and the router is a Linux network namespace inside one container. The container has no network of its own, and it runs privileged, because it makes those namespaces.

| file | what it is |
|---|---|
| `steps/01-one-cable.sh` | a laptop and a server, one cable, no IP address |
| `steps/02-switch.sh break`, `fix` | a desktop with no free cable end; then a switch with three ports |
| `steps/03-router.sh break`, `fix` | the server in another network; then a router and a default route |
| `src/send_frame.py`, `src/recv_frame.py` | an Ethernet frame sent and read by hand |
| `up.sh [N]`, `down.sh` | the network as it stands after step N; remove it |

Clean up:

```bash
docker compose down --rmi local
```

The full lab, all twelve steps, is in [lab](lab).
