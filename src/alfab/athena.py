"""Executa SQL no Athena e mede tempo e bytes lidos."""
import time


class ConsultaFalhou(RuntimeError):
    pass


class Athena:
    def __init__(self, cliente, workgroup: str, espera: float = 0.7, limite_segundos: int = 600):
        self.cliente, self.workgroup = cliente, workgroup
        self.espera, self.limite = espera, limite_segundos

    def executar(self, sql: str) -> dict:
        qid = self.cliente.start_query_execution(QueryString=sql, WorkGroup=self.workgroup)["QueryExecutionId"]
        fim = time.monotonic() + self.limite
        while True:
            q = self.cliente.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
            estado = q["Status"]["State"]
            if estado == "SUCCEEDED":
                e = q.get("Statistics", {})
                return {"id": qid, "bytes": e.get("DataScannedInBytes", 0), "ms": e.get("TotalExecutionTimeInMillis", 0)}
            if estado in ("FAILED", "CANCELLED"):
                raise ConsultaFalhou(f"{q['Status'].get('StateChangeReason', estado)} (consulta {qid})")
            if time.monotonic() > fim:
                self.cliente.stop_query_execution(QueryExecutionId=qid)
                raise ConsultaFalhou(f"passou de {self.limite}s e foi cancelada (consulta {qid})")
            time.sleep(self.espera)

    def linhas_gravadas(self, qid: str) -> int:
        """Quantas linhas um CREATE TABLE AS gravou."""
        return self.cliente.get_query_results(QueryExecutionId=qid).get("UpdateCount", 0)

    def linhas(self, sql: str) -> tuple[list[dict], dict]:
        medida = self.executar(sql)
        r = self.cliente.get_query_results(QueryExecutionId=medida["id"])["ResultSet"]["Rows"]
        tabela = [[c.get("VarCharValue") for c in linha["Data"]] for linha in r]
        return [dict(zip(tabela[0], linha)) for linha in tabela[1:]], medida
