"""Runs each model's code on the table, each in its own process with a time limit, and compares the number with the right one."""
import json, os, re, statistics, subprocess, sys, tempfile
from cases import cases, table
LIMIT = 12   # seconds the studio gives Inkling before it moves on
def run(code, csv):
    with tempfile.TemporaryDirectory() as t:
        open(os.path.join(t, "a.py"), "w").write(f"import pandas as pd, numpy as np\ndf = pd.read_csv({csv!r})\n{code}\nprint('\\nRESULT', float(np.asarray(result).ravel()[0]))\n")
        try: p = subprocess.run([sys.executable, "a.py"], cwd=t, capture_output=True, text=True, timeout=60, env={"PATH": os.environ["PATH"], "HOME": t, "MPLBACKEND": "Agg"})
        except subprocess.TimeoutExpired: return None, "code ran too long"
    m = re.findall(r"^RESULT (\S+)$", p.stdout, re.M)
    return (float(m[-1]), "") if m else (None, (p.stderr.strip().split("\n") or ["no result"])[-1][:100])
def main():
    d = table(); csv = os.path.abspath("table.csv"); d.to_csv(csv, index=False); right = {i: float(v) for i, _, v in cases(d)}
    rows = json.load(open("replies.json")) if os.path.exists("replies.json") else []
    for r in rows:
        if "error" in r: r.update(ok=False, why=r["error"]); continue
        m = re.search(r"```[a-zA-Z]*\n([\s\S]*?)```", r["text"]); got, why = run(m[1] if m else r["text"], csv); w = right[r["id"]]
        r.update(ok=got is not None and abs(got - w) <= max(.005 * abs(w), 1e-9), why=why or f"got {got:.6g}, right is {w:.6g}")
    L = ["# Inkling 2 Mini against the model the studio uses now", ""]
    if not rows: L.append("Nothing was tested: add the keys NVIDIA_API_KEY and GROQ_API_KEY as repository secrets, then run again.")
    else:
        L += [f"| Model | Correct | Answered | Median wait | Correct within {LIMIT} s |", "|---|---|---|---|---|"]
        for n in dict.fromkeys(r["model"] for r in rows):
            R = [r for r in rows if r["model"] == n]; a = [r["seconds"] for r in R if "error" not in r]
            L.append(f"| {n} | {sum(r['ok'] for r in R)}/{len(R)} | {len(a)}/{len(R)} | {f'{statistics.median(a):.1f} s' if a else '-'} | {sum(r['ok'] and r['seconds'] <= LIMIT for r in R)}/{len(R)} |")
        L += ["", "| Request | Model | Result | Seconds | Detail |", "|---|---|---|---|---|"] + [f"| {r['id']} | {r['model']} | {'right' if r['ok'] else 'wrong'} | {r['seconds']} | {r['why'].replace('|', '/')} |" for r in rows]
        L += ["", "Twelve requests, asked once each: a first look, not proof. Python only."]
    s = "\n".join(L); print(s); open("report.md", "w").write(s + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"): open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(s + "\n")
main()
