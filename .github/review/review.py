"""Runs on every pull request.

1. Builds the offices as they are on main, in a fresh practice cloud.
2. Asks Terraform what the pull request would change, and posts that plan.
3. Runs the checks, and posts Kofi's review.
"""
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".desk"))
import practice  # noqa: E402

T = practice.STORY["review"]
CITY = {**practice.PLACES}
# Server, drive and night copies: dollars a month, the same numbers as the price list on the Desk.
PRICE = {"us-east-2": (30.37, 40.00, 11.50), "ca-central-1": (33.87, 44.00, 12.50), "ca-west-1": (33.87, 44.00, 12.50)}
# The front desks' own internet addresses.
HOME = {"duluth": "198.51.100.24"}
NEW_HOME = "203.0.113.57"
WORK = os.environ.get("REVIEW_WORK", "/tmp/review")


def run(args, cwd=WORK, text=None):
    return subprocess.run(args, cwd=cwd, input=text, capture_output=True, text=True)


# ---------------------------------------------------------------- Terraform
def plan(name):
    """Returns (did it work, what it printed, the plan as data)."""
    r = run(["terraform", "plan", "-no-color", "-input=false", "-out=" + name])
    if r.returncode:
        return False, clean(r.stdout + r.stderr), None
    data = json.loads(run(["terraform", "show", "-json", name]).stdout)
    return True, clean(r.stdout), data


def clean(text):
    text = re.sub(r"(?m)^.*(Refreshing state|Reading\.\.\.|Read complete).*\n?", "", text)
    text = re.sub(r"\n─+\n[\s\S]*$", "\n", text)
    return text.strip()


def offices_in(folder=WORK):
    r = run(["terraform", "console"], cwd=folder, text="jsonencode(local.offices)\n")
    try:
        return json.loads(json.loads(r.stdout.strip().splitlines()[-1]))
    except (ValueError, IndexError):
        return None


def destroyed(data):
    """Names of everything a plan would delete, with or without building a new one."""
    return [c for c in (data or {}).get("resource_changes", []) if "delete" in c["change"]["actions"]]


def short(change):
    return f"{change['type']}.{change['name']}"


def doors(data):
    """{'duluth': {'files_door': [(445, 445, '0.0.0.0/0')], 'booking_door': [...]}}"""
    out = {}
    for r in data["planned_values"].get("root_module", {}).get("resources", []):
        if r["type"] == "aws_security_group" and r["name"] in ("files_door", "booking_door"):
            rows = []
            for i in r["values"].get("ingress") or []:
                kind = str(i.get("protocol")).lower()
                lo, hi = (0, 65535) if kind in ("-1", "all") else (i["from_port"], i["to_port"]) if kind in ("tcp", "6") else (-1, -1)
                rows += [(lo, hi, c) for c in (i.get("cidr_blocks") or []) + (i.get("ipv6_cidr_blocks") or [])]
            out.setdefault(r.get("index"), {})[r["name"]] = rows
    return out


def lets(rows, port, address):
    a = ipaddress.ip_address(address)
    return any(lo <= port <= hi and a in ipaddress.ip_network(c, strict=False) for lo, hi, c in rows or [])


def lets_everyone(rows, port):
    """One visitor from one address can't stand for everybody, so this adds up all the addresses."""
    nets = [ipaddress.ip_network(c, strict=False) for lo, hi, c in rows or [] if lo <= port <= hi]
    return ipaddress.ip_network("0.0.0.0/0") in ipaddress.collapse_addresses([n for n in nets if n.version == 4])


# ---------------------------------------------------------------- what if
def what_if(name, offices):
    """Asks for a plan with a different list of offices. Nothing gets changed."""
    path = os.path.join(WORK, "whatif_override.tf.json")
    with open(path, "w") as f:
        json.dump({"locals": {"offices": offices}}, f)
    try:
        return plan(name)
    finally:
        os.remove(path)


