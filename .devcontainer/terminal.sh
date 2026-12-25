# Runs in every new terminal of the codespace.
[ -t 1 ] && [ -n "$CODESPACE_NAME" ] || return 0
_room="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
(python3 "$_room/.desk/practice.py" desk terminal > /dev/null 2>&1 &)
echo "The Desk: https://$CODESPACE_NAME-8080.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
echo "To open it, hold Command on a Mac, or Ctrl on Windows and a Chromebook, and click the address."
echo

# The first version of a copy shows the email address its owner had on GitHub at that moment, and anybody can read it. This says so, without the address, before there's any work to lose.
_who="$(timeout 3 git -C "$_room" log --max-parents=0 --format=%ae HEAD 2> /dev/null | tail -n 1)"
case "$_who" in
  "" | *@users.noreply.github.com | noreply@github.com) ;;
  *) cat << 'EOF'
STOP: your own email address is showing in this copy, and anybody can read it.
Fix it now, before you do any more work:
  1. Open https://github.com/settings/emails and switch on Keep my email addresses private.
  2. Delete this copy. On its GitHub page, click Settings. At the very bottom, click Delete this repository.
  3. Make a new copy from the project link, and start again there.
Switching it on without a new copy doesn't hide your address.

EOF
    ;;
esac
unset _who

# After a stop, the practice cloud builds itself again. A plan made in the middle of that would be wrong, so Terraform waits.
terraform() {
  local said="" n=0
  case "$1" in plan | apply | destroy | refresh | import)
    while [ $n -lt 600 ] && grep -q '"busy"' "$_room/.practice/world.json" 2> /dev/null; do
      [ -n "$said" ] || { said=1; echo "Your practice cloud is still getting ready. Terraform starts by itself when it's done."; }
      sleep 1; n=$((n + 1))
    done ;;
  esac
  command terraform "$@"
}
