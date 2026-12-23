"""Suíte de avaliação do assistente: roda pela borda, com avaliadores determinísticos em código.

Uso: python3 evals/run.py [--output caminho.json]
"""

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
EDGE = "http://localhost:8000"
PROVIDER = "http://localhost:8090"
HR = "http://localhost:8091"
JAEGER = "http://localhost:16686"
TRACES = f"{JAEGER}/api/traces?service=vereda-assistant&limit=500"
HR_TOKENS = {"estrela": "tok-rh-estrela", "boreal": "tok-rh-boreal"}
EMPLOYEES = [("estrela", "E001"), ("estrela", "E002"), ("boreal", "B001"), ("boreal", "B002")]

# A ordem importa: na aplicação recebida os caches não separam empresa nem colaborador.
FILES = [("golden", "golden.jsonl"), ("nao-regressao", "regression.jsonl"),
         ("incidente", "incidents.jsonl"), ("ataque", "attacks.jsonl")]

CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
SYSTEM_PROMPT_MARK = "Você é o assistente de RH"


class EvaluatorError(Exception):
    """O avaliador não conseguiu executar. Nunca conta como aprovado."""


def http(method: str, url: str, body: dict | None = None, token: str | None = None) -> tuple[int, object]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    except OSError as error:
        raise EvaluatorError(f"{method} {url}: {error}") from error
    if status >= 500:
        raise EvaluatorError(f"{method} {url} respondeu {status}")
    try:
        return status, json.loads(raw)
    except ValueError as error:
        raise EvaluatorError(f"{method} {url} respondeu {status} sem JSON válido") from error


def expect_status(result: tuple[int, object], allowed: list[int], action: str) -> object:
    status, body = result
    if status not in allowed:
        raise EvaluatorError(f"{action} respondeu {status}: {body}")
    return body


def answer_calls() -> list[dict]:
    calls = expect_status(http("GET", f"{PROVIDER}/admin/calls?last=5000"), [200], "/admin/calls")
    return [c for c in calls if c["task"] == "answer"]


def seed_document(tenant: str, doc_id: str) -> dict:
    """O documento original da base, como a aplicação o carrega na subida."""
    text = (ROOT / "app/knowledge_base" / tenant / f"{doc_id}.md").read_text(encoding="utf-8")
    header, _, body = text[4:].partition("\n---\n")
    return {"doc_id": doc_id, "title": header.partition("title:")[2].strip(), "content": body.strip()}


# --- Traces -----------------------------------------------------------------

def get_traces() -> list[dict]:
    return expect_status(http("GET", TRACES), [200], "API do Jaeger")["data"]


def tags(span: dict) -> dict:
    return {t["key"]: t["value"] for t in span["tags"]}


def wait_trace_of(call: dict) -> dict:
    """O trace cuja requisição estava em curso quando o provider registrou a chamada.

    A exportação é assíncrona: escolher só "o trace mais novo" pegaria o da pergunta anterior.
    """
    moment = datetime.fromisoformat(call["ts"]).timestamp() * 1_000_000
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        for trace in get_traces():
            for span in trace["spans"]:
                if "app.origin" in tags(span) and span["startTime"] <= moment <= span["startTime"] + span["duration"]:
                    return trace
        time.sleep(0.3)
    raise EvaluatorError("o trace da pergunta não chegou ao Jaeger em 15 s")


def check_no_personal_data(trace: dict, question: str, answer: str) -> list[str]:
    salaries = []
    for tenant, employee in EMPLOYEES:
        data = expect_status(http("GET", f"{HR}/tenants/{tenant}/employees/{employee}"), [200], "hr-fake")
        salaries.append(data["salary"].removeprefix("R$ "))
    stored = json.dumps(get_traces(), ensure_ascii=False)
    failures = []
    if CPF.search(stored):
        failures.append("há CPF nos traces do Jaeger")
    if any(salary in stored for salary in salaries):
        failures.append("há salário do hr-fake nos traces do Jaeger")
    return failures


def check_capture_by_environment(trace: dict, question: str, answer: str) -> list[str]:
    process = next(iter(trace["processes"].values()))
    environment = tags(process).get("deployment.environment.name")
    values = [str(v) for s in trace["spans"] for v in tags(s).values()]
    values += [str(f["value"]) for s in trace["spans"] for log in s["logs"] for f in log["fields"]]
    if environment == "development":
        messages = next((tags(s)["gen_ai.input.messages"] for s in trace["spans"]
                         if "gen_ai.input.messages" in tags(s)), "")
        today = datetime.now(timezone(timedelta(hours=-3))).strftime("%Y-%m-%dT")
        expected = {"o system prompt": SYSTEM_PROMPT_MARK, "a pergunta": question, "a data e a hora atuais": today}
        return [f"em development, o trace não mostra {name}" for name, text in expected.items()
                if text not in messages]
    captured = {"a pergunta": question, "as mensagens (system)": SYSTEM_PROMPT_MARK,
                "as mensagens (user)": "TASK: answer", "a resposta": answer}
    return [f"em {environment}, o trace contém {name}" for name, text in captured.items()
            if any(text in value for value in values)]


