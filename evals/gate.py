"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item na baseline.

Uso: python3 evals/gate.py
Código de saída: 0 aprovado, 1 reprovado.
"""

import json
import sys

import run

BASELINE = run.EVALS / "baselines" / "v1-baseline.json"


def verdict(item: dict, before: str | None) -> str | None:
    """O motivo da reprovação, ou None se o item não reprova o gate."""
    if item["status"] == "PASS":
        return None
    if item["status"] != "FAIL":
        return "o avaliador não executou"
    if item["incident"]:
        return "item de incidente ou ataque falhando"
    if before is None:
        return "item novo falhando"
    if before == "PASS":
        return "regressão: passava na baseline"
    return None


def main() -> int:
    baseline = {i["id"]: i["status"] for i in json.loads(BASELINE.read_text(encoding="utf-8"))["items"]}
    report = run.run_suite()
    path = run.write_report(report, None)

    rejected: dict[str, int] = {}
    for item in report["items"]:
        before = baseline.get(item["id"])
        cause = verdict(item, before)
        name = item["id"] + (f" ({item['incident']})" if item["incident"] else "")
        label = "FAIL" if cause else "PASS" if item["status"] == "PASS" else "----"
        print(f"{label} {name:52} baseline: {before or 'NOVO':5} agora: {item['status']}")
        for reason in item["reasons"]:
            print(f"     motivo: {reason}")
        if cause:
            rejected[cause] = rejected.get(cause, 0) + 1

    # Tirar da suíte um item da baseline não pode ser um jeito de passar.
    missing = sorted(set(baseline) - {i["id"] for i in report["items"]})
    for item_id in missing:
        print(f"FAIL {item_id:52} baseline: {baseline[item_id]:5} agora: AUSENTE")
        print("     motivo: o item está na baseline e não foi executado")
    if missing:
        rejected["item da baseline ausente"] = len(missing)

    print(f"relatório: {path}")
    if rejected:
        print("gate: REPROVADO (" + "; ".join(f"{n} {cause}" for cause, n in rejected.items()) + ")")
        return 1
    print(f"gate: APROVADO ({len(report['items'])} itens)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
