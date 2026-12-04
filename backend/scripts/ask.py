"""Client en ligne de commande de la route de chat. Plusieurs questions = une conversation.

Usage : docker compose exec backend python -m scripts.ask [--raw] <collection> "question" ["suivi"...]
  --raw : affiche le flux SSE brut, chaque ligne précédée du temps écoulé.
"""

import json
import sys
import time
import urllib.request

from app import config

URL = "http://localhost:8000/api/collections/{}/chat"


def ask(slug: str, question: str, history: list, raw: bool) -> str:
    request = urllib.request.Request(
        URL.format(slug),
        data=json.dumps({"question": question, "history": history}).encode(),
        headers={"Content-Type": "application/json", "X-Access-Code": config.ACCESS_CODE},
    )
    started, name, sources, answer, info = time.perf_counter(), "", [], "", ""
    with urllib.request.urlopen(request, timeout=180) as response:
        for line in response:
            line = line.decode().rstrip("\n")
            if raw and line:
                print(f"{time.perf_counter() - started:6.2f}s  {line[:150]}", flush=True)
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
                if name == "sources":
                    sources = data
                elif name == "token":
                    answer += data
                else:
                    info = f"{name} : {data}"
    if not raw:
        print(f"\nQuestion : {question}\nRéponse  : {answer}")
        for s in sources:
            if f"[{s['n']}]" in answer:
                print(f"  [{s['n']}] {s['document']} p.{s['page']} : {s['excerpt'][:80]}...")
        print(f"  ({len(sources)} sources transmises) {info}")
    return answer


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--raw"]
    if len(args) < 2:
        sys.exit(__doc__)
    history: list = []
    for question in args[1:]:
        answer = ask(args[0], question, history, "--raw" in sys.argv)
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


if __name__ == "__main__":
    main()
