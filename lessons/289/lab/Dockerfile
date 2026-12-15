# The small internet's one image: Ubuntu 26.04 and the programs the twelve steps run.
# Start it: docker compose up -d --build (or ./run.sh for the whole pass with every capture).
FROM ubuntu:26.04
ENV DEBIAN_FRONTEND=noninteractive
# PostgreSQL's package would make a database of its own while it installs. Step 10 makes its own.
RUN mkdir -p /etc/postgresql-common \
 && echo "create_main_cluster = false" > /etc/postgresql-common/createcluster.conf \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      iproute2 iputils-ping tcpdump traceroute procps \
      python3 curl ca-certificates openssl \
      dnsmasq-base udhcpc \
      bind9 bind9-dnsutils \
      nftables conntrack \
      frr \
      haproxy apache2-utils socat netcat-openbsd \
      postgresql postgresql-client \
 && rm -rf /var/lib/apt/lists/*
ENV EVIDENCE=/evidence
WORKDIR /lab
COPY . /lab
CMD ["sleep", "infinity"]
