"""Roda o Kafka uma vez em uma EC2 temporária e compara com o que o Kinesis faz neste projeto.

A máquina não aceita conexões de entrada, grava o resultado no S3 e se apaga sozinha, mesmo se algo falhar.
Os eventos são simulados, com repetidos e inválidos, e passam pela mesma validação do consumidor do Kinesis.
"""
import datetime as dt
import json
import os
import random
import sys
import time
from collections import Counter

import boto3
import simular_eventos as sim

from alfab.eventos import carregar_municipios, validar

VERSAO = "4.2.2"
bucket = os.environ["ALFAB_BUCKET"]
ec2, s3, ssm = boto3.client("ec2"), boto3.client("s3"), boto3.client("ssm")

MAQUINA = r"""#!/bin/bash
shutdown -h +15   # limite de segurança: a máquina se apaga em 15 minutos aconteça o que acontecer
S3=s3://@BUCKET@/@PREFIXO@
cd /opt; exec > /opt/log.txt 2>&1
fim() { aws s3 cp /opt/log.txt $S3/log.txt; shutdown -h now; }
trap fim EXIT
set -ex
dnf install -y -q java-17-amazon-corretto-headless
curl -sfO --retry 5 --retry-all-errors https://dlcdn.apache.org/kafka/@VERSAO@/kafka_2.13-@VERSAO@.tgz
curl -sf --retry 5 --retry-all-errors https://dlcdn.apache.org/kafka/@VERSAO@/kafka_2.13-@VERSAO@.tgz.sha512 | cut -d: -f2 | tr -d ' \n' | tr A-F a-f > esperado
[ "$(sha512sum kafka_2.13-@VERSAO@.tgz | cut -d' ' -f1)" = "$(cat esperado)" ]
tar xzf kafka_2.13-@VERSAO@.tgz; cd kafka_2.13-@VERSAO@
sed -i 's#^log.dirs=.*#log.dirs=/opt/dados#' config/server.properties
# Uma partição interna basta para uma demonstração; as 50 padrão atrasam a primeira leitura.
echo offsets.topic.num.partitions=1 >> config/server.properties
bin/kafka-storage.sh format --standalone -t "$(bin/kafka-storage.sh random-uuid)" -c config/server.properties
export KAFKA_HEAP_OPTS="-Xmx512M -Xms512M"
B="--bootstrap-server localhost:9092"
iniciar() { bin/kafka-server-start.sh -daemon config/server.properties
  for i in $(seq 40); do KAFKA_HEAP_OPTS=-Xmx128M bin/kafka-topics.sh $B --list && return; sleep 2; done; return 1; }
iniciar
export KAFKA_HEAP_OPTS=-Xmx256M
R=/opt/resultado; mkdir $R
ler() { bin/kafka-console-consumer.sh $B --topic alfab-eventos --group $1 --from-beginning --timeout-ms 20000 \
  --formatter-property print.partition=true --formatter-property print.offset=true --formatter-property print.key=true --formatter-property key.separator='|' > $R/$1.txt || true; }
bin/kafka-topics.sh $B --create --topic alfab-eventos --partitions 3 --replication-factor 1
aws s3 cp $S3/eventos.txt eventos.txt
bin/kafka-console-producer.sh $B --topic alfab-eventos --reader-property parse.key=true --reader-property key.separator='|' < eventos.txt
ler consumidor
bin/kafka-consumer-groups.sh $B --describe --group consumidor > $R/grupo.txt
bin/kafka-console-consumer.sh $B --topic alfab-eventos --group consumidor --timeout-ms 20000 > $R/mesmo_grupo.txt || true
ler releitura
pkill -9 -f kafka.Kafka; sleep 2
if KAFKA_HEAP_OPTS=-Xmx128M timeout 12 bin/kafka-topics.sh $B --list; then echo no_ar > $R/queda.txt; else echo fora_do_ar > $R/queda.txt; fi
KAFKA_HEAP_OPTS="-Xmx512M -Xms512M" iniciar
ler depois_da_queda
aws s3 cp --recursive $R $S3/resultado/
touch /opt/ok; aws s3 cp /opt/ok $S3/resultado/ok
"""


def gerar(rodada: str) -> tuple[list[str], int, Counter]:
    rng, municipios, linhas, motivos = random.Random(7), sim.base_municipios(20), [], Counter()
    unicos = 0
    for i in range(300):
        e = sim.evento(rng, rodada, i, rng.choice(municipios))
        if rng.random() < 0.05:
            motivo = rng.choice(sorted(sim.DEFEITOS))
            motivos[motivo] += 1
            corpo = sim.DEFEITOS[motivo](e)
        else:
            unicos += 1
            corpo = json.dumps(e)
        linhas += [f"{e['id_aluno']}|{corpo}"] * (2 if rng.random() < 0.05 and corpo == json.dumps(e) else 1)
    return linhas, unicos, motivos


