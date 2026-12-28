"""Empacota o código e as bibliotecas, envia ao S3 e implanta a pipeline; com --streaming, também o streaming."""
import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
from alfab.athena import Athena  # noqa: E402
from alfab.camada import Contexto  # noqa: E402

# Partes do pyarrow que a pipeline não usa; sem o corte, o pacote passa dos 250 MB da Lambda.
# libarrow_substrait parece sobra, mas o módulo principal depende dela.
SOBRAS = ("tests", "include", "src", "*flight*", "libarrow_s3*", "_s3fs*", "libarrow_gcs*", "_gcsfs*", "libarrow_azure*", "_azurefs*")


def compactar(itens: list[tuple[Path, str]]) -> bytes:
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for arquivo, nome in sorted(itens, key=lambda i: i[1]):
            # Data fixa: o mesmo conteúdo gera sempre o mesmo pacote.
            info = zipfile.ZipInfo(nome, (2026, 1, 1, 0, 0, 0))
            info.external_attr, info.compress_type = 0o644 << 16, zipfile.ZIP_DEFLATED
            z.writestr(info, arquivo.read_bytes())
    return saida.getvalue()


def codigo() -> bytes:
    itens = [(p, p.relative_to(RAIZ / "src").as_posix()) for p in (RAIZ / "src" / "alfab").rglob("*.py")]
    itens += [(p, p.relative_to(RAIZ).as_posix()) for p in (RAIZ / "sql").rglob("*.sql")]
    return compactar(itens)


def bibliotecas() -> bytes:
    pacotes = [x for x in (RAIZ / "requirements.txt").read_text().split() if not x.startswith("boto3")]
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--target", d, "--platform", "manylinux2014_x86_64",
             "--platform", "manylinux_2_28_x86_64", "--python-version", "3.13", "--implementation", "cp",
             "--only-binary=:all:", *pacotes], check=True)
        for padrao in SOBRAS:
            for p in Path(d, "pyarrow").glob(padrao):
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        return compactar([(p, f"python/{p.relative_to(d).as_posix()}") for p in Path(d).rglob("*") if p.is_file()])


def enviar(s3, bucket: str, chave: str, gerar) -> str:
    try:
        s3.head_object(Bucket=bucket, Key=chave)
    except ClientError as e:
        if e.response["Error"]["Code"] != "404":
            raise
        s3.upload_fileobj(io.BytesIO(gerar()), bucket, chave)
    return chave


def implantar(pilha: str, projeto: str, parametros: dict[str, str]) -> None:
    subprocess.run(
        [shutil.which("aws"), "cloudformation", "deploy", "--stack-name", f"{projeto}-{pilha}", "--no-fail-on-empty-changeset",
         "--template-file", str(RAIZ / "infra" / f"{pilha}.yaml"), "--tags", f"projeto={projeto}",
         "--parameter-overrides", *(f"{k}={v}" for k, v in parametros.items())], check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--agendamento", choices=["ENABLED", "DISABLED"], default="ENABLED")
    ap.add_argument("--streaming", choices=["ligado", "desligado"], help="implanta o streaming; desligado remove só o Kinesis")
    args = ap.parse_args()
    projeto = os.environ.get("ALFAB_PROJETO", "alfab")
    bucket, s3 = os.environ["ALFAB_BUCKET"], boto3.client("s3")
    papel = os.environ.get("ALFAB_PAPEL") or boto3.client("iam").get_role(RoleName="LabRole")["Role"]["Arn"]
    pacote = codigo()
    chave_codigo = enviar(s3, bucket, f"artefatos/codigo-{hashlib.sha256(pacote).hexdigest()[:16]}.zip", lambda: pacote)
    receita = (RAIZ / "requirements.txt").read_text() + repr(SOBRAS)
    chave_bibliotecas = enviar(s3, bucket, f"artefatos/bibliotecas-{hashlib.sha256(receita.encode()).hexdigest()[:16]}.zip", bibliotecas)
    comuns = {"Projeto": projeto, "PapelExecucao": papel, "ChaveCodigo": chave_codigo}
    implantar("pipeline", projeto, {**comuns, "ChaveBibliotecas": chave_bibliotecas, "ProjetoGcp": os.environ["ALFAB_GCP_PROJETO"],
                                    "EstadoAgendamento": args.agendamento})
    if args.streaming:
        implantar("streaming", projeto, {**comuns, "Stream": args.streaming})
        athena, ctx = Athena(boto3.client("athena"), projeto), Contexto(projeto, "", {}, {})
        for nome in ("silver.evento_resultado", "gold.indicador_tempo_real"):  # a segunda lê a primeira
            sql = (RAIZ / "sql" / "streaming" / f"{nome}.sql").read_text(encoding="utf-8")
            athena.executar(f"CREATE OR REPLACE VIEW {projeto}_{nome} AS {ctx.resolver(sql)}")


if __name__ == "__main__":
    main()
