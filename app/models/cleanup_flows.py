"""Fluxos de limpeza financeira (ARECEBER, APAGAR, SAIDAS, ENTRADAS).

Ordem imposta pelos metadados reais do Eagle:
  1. captura de saldos e contas impactadas (ANTES de qualquer DELETE)
  2. backup em SELECT (comentado) na mesma ordem da cascata
  3. triggers OFF -> DELETEs em cascata (filhas antes do pai) -> triggers ON
  4. ajuste de caixa COM TRIGGERS ATIVOS: LANCAMENTOSCC_BIUD calcula FLUXOCC_ID,
     gera a PK (NEXT VALUE FOR LANCAMENTOSCC) e atualiza o saldo da conta.
"""
import re
from dataclasses import dataclass, field

PRE_TBL = "EAGLE_LIMPEZA_SALDO"
CC_TBL = "EAGLE_LIMPEZA_CC"
LANC_KEEP = "EAGLE_LIMPEZA_LANC_KEEP"

# saldo por conta corrente derivado da view (fonte da verdade)
# Movimento acumulado por conta, exatamente como o relatório soma a view
# (MemoValorEnt/MemoValorSaida = SUM dos campos ENTRADA/SAIDA).
SALDO_VIEW = ("SELECT CONTASCORRENTES_ID,\n"
              "       COALESCE(SUM(LANCAMENTOCC_VALOR_ENTRADA), 0)\n"
              "       - COALESCE(SUM(LANCAMENTOCC_VALOR_SAIDA), 0)\n"
              "  FROM RFINANCEIRO001\n GROUP BY CONTASCORRENTES_ID")

# Saldo armazenado (FLUXOCC/CONTASCORRENTES): NÃO é recalculado no DELETE —
# o trigger LANCAMENTOSCC_BIUD só valida (CHECK_LANCAMENTOCC) ao apagar.
SALDO_CONTA = ("SELECT CONTASCORRENTES_ID, "
               "COALESCE(CONTACORRENTE_SALDO_DISPONIVEL, 0) FROM CONTASCORRENTES")


@dataclass
class Flow:
    key: str
    root: str
    fixed_filter: str
    date_col: str = ""
    pay_table: str = ""      # RECEBIMENTOS | PAGAMENTOS
    pay_fk: str = ""         # coluna em LANCAMENTOSCC
    pay_value: str = ""      # coluna de valor do pagamento/recebimento
    conta_table: str = ""    # ARECEBER | APAGAR (para SAIDAS/ENTRADAS)
    conta_fk: str = ""       # coluna da conta que aponta para a raiz
    reneg_flag: str = ""     # coluna que marca a origem renegociada
    reneg_dest: str = ""     # SQL: destinos EM ABERTO de :ORIGEM (correlacionado)
    reneg_trace: str = ""    # SQL: EXISTS que comprova renegociacao rastreavel
    reneg_loose: tuple = ()  # (tabela, coluna_origem) sem FK -> limpeza explicita
    plano_posicao: int = 0   # PLANOCONTA_POSICAO_CAIXA: 0=Receitas, 1=Despesas
    guard: str = ""          # condicao SEMPRE aplicada (integridade)
    opt_date_col: str = ""   # data usada só no fluxo COMPLETO (limite opcional)
    label: str = ""
    notes: list = field(default_factory=list)


