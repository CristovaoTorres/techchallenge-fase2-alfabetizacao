"""Constrói uma camada com publicação segura.

1. Cria as tabelas novas ao lado das atuais. 2. Mede e grava as regras.
3. Só então aponta as views para elas, uma a uma. Se uma regra bloqueante falha, nenhuma é trocada.
"""
import argparse
import datetime as dt
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from alfab import bronze, qualidade, registro as ops
from alfab.athena import Athena

# No repositório, sql/ fica ao lado de src/; na Lambda, ao lado do pacote.
SQL = next(p / "sql" for p in Path(__file__).resolve().parents if (p / "sql").is_dir())
TIPOS = {"INTEGER": "bigint", "FLOAT": "double", "STRING": "string", "GEOGRAPHY": "string"}
CAMADAS = {"silver": qualidade.SILVER, "gold": qualidade.GOLD}


class Contexto:
    def __init__(self, projeto: str, exec_id: str, manifesto: dict, em_construcao: dict[str, set[str]]):
        self.projeto, self.exec_id, self.manifesto = projeto, exec_id, manifesto
        self.em_construcao = em_construcao

    def tabela(self, camada: str, nome: str) -> str:
        return f"{self.projeto}_{camada}.{nome}__{self.exec_id.lower()}"

    def resolver(self, sql: str) -> str:
        """Troca ${camada.nome}. Tabela em construção vale mais que a publicada."""

        def trocar(m):
            camada, nome = m.group(1), m.group(2)
            if camada == "comum":
                return "(\n" + self.resolver((SQL / "comum" / f"{nome}.sql").read_text(encoding="utf-8")) + ")"
            if camada == "bronze":
                run = self.manifesto["tabelas"][nome]["run_id_dados"]
                return f"(SELECT * FROM {self.projeto}_bronze.{nome} WHERE run_id = '{run}')"
            if nome in self.em_construcao.get(camada, ()):
                return self.tabela(camada, nome)
            return f"{self.projeto}_{camada}.{nome}"

        return re.sub(r"\$\{(\w+)\.(\w+)\}", trocar, sql)


def ddl_bronze(projeto: str, bucket: str, nome: str, t: dict) -> list[str]:
    colunas = ", ".join(f"`{c}` {TIPOS[tipo]}" for c, tipo in t["esquema"].items())
    base = f"s3://{bucket}/{bronze.PREFIXO}/{nome}/"
    return [
        f"CREATE EXTERNAL TABLE IF NOT EXISTS {projeto}_bronze.{nome} ({colunas}) "
        f"PARTITIONED BY (run_id string) STORED AS PARQUET LOCATION '{base}'",
        f"ALTER TABLE {projeto}_bronze.{nome} ADD IF NOT EXISTS PARTITION (run_id = '{t['run_id_dados']}') "
        f"LOCATION '{base}run_id={t['run_id_dados']}/'",
    ]


def ctas(ctx: Contexto, bucket: str, camada: str, nome: str, sql: str) -> str:
    particao = re.search(r"^-- particao: (\w+)", sql, re.M)
    extra = f", partitioned_by = ARRAY['{particao.group(1)}']" if particao else ""
    return (
        f"CREATE TABLE {ctx.tabela(camada, nome)} WITH (format = 'PARQUET', write_compression = 'ZSTD', "
        f"external_location = 's3://{bucket}/{camada}/{nome}/exec_id={ctx.exec_id}/'{extra}) AS\n{ctx.resolver(sql)}"
    )


def medir(athena, ctx: Contexto, camada: str, regras) -> tuple[list[dict], int]:
    def uma(regra):
        linhas, medida = athena.linhas(ctx.resolver(regra.sql))
        bruto = linhas[0]["valor"] if linhas else None
        valor = None if bruto is None else float(bruto)
        return {
            "exec_id": ctx.exec_id, "camada": camada, "regra": regra.nome, "severidade": regra.severidade,
            "valor": valor, "operador": regra.operador, "limite": float(regra.limite), "passou": regra.avaliar(valor),
            "justificativa": regra.justificativa, "medido_em": dt.datetime.now(dt.timezone.utc).isoformat(),
        }, medida["bytes"]

    with ThreadPoolExecutor(6) as ex:
        pares = list(ex.map(uma, regras))
    return [p[0] for p in pares], sum(p[1] for p in pares)


