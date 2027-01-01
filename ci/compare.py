"""Run the examples of both changes, and many more values, on develop and on the changed programs."""
import datetime, json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

develop, tags, time, rc = map(os.path.abspath, sys.argv[1:5])
NT = os.name == "nt"
root = tempfile.mkdtemp()
PY = sys.executable
ECHO = "import json, sys\nlines = sys.stdin.readlines()\nprint(json.dumps(json.loads(lines[-1])))\n"
bad = []

def home(name, hooks=False):
    d = os.path.join(root, name); os.makedirs(d + "/data/hooks")
    with open(d + "/rc", "w") as f:
        f.write("confirmation=no\nnews.version=99.0.0\n")
    for h in ("on-add", "on-modify") if hooks else ():
        p = f"{d}/data/hooks/{h}"
        with open(p + "-echo.py" if NT else p, "w", newline="\n") as f:
            f.write(f"#!{PY}\n" + ECHO)
        if NT:
            os.rename(p + "-echo.py", f"{d}/{h}-echo.py")
            with open(p + ".bat", "w", newline="\r\n") as f:
                f.write(f'@"{PY}" "{d}/{h}-echo.py"\n')
        else:
            os.chmod(p, 0o755)
    return d

def run(task, d, *args, text=None):
    e = dict(os.environ, HOME=d, USERPROFILE=d, TASKRC=d + "/rc", TASKDATA=d + "/data", TZ="EST5EDT")
    try:
        p = subprocess.run([task, *args], env=e, cwd=rc, input=(text or "").encode(), capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "timeout", "", ""
    dec = lambda b: b.decode("utf-8", "replace").replace("\r\n", "\n").strip()
    return p.returncode, dec(p.stdout), dec(p.stderr)

def want(what, got, expected):
    ok = got == expected
    print(("ok   " if ok else "WRONG"), what, "->", ascii(got), "" if ok else "expected " + ascii(expected))
    if not ok: bad.append(what)

print("## example with the hook")
hooks_run = True
for name, b, tag, n in (("develop", develop, r"b\u00fcro", "0"), ("tags", tags, "b\u00fcro", "1")):
    d = home("hook-" + name, True)
    r = run(b, d, "add", "Call", "the", "landlord", "+b\u00fcro")
    if r[0] != 0:
        hooks_run = False
        print("hooks don't work here:", name, r); continue
    want(f"{name}: _get 1.tags", run(b, d, "_get", "1.tags")[1], tag)
    want(f"{name}: +b\u00fcro count".encode("ascii", "replace").decode(), run(b, d, "+b\u00fcro", "count")[1], n)
if hooks_run:
    d = home("heal", True); run(develop, d, "add", "x", "+b\u00fcro")
    run(tags, d, "1", "modify", "-b\u00fcro", "+home"); want("old tag survives one removal", run(tags, d, "_get", "1.tags")[1], "b\u00fcro,home")
    run(tags, d, "1", "modify", "-b\u00fcro"); want("and is gone after the second", run(tags, d, "_get", "1.tags")[1], "home")
    d = home("typed", True); run(tags, d, "add", "x", "+dept\\u2026"); want("typed tag is decoded", run(tags, d, "_get", "1.tags")[1], "dept\u2026")

print("## tags: import, export, import again")
T = ["b\u00fcro", "\u0639\u0645\u0644", "\u0434\u043e\u043c", "\u5bb6", "plain", "a/b", "\U0001f980", "ok\u200dx", "foo\\new", 'a"b', "x\\u00fcy", "\u00fcber_gr\u00f6\u00dfe", "\uff46ull", "\\u0000z", "work\\urgent", "a\\u12", "a\\u002cb", "a\\u0020b", "caf\u00e9\u0301", "\u0935\u093f"]
def tagrow(i):
    t, row = T[i], []
    for n, b in (("develop", develop), ("tags", tags)):
        d = home(f"i{i}{n}"); r = run(b, d, "import", "-", text=json.dumps([{"description": "x", "tags": [t]}]))
        raw = '[{"description":"x","tags":["%s"]}]' % t.replace('"', '\\"')
        u = home(f"u{i}{n}"); run(b, u, "import", "-", text=raw)
        ex = run(b, d, "export")[1]; d2 = home(f"r{i}{n}"); run(b, d2, "import", "-", text=ex)
        row += [r[0], run(b, d, "_get", "1.tags")[1], run(b, u, "_get", "1.tags")[1], run(b, d2, "_get", "1.tags")[1]]
        if hooks_run:
            h = home(f"h{i}{n}", True); run(b, h, "add", "x", "+" + t); run(b, h, "1", "modify", "pri:H"); row.append(run(b, h, "_get", "1.tags")[1])
    return "TAG " + ascii(t) + " " + ascii(row)
with ThreadPoolExecutor(4) as x:
    print("\n".join(x.map(tagrow, range(len(T)))))

print("## dates: the examples")
d = home("dates"); day = datetime.date.today()
def due(b, v, *o, d=None):
    d = d or tempfile.mkdtemp(dir=root)
    if not os.path.exists(d + "/rc"):
        os.makedirs(d + "/data"); open(d + "/rc", "w").write("confirmation=no\nnews.version=99.0.0\n")
    r = run(b, d, *o, "add", "x", "due:" + v)
    return (run(b, d, "_get", "1.due")[1] if r[0] == 0 else "ERROR " + r[2].split("\n")[-1])
err = lambda v: f"ERROR '{v}' is not a valid date in the 'Y-M-D' format."
for v, old, new in (("2027-01-05 10:00", "2027-01-05T00:00:00", "2027-01-05T10:00:00"), ("2027-01-05 10:00:30", "2027-01-05T00:00:00", "2027-01-05T10:00:30"),
    ("2027-01-05 9am", "2027-01-05T00:00:00", "2027-01-05T09:00:00"), ("2027-01-05 10:30pm", "2027-01-05T00:00:00", "2027-01-05T22:30:00"),
    ("2027-01-05T10:00", "2027-01-05T10:00:00", "2027-01-05T10:00:00"), ("2027-03-14 02:30", "2027-03-14T00:00:00", "2027-03-14T03:30:00"), ("2027-11-07 10:00", "2027-11-07T00:00:00", "2027-11-07T10:00:00")):
    want(f"develop {v}", due(develop, v), old); want(f"time {v}", due(time, v), new)
for v in ("Jan 5", "eod 10:00", "2027-01-05T10:00 11:00", "9am tomorrow", "2027-01-05 10:30 am", "tomorrow x", "9999-W52-6 10:00"):
    want(f"time {v}", due(time, v), err(v))
for v, t in (("tomorrow 10:00", "10:00"), ("monday 9am", "09:00"), ("tomorrow@10:00", "00:00"), ("tomorrow+10h", "10:00")):
    a, b = due(develop, v), due(time, v)
    want(f"time {v}: same day as develop, at {t}", (b[:10] == a[:10], b[11:16]), (True, t))
want("dateformat with a time", due(time, "2027-01-05 10:00", "rc.dateformat=Y-M-D H:N"), "2027-01-05T10:00:00")
d = home("filter"); run(time, d, "add", "x", "due:2027-01-05 10:00")
want("filter with a space", run(time, d, "due.before:2027-01-06 10:00", "count")[1], "0"); want("filter with T", run(time, d, "due.before:2027-01-06T10:00", "count")[1], "1")

print("## dates: many values, develop against time")
V = """today|tomorrow|tomorrow |  tomorrow|tomorrow 10:00|tomorrow T10:00|tomorrow at 10|tomorrow@10:00|tomorrow+10h|tomorrow + 10h|tomorrow+10:00|tomorrow	10:00|tomorrow, 10:00|tomorrow 10am|tomorrow morning|monday|monday 9am|next monday|friday 17:00|friday + 17h|fri 5pm|eom|eom - 1 day|eom 5pm|eod|som + 3 days|later|someday maybe|easter|3 days|3d|in 3 days|3 days ago|2 weeks|2 weeks 3 days|1 week|1 month|now + 3 days|now 5|PT2H30M|noon|tomorrow noon
1st|15th|15th 10:00|3rd of january|Jan 5|January 5 2027|5 Jan|Jan 5, 2027|2027-01-05|2027-01-05 10:00|2027-01-05 10:00:00|2027-01-05T10:00|2027-01-05T10:00Z|2027-01-05T10:00:00+03:00|2027-01-05T10:00:00 +0300|2027-01-05 10:00:00Z|2027-01-05T10:00:00.123Z|2027-01-05 + 10h|2027-01-05 - 1 week|20270105|20270105T100000Z|20270105 1000|2027-W01-2|2027-W01-2 10:00|2027-005|2027-005 9|2027-1-5|2027-01-05  |2027-01-05 (Tue)|2027-02-30|2027-02-30 10:00|2027-03-14 02:30|2027-11-07 01:30|2027-11-07 10:00
1/5/2027|1/5/2027 10:00|5.1.2027|5.1.2027 10:00|2027/01/05 10:00|1798750000|1798750000 x|10:00|10:30 am|10:30am|10am|17:00 tomorrow|10:00 + 1 day|10:00 Z|due|due - 3 days|due 10:00|(tomorrow + 10h)|( tomorrow 10:00 )|tomorrow and 10:00|true|foo|foo bar|today today|\u063a\u062f\u0627|tomorrow \u063a\u062f\u0627|0|-1|5 5|2027|2027 01 05|2027-01""".replace("\n", "|").split("|")
def one(j):
    f, v = j
    a, b = (due(x, v, "rc.dateformat=" + f) for x in (develop, time))
    # Dates near today are written as the number of days from today, so every system gives the same text.
    def rel(s):
        m = re.fullmatch(r"(\d{4}-\d\d-\d\d)T(.*)", s)
        if not m or re.search(r"2027|17987", v): return s
        try: return f"{(datetime.date.fromisoformat(m[1]) - day).days:+d}d {m[2]}"
        except ValueError: return s
    same = a[:15] == b[:15]
    return f"DATE {f} {ascii(v)} " + ("same" if same else ascii(rel(a)) + " -> " + ascii(rel(b)))
J = [(f, v) for f in ("Y-M-D", "m/d/Y", "D.M.Y", "Y-M-D H:N", "b d, Y", "d") for v in V]
with ThreadPoolExecutor(4) as x:
    o = list(x.map(one, J))
print("\n".join(l for l in o if not l.endswith(" same"))); print("#", len(o), "compared,", sum(l.endswith(" same") for l in o), "the same")
print("RESULT", "all expected" if not bad else f"{len(bad)} WRONG: {bad}")
sys.exit(bool(bad))