FLOWS = {
    "ARECEBER": Flow("ARECEBER", "ARECEBER", "ARECEBER_SALDO = 0",
                     pay_table="RECEBIMENTOS", pay_fk="RECEBIMENTOS_ID",
                     pay_value="RECEBIMENTO_VALOR_LIQUIDO",
                     label="Contas a receber quitadas", plano_posicao=0,
                     opt_date_col="ARECEBER_VENCIMENTO",
                     # RENEGOCIACAO_CONSOLIDAR marca a origem com RENEGOCIADO = -1
                     reneg_flag="RENEGOCIADO",
                     # destino: ARECEBER.RENEGOCIACAO_PARCELAS_ID -> RENEGOCIACAOPARCELAS
                     #          <- RENEGOCIACAO (pivo, PK = ARECEBER_ID da origem)
                     reneg_dest=("SELECT 1 FROM ARECEBER D\n"
                                 "        JOIN RENEGOCIACAOPARCELAS RP\n"
                                 "          ON RP.RENEGOCIACAOPARCELA_ID = D.RENEGOCIACAO_PARCELAS_ID\n"
                                 "        JOIN RENEGOCIACAO RG\n"
                                 "          ON RG.RENEGOCIACAO_ID = RP.RENEGOCIACAO_ID\n"
                                 "       WHERE RG.ARECEBER_ID = ARECEBER.ARECEBER_ID\n"
                                 "         AND D.ARECEBER_SALDO > 0"),
                     reneg_trace=("SELECT 1 FROM RENEGOCIACAO RG0\n"
                                  "       WHERE RG0.ARECEBER_ID = ARECEBER.ARECEBER_ID"),
                     reneg_loose=(("HISTORICO_ARECEBER_RENEG", "CONTA_ORIGEM"),
                                  ("RENEGOCIACAO", "ARECEBER_ID"))),
    "APAGAR": Flow("APAGAR", "APAGAR", "APAGAR_SALDO = 0",
                   pay_table="PAGAMENTOS", pay_fk="PAGAMENTOS_ID",
                   pay_value="PAGAMENTO_VALOR_LIQUIDO",
                   label="Contas a pagar quitadas", plano_posicao=1,
                   opt_date_col="APAGAR_VENCIMENTO",
                   reneg_flag="APAGAR_RENEGOCIADO",
                   # destino direto: DETALHAMENTO_RENEG_APAGAR liga origem -> gerada
                   reneg_dest=("SELECT 1 FROM DETALHAMENTO_RENEG_APAGAR DT\n"
                               "        JOIN APAGAR D ON D.APAGAR_ID = DT.CONTA_GERADA\n"
                               "       WHERE DT.CONTA_RENEGOCIADA = APAGAR.APAGAR_ID\n"
                               "         AND D.APAGAR_SALDO > 0"),
                   reneg_trace=("SELECT 1 FROM DETALHAMENTO_RENEG_APAGAR DT0\n"
                                "       WHERE DT0.CONTA_RENEGOCIADA = APAGAR.APAGAR_ID"),
                   reneg_loose=()),
    "SAIDAS": Flow("SAIDAS", "SAIDAS", "", date_col="SAIDA_DATA_EMISSAO",
                   conta_table="ARECEBER", conta_fk="SAIDAS_ID",
                   label="Saídas anteriores a uma data", plano_posicao=0),
    "ORCAMENTOS": Flow("ORCAMENTOS", "ORCAMENTOS", "", date_col="ORCAMENTO_DATA",
                       label="Orçamentos anteriores a uma data",
                       # SAIDAS.ORCAMENTOS_ID é NO ACTION: só sai o orçamento que
                       # não tem mais saída apontando para ele
                       guard=("NOT EXISTS (SELECT 1 FROM SAIDAS S0\n"
                              "                WHERE S0.ORCAMENTOS_ID = ORCAMENTOS.ORCAMENTOS_ID)")),
    "ENTRADAS": Flow("ENTRADAS", "ENTRADAS", "", date_col="ENTRADA_DATA_ENTRADA",
                     conta_table="APAGAR", conta_fk="ENTRADAS_ID",
                     label="Entradas anteriores a uma data", plano_posicao=1),
}


