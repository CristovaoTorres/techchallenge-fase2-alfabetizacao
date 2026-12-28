"""Consulta no Cost Explorer o que a AWS cobrou de verdade e gera docs/finops/cobranca.md.

A AWS leva até 24 horas para lançar o uso. Cada consulta a esta API custa US$ 0,01.
"""
import argparse
import datetime as dt
from pathlib import Path

import boto3

SAIDA = Path(__file__).resolve().parents[1] / "docs" / "finops" / "cobranca.md"
br = lambda v, c: f"{v:,.{c}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--desde", default="2026-12-28")
    ap.add_argument("--ate", default=(dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=1)).isoformat(), help="dia seguinte ao último")
    a = ap.parse_args()
    ce, linhas, pagina = boto3.client("ce", region_name="us-east-1"), {}, {}
    while True:
        r = ce.get_cost_and_usage(
            TimePeriod={"Start": a.desde, "End": a.ate}, Granularity="DAILY", Metrics=["UnblendedCost", "UsageQuantity"],
            GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}, {"Type": "DIMENSION", "Key": "USAGE_TYPE"}],
            # Sem os créditos do laboratório, que zerariam a conta e esconderiam o uso.
            Filter={"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}, **pagina)
        for dia in r["ResultsByTime"]:
            for g in dia["Groups"]:
                x = linhas.setdefault(tuple(g["Keys"]), [0.0, 0.0])
                x[0] += float(g["Metrics"]["UsageQuantity"]["Amount"])
                x[1] += float(g["Metrics"]["UnblendedCost"]["Amount"])
        if not r.get("NextPageToken"):
            break
        pagina = {"NextPageToken": r["NextPageToken"]}
    if not linhas:
        print("A AWS ainda não lançou nenhum uso neste período. Tente de novo mais tarde.")
        return 1
    corpo = "\n".join(f"| {s} | `{u}` | {br(q, 4)} | {br(c, 4)} |" for (s, u), (q, c) in sorted(linhas.items(), key=lambda i: -i[1][1]))
    total = sum(c for _, c in linhas.values())
    SAIDA.write_text(f"""# O que a AWS cobrou

Gerado por `scripts/cobranca.py` em {dt.datetime.now(dt.timezone.utc):%d/%m/%Y %H:%M} UTC, com dados do Cost Explorer. Não edite à mão.

Uso de {a.desde} até antes de {a.ate}, sem descontar créditos. Inclui todos os testes e demonstrações, não só a rotina diária. Os valores são estimados pela AWS até o fechamento do mês.

**Total: US$ {br(total, 4)}**

| Serviço | Tipo de uso | Quantidade | Cobrado (US$) |
|---|---|---|---|
{corpo}
""", encoding="utf-8", newline="\n")
    print(f"{len(linhas)} itens, US$ {total:.4f}. Gravado em {SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
