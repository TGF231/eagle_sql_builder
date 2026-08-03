"""Gera SQL a partir dos specs visuais e monta o pacote final."""
import logging

from ..models.query_generator import (QueryGenerator)
from ..models.script_packager import PackageOptions, ScriptPackager, export_rows

log = logging.getLogger(__name__)


class QueryController:
    def __init__(self, cfg, conn_ctrl):
        self.cfg = cfg
        self.conn_ctrl = conn_ctrl
        self.packager = ScriptPackager(cfg.OUTPUT_DIR)

    @property
    def gen(self) -> QueryGenerator:
        return QueryGenerator(self.conn_ctrl.tables)

    def build_sql(self, kind: str, spec) -> str:
        g = self.gen
        if kind == "SELECT":
            return g.select_sql(spec)
        if kind == "INSERT":
            return g.insert_sql(spec)
        if kind == "UPDATE":
            return g.update_sql(spec)
        if kind == "DELETE":
            return g.delete_sql(spec)
        raise ValueError(f"Tipo de query inválido: {kind}")

    def estimate_iterations(self, kind: str, sql: str, batch: int):
        """Calculadora: COUNT(*) do WHERE do DML / linhas por lote = execuções.

        Retorna (total_registros, iteracoes_sugeridas). Exige conexão ativa.
        Inclui +1 de margem (versões de registro/garbage collection podem exigir
        uma passada extra; a sonda encerra antes se sobrar folga).
        """
        import math
        if kind not in ("UPDATE", "DELETE"):
            raise ValueError("A calculadora aplica-se a UPDATE/DELETE.")
        csql = self.gen.count_sql(sql)
        if not csql:
            raise ValueError("WHERE não derivável do SQL atual — edite para a forma "
                             "'DML ... WHERE ...' ou recalcule antes de editar.")
        _, rows = self.conn_ctrl.run_select(csql, 1)
        total = int(rows[0][0]) if rows else 0
        iters = max(1, math.ceil(total / max(1, batch))) + 1
        return total, iters

    def all_triggers(self) -> list[str]:
        """Todos os triggers de usuário (banco conectado ou DDL)."""
        return sorted((getattr(self.conn_ctrl, "triggers", {}) or {}).keys())

    def triggers_for(self, dml_sql: str) -> tuple[list[str], list[str]]:
        """(triggers, tabelas_alvo): apenas os triggers das tabelas onde o DML
        dispara. Subselect é leitura — triggers dele ficam de fora."""
        targets = self.gen.target_tables(dml_sql)
        trig_map = getattr(self.conn_ctrl, "triggers", {}) or {}
        trigs = sorted(n for n, t in trig_map.items() if t.upper() in targets)
        return trigs, targets

    def list_planocontas(self, posicao: int | None = None) -> list[tuple]:
        """[(id, rótulo)] de planos ANALÍTICOS e ativos, ordenados por ID.

        posicao = PLANOCONTA_POSICAO_CAIXA: 0=Receitas (ARECEBER/SAIDAS),
        1=Despesas (APAGAR/ENTRADAS). None traz todos.
        """
        w = ["PLANOCONTA_INATIVO = 0", "PLANOCONTA_FILHO = -1"]
        if posicao is not None:
            w.append(f"PLANOCONTA_POSICAO_CAIXA = {int(posicao)}")
        sql = ("SELECT PLANOCONTAS_ID, PLANOCONTA_NOME, PLANOCONTA_GRUPO, COD_CTA\n"
               "  FROM PLANOCONTAS\n WHERE " + " AND ".join(w) +
               "\n ORDER BY PLANOCONTAS_ID")
        _h, rows = self.conn_ctrl.run_select(sql, 5000)
        out = []
        for pid, nome, grupo, cod in rows:
            r = [f"{int(pid):>6}", "—"]
            if cod:
                r.append(f"[{str(cod).strip()}]")
            r.append((nome or "").strip())
            if grupo:
                r.append(f"({str(grupo).strip()})")
            out.append((int(pid), " ".join(r)))
        return out

    def cleanup_preview(self, flow_key: str, date_limit: str = "", extra: str = "",
                        clean_contas: bool = False, planocontas_id: int = 0,
                        adjust_ref: str = "movimento",
                        include_reneg: bool = False):
        """(fases, info) do fluxo de limpeza financeira."""
        from ..models.cleanup_flows import CleanupBuilder
        return CleanupBuilder(self.gen).build(flow_key, date_limit, extra,
                                              clean_contas, planocontas_id,
                                              adjust_ref, include_reneg)

    def cleanup_complete_preview(self, date_limit: str, plano_receita: int = 0,
                                 plano_despesa: int = 0, adjust_ref: str = "movimento",
                                 extra: str = "", include_reneg: bool = False,
                                 clean_avulsos: bool = True):
        """(fases, info) do fluxo COMPLETO: contas, documentos, orçamentos e
        lançamentos numa passada só."""
        from ..models.cleanup_flows import CleanupBuilder
        return CleanupBuilder(self.gen).build_complete(
            date_limit, plano_receita, plano_despesa, adjust_ref, extra,
            include_reneg, clean_avulsos)

    def cleanup_triggers(self, info) -> list[str]:
        """Triggers das tabelas tocadas pela cascata (+ LANCAMENTOSCC)."""
        tabs = {n["table"] for n in info.get("nodes", [])}
        tabs |= {info["flow"].root, "LANCAMENTOSCC"}
        tmap = getattr(self.conn_ctrl, "triggers", {}) or {}
        return sorted(n for n, t in tmap.items() if t.upper() in tabs)

    def rebuild_preview(self, dml_sql: str, keep_where: str | None = None):
        """(fases, análise, keep_where) do plano de reconstrução a partir do DML."""
        g = self.gen
        targets = g.target_tables(dml_sql)
        if not targets:
            raise ValueError("Não foi possível identificar a tabela alvo do DML.")
        keep = keep_where or g.negate_where(dml_sql)
        if not keep:
            raise ValueError("Não foi possível derivar a condição de RETENÇÃO do WHERE. "
                             "Use a forma 'DELETE FROM t WHERE ...' ou informe manualmente.")
        phases, an = g.rebuild_plan(targets[0], keep)
        if not phases:
            raise ValueError(f"{targets[0]}: metadados insuficientes (colunas/PK) "
                             "para reconstruir.")
        return phases, an, keep

    def package_rebuild(self, phases, fdb_path, user, password, zip_password,
                        fb_bin, triggers=None, do_sweep: bool = False) -> str:
        opts = PackageOptions(
            fdb_path=fdb_path or "CAMINHO\\DO\\BANCO.FDB",
            user=user or self.cfg.DEFAULT_USER,
            password=password or self.cfg.DEFAULT_PASSWORD,
            fb_bin=(fb_bin or self.cfg.FB_BIN).rstrip("\\/"),
            charset=self.cfg.CHARSET,
            do_backup=True,  # obrigatório nesta estratégia
            zip_password=zip_password or None,
            fb_bin_candidates=list(getattr(self.cfg, "FB_BIN_CANDIDATES", [])),
            triggers=list(triggers or []),
            do_sweep=do_sweep,
        )
        return self.packager.build_rebuild_package(phases, opts)

    def prepare_snapshot(self, kind: str, sql: str, batch: int):
        """Roda o select condutor AGORA e materializa DML literais (sem subconsulta
        em execução). Retorna (script, total_chaves). Exige conexão ativa."""
        if kind not in ("UPDATE", "DELETE"):
            raise ValueError("Snapshot aplica-se a UPDATE/DELETE.")
        dsel = self.gen.driving_select(sql)
        if not dsel:
            raise ValueError("SQL sem a forma 'DML ... WHERE col IN/EXISTS (subselect)'.")
        _, rows = self.conn_ctrl.run_select(dsel, 5_000_000)
        keys = [r[0] for r in rows if r[0] is not None]
        if not keys:
            raise ValueError("O select condutor não retornou chaves — nada a fazer.")
        script = self.gen.literal_dml_script(sql, keys, batch)
        if not script:
            raise ValueError("Falha ao materializar o script literal.")
        return script, len(keys)

    def prepare_parallel(self, kind: str, sql: str, batch: int, workers: int,
                         mode: str = "mod", checkpoint: bool = False):
        """N pares (bloco, sonda). mode='mod' (embaralhado, sem preparação) ou
        'range' (faixas contíguas por quantis — exige conexão ativa para calcular
        os cortes; carga balanceada por contagem de linhas + localidade de páginas).
        None se o SQL não tiver a forma suportada."""
        if kind not in ("UPDATE", "DELETE"):
            raise ValueError("Paralelismo aplica-se a UPDATE/DELETE.")
        jp = "W" if checkpoint else None
        if mode != "range":
            return self.gen.parallel_worker_scripts(sql, batch, workers, jp)
        meta = self.gen.range_bounds_sqls(sql, workers)
        if not meta:
            return None
        count_sql, cut_tpl, rt, rcol = meta
        _, rows = self.conn_ctrl.run_select(count_sql, 1)
        total = int(rows[0][0]) if rows else 0
        if total < workers:
            return self.gen.parallel_worker_scripts(sql, batch, workers, jp)
        bounds = []
        for k in range(1, workers):
            _, r = self.conn_ctrl.run_select(cut_tpl.format(skip=k * total // workers), 1)
            if r and r[0][0] is not None:
                bounds.append(r[0][0])
        bounds = sorted(set(bounds))
        if not bounds:
            return self.gen.parallel_worker_scripts(sql, batch, workers, jp)
        return self.gen.parallel_worker_scripts_ranges(sql, batch, bounds, jp)

    def package_parallel(self, worker_scripts, fdb_path, user, password,
                         do_backup, zip_password, fb_bin, iterations,
                         with_checkpoint: bool = False,
                         use_powershell: bool = False,
                         triggers: list[str] | None = None,
                         do_sweep: bool = False) -> str:
        opts = PackageOptions(
            fdb_path=fdb_path or "CAMINHO\\DO\\BANCO.FDB",
            user=user or self.cfg.DEFAULT_USER,
            password=password or self.cfg.DEFAULT_PASSWORD,
            fb_bin=(fb_bin or self.cfg.FB_BIN).rstrip("\\/"),
            charset=self.cfg.CHARSET,
            do_backup=do_backup,
            zip_password=zip_password or None,
            fb_bin_candidates=list(getattr(self.cfg, "FB_BIN_CANDIDATES", [])),
            with_checkpoint=with_checkpoint,
            use_powershell=use_powershell,
            triggers=list(triggers or []),
            do_sweep=do_sweep,
        )
        return self.packager.build_parallel_package(worker_scripts, opts, iterations)

    def prepare_commit_loop(self, kind: str, sql: str, batch: int,
                            use_block: bool = False,
                            checkpoint: bool = False) -> tuple[str, str | None, str]:
        """Retorna (script, sonda, modo). Modos: 'block' (EXECUTE BLOCK dirigido pelo
        subselect), 'rows' (DML com ROWS <lote>). O loop e o COMMIT ficam no .bat/.sh."""
        if kind not in ("UPDATE", "DELETE"):
            raise ValueError("Loop de commit aplica-se a UPDATE/DELETE (usa ROWS + COMMIT).")
        g = self.gen
        probe = g.probe_sql(sql)
        is_block_text = "EXECUTE BLOCK" in sql.upper()
        if use_block or is_block_text:
            block = g.dml_to_execute_block(sql, batch,
                                           "MAIN" if checkpoint else None)
            if block:
                return block, probe, "block"
            if is_block_text:  # bloco editado além do formato: não anexar ROWS nele
                return sql, probe, "block"
        return g.batch_dml(sql, batch), probe, "rows"

    def execute_select(self, sql: str):
        return self.conn_ctrl.run_select(sql, self.cfg.MAX_GRID_ROWS)

    def execute_select_all(self, sql: str):
        """Busca o resultado completo em UMA consulta (limitado por ALL_ROWS_CAP).

        Retorna (headers, rows, truncated): truncated=True indica que o teto foi
        atingido e pode haver mais linhas no banco.
        """
        cap = getattr(self.cfg, "ALL_ROWS_CAP", 200_000)
        headers, rows = self.conn_ctrl.run_select(sql, cap + 1)
        truncated = len(rows) > cap
        return headers, rows[:cap], truncated

    def execute_select_page(self, sql: str, page: int, page_size: int):
        """Pagina qualquer SELECT embrulhando-o em derived table com FIRST/SKIP (FB 2.5).

        Busca page_size+1 linhas para detectar existência de próxima página.
        """
        base = sql.rstrip().rstrip(";")
        wrapped = (f"SELECT FIRST {page_size + 1} SKIP {(page - 1) * page_size} x.*\n"
                   f"FROM (\n{base}\n) x")
        headers, rows = self.conn_ctrl.run_select(wrapped, page_size + 1)
        has_next = len(rows) > page_size
        return headers, rows[:page_size], has_next

    def export_result(self, headers, rows, path: str):
        export_rows(headers, rows, path)

    def package(self, sql: str, kind: str, fdb_path: str, user: str, password: str,
                do_backup: bool, zip_password: str | None, make_sh: bool,
                select_output: str | None = None, extra_files=None,
                loop_iterations: int | None = None, probe_sql: str | None = None,
                fb_bin: str | None = None, with_checkpoint: bool = False,
                use_powershell: bool = False,
                triggers: list[str] | None = None,
                do_sweep: bool = False) -> str:
        is_dml = kind in ("INSERT", "UPDATE", "DELETE")
        opts = PackageOptions(
            fdb_path=fdb_path or "CAMINHO\\DO\\BANCO.FDB",
            user=user or self.cfg.DEFAULT_USER,
            password=password or self.cfg.DEFAULT_PASSWORD,
            fb_bin=(fb_bin or self.cfg.FB_BIN).rstrip("\\/"),
            charset=self.cfg.CHARSET,
            do_backup=do_backup,
            zip_password=zip_password or None,
            make_sh=make_sh,
            loop_iterations=loop_iterations,
            probe_sql=probe_sql,
            fb_bin_candidates=list(getattr(self.cfg, "FB_BIN_CANDIDATES", [])),
            with_checkpoint=with_checkpoint,
            use_powershell=use_powershell,
            triggers=list(triggers or []),
            do_sweep=do_sweep,
        )
        return self.packager.build_package(sql, is_dml, opts, select_output, extra_files)
