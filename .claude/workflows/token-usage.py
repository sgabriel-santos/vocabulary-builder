"""Resume o consumo de tokens de uma execução de workflow, por agente e por papel.

Uso: python3 .claude/workflows/token-usage.py [DIR_DO_WORKFLOW]
Sem argumento, usa a execução mais recente deste projeto
(~/.claude/projects/<projeto>/<sessão>/subagents/workflows/wf_*).
"""

import collections
import glob
import json
import os
import sys

# Padrões do início do prompt de cada agente do blueprint-sessions
ROLES = [
    ("implementar", "Implemente a sessão"),
    ("revisar", "Revise, como revisor independente"),
    ("corrigir", "apontou problemas a corrigir"),
    ("revisar-de-novo", "Confira se cada problema"),
    ("commitar", "Finalize a sessão"),
]


def latest_run():
    project = os.getcwd().replace("/", "-").replace(".", "-")
    runs = glob.glob(os.path.expanduser(f"~/.claude/projects/{project}/*/subagents/workflows/wf_*"))
    if not runs:
        sys.exit("Nenhuma execução de workflow encontrada; passe o diretório como argumento.")
    return max(runs, key=os.path.getmtime)


def role_of(text):
    for role, marker in ROLES:
        if marker in text:
            return role
    return "outro"


def summarize(path):
    usage = collections.Counter()
    models, seen = set(), set()
    role, start, end = None, None, None
    for line in open(path):
        event = json.loads(line)
        start = start or event.get("timestamp")
        end = event.get("timestamp") or end
        message = event.get("message") or {}
        # A primeira mensagem repete o comando do usuário; o prompt do script vem numa das seguintes
        if event.get("type") == "user" and role is None:
            role = role_of(json.dumps(message.get("content"), ensure_ascii=False))
            role = None if role == "outro" else role
        if event.get("type") != "assistant" or message.get("id") in seen:
            continue
        # Uma resposta com vários blocos aparece em várias linhas com o mesmo id e o mesmo usage
        seen.add(message.get("id"))
        models.add(message.get("model"))
        u = message.get("usage") or {}
        usage["turns"] += 1
        usage["input"] += u.get("input_tokens", 0)
        usage["cache_write"] += u.get("cache_creation_input_tokens", 0)
        usage["cache_read"] += u.get("cache_read_input_tokens", 0)
        usage["output"] += u.get("output_tokens", 0)
    return role or "outro", ",".join(sorted(filter(None, models))), (start or "")[11:16], (end or "")[11:16], usage


def weighted(u):
    # Aproximação pela proporção de preços da API (leitura de cache 0,1x, escrita 1,25x, saída 5x a entrada);
    # o peso exato no limite de uso não é público
    return u["input"] + 0.1 * u["cache_read"] + 1.25 * u["cache_write"] + 5 * u["output"]


def k(n):
    return f"{n / 1000:,.0f}k"


def main():
    run = sys.argv[1] if len(sys.argv) > 1 else latest_run()
    agents = sorted(glob.glob(os.path.join(run, "agent-*.jsonl")), key=os.path.getmtime)
    print(f"Execução: {run}\n")
    print(f"{'papel':<16} {'modelo':<18} {'horário':<12} {'passos':>6} {'cache_read':>11} {'cache_write':>11} {'saída':>8} {'ponderado':>10}")
    by_role = collections.defaultdict(collections.Counter)
    for path in agents:
        role, model, start, end, u = summarize(path)
        by_role[role].update(u)
        by_role[role]["agents"] += 1
        print(f"{role:<16} {model:<18} {start}-{end:<6} {u['turns']:>6} {k(u['cache_read']):>11} {k(u['cache_write']):>11} {k(u['output']):>8} {k(weighted(u)):>10}")

    total = sum(weighted(u) for u in by_role.values()) or 1
    print(f"\n{'papel':<16} {'agentes':>7} {'passos/agente':>13} {'ponderado':>10} {'fatia':>6}")
    for role, u in sorted(by_role.items(), key=lambda item: -weighted(item[1])):
        print(f"{role:<16} {u['agents']:>7} {u['turns'] / u['agents']:>13.0f} {k(weighted(u)):>10} {weighted(u) / total:>6.0%}")
    print(f"{'total':<16} {sum(u['agents'] for u in by_role.values()):>7} {'':>13} {k(total):>10}")


if __name__ == "__main__":
    main()
