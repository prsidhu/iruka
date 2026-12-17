"""Run one model over gold.jsonl with prompt.txt and write Iruka prediction records.

    python3 run_model.py --backend anthropic   --model claude-haiku-5-5 --out pred.haiku.jsonl
    python3 run_model.py --backend openai      --model NAME --base-url http://localhost:8080/v1 --out pred.qwen.jsonl
    python3 run_model.py --backend claude-code --model claude-haiku-5-5 --out pred.haiku.jsonl

anthropic    the Claude Messages API; needs ANTHROPIC_API_KEY.
openai       any server that speaks /v1/chat/completions (mlx_lm.server, llama.cpp, Ollama, vLLM).
claude-code  the `claude` command in print mode, with its system prompt replaced and its tools off.
             Claude Code adds about 2,000 tokens of its own context to each call, caches the prompt, and
             leaves the model free to reason before it replies.

Standard library only. Documents already in --out are skipped, so a stopped run can be continued.
The model sees the abstract and the prompt, never the gold facts.
"""

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_TOKENS = 2000


def _post(url, body, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_anthropic(a, system, text):
    out = _post("https://api.anthropic.com/v1/messages",
                {"model": a.model, "max_tokens": MAX_TOKENS, "system": system,
                 "messages": [{"role": "user", "content": text}]},
                {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, a.timeout)
    u = out.get("usage", {})
    reply = "".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text")
    return reply, {"input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0),
                   "cache_read_tokens": u.get("cache_read_input_tokens", 0),
                   "cache_write_tokens": u.get("cache_creation_input_tokens", 0)}


def call_openai(a, system, text):
    headers = {"authorization": "Bearer " + os.environ["OPENAI_API_KEY"]} if os.environ.get("OPENAI_API_KEY") else {}
    out = _post(a.base_url.rstrip("/") + "/chat/completions",
                {"model": a.model, "max_tokens": MAX_TOKENS, "temperature": 0,
                 "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}]},
                headers, a.timeout)
    u = out.get("usage") or {}
    return out["choices"][0]["message"]["content"] or "", {
        "input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0)}


def call_claude_code(a, system, text):
    done = subprocess.run(
        ["claude", "-p", "--model", a.model, "--system-prompt", system, "--tools", "", "--strict-mcp-config",
         "--disable-slash-commands", "--no-session-persistence", "--exclude-dynamic-system-prompt-sections",
         "--output-format", "json"],
        input=text, capture_output=True, text=True, timeout=a.timeout, cwd=a.scratch)
    out = json.loads(done.stdout)
    if out.get("is_error"):
        raise RuntimeError(str(out.get("result"))[:200])
    u = out.get("usage", {})
    return out.get("result") or "", {
        "input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0),
        "cache_read_tokens": u.get("cache_read_input_tokens", 0),
        "cache_write_tokens": u.get("cache_creation_input_tokens", 0),
        # reasoning the model chose to do before replying; already counted in output_tokens
        "thinking_tokens": (u.get("output_tokens_details") or {}).get("thinking_tokens", 0)}


BACKENDS = {"anthropic": call_anthropic, "openai": call_openai, "claude-code": call_claude_code}


def parse_facts(reply):
    """The reply's JSON object -> (facts, parsed). Anything that is not a fact object is dropped."""
    start, end = reply.find("{"), reply.rfind("}")
    try:
        facts = json.loads(reply[start:end + 1])["facts"]
    except (ValueError, KeyError, TypeError):
        return [], False
    if not isinstance(facts, list):
        return [], False
    keep = []
    for f in facts:
        if isinstance(f, dict) and isinstance(f.get("span"), str) and f["span"]:
            name = f.get("name")
            keep.append({"type": str(f.get("type")), "span": f["span"],
                         "name": name if isinstance(name, str) and name else None})
    return keep, True


def run_one(a, system, call, rec):
    t0, last = time.time(), None
    for attempt in range(a.retries + 1):
        try:
            reply, usage = call(a, system, rec["text"])
            break
        except (urllib.error.URLError, subprocess.SubprocessError, RuntimeError, ValueError, KeyError, OSError) as e:
            last = e
            time.sleep(2 * (attempt + 1))
    else:
        raise RuntimeError("document failed after %d tries: %s" % (a.retries + 1, last))
    facts, parsed = parse_facts(reply)
    usage["wall_ms"] = int(1000 * (time.time() - t0))
    return {"id": rec["id"], "model_id": a.model_id or a.model, "facts": facts, "usage": usage,
            "reply_parsed": parsed}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--backend", required=True, choices=sorted(BACKENDS))
    ap.add_argument("--model", required=True)
    ap.add_argument("--model-id", help="the id written on each record; defaults to --model")
    ap.add_argument("--out", required=True)
    ap.add_argument("--gold", default=os.path.join(HERE, "gold.jsonl"))
    ap.add_argument("--base-url", default="http://localhost:8080/v1")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--limit", type=int, help="only the first N documents")
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--scratch", default=None, help="claude-code: the directory to run the command in")
    a = ap.parse_args(argv)
    if a.backend == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("run_model: set ANTHROPIC_API_KEY for the anthropic backend")
    with open(os.path.join(HERE, "prompt.txt"), encoding="utf-8") as fh:
        system = fh.read().strip()
    with open(a.gold, encoding="utf-8") as fh:
        docs = [json.loads(line) for line in fh if line.strip()][:a.limit]
    done = set()
    if os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as fh:
            done = {json.loads(line)["id"] for line in fh if line.strip()}
    todo = [d for d in docs if d["id"] not in done]
    call, unparsed = BACKENDS[a.backend], 0
    with open(a.out, "a", encoding="utf-8", newline="\n") as fh, \
            concurrent.futures.ThreadPoolExecutor(a.workers) as pool:
        for n, rec in enumerate(pool.map(lambda d: run_one(a, system, call, d), todo), 1):
            unparsed += not rec["reply_parsed"]
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            if n % 25 == 0 or n == len(todo):
                print("%d/%d done, %d replies not parsed" % (n, len(todo), unparsed), file=sys.stderr)
    order = {d["id"]: i for i, d in enumerate(docs)}
    with open(a.out, encoding="utf-8") as fh:
        recs = sorted((json.loads(line) for line in fh if line.strip()), key=lambda r: order.get(r["id"], len(order)))
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        for rec in recs:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({"wrote": a.out, "documents": len(recs),
                      "replies_not_parsed": sum(not r["reply_parsed"] for r in recs)}, indent=2))


if __name__ == "__main__":
    main()
