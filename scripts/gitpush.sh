#!/usr/bin/env bash
# usage: gitpush.sh "msg" path1 [path2 ...]   (matrix jobs ek saath push karein to rebase+retry)
set -e
msg="$1"; shift
git config user.name "video-bot"
git config user.email "video-bot@users.noreply.github.com"
git add -f "$@"
if git diff --cached --quiet; then echo "nothing to commit"; exit 0; fi
git commit -m "$msg"
for i in 1 2 3 4 5 6; do
  if git pull --rebase origin "${GITHUB_REF_NAME}" && git push origin "HEAD:${GITHUB_REF_NAME}"; then exit 0; fi
  sleep $((RANDOM % 8 + 3))
done
echo "push failed"; exit 1