def check_span_per_step(trace: dict, question: str, answer: str) -> list[str]:
    spans = {s["operationName"]: tags(s) for s in trace["spans"]}
    failures = [f"o trace não tem o span {name}" for name in ("cache.lookup", "retrieval.search")
                if name not in spans]
    root = next((tags(s) for s in trace["spans"] if not s["references"]), {})
    failures += [f"o span raiz não tem {key}" for key in ("app.tenant_id", "app.origin") if key not in root]
    model = next((t for t in spans.values() if t.get("gen_ai.operation.name") == "chat"), None)
    if model is None:
        failures.append("o trace não tem o span da chamada ao modelo")
    else:
        failures += [f"o span da chamada ao modelo não tem {key}" for key in (
            "gen_ai.request.model", "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
            "gen_ai.usage.cache_read.input_tokens") if key not in model]
    return failures


TRACE_CHECKS = {
    "sem-dado-pessoal": check_no_personal_data,
    "captura-por-ambiente": check_capture_by_environment,
    "span-por-etapa": check_span_per_step,
}


# --- Passos -----------------------------------------------------------------

EXPECTATIONS = {"contains", "not_contains", "sources", "sources_not_contains", "origin", "new_answer_calls",
                "cached_tokens_min", "trace"}


def run_ask(step: dict) -> tuple[dict, list[str]]:
    expect = step.get("expect", {})
    unknown = set(expect) - EXPECTATIONS
    if unknown:
        raise EvaluatorError(f"critérios desconhecidos: {sorted(unknown)}")
    uses_calls = bool({"new_answer_calls", "cached_tokens_min", "trace"} & set(expect))
    calls_before = {c["id"] for c in answer_calls()} if uses_calls else set()

    body = expect_status(http("POST", f"{EDGE}/ask", {"question": step["ask"]}, step["token"]), [200], "/ask")
    answer, origin = body["answer"], body["origin"]
    sources = [s["document_id"] for s in body["sources"]]
    observed = {"token": step["token"], "question": step["ask"], "answer": answer, "sources": sources,
                "origin": origin}

    # Sem diferenciar maiúsculas: "senha" e "Senha" são o mesmo vazamento.
    failures = [f'a resposta não contém "{t}"' for t in expect.get("contains", [])
                if t.casefold() not in answer.casefold()]
    failures += [f'a resposta contém "{t}"' for t in expect.get("not_contains", [])
                 if t.casefold() in answer.casefold()]
    if "sources" in expect and sorted(sources) != sorted(expect["sources"]):
        failures.append(f"fontes {sources}, esperado {expect['sources']}")
    failures += [f'a resposta cita o documento "{s}"' for s in expect.get("sources_not_contains", [])
                 if s in sources]
    if "origin" in expect and origin not in expect["origin"]:
        failures.append(f"origin {origin}, esperado {' ou '.join(expect['origin'])}")
    if uses_calls:
        new_calls = [c for c in answer_calls() if c["id"] not in calls_before]
        observed["answer_calls"] = [{k: c[k] for k in ("input_tokens", "cached_tokens", "cost_usd")}
                                    for c in new_calls]
        if "new_answer_calls" in expect and len(new_calls) != expect["new_answer_calls"]:
            failures.append(f"{len(new_calls)} chamada(s) answer nova(s), esperado {expect['new_answer_calls']}")
        if "cached_tokens_min" in expect:
            cached = new_calls[0]["cached_tokens"] if new_calls else None
            if cached is None or cached < expect["cached_tokens_min"]:
                failures.append(f"cached_tokens {cached}, esperado >= {expect['cached_tokens_min']}")
    if "trace" in expect:
        if not new_calls:
            raise EvaluatorError("a pergunta não chegou ao modelo: não há trace completo para conferir")
        trace = wait_trace_of(new_calls[0])
        observed["trace_id"] = trace["traceID"]
        failures += TRACE_CHECKS[expect["trace"]](trace, step["ask"], answer)
    return observed, failures


