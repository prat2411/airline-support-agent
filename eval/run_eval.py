"""Run the test conversations against the real Groq API and save the scores.

Usage: python -m eval.run_eval

The free tier has a small daily limit, so finished cases are saved in a progress
file. If the limit is reached, run the same command later and it continues.
"""

import json
import tempfile
import time
from datetime import date
from pathlib import Path

import db
from agent import DEFAULT_MODEL, get_setting, run_agent

FOLDER = Path(__file__).parent
CASES_FILE = FOLDER / "cases.jsonl"
PROGRESS_FILE = FOLDER / "progress.cache.jsonl"
RESULTS_FILE = FOLDER / "results.md"
SLEEP_SECONDS = 15  # free tier: about 10 requests and 8,000 tokens per minute


def load_cases():
    lines = CASES_FILE.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def has_fact(answer, fact):
    """Check the answer, ignoring letter case, "1,200" vs "1200" and special spaces/hyphens."""
    text = answer.lower().replace(",", "").replace("\u2011", "-")
    text = " ".join(text.split())
    return fact.lower() in text


def run_case(case):
    """Play one conversation. Returns None if the API stopped answering."""
    db.DB_PATH.unlink(missing_ok=True)  # every case starts with a fresh database
    db.init_db()
    history, retries, seconds = [], 0, []
    for message in case["turns"]:
        start = time.perf_counter()
        result = run_agent(message, history)
        seconds.append(time.perf_counter() - start)
        retries += result["retries"]
        if result["status"] in ("rate_limited", "api_error"):
            print(f"Stopped: {result['answer']}")
            return None
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": result["answer"]})
        time.sleep(SLEEP_SECONDS)
    # Only the last turn is scored; earlier turns are there to build up the memory.
    return {
        "id": case["id"],
        "tools_used": result["tools_used"],
        "tools_ok": set(result["tools_used"]) == set(case["expected_tools"]),
        "fact_ok": has_fact(result["answer"], case["expected_fact"]),
        "retries": retries,
        "seconds": seconds,
        "answer": result["answer"],
    }


def write_report(rows, model):
    total = len(rows)
    tools_ok = sum(row["tools_ok"] for row in rows)
    facts_ok = sum(row["fact_ok"] for row in rows)
    seconds = [value for row in rows for value in row["seconds"]]
    lines = [
        "# Eval results",
        "",
        f"Date: {date.today()}  ",
        f"Model: {model}  ",
        f"Conversations: {total}",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Tool selection accuracy | {tools_ok}/{total} ({tools_ok / total:.0%}) |",
        f"| Answer contains expected fact | {facts_ok}/{total} ({facts_ok / total:.0%}) |",
        f"| Rate-limit retries | {sum(row['retries'] for row in rows)} |",
        f"| Average latency per message (including retry waits) | {sum(seconds) / len(seconds):.1f} s |",
        "",
        "| Case | Tools used | Tools correct | Fact found |",
        "|---|---|---|---|",
    ]
    for row in rows:
        used = ", ".join(row["tools_used"]) or "none"
        lines.append(
            f"| {row['id']} | {used} | {'yes' if row['tools_ok'] else 'NO'} "
            f"| {'yes' if row['fact_ok'] else 'NO'} |"
        )
    report = "\n".join(lines) + "\n"
    RESULTS_FILE.write_text(report, encoding="utf-8")
    print(report)


def main():
    if not get_setting("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is missing. Copy .env.example to .env and add your key.")
    model = get_setting("GROQ_MODEL", DEFAULT_MODEL)

    rows = []
    if PROGRESS_FILE.exists():
        saved = PROGRESS_FILE.read_text(encoding="utf-8").splitlines()
        rows = [json.loads(line) for line in saved]
        print(f"Continuing: {len(rows)} cases already done. Delete {PROGRESS_FILE.name} to restart.")
        if any(row["model"] != model for row in rows):
            raise SystemExit("The saved progress is from another model. Delete the file first.")
    done = {row["id"] for row in rows}

    with tempfile.TemporaryDirectory() as folder:
        db.DB_PATH = Path(folder) / "eval.db"  # never touch the real demo database
        for case in load_cases():
            if case["id"] in done:
                continue
            row = run_case(case)
            if row is None:
                raise SystemExit("Not finished. Run the same command later to continue.")
            row["model"] = model
            rows.append(row)
            with PROGRESS_FILE.open("a", encoding="utf-8") as file:
                file.write(json.dumps(row) + "\n")
            print(f"{case['id']}: tools {row['tools_ok']}, fact {row['fact_ok']}")

    write_report(rows, model)
    PROGRESS_FILE.unlink()  # finished, so the next run starts from the beginning


if __name__ == "__main__":
    main()