def main() -> int:
    rodada = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")
    prefixo = f"demo/kafka/{rodada}"
    linhas, unicos, motivos = gerar(rodada)
    s3.put_object(Bucket=bucket, Key=f"{prefixo}/eventos.txt", Body=("\n".join(linhas) + "\n").encode())
    imagem = ssm.get_parameter(Name="/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64")["Parameter"]["Value"]
    dados = MAQUINA.replace("@BUCKET@", bucket).replace("@PREFIXO@", prefixo).replace("@VERSAO@", VERSAO)
    r = ec2.run_instances(
        ImageId=imagem, InstanceType="t3.small", MinCount=1, MaxCount=1, UserData=dados,
        IamInstanceProfile={"Name": "LabInstanceProfile"}, InstanceInitiatedShutdownBehavior="terminate",
        CreditSpecification={"CpuCredits": "standard"}, MetadataOptions={"HttpTokens": "required"},
        TagSpecifications=[{"ResourceType": t, "Tags": [{"Key": "projeto", "Value": "alfab"}, {"Key": "Name", "Value": "alfab-demo-kafka"}]}
                           for t in ("instance", "volume")])
    maquina, inicio = r["Instances"][0]["InstanceId"], time.time()
    print(f"Kafka {VERSAO} em uma EC2 t3.small temporária, {rodada}", flush=True)
    estado = lambda: ec2.describe_instances(InstanceIds=[maquina])["Reservations"][0]["Instances"][0]["State"]["Name"]
    time.sleep(5)
    try:
        while estado() not in ("shutting-down", "terminated"):
            if time.time() - inicio > 900:
                raise RuntimeError("a máquina não terminou em 15 minutos")
            time.sleep(5)
    finally:
        ec2.terminate_instances(InstanceIds=[maquina])
        ec2.get_waiter("instance_terminated").wait(InstanceIds=[maquina], WaiterConfig={"Delay": 5})
    segundos = time.time() - inicio
    baixar = lambda n: s3.get_object(Bucket=bucket, Key=f"{prefixo}/{n}")["Body"].read().decode()
    try:
        baixar("resultado/ok")
    except s3.exceptions.NoSuchKey:
        print(baixar("log.txt")[-3000:])
        return 1
    ler = lambda n: [x.split("|", 3) for x in baixar(f"resultado/{n}.txt").splitlines() if x.startswith("Partition")]
    lidos, relidos, apos_queda = ler("consumidor"), ler("releitura"), ler("depois_da_queda")
    conhecidos = carregar_municipios(sim.athena, sim.projeto)
    vistos, achados = set(), Counter()
    for *_, corpo in lidos:
        e, motivo = validar(corpo, conhecidos)
        if motivo:
            achados[motivo] += 1
        else:
            vistos.add(e["evento_id"])
    particoes: dict[str, set] = {}
    for p, _, chave, _ in lidos:
        particoes.setdefault(chave, set()).add(p)
    posicoes: dict[str, list] = {}
    for p, o, *_ in lidos:
        posicoes.setdefault(p, []).append(int(o.split(":")[1]))
    # Colunas: GROUP TOPIC PARTITION CURRENT-OFFSET LOG-END-OFFSET LAG
    grupo = [x.split() for x in baixar("resultado/grupo.txt").splitlines() if x.split()[1:2] == ["alfab-eventos"]]
    provas = [
        ("Eventos enviados e lidos", len(linhas), len(lidos)),
        ("Inválidos, com os motivos esperados", dict(sorted(motivos.items())), dict(sorted(achados.items()))),
        ("Alunos únicos depois de remover repetidos", unicos, len(vistos)),
        ("Partições usadas", 3, len(posicoes)),
        ("Mesma chave sempre na mesma partição", True, bool(particoes) and all(len(v) == 1 for v in particoes.values())),
        ("Ordem mantida dentro de cada partição", True, bool(posicoes) and all(v == sorted(v) for v in posicoes.values())),
        ("Posição do grupo: eventos já lidos", len(linhas), sum(int(g[3]) for g in grupo)),
        ("Posição do grupo: eventos por ler (LAG)", 0, sum(int(g[5]) for g in grupo) if grupo else None),
        ("Mesmo grupo lendo de novo: nada repetido", 0, len(baixar("resultado/mesmo_grupo.txt").splitlines())),
        ("Outro grupo relê tudo desde o início", len(linhas), len(relidos)),
        ("Servidor derrubado à força", "fora_do_ar", baixar("resultado/queda.txt").strip()),
        ("Eventos preservados depois de reiniciar", len(linhas), len(apos_queda)),
    ]
    for nome, esperado, achado in provas:
        print(f"{'ok    ' if esperado == achado else 'FALHOU'} {nome}: esperado {esperado}, encontrado {achado}")
    print("\nAtraso do grupo (LAG) por partição:\n" + "\n".join(x.rstrip() for x in baixar("resultado/grupo.txt").splitlines() if x.strip()))
    print(f"\nMáquina: {segundos:.0f} s entre criar e apagar. Estado final: {estado()}")
    discos = ec2.describe_volumes(Filters=[{"Name": "tag:Name", "Values": ["alfab-demo-kafka"]}])["Volumes"]
    print(f"Discos restantes: {len(discos)}")
    return 0 if all(e == a for _, e, a in provas) and not discos else 1


if __name__ == "__main__":
    sys.exit(main())
