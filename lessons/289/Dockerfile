# The exercise's one image: Ubuntu 26.04 and the four tools steps 1 to 3 use.
FROM ubuntu:26.04
RUN apt-get update \
 && apt-get install -y --no-install-recommends iproute2 iputils-ping tcpdump python3 \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /lab
COPY . /lab
CMD ["sleep", "infinity"]