class CleanupBuilder:
    def __init__(self, gen):
        self.gen = gen  # QueryGenerator

    # nomes candidatos do flag de renegociação, em ordem de preferência
    FLAG_CANDIDATES = ("{root}_RENEGOCIADO", "RENEGOCIADO", "{root}_RENEG")

    def resolve_flag(self, flow: Flow) -> str:
        """Localiza a coluna do flag NO DDL (o nome varia: RENEGOCIADO em ARECEBER,
        APAGAR_RENEGOCIADO em APAGAR) e envolve em COALESCE se for nullable."""
        tb = self.gen.tables.get(flow.root.upper())
        if not tb:
            raise ValueError(f"Tabela {flow.root} ausente nos metadados.")
        for pat in self.FLAG_CANDIDATES:
            col = tb.column(pat.format(root=flow.root.upper()))
            if col:
                return (col.name if not col.nullable
                        else f"COALESCE({col.name}, 0)")
        raise ValueError(
            f"{flow.root}: coluna de flag de renegociação não encontrada "
            f"(procurei {[p.format(root=flow.root.upper()) for p in self.FLAG_CANDIDATES]}). "
            "Atualize o DDL ou conecte ao banco.")

    # palavras que aparecem em condições e não são colunas
    _SQL_WORDS = {
        "AND", "OR", "NOT", "IN", "EXISTS", "IS", "NULL", "LIKE", "BETWEEN",
        "CONTAINING", "STARTING", "WITH", "SELECT", "FROM", "WHERE", "FIRST",
        "SKIP", "JOIN", "ON", "ORDER", "BY", "GROUP", "HAVING", "CASE", "WHEN",
        "THEN", "ELSE", "END", "CURRENT_DATE", "CURRENT_TIME", "CURRENT_TIMESTAMP",
        "CURRENT_USER", "COALESCE", "CAST", "AS", "SUM", "COUNT", "MIN", "MAX",
        "AVG", "UPPER", "LOWER", "TRIM", "DISTINCT", "LEFT", "RIGHT", "INNER",
        "OUTER", "SUBSTRING", "EXTRACT", "GEN_ID", "ROWS",
    }

    def check_extra(self, flow: Flow, extra: str) -> list[str]:
        """Valida os identificadores do filtro extra.

        Escopo aceito: colunas da tabela do fluxo (que é onde o WHERE roda) e,
        dentro de subconsultas, colunas das tabelas citadas em FROM/JOIN. Coluna
        de tabela filha usada "solta" é rejeitada — o SQL falharia na execução;
        para cruzar tabelas, use o botão Sub… (gera IN (SELECT ... FROM t)).
        """
        if not extra.strip():
            return []
        g = self.gen
        txt = re.sub(r"'[^']*'", " ", extra)  # literais fora da análise
        cols = set()
        tb = g.tables.get(flow.root.upper())
        if tb:
            cols |= {c.name.upper() for c in tb.columns}
        citadas = {flow.root.upper()}
        for m in re.finditer(r"\b(?:FROM|JOIN)\s+([A-Za-z_][\w$]*)", txt, re.I):
            t = m.group(1).upper()
            citadas.add(t)
            mt = g.tables.get(t)
            if mt:
                cols |= {c.name.upper() for c in mt.columns}
        ruins = []
        for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_$]*", txt):
            up = tok.upper()
            if (up in self._SQL_WORDS or up in cols or up in citadas
                    or up in g.tables or len(up) <= 2):
                continue
            if tok not in ruins:
                ruins.append(tok)
        return ruins

    def validate(self, flow: Flow, include_reneg: bool) -> list[str]:
        """Confere no DDL toda coluna/tabela que o fluxo referencia."""
        g, miss = self.gen, []
        def col(tab, c):
            tb = g.tables.get(tab.upper())
            if not tb:
                miss.append(f"tabela {tab}")
            elif not tb.column(c):
                miss.append(f"{tab}.{c}")
        for c in (flow.fixed_filter.split()[0] if flow.fixed_filter else "",):
            if c:
                col(flow.root, c)
        if flow.date_col:
            col(flow.root, flow.date_col)
        if flow.pay_table:
            col(flow.pay_table, flow.pay_value)
            col("LANCAMENTOSCC", flow.pay_fk)
            col(flow.pay_table, f"{flow.root}_ID")
        if flow.conta_table:
            col(flow.conta_table, flow.conta_fk)
        # renegociação só existe nas CONTAS (ARECEBER/APAGAR); documentos como
        # SAIDAS/ENTRADAS/ORCAMENTOS não têm flag e simplesmente ignoram a opção
        if include_reneg and flow.reneg_flag:
            try:
                self.resolve_flag(flow)
            except ValueError as e:
                miss.append(str(e))
            for tab, c in flow.reneg_loose:
                col(tab, c)
        return miss

    def reneg_condition(self, flow: Flow) -> str:
        """Origem renegociada cujos destinos JÁ estão quitados (nenhum em aberto).

        Cadeias (A->B->C) convergem em execuções sucessivas: só a ponta é
        purgável de cada vez, então B sai nesta rodada e A na próxima.
        """
        if not flow.reneg_flag:
            return ""
        # o nome real vem do DDL; reneg_flag serve apenas como "fluxo suporta"
        return (f"({self.resolve_flag(flow)} <> 0\n"
                f"    AND EXISTS ({flow.reneg_trace})\n"
                f"    AND NOT EXISTS ({flow.reneg_dest}))")

    def reneg_cleanup(self, flow: Flow, rf: str) -> str:
        """Tabelas de renegociação SEM FK para a raiz: o motor de cascata não as
        alcança, então a limpeza é explícita e na ordem certa."""
        l = ["-- Vinculos de renegociacao sem FK (invisiveis a cascata automatica)."]
        for tab, col in flow.reneg_loose:
            l.append(f"DELETE FROM {tab}\n WHERE {col} IN "
                     f"(SELECT {flow.root}_ID FROM {flow.root} WHERE {rf});")
        if flow.key == "ARECEBER":
            l += [
                "-- Parcelas de destino ja apagadas acima (entram por SALDO = 0);",
                "-- agora as parcelas-modelo orfas e o cabecalho do evento.",
                "DELETE FROM RENEGOCIACAOPARCELAS\n"
                " WHERE NOT EXISTS (SELECT 1 FROM ARECEBER A\n"
                "                    WHERE A.RENEGOCIACAO_PARCELAS_ID ="
                " RENEGOCIACAOPARCELAS.RENEGOCIACAOPARCELA_ID)\n"
                "   AND NOT EXISTS (SELECT 1 FROM RENEGOCIACAO RG\n"
                "                    WHERE RG.RENEGOCIACAO_ID ="
                " RENEGOCIACAOPARCELAS.RENEGOCIACAO_ID);",
                "DELETE FROM RENEGOCIACOES_ARECEBER\n"
                " WHERE NOT EXISTS (SELECT 1 FROM HISTORICO_ARECEBER_RENEG H\n"
                "                    WHERE H.RENEGOCIACAO_ID = RENEGOCIACOES_ARECEBER.ID);",
            ]
        else:
            l.append("DELETE FROM RENEGOCIACOES_APAGAR\n"
                     " WHERE NOT EXISTS (SELECT 1 FROM HISTORICO_RENEGOCIACAO_APAGAR H\n"
                     "                    WHERE H.RENEGOCIACAO_ID = RENEGOCIACOES_APAGAR.ID)\n"
                     "   AND NOT EXISTS (SELECT 1 FROM DETALHAMENTO_RENEG_APAGAR D\n"
                     "                    WHERE D.RENEGOCIACAO_ID = RENEGOCIACOES_APAGAR.ID);")
        l.append("COMMIT;")
        return "\n".join(l)

    def root_filter(self, flow: Flow, date_limit: str = "", extra: str = "",
                    include_reneg: bool = False, use_opt_date: bool = False) -> str:
        parts = []
        if flow.fixed_filter:
            base = flow.fixed_filter
            rc = self.reneg_condition(flow) if include_reneg else ""
            parts.append(f"({base}\n    OR {rc})" if rc else base)
        if flow.date_col:
            if not date_limit:
                raise ValueError(f"Informe a data limite para o fluxo {flow.key}.")
            parts.append(f"{flow.date_col} < '{date_limit}'")
        if use_opt_date and flow.opt_date_col and date_limit:
            parts.append(f"{flow.opt_date_col} < '{date_limit}'")
        if extra.strip():
            parts.append(f"({extra.strip()})")
        if flow.guard:
            parts.append(flow.guard)
        return " AND ".join(parts)

    # ---------- fases ----------
    def _capture(self, flow: Flow, rf: str) -> str:
        l = ["-- Snapshot do saldo por conta (view RFINANCEIRO001) ANTES da limpeza",
             "-- RECREATE: idempotente e imune a estrutura de execucoes antigas",
             f"RECREATE TABLE {PRE_TBL} (CONTASCORRENTES_ID INTEGER NOT NULL,",
             "  MOVIMENTO_ANTES NUMERIC(15,2), SALDO_CONTA NUMERIC(15,2),",
             "  DIVERGENCIA_PREVIA NUMERIC(15,2), CONSTRAINT PK_EAGLE_LIMP_SALDO",
             "  PRIMARY KEY (CONTASCORRENTES_ID));",
             f"RECREATE TABLE {CC_TBL} (CONTASCORRENTES_ID INTEGER NOT NULL,",
             "  CONSTRAINT PK_EAGLE_LIMP_CC PRIMARY KEY (CONTASCORRENTES_ID));",
             f"RECREATE TABLE {LANC_KEEP} (LANCAMENTOSCC_ID INTEGER NOT NULL,",
             "  CONSTRAINT PK_EAGLE_LIMP_LK PRIMARY KEY (LANCAMENTOSCC_ID));",
             "COMMIT;"]
        return "\n".join(l)

    def _fill_capture(self, flow: Flow, rf: str) -> str:
        l = [
             "-- MOVIMENTO_ANTES: soma da view (como o relatorio RFINANCEIRO001 agrupa)",
             "-- SALDO_CONTA: saldo armazenado, que o DELETE nao altera",
             "-- DIVERGENCIA_PREVIA: diferenca JA existente antes da limpeza (auditoria)",
             f"INSERT INTO {PRE_TBL} (CONTASCORRENTES_ID, MOVIMENTO_ANTES, SALDO_CONTA,",
             "       DIVERGENCIA_PREVIA)",
             "  SELECT C.CONTASCORRENTES_ID, COALESCE(M.MOV, 0),",
             "         COALESCE(C.CONTACORRENTE_SALDO_DISPONIVEL, 0),",
             "         COALESCE(C.CONTACORRENTE_SALDO_DISPONIVEL, 0) - COALESCE(M.MOV, 0)",
             "    FROM CONTASCORRENTES C",
             "    LEFT JOIN (" + SALDO_VIEW.replace(chr(10), chr(10) + "              ")
             + ") M (CONTASCORRENTES_ID, MOV)",
             "      ON M.CONTASCORRENTES_ID = C.CONTASCORRENTES_ID;", ""]
        if flow.pay_table:
            l += ["-- Contas correntes impactadas: as dos lancamentos que serao removidos",
                  f"INSERT INTO {CC_TBL} (CONTASCORRENTES_ID)",
                  "  SELECT DISTINCT L.CONTASCORRENTES_ID FROM LANCAMENTOSCC L",
                  f"   WHERE EXISTS (SELECT 1 FROM {flow.pay_table} P",
                  f"                  WHERE P.{flow.pay_table[:-1]}S_ID = L.{flow.pay_fk}"
                  .replace(f"{flow.pay_table[:-1]}S_ID", f"{flow.pay_fk}"),
                  f"                    AND EXISTS (SELECT 1 FROM {flow.root} R",
                  f"                                 WHERE R.{flow.root}_ID = P.{flow.root}_ID"
                  .replace(f"{flow.root}_ID = P.{flow.root}_ID",
                           f"{flow.root}_ID = P.{flow.root}_ID"),
                  f"                                   AND ({rf})));"]
        else:
            l += ["-- Fluxo sem impacto direto em lancamentos: tabela de contas fica vazia",
                  "-- (a limpeza de contas, se marcada, gera o proprio ajuste)."]
        l.append("COMMIT;")
        return "\n".join(l)

    def _keep_partial(self, flow: Flow, rf: str) -> str:
        """Preserva o lançamento dos pagamentos/recebimentos parciais, desvinculando-o."""
        p, pk = flow.pay_table, flow.pay_fk
        alvo = (f"L.{pk} IS NOT NULL\n"
                f"   AND EXISTS (SELECT 1 FROM {p} P\n"
                f"                WHERE P.{pk} = L.{pk}\n"
                f"                  AND P.{flow.pay_value} > 0\n"
                f"                  AND EXISTS (SELECT 1 FROM {flow.root} R\n"
                f"                               WHERE R.{flow.root}_ID = P.{flow.root}_ID\n"
                f"                                 AND ({rf})))")
        registro = (f"-- Registra os lancamentos preservados: o expurgo de avulsos\n"
                    f"-- do fluxo COMPLETO precisa saber que eles ficaram de proposito.\n"
                    f"INSERT INTO {LANC_KEEP} (LANCAMENTOSCC_ID)\n"
                    f"  SELECT L.LANCAMENTOSCC_ID FROM LANCAMENTOSCC L\n"
                    f"   WHERE {alvo}\n"
                    f"     AND NOT EXISTS (SELECT 1 FROM {LANC_KEEP} K\n"
                    f"                      WHERE K.LANCAMENTOSCC_ID = L.LANCAMENTOSCC_ID);\n"
                    f"COMMIT;\n")
        return (registro + f"-- Mantem o movimento de caixa dos {p.lower()} parciais (valor > 0),\n"
                f"-- apenas desvinculando (o CASCADE da FK apagaria o lancamento junto).\n"
                f"UPDATE LANCAMENTOSCC SET {pk} = NULL\n"
                f" WHERE {pk} IS NOT NULL\n"
                f"   AND EXISTS (SELECT 1 FROM {p} P\n"
                f"                WHERE P.{pk} = LANCAMENTOSCC.{pk}\n"
                f"                  AND P.{flow.pay_value} > 0\n"
                f"                  AND EXISTS (SELECT 1 FROM {flow.root} R\n"
                f"                               WHERE R.{flow.root}_ID = P.{flow.root}_ID\n"
                f"                                 AND ({rf})));\nCOMMIT;")

    def _unlink(self, flow: Flow, rf: str) -> str:
        """Desvincula as contas das saídas/entradas que serão removidas."""
        c, fk = flow.conta_table, flow.conta_fk
        return (f"-- Opcao 1: preservar as contas — desvincula antes de apagar a raiz.\n"
                f"-- (a coluna do vinculo fica em {c}, nao em {flow.root})\n"
                f"UPDATE {c} SET {fk} = NULL\n"
                f" WHERE {fk} IN (SELECT {flow.root}_ID FROM {flow.root} WHERE {rf});\n"
                f"COMMIT;")

    def _adjust(self, plano_rec: int, plano_desp: int, hist: str,
                ref: str = "movimento") -> str:
        dif = ("P.MOVIMENTO_ANTES" if ref == "movimento" else "P.SALDO_CONTA")
        plano = (str(int(plano_rec)) if plano_rec == plano_desp else
                 f"CASE WHEN D.DIF >= 0 THEN {int(plano_rec)} "
                 f"ELSE {int(plano_desp)} END")
        return (
            f"-- Ajuste de caixa (referencia: {ref}).\n"
            f"-- 'movimento': repoe exatamente o que a limpeza removeu.\n"
            f"-- 'saldo': faz a soma da view bater com CONTACORRENTE_SALDO_DISPONIVEL\n"
            f"--           (absorve tambem divergencias anteriores — ver {PRE_TBL}).\n"
            f"-- Plano de contas: DIF >= 0 gera ENTRADA (receita); DIF < 0, SAIDA (despesa).\n"
            f"-- ATENCAO: rodar com TRIGGERS ATIVOS — LANCAMENTOSCC_BIUD gera a PK\n"
            f"-- (NEXT VALUE FOR LANCAMENTOSCC), resolve FLUXOCC_ID e atualiza o saldo.\n"
            f"INSERT INTO LANCAMENTOSCC (LANCAMENTOCC_CD, LANCAMENTOCC_DATA,\n"
            f"       LANCAMENTOCC_HISTORICO, CONTASCORRENTES_ID, PLANOCONTAS_ID,\n"
            f"       LANCAMENTOCC_VALOR, LANCAMENTOCC_ORIGEM)\n"
            f"  SELECT CASE WHEN D.DIF >= 0 THEN 0 ELSE 1 END, CURRENT_DATE,\n"
            f"         '{hist}', D.CONTASCORRENTES_ID, {plano},\n"
            f"         ABS(D.DIF), 0\n"
            f"    FROM (SELECT P.CONTASCORRENTES_ID,\n"
            f"                 {dif} - COALESCE(V.SALDO_DEPOIS, 0) AS DIF\n"
            f"            FROM {PRE_TBL} P\n"
            f"            JOIN {CC_TBL} C ON C.CONTASCORRENTES_ID = P.CONTASCORRENTES_ID\n"
            f"            LEFT JOIN ({SALDO_VIEW.replace(chr(10), chr(10) + '                  ')}"
            f") V (CONTASCORRENTES_ID, SALDO_DEPOIS)\n"
            f"              ON V.CONTASCORRENTES_ID = P.CONTASCORRENTES_ID) D\n"
            f"   WHERE D.DIF <> 0;\nCOMMIT;")


    # ---------- fluxo COMPLETO ----------
    # Ordem imposta pelas FKs (quem é referenciado sai por último):
    #   contas -> documentos -> orçamentos -> lançamentos avulsos -> ajuste
    ORDEM_COMPLETO = ["ARECEBER", "APAGAR", "SAIDAS", "ENTRADAS", "ORCAMENTOS"]

    def _avulsos(self, date_limit: str) -> str:
        """Lançamentos que sobraram: manuais e transferências anteriores ao limite.

        Só entram os SEM vínculo com documento (os vinculados já saíram na
        cascata, e apagar o lançamento de um recebimento SOBREVIVENTE apagaria
        o caixa de um documento que ficou). Os parciais preservados na fase 04
        são excluídos explicitamente via EAGLE_LIMPEZA_LANC_KEEP.
        """
        return (f"-- Lancamentos avulsos anteriores a {date_limit}: manuais e\n"
                f"-- transferencias. Vinculados a documentos vivos NAO entram.\n"
                f"DELETE FROM LANCAMENTOSCC\n"
                f" WHERE LANCAMENTOCC_DATA < '{date_limit}'\n"
                f"   AND RECEBIMENTOS_ID IS NULL\n"
                f"   AND PAGAMENTOS_ID IS NULL\n"
                f"   AND TRANSFERENCIACC_ID IS NULL\n"
                f"   AND NOT EXISTS (SELECT 1 FROM {LANC_KEEP} K\n"
                f"                    WHERE K.LANCAMENTOSCC_ID ="
                f" LANCAMENTOSCC.LANCAMENTOSCC_ID);\n"
                f"-- Transferencias entre contas do periodo -- as duas pontas somem juntas\n"
                f"-- (FK TRANSFERENCIACC_ID e ON DELETE CASCADE).\n"
                f"DELETE FROM TRANSFERENCIACC\n"
                f" WHERE EXISTS (SELECT 1 FROM LANCAMENTOSCC L\n"
                f"                WHERE L.TRANSFERENCIACC_ID ="
                f" TRANSFERENCIACC.TRANSFERENCIACC_ID\n"
                f"                  AND L.LANCAMENTOCC_DATA < '{date_limit}');\n"
                f"COMMIT;")

    def build_complete(self, date_limit: str, plano_receita: int = 0,
                       plano_despesa: int = 0, adjust_ref: str = "movimento",
                       extra: str = "", include_reneg: bool = False,
                       clean_avulsos: bool = True,
                       hist: str = "Ajuste de caixa referente a limpeza de banco de dados",
                       max_depth: int = 3) -> tuple[list[dict], dict]:
        """Expurga contas, documentos, orçamentos e lançamentos numa só passada,
        com UMA captura de saldos no início e UM ajuste de caixa no fim."""
        if not date_limit:
            raise ValueError("O fluxo COMPLETO exige a data limite.")
        base = FLOWS["ARECEBER"]
        info = {"flow": base, "warnings": [], "nodes": [], "deletes": [],
                "set_null": [], "sub": {}, "root_filter": f"data limite < {date_limit}"}
        phases = [
            {"name": "01_capturas", "gate": False, "tolerant": True,
             "sql": self._capture(base, "")},
            {"name": "02_snapshot_saldos", "gate": False, "tolerant": False,
             "sql": self._fill_capture(base, self.root_filter(base, date_limit, extra,
                                                              include_reneg, True))},
        ]
        for i, key in enumerate(self.ORDEM_COMPLETO, start=1):
            flow = FLOWS[key]
            sub, sinfo = self.build(
                key, date_limit=date_limit, extra=extra,
                clean_contas=False,
                include_reneg=include_reneg and bool(flow.reneg_flag),
                max_depth=max_depth, standalone=False,
                use_opt_date=True)
            for j, ph in enumerate(sub, start=1):
                etapa = ph["name"].split("_", 1)[1]
                phases.append({**ph,
                               "name": f"{i + 2:02d}{j}_{key.lower()}_{etapa}"})
            info["sub"][key] = sinfo["root_filter"]
            info["deletes"] += sinfo["deletes"]
            info["nodes"] += sinfo["nodes"]
            info["set_null"] += sinfo["set_null"]
            for w in sinfo["warnings"]:
                if w not in info["warnings"]:
                    info["warnings"].append(w)
        if clean_avulsos:
            phases.append({"name": "08_lancamentos_avulsos", "gate": False,
                           "tolerant": False, "sql": self._avulsos(date_limit)})
            info["warnings"].append(
                "Lançamentos avulsos: apaga manuais e transferências anteriores ao "
                "limite. É a etapa que mais mexe no caixa — confira o backup SELECT "
                "antes de executar.")
        if not (plano_receita and plano_despesa):
            info["warnings"].append(
                "Planos de contas de receita/despesa não informados: a fase de ajuste "
                "sai COMENTADA (o expurgo roda, o saldo não é reposto).")
        adj = self._adjust(plano_receita or 0, plano_despesa or 0, hist, adjust_ref)
        if not (plano_receita and plano_despesa):
            adj = "\n".join("-- " + l for l in adj.splitlines())
        phases.append({"name": "09_ajuste_caixa", "gate": False, "tolerant": False,
                       "sql": adj, "triggers_on": True})
        info["warnings"].append(
            "Fluxo COMPLETO: a ordem das fases segue as FKs (contas → documentos → "
            "orçamentos). Não reordene as fases do pacote.")
        return phases, info

    def build(self, flow_key: str, date_limit: str = "", extra: str = "",
              clean_contas: bool = False, planocontas_id: int = 0,
              adjust_ref: str = "movimento", include_reneg: bool = False,
              hist: str = "Ajuste de caixa referente a limpeza de banco de dados",
              max_depth: int = 3, standalone: bool = True,
              use_opt_date: bool = False) -> tuple[list[dict], dict]:
        flow = FLOWS[flow_key.upper()]
        miss = self.validate(flow, include_reneg)
        ruins = self.check_extra(flow, extra)
        if ruins:
            raise ValueError(
                "Filtro adicional referencia identificador inexistente no escopo "
                f"de {flow.root} e suas dependentes: {', '.join(ruins)}")
        if miss:
            raise ValueError("Metadados incompatíveis com o fluxo "
                             f"{flow.key}: " + "; ".join(miss))
        rf = self.root_filter(flow, date_limit, extra, include_reneg,
                              use_opt_date)
        g = self.gen
        info = {"flow": flow, "root_filter": rf, "warnings": []}
        phases = []
        if standalone:
            phases += [
                {"name": "01_capturas", "gate": False, "tolerant": True,
                 "sql": self._capture(flow, rf)},
                {"name": "02_snapshot_saldos", "gate": False, "tolerant": False,
                 "sql": self._fill_capture(flow, rf)},
            ]
        # backup comentado
        skip = set()
        conta_rf = ""
        if flow.conta_table and not clean_contas:
            skip.add(flow.conta_table)
        deletes, nodes = g.cascade_deletes(flow.root, rf, max_depth, skip)
        sels = g.backup_selects(flow.root, rf, nodes, skip)
        phases.append({"name": "03_backup_select", "gate": False, "tolerant": True,
                       "sql": "-- Reversao/conferencia: descomente para inspecionar o que sai.\n"
                              + "\n".join("-- " + s for s in sels)})
        if flow.pay_table:
            phases.append({"name": "04_preservar_parciais", "gate": False,
                           "tolerant": False, "sql": self._keep_partial(flow, rf)})
        if flow.conta_table:
            if clean_contas:
                # limpa as contas vinculadas com o MESMO filtro de data
                sub = (f"{flow.conta_table}.{flow.conta_fk} IN "
                       f"(SELECT {flow.root}_ID FROM {flow.root} WHERE {rf})")
                cflow = FLOWS[flow.conta_table]
                conta_rf = f"{cflow.fixed_filter} AND {sub}"
                cdel, cnodes = g.cascade_deletes(cflow.root, conta_rf, max_depth)
                phases.append({"name": "04_contas_parciais", "gate": False,
                               "tolerant": False,
                               "sql": self._keep_partial(cflow, conta_rf)})
                phases.append({"name": "05_contas_cascata", "gate": False,
                               "tolerant": False,
                               "sql": "-- Limpeza completa das contas vinculadas\n"
                                      + "\n".join(cdel)})
                info["conta_filter"] = conta_rf
            else:
                phases.append({"name": "05_desvincular_contas", "gate": False,
                               "tolerant": False, "sql": self._unlink(flow, rf)})
        if include_reneg and flow.reneg_flag:
            phases.append({"name": "05b_renegociacoes", "gate": False,
                           "tolerant": False, "sql": self.reneg_cleanup(flow, rf)})
            info["warnings"].append(
                "Renegociadas incluídas: só saem as origens cujos destinos estão "
                "TODOS quitados. Cadeias (A→B→C) precisam de execuções sucessivas — "
                "a ponta primeiro.")
        phases.append({"name": "06_cascata", "gate": False, "tolerant": False,
                       "sql": "-- Filhas antes do pai (ordem derivada das FKs)\n"
                              + "\n".join(deletes)})
        need_adj = bool(flow.pay_table or clean_contas)
        if need_adj and standalone:
            if not planocontas_id:
                info["warnings"].append(
                    "PLANOCONTAS_ID do ajuste não informado: a fase 07 sai comentada.")
            adj = self._adjust(planocontas_id or 0, planocontas_id or 0,
                               hist, adjust_ref)
            if not planocontas_id:
                adj = "\n".join("-- " + l for l in adj.splitlines())
            phases.append({"name": "07_ajuste_caixa", "gate": False, "tolerant": False,
                           "sql": adj, "triggers_on": True})
        if need_adj:
            info["warnings"].append(
                "FLUXOCC guarda saldos por dia e NÃO é recalculado ao apagar lançamentos: "
                "os dias anteriores permanecerão com o saldo antigo. O ajuste corrige o "
                "acumulado da conta, não o histórico diário.")
            info["warnings"].append(
                "O ajuste entra com CURRENT_DATE: se o caixa do dia estiver FECHADO "
                "(FLUXOCC_DATA_FECHAMENTO), CHECK_LANCAMENTOCC aborta o INSERT.")
        info["warnings"].append(
            "CHECK_LANCAMENTOCC também dispara no DELETE: apagar lançamentos de caixas "
            "fechados só funciona com os triggers inativados (opção marcada).")
        info["need_adj"] = need_adj
        info["nodes"] = nodes
        info["deletes"] = deletes
        info["set_null"] = [n["table"] for n in nodes if n["set_null"]]
        return phases, info
