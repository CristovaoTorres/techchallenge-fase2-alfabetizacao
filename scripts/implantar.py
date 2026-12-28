"""Empacota o código e as bibliotecas, envia ao S3 e implanta infra/pipeline.yaml."""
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--agendamento", choices=["ENABLED", "DISABLED"], default="ENABLED")
    args = ap.parse_args()
    projeto = os.environ.get("ALFAB_PROJETO", "alfab")
    bucket, s3 = os.environ["ALFAB_BUCKET"], boto3.client("s3")
    papel = os.environ.get("ALFAB_PAPEL") or boto3.client("iam").get_role(RoleName="LabRole")["Role"]["Arn"]
    pacote = codigo()
    chave_codigo = enviar(s3, bucket, f"artefatos/codigo-{hashlib.sha256(pacote).hexdigest()[:16]}.zip", lambda: pacote)
    receita = (RAIZ / "requirements.txt").read_text() + repr(SOBRAS)
    chave_bibliotecas = enviar(s3, bucket, f"artefatos/bibliotecas-{hashlib.sha256(receita.encode()).hexdigest()[:16]}.zip", bibliotecas)
    subprocess.run(
        [shutil.which("aws"), "cloudformation", "deploy", "--stack-name", f"{projeto}-pipeline", "--no-fail-on-empty-changeset",
         "--template-file", str(RAIZ / "infra" / "pipeline.yaml"), "--tags", f"projeto={projeto}", "--parameter-overrides",
         f"Projeto={projeto}", f"PapelExecucao={papel}", f"ChaveCodigo={chave_codigo}", f"ChaveBibliotecas={chave_bibliotecas}",
         f"ProjetoGcp={os.environ['ALFAB_GCP_PROJETO']}", f"EstadoAgendamento={args.agendamento}"], check=True)


if __name__ == "__main__":
    main()
