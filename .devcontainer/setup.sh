#!/bin/bash
# Runs once, when the codespace is made. It takes about two minutes.
set -e
pip install -q --disable-pip-version-check -r .devcontainer/requirements.txt
mkdir -p "$TF_PLUGIN_CACHE_DIR"
git config --global push.autoSetupRemote true
git config --global advice.detachedHead false
# This project is public. Your commits show your GitHub username and GitHub's private address for you, not your real name or email.
if [ -n "$GITHUB_USER" ]; then
  id=$(gh api "users/$GITHUB_USER" -q .id 2> /dev/null || true)
  git config --global user.name "$GITHUB_USER"
  git config --global user.email "${id:+$id+}$GITHUB_USER@users.noreply.github.com"
fi
for d in . flower-shop; do (cd "$d" && terraform init -input=false -no-color > /dev/null); done
echo ". '$PWD/.devcontainer/terminal.sh'" >> ~/.bashrc
echo "Ready."
