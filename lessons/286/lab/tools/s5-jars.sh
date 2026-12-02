#!/bin/bash
# s5-jars.sh: the four jars stage 5 mounts into Spark and Flink, from Maven Central into pipelines/jars/, each checked
# by SHA-256. About 700 MB, most of it the AWS SDK's bundle. They stay outside Git (pipelines/.gitignore).
# The download runs in a container, so it needs only Docker.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p pipelines/jars
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/pipelines/jars:/jars" -w /jars python:3.14.10-slim python -c '
import hashlib, os, sys, urllib.request
BASE = "https://repo1.maven.org/maven2/"
JARS = [
    ("org/apache/hadoop/hadoop-aws/3.5.0/hadoop-aws-3.5.0.jar",
     "66bd9eefb938b1a1657487324b63c13df2d8b17164a1dd24e0ef37b905bc5baa"),
    ("software/amazon/s3/analyticsaccelerator/analyticsaccelerator-s3/1.3.1/analyticsaccelerator-s3-1.3.1.jar",
     "4959a9747cbb479c73c3ffbcd479bee5b014f8b2880994585a8693fb9d24675e"),
    ("software/amazon/awssdk/bundle/2.35.4/bundle-2.35.4.jar",
     "db4b55f24ad1b4e70f17eb1717a4de76a8dadc5a27d764be7c44ff67b2c1c677"),
    ("org/apache/flink/flink-sql-connector-kafka/5.1.0-2.3/flink-sql-connector-kafka-5.1.0-2.3.jar",
     "08630bfc4bf1e82cf8d65fbdb04a97967216fc44acd4215708f9a5256fd2928a"),
]
def sha(name):
    h = hashlib.sha256()
    with open(name, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
for path, want in JARS:
    name = path.rsplit("/", 1)[1]
    if os.path.exists(name) and sha(name) == want:
        print(f"{name}: already here")
        continue
    print(f"{name}: downloading", flush=True)
    urllib.request.urlretrieve(BASE + path, name + ".part")
    if sha(name + ".part") != want:
        os.remove(name + ".part")
        sys.exit(f"{name}: wrong SHA-256, removed")
    os.replace(name + ".part", name)
    print(f"{name}: ok")
'
