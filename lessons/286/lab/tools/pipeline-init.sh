#!/bin/bash
# The team's repository, and the pipeline behind it.
#   .pipeline/tickets.git   the shared repository (what a Git server would hold), with the hook that starts the pipeline
#   .pipeline/team          a working copy: the app, its settings and its manifests. Change, commit, push.
set -euo pipefail
cd "$(dirname "$0")/.."
lab="$PWD"
rm -rf .pipeline && mkdir -p .pipeline
git init -q --bare -b main .pipeline/tickets.git
sed "s|LAB_DIR|$lab|" pipeline/post-receive > .pipeline/tickets.git/hooks/post-receive
chmod +x .pipeline/tickets.git/hooks/post-receive
git init -q -b main .pipeline/team
mkdir -p .pipeline/team/app
cp -R app/tickets app/tests app/requirements.txt app/Dockerfile app/.dockerignore .pipeline/team/app/
cp -R k8s pipeline .pipeline/team/
find .pipeline/team -name __pycache__ -prune -exec rm -rf {} +
cd .pipeline/team
git add -A
git -c user.name="The team" -c user.email="team@example.com" commit -q -m "The app as it runs today"
git remote add origin "$lab/.pipeline/tickets.git"
echo "the team's repository is ready: $(git log --oneline | wc -l | tr -d ' ') commit, in .pipeline/team"