def contar_entrada(athena, ctx: Contexto, consultas: dict[str, str]) -> int:
    """Linhas das tabelas de origem que a camada lê, cada tabela contada uma vez."""
    texto = " ".join(consultas.values())
    while "${comum." in texto:
        texto = re.sub(r"\$\{comum\.(\w+)\}", lambda m: (SQL / "comum" / f"{m.group(1)}.sql").read_text(encoding="utf-8"), texto)
    origens = {m for m in re.findall(r"\$\{(\w+)\.(\w+)\}", texto) if m[1] not in ctx.em_construcao.get(m[0], ())}
    total = sum(ctx.manifesto["tabelas"][n]["linhas"] for c, n in origens if c == "bronze")
    outras = [f"(SELECT COUNT(*) FROM {ctx.projeto}_{c}.{n})" for c, n in sorted(origens) if c != "bronze"]
    if outras:
        total += int(athena.linhas(f"SELECT {' + '.join(outras)} AS valor")[0][0]["valor"])
    return total


def construir(camada: str, athena, s3, bucket: str, projeto: str, manifesto: dict, exec_id: str, regras=None,
              execucao: str | None = None) -> dict:
    regras = CAMADAS[camada] if regras is None else regras
    consultas = {p.stem: p.read_text(encoding="utf-8") for p in sorted((SQL / camada).glob("*.sql"))}
    ctx = Contexto(projeto, exec_id, manifesto, {camada: set(consultas)})
    registro = {
        "exec_id": exec_id, "execucao": execucao, "camada": camada, "run_id_bronze": manifesto["run_id"], "situacao": "erro", "detalhe": None,
        "iniciado_em": dt.datetime.now(dt.timezone.utc).isoformat(), "bytes_lidos": 0,
        "linhas_entrada": None, "linhas_saida": None, "tabelas": {},
    }
    inicio = time.monotonic()
    try:
        with ThreadPoolExecutor(7) as ex:
            if camada == "silver":
                def registrar(item):
                    for comando in ddl_bronze(projeto, bucket, *item):
                        athena.executar(comando)

                list(ex.map(registrar, manifesto["tabelas"].items()))
            medidas = list(ex.map(lambda i: athena.executar(ctas(ctx, bucket, camada, *i)), consultas.items()))
            registro["tabelas"] = dict(zip(consultas, ex.map(lambda m: athena.linhas_gravadas(m["id"]), medidas)))
        registro["linhas_entrada"] = contar_entrada(athena, ctx, consultas)
        registro["linhas_saida"] = sum(registro["tabelas"].values())
        registro["bytes_lidos"] += sum(m["bytes"] for m in medidas)
        resultados, lidos = medir(athena, ctx, camada, regras)
        registro["bytes_lidos"] += lidos
        ops.gravar(s3, bucket, f"ops/qualidade/{exec_id}_{camada}.json", resultados)
        registro["resultados"] = resultados
        qualidade.decidir(regras, resultados)
        for nome in consultas:
            athena.executar(f"CREATE OR REPLACE VIEW {projeto}_{camada}.{nome} AS SELECT * FROM {ctx.tabela(camada, nome)}")
        registro["situacao"] = "publicada"
    except qualidade.PipelineBloqueada as e:
        registro.update(situacao="bloqueada", detalhe=str(e))
        raise
    except Exception as e:
        registro["detalhe"] = str(e)[:1000]
        raise
    finally:
        registro["segundos"] = round(time.monotonic() - inicio, 1)
        ops.gravar(s3, bucket, f"ops/execucoes/{exec_id}_{camada}.json", [{k: v for k, v in registro.items() if k != "resultados"}])
    return registro


def main() -> int:
    import boto3

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("camada", choices=sorted(CAMADAS))
    args = ap.parse_args()
    bucket, projeto = os.environ["ALFAB_BUCKET"], os.environ.get("ALFAB_PROJETO", "alfab")
    s3 = boto3.client("s3")
    manifesto = bronze.ultimo_manifesto(s3, bucket)
    if manifesto is None:
        sys.exit("Nenhuma carga completa na Bronze. Rode alfab.bronze antes.")
    exec_id = bronze.novo_run_id(dt.datetime.now(dt.timezone.utc))
    try:
        r = construir(args.camada, Athena(boto3.client("athena"), projeto), s3, bucket, projeto, manifesto, exec_id)
    except qualidade.PipelineBloqueada as e:
        print(f"BLOQUEADA {exec_id}: {e}")
        return 2
    print(f"{r['situacao']} {exec_id} em {r['segundos']}s, {r['bytes_lidos'] / 1e6:.1f} MB lidos")
    for x in r["resultados"]:
        print(f"{'ok    ' if x['passou'] else 'FALHOU'} {x['severidade']:12}{x['regra']:34}{x['valor']} ({x['operador']} {x['limite']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