def never_delete():
    """Returns the names on the list, and the lines that aren't a name."""
    names, odd = [], []
    with open(os.path.join(ROOT, "never-delete.txt")) as f:
        for row in f:
            row = row.split("#")[0].strip()
            m = re.match(r"^(?:resource\s+)?\"?([a-z0-9_]+)\"?[.\s]+\"?([a-z0-9_]+)\"?", row)
            if m:
                names.append(f"{m.group(1)}.{m.group(2)}")
            elif row:
                odd.append(row[:60])
    return names, odd


# ---------------------------------------------------------------- GitHub
DRY = os.environ.get("REVIEW_DRY")
EVENT = json.load(open(os.environ["GITHUB_EVENT_PATH"])) if os.environ.get("GITHUB_EVENT_PATH") and not DRY else None
REPO = os.environ.get("GITHUB_REPOSITORY", "")


def api(method, path, body=None):
    args = ["gh", "api", "-X", method, f"repos/{REPO}/{path}"]
    r = run(args + (["--input", "-"] if body is not None else []), cwd=ROOT, text=json.dumps(body) if body is not None else None)
    if r.returncode:
        raise RuntimeError(f"{method} {path}: {r.stderr.strip()} {r.stdout[:300]}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def post(checks, plan_text, verdict, words):
    result = {"checks": checks, "verdict": verdict, "words": words}
    body = "**Kofi, senior cloud engineer**\n\n" + (words or "")
    if verdict == "again" and words != T["broken"]:
        body += "\n\nWant a hint? Open the Desk, and click Hints."
    print(json.dumps(result, indent=1))
    if DRY:
        with open(DRY, "w") as f:
            json.dump({**result, "plan": plan_text, "review": body if words else None}, f, indent=1)
        return
    n, sha = EVENT["pull_request"]["number"], EVENT["pull_request"]["head"]["sha"]
    for name, ok, why in checks:
        api("POST", f"statuses/{sha}", {"state": "success" if ok else "failure", "context": name, "description": why[:139]})
    rows = plan_text.count("\n") + 1
    note = (f"<!-- the-plan -->\n**What Terraform would do**\n\n<details><summary>Show the plan ({rows} lines)</summary>\n\n"
            f"```\n{plan_text[:60000]}\n```\n\n</details>")
    old = [c for c in api("GET", f"issues/{n}/comments?per_page=100") if c["body"].startswith("<!-- the-plan -->")]
    if old:
        api("PATCH", f"issues/comments/{old[0]['id']}", {"body": note})
    else:
        api("POST", f"issues/{n}/comments", {"body": note})
    if not words:
        return
    mine = [r for r in api("GET", f"pulls/{n}/reviews?per_page=100") if r["user"]["type"] == "Bot"]
    for r in mine:
        if r["state"] == "CHANGES_REQUESTED":
            api("PUT", f"pulls/{n}/reviews/{r['id']}/dismissals", {"message": "You changed it. Looking again."})
    api("POST", f"pulls/{n}/reviews", {"commit_id": sha, "event": "REQUEST_CHANGES" if verdict == "again" else "COMMENT", "body": body})


# ---------------------------------------------------------------- the checks
def check_doors(offices, d):
    """The booking door is for everybody. The files door is for one address: the front desk's own."""
    locked_out, open_to, words = [], [], []
    front_desks = {ipaddress.ip_network(HOME.get(k, NEW_HOME)) for k in offices}
    for key, o in offices.items():
        rows, name = d.get(key, {}), o.get("sign", key)
        home = HOME.get(key, NEW_HOME)
        files = (rows.get("files_door") or []) + [r for r in rows.get("booking_door") or [] if r[0] <= 445 <= r[1]]
        others = [n for n in (ipaddress.ip_network(c, strict=False) for _, _, c in files) if n != ipaddress.ip_network(home)]
        strangers = [n for n in others if n not in front_desks]
        booking = lets_everyone(rows.get("booking_door"), 443)
        some = not booking and any(lo <= 443 <= hi and ipaddress.ip_network(c, strict=False) not in front_desks for lo, hi, c in rows.get("booking_door") or [])
        desk = lets(files, 445, home)
        if strangers:
            open_to.append(f"More than the front desk can open the patient files at {name}")
        elif others:
            open_to.append(f"Another office's address opens the patient files at {name}")
        if not booking:
            locked_out.append(f"Only some patients can book a visit at {name}" if some else f"Patients can't book a visit at {name}")
        if not desk:
            locked_out.append(f"The front desk at {name} can't open its patient files")
        # what Kofi says about it, the most serious one first
        if lets(files, 445, "192.0.2.77"):
            words.append((0, T["door_open"] if lets(rows.get("files_door"), 445, "192.0.2.77") else T["door_booking_files"]))
        elif not booking:
            words.append((1, T["door_booking_some"] if some else T["door_booking"]))
        elif not desk and str(o.get("office_line", "")).split("/")[0] != home:
            words.append((2, T["address"].format(sign=name)))
        elif not desk:
            words.append((3, T["door_locked_out"].format(sign=name)))
        elif others:
            words.append((4, T["door_extra"].format(sign=name)))
    return locked_out, open_to, min(words)[1] if words else None


# ---------------------------------------------------------------- the reason in the description
def answers(text):
    """Reads the lines that start with Monthly cost:, Turned down: and Why:"""
    text = re.sub(r"(?i)(?<=[.;,])[ \t]+(?=(?:monthly cost|turned down|why)\s*:)", "\n", text)
    out, now = {}, None
    for row in text.splitlines():
        m = re.match(r"^[\s>*_#\-\u2022\d.)]*((?:monthly\s+)?cost[^:\n]{0,20}|[^:\n]{0,20}turned\s+down|why[^:\n]{0,30}?)[*_\s]*:(.*)$", row, re.I)
        if m:
            label = m.group(1).lower()
            now = "cost" if "cost" in label else "down" if "turned" in label else "why"
            out[now] = m.group(2).strip(" *_")
        elif now and row.strip():
            out[now] += " " + row.strip()
    return out


def right_total(text, total):
    """Does the text have the right total in it, to the cent? 90.37, $90.37 and 90,37 all count."""
    whole, cents = f"{total:.2f}".split(".")
    return bool(re.search(rf"(?<![\d.,]){whole}[.,]{cents}(?!\d)", text))


def rounded_total(text, total):
    """Somebody who writes $90 or 90.4 did the sum. They only have to write the cents too."""
    return bool(re.search(rf"(?<![\d.,])(?:{int(total)}|{round(total)})(?:[.,]\d)?(?![\d]|[.,]\d)", text))


PLACE_WORDS = {"us-east-2": r"ohio|us-east-2|\busa?\b|u\.s\.|united states|america", "ca-central-1": r"montr[e\u00e9]al|ca-central-1", "ca-west-1": r"calgary|ca-west-1"}


SMALL_WORDS = set("a an the it it's its is isn't was be because cause so of in on at to for from and or but not no yes we i they that this there here has have with than as by us our my canada canadian dollar dollars month city place".split())


def names_place(text, place):
    return bool(re.search(PLACE_WORDS[place], text, re.I)) if place in PLACE_WORDS else False


def has_reason(text):
    """A reason is a few words of its own, like "Ohio is outside Canada". A place name or a price alone isn't one. A person judges if it's a good one."""
    rest = re.sub("|".join(PLACE_WORDS.values()), " ", text, flags=re.I)
    words = re.findall(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)?", rest)
    own = [w for w in words if w.lower().replace("\u2019", "'") not in SMALL_WORDS]
    return (len(words) >= 2 and bool(own)) or any(len(w) >= 5 and ord(w[0]) > 0x2E80 for w in words)


def review_new_office(key, o, others, text):
    """One thing at a time, the most serious one first."""
    place, copies = o.get("place"), o.get("copies_place")
    city = lambda p: CITY.get(p, p)
    if not str(place).startswith("ca-"):
        return "again", T["wrong_country"].format(city=city(place))
    if not str(copies).startswith("ca-"):
        return "again", T["copies_country"].format(city=city(copies))
    if place == copies:
        return "again", T["same_city"].format(city=city(place))
    try:
        mine = ipaddress.ip_network(o.get("network"))
        if mine.prefixlen != 16 or not str(mine).startswith("10."):
            raise ValueError
        for other in others:
            if mine.overlaps(ipaddress.ip_network(other["network"], strict=False)):
                return "again", T["network"].format(sign=other["sign"], network=other["network"])
    except ValueError:
        return "again", T["network_odd"].format(network=o.get("network"))
    if sorted(o.get("staff", [])) != ["mika", "sol"]:
        return "again", T["staff"]
    if " ".join(str(o.get("sign", "")).casefold().split()) != "teacup dental winnipeg":
        return "again", T["sign"].format(sign=o.get("sign"))
    said = answers(text)
    server, drive, _ = PRICE[place]
    total = server + drive + PRICE[copies][2]
    cost = said.get("cost") or text
    ask = []
    if not right_total(cost, total):
        ask.append(T["ask_cost_cents"] if rounded_total(cost, total) else T["ask_cost_wrong"] if re.search(r"\d{2,3}", said.get("cost", "") or " ".join(re.findall(r"\$\s?\d+", text))) else T["ask_cost"])
    if not any(p != place and names_place(said.get("down", ""), p) for p in PLACE_WORDS):
        ask.append(T["ask_down"])
    if not has_reason(said.get("why", "")):
        ask.append(T["ask_why"])
    if ask:
        return "again", T["ask"] + "\n\n" + "\n".join(f"{i + 1}. {q}" for i, q in enumerate(ask)) + "\n\n" + T["ask_end"]
    if place == "ca-central-1" and not re.search(r"km|kilomet|closer|farther|further|distance|near", text, re.I):
        return "good", T["office_good"] + " " + T["farther"]
    return "good", T["office_good"]


def locks_hit(out):
    """The names in Terraform's own lock messages."""
    text = " ".join(out.replace("\u2502", " ").split())
    return re.findall(r"Resource (\w+\.\w+)\S* has lifecycle\.prevent_destroy set", text)


def refused(out, what):
    """True when Terraform's own lock message names this thing. The plan above the message can name other things."""
    return what in locks_hit(out)


def safe_files(offices, key):
    """Three what-ifs, run after the pull request is applied."""
    rows, words = [], []
    keep, odd = never_delete()
    base = lambda: json.loads(json.dumps(offices))
    guard = lambda data: [c for c in destroyed(data) if short(c) in keep]
    drive = lambda data: [c for c in destroyed(data) if c["type"] == "aws_ebs_volume"]

    a = base()
    a[key]["sign"] = "Teacup Dental on Main Street"
    ok, out, data = what_if("sign", a)
    good = ok and not drive(data) and not guard(data)
    rows.append(("A new sign loses no files", good))
    if not good:
        words.append(T["if_sign"])

    b = base()
    b[key]["staff"] = sorted(b[key]["staff"] + ["june"])
    ok, out, data = what_if("hire", b)
    good = ok and not drive(data) and not guard(data)
    rows.append(("A new hire loses no files", good))
    if not good:
        if not ok and refused(out, "aws_instance.server") and not refused(out, "aws_ebs_volume.patient_drive"):
            words.append(T["if_server_locked"])
        elif ok and guard(data) and not drive(data):
            words.append(T["if_server_listed"])
        else:
            words.append(T["if_hire"])

    c = base()
    c.pop(key)
    ok, out, data = what_if("close", c)
    in_file = not ok and refused(out, "aws_ebs_volume.patient_drive")
    on_list = "aws_ebs_volume.patient_drive" in keep
    rows.append(("Nobody can delete the files", in_file and on_list))
    if not in_file:
        words.append(T["if_no_lock"])
    if not on_list:
        words.append(T["if_odd_list"].format(row=odd[0]) if odd else T["if_no_list"])
    return rows, words


def staff_and_sign(offices, key, was):
    """Did the two people get in, did everybody else stay, and is the sign right?"""
    want, t = practice.STORY["tonight"]["staff"], practice.STORY["tuesday"]
    have = [str(x).strip().lower() for x in offices[key].get("staff", [])]
    missing, extra = [n for n in want if n not in have], [n for n in have if n not in want]
    notes = []
    for n in missing:
        notes.append(T.get("no_" + n) or T["staff_gone"].format(name=n.capitalize()))
    if extra:
        notes.append(T["staff_extra"].format(name=extra[0].capitalize()))
    same = offices.get("duluth") == was.get("duluth")
    if not same:
        notes.append(T["duluth_changed"])
    staff_ok = not missing and not extra and same
    why = (f"{missing[0].capitalize()} isn't on the list" if missing else f"Nobody asked for {extra[0]}" if extra
           else "Everybody who works there is on the list" if same else "Something changed at Duluth")
    sign_ok = " ".join(str(offices[key].get("sign", "")).casefold().split()) == practice.STORY["tonight"]["sign"].casefold()
    if not sign_ok:
        notes.append(T["no_sign"])
    return [("The right staff is on the list", staff_ok, why),
            ("The new sign is in the file", sign_ok, "It says what Dr. Tate asked for" if sign_ok else f"Dr. Tate asked for {practice.STORY['tonight']['sign']}")], notes


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    base = EVENT["pull_request"]["base"]["sha"] if EVENT else os.environ["REVIEW_BASE"]
    text = f"{EVENT['pull_request']['title']}\n{EVENT['pull_request'].get('body') or ''}" if EVENT else os.environ.get("REVIEW_TEXT", "")
    head = EVENT["pull_request"]["head"]["ref"] if EVENT else os.environ.get("REVIEW_HEAD", "")
    before = run(["git", "show", f"{base}:office.tf"], cwd=ROOT).stdout if not os.environ.get("REVIEW_BASE_FILE") else open(os.environ["REVIEW_BASE_FILE"]).read()
    with open(os.path.join(ROOT, "office.tf")) as f:
        after = f.read()
    shutil.copy(os.path.join(ROOT, "practice-cloud.tf"), WORK)
    shutil.copy(os.path.join(ROOT, ".terraform.lock.hcl"), WORK)
    main_tf = os.path.join(WORK, "office.tf")
    with open(main_tf, "w") as f:
        f.write(before)

    # the offices as they are today
    practice.start_cloud()
    r = run(["terraform", "init", "-input=false", "-no-color"])
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)
    r = run(["terraform", "apply", "-auto-approve", "-input=false", "-no-color"])
    if r.returncode:
        raise SystemExit("main does not build:\n" + r.stdout + r.stderr)
    was = offices_in() or {}
    new_on_main = [k for k in was if k != "duluth"]
    t = practice.STORY["tuesday"]
    for k in new_on_main[:1]:
        if t["sign_word"] not in was[k]["sign"]:
            o = practice.look()["offices"][k]
            practice.set_staff_by_hand(o, sorted(set(o["staff"]) | {t["who"]}))

    # what the pull request would change
    with open(main_tf, "w") as f:
        f.write(after)
    ok, out, data = plan("pr")
    offices = offices_in() if ok else None
    if not ok or not offices:
        if ok:
            out = "Terraform can't find the list of offices at the top of office.tf."
        locked = locks_hit(out)
        if not locked:
            return post([("The file builds", False, "Terraform can't use this file yet")], out, "again", T["broken"])
        others = [x for x in locked if x != "aws_ebs_volume.patient_drive"]
        missing = [k for k in was if k not in (offices_in() or was)]
        if missing:
            name = missing[0].capitalize()
            return post([("The file builds", False, f"Terraform refused: {name} is missing from the list")], out, "again", T["office_gone_locked"].format(name=name))
        return post([("The file builds", False, f"Terraform refused: there's a lock on {(others or locked)[0]}")], out, "again",
                    T["blocked"].format(what=others[0]) if others else T["blocked_drive"])

    locked_out, open_to, about_doors = check_doors(offices, doors(data))
    checks = [("The file builds", True, "Terraform can read it and build it"),
              ("The right people get in", not locked_out, locked_out[0] if locked_out else "Patients can book, and each front desk can open its files"),
              ("Strangers stay out", not open_to, open_to[0] if open_to else "Only the front desk's own address can open patient files")]
    new = [k for k in offices if k != "duluth"]
    if new:
        abroad = [offices[k]["sign"] for k in new for p in ("place", "copies_place") if not str(offices[k].get(p)).startswith("ca-")]
        checks.append(("Canadian files stay in Canada", not abroad, f"{abroad[0]} keeps files outside Canada" if abroad else "The files and their copies are both in Canada"))
    keep, _ = never_delete()
    hit = [c for c in destroyed(data) if short(c) in keep]
    if keep:
        checks.append(("Nothing on the never-delete list goes", not hit, f"This would delete {hit[0]['address']}" if hit else "This pull request deletes nothing on the list"))

    gone_offices = [k for k in was if k not in offices]
    if gone_offices:
        checks.append(("Every office is still there", False, f"{gone_offices[0].capitalize()} is missing from the list"))

    if gone_offices:
        verdict, words = "again", T["office_gone"].format(name=gone_offices[0].capitalize())
    elif about_doors:
        verdict, words = "again", about_doors
    elif not new_on_main and offices.get("duluth") != was.get("duluth"):
        verdict, words = "again", T["duluth_changed"]
    elif not new_on_main and destroyed(data):
        verdict, words = "again", T["extra_destroy"].format(what=short(destroyed(data)[0]))
    elif new and not new_on_main:
        verdict, words = review_new_office(new[0], offices[new[0]], [o for k, o in offices.items() if k != new[0]], text)
    elif not new:
        line = re.search(r'resource "aws_security_group" "files_door"[\s\S]*?cidr_blocks\s*=\s*(\[.*?\])', after)
        typed = line and re.search(r"\d+\.\d+\.\d+\.\d+", line.group(1))
        verdict, words = "good", T["door_typed"] if typed else T["door_good"]
    else:
        fixing = keep or "prevent_destroy" in after or head.lower().startswith(practice.STORY["tonight"]["branch"]) or "theo" in offices[new[0]].get("staff", [])
        if not fixing:
            verdict, words = "good", None
        else:
            r = run(["terraform", "apply", "-auto-approve", "-input=false", "-no-color", "pr"])
            if r.returncode:
                raise SystemExit(r.stdout + r.stderr)
            rows, notes = safe_files(offices, new[0])
            gone = [c for c in destroyed(data) if c["type"] == "aws_ebs_volume"]
            if gone:
                notes.insert(0, T["still_loses"])
            for name, good in rows:
                checks.append((name, good, "Tested on a copy of your offices"))
            more, about = staff_and_sign(offices, new[0], was)
            checks += more
            notes = about + notes
            if notes:
                verdict = "again"
                words = T["fix_again"] + "\n\n" + "\n".join(f"{i + 1}. {x}" for i, x in enumerate(notes))
            else:
                verdict, words = "good", T["fix_good"]
    red = [note for _, good, note in checks if not good]
    if verdict == "good" and red:   # he never says merge over a red check
        verdict, words = "again", T["red_check"].format(note=red[0])
    post(checks, out, verdict, words)


if __name__ == "__main__":
    main()