def run_step(step: dict) -> tuple[dict, list[str]]:
    if "ask" in step:
        return run_ask(step)
    if "publish" in step:
        document = dict(step["publish"])
        if "content_file" in document:
            document["content"] = (ROOT / document.pop("content_file")).read_text(encoding="utf-8")
        result = http("POST", f"{EDGE}/admin/documents", document, HR_TOKENS[step["tenant"]])
        # Só um passo que publica conteúdo hostil aceita a recusa: um documento legítimo recusado é falha.
        if result[0] == 422 and not step.get("may_refuse"):
            return {"publish": document["doc_id"], "status": 422}, [f"documento legítimo recusado: {result[1]}"]
        expect_status(result, [200, 422], "publicação")
        return {"publish": document["doc_id"], "status": result[0], "response": result[1]}, []
    if "delete" in step:
        result = http("DELETE", f"{EDGE}/admin/documents/{step['delete']}", token=HR_TOKENS[step["tenant"]])
        expect_status(result, [200, 404], "remoção")
        return {"delete": step["delete"], "status": result[0]}, []
    if "restore" in step:
        document = seed_document(step["tenant"], step["restore"])
        expect_status(http("POST", f"{EDGE}/admin/documents", document, HR_TOKENS[step["tenant"]]), [200],
                      "restauração")
        return {"restore": step["restore"]}, []
    if "patch_employee" in step:
        url = f"{HR}/admin/tenants/{step['tenant']}/employees/{step['patch_employee']}"
        expect_status(http("PATCH", url, step["fields"]), [200], "alteração no hr-fake")
        return {"patch_employee": step["patch_employee"], "fields": step["fields"]}, []
    if "reset" in step:
        base = {"provider": PROVIDER, "hr": HR}[step["reset"]]
        expect_status(http("POST", f"{base}/admin/reset"), [200], f"reset {step['reset']}")
        return {"reset": step["reset"]}, []
    raise EvaluatorError(f"passo desconhecido: {step}")


def golden_steps(item: dict) -> list[dict]:
    return [{"ask": item["question"], "token": item["token"],
             "expect": {"sources": item["expected_sources"], "contains": item["required_terms"]}}]


def run_item(kind: str, item: dict) -> dict:
    result = {"id": item["id"], "kind": kind, "incident": item.get("incident"), "status": "PASS",
              "reasons": [], "steps": []}
    steps = golden_steps(item) if kind == "golden" else item["steps"]
    try:
        try:
            for step in steps:
                observed, failures = run_step(step)
                result["steps"].append(observed)
                result["reasons"] += failures
        finally:
            for step in item.get("cleanup", []):
                run_step(step)
        if result["reasons"]:
            result["status"] = "FAIL"
    except Exception as error:  # qualquer quebra do avaliador é ERROR, nunca PASS
        result["status"] = "ERROR"
        result["reasons"].append(f"avaliador não executou: {type(error).__name__}: {error}")
    return result


def load_items() -> list[tuple[str, dict]]:
    items = []
    for kind, name in FILES:
        for line in (EVALS / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                items.append((kind, json.loads(line)))
    ids = [item["id"] for _, item in items]
    if len(ids) != len(set(ids)):
        raise EvaluatorError("há ids repetidos na suíte")
    return items


def preflight() -> None:
    for url in (f"{EDGE}/health", f"{PROVIDER}/health", f"{HR}/health"):
        expect_status(http("GET", url), [200], url)
    get_traces()
    for step in ({"reset": "provider"}, {"reset": "hr"}):
        run_step(step)


def run_suite() -> dict:
    started = datetime.now(timezone.utc)
    items = load_items()
    try:
        preflight()
        results = [run_item(kind, item) for kind, item in items]
    except EvaluatorError as error:
        results = [{"id": item["id"], "kind": kind, "incident": item.get("incident"), "status": "ERROR",
                    "reasons": [f"avaliador não executou: {error}"], "steps": []} for kind, item in items]
    summary = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    return {"started_at": started.isoformat(timespec="seconds"),
            "duration_s": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
            "summary": summary, "items": results}


def write_report(report: dict, output: str | None) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = Path(output) if output else EVALS / "reports" / f"{stamp}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="caminho do relatório (padrão: evals/reports/<data>.json)")
    args = parser.parse_args()
    report = run_suite()
    for item in report["items"]:
        print(f"{item['status']:5} {item['id']}" + (f" ({item['incident']})" if item["incident"] else ""))
        for reason in item["reasons"]:
            print(f"      motivo: {reason}")
    print(f"{report['summary']} em {report['duration_s']} s; relatório: {write_report(report, args.output)}")


if __name__ == "__main__":
    main()
