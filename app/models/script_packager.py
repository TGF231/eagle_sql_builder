"""Monta script.sql, executar.bat/.sh (isql + gbak) e o .zip final (opcionalmente com senha)."""
import csv
import logging
import os
import zipfile
from dataclasses import dataclass
from datetime import datetime

log = logging.getLogger(__name__)

try:
    import pyminizip
except ImportError:
    pyminizip = None


@dataclass
class PackageOptions:
    fdb_path: str
    user: str
    password: str
    fb_bin: str
    charset: str = "WIN1252"
    do_backup: bool = False
    zip_password: str | None = None
    make_sh: bool = False  # gera executar.sh além do .bat


class ScriptPackager:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def _sql_file(self, sql_body: str, is_dml: bool) -> str:
        lines = [
            "-- Gerado por Eagle SQL Builder (Firebird 2.5)",
            f"-- {datetime.now():%Y-%m-%d %H:%M:%S}",
            "SET NAMES WIN1252;",
            "",
        ]
        body = sql_body.rstrip()
        if not body.endswith(";"):
            body += ";"
        lines.append(body)
        if is_dml and "COMMIT;" not in body.upper():
            lines.append("COMMIT;")
        lines.append("")
        return "\n".join(lines)

    def _bat_file(self, o: PackageOptions, sql_name: str, is_dml: bool,
                  select_output: str | None) -> str:
        isql = os.path.join(o.fb_bin, "isql.exe")
        gbak = os.path.join(o.fb_bin, "gbak.exe")
        db = o.fdb_path
        base = os.path.splitext(os.path.basename(db))[0]
        l = [
            "@echo off",
            "setlocal EnableDelayedExpansion",
            "chcp 1252 >nul",
            f'set DB="{db}"',
            f'set ISQL="{isql}"',
            f"set USR={o.user}",
            f"set PWD={o.password}",
            "",
        ]
        if o.do_backup and is_dml:
            l += [
                "rem ===== Backup automatico (gbak) antes do DML =====",
                'set TS=%date:~6,4%%date:~3,2%%date:~0,2%_%time:~0,2%%time:~3,2%%time:~6,2%',
                "set TS=%TS: =0%",
                f'set BKP="%~dp0{base}_%TS%.gbak"',
                f'"{gbak}" -b -g -user %USR% -password %PWD% %DB% %BKP%',
                "if errorlevel 1 (",
                "  echo [ERRO] Backup falhou. Execucao abortada.",
                "  exit /b 1",
                ")",
                "echo Backup gerado: %BKP%",
                "",
            ]
        redir = f' -o "%~dp0{select_output}"' if select_output else ""
        l += [
            "rem ===== Execucao do script via isql =====",
            f'%ISQL% -user %USR% -password %PWD% -ch {o.charset} -i "%~dp0{sql_name}"{redir} %DB%',
            "if errorlevel 1 (",
            "  echo [ERRO] isql retornou erro. Verifique o log acima.",
            "  exit /b 1",
            ")",
            "echo Concluido com sucesso.",
            "endlocal",
            "",
        ]
        return "\r\n".join(l)

    def _sh_file(self, o: PackageOptions, sql_name: str, is_dml: bool,
                 select_output: str | None) -> str:
        base = os.path.splitext(os.path.basename(o.fdb_path))[0]
        l = [
            "#!/bin/sh",
            "set -e",
            f'DB="{o.fdb_path}"',
            'DIR="$(cd "$(dirname "$0")" && pwd)"',
            f'USR="{o.user}"; PWD_="{o.password}"',
        ]
        if o.do_backup and is_dml:
            l += [
                'TS=$(date +%Y%m%d_%H%M%S)',
                f'gbak -b -g -user "$USR" -password "$PWD_" "$DB" "$DIR/{base}_$TS.gbak"',
            ]
        redir = f' -o "$DIR/{select_output}"' if select_output else ""
        l.append(f'isql -user "$USR" -password "$PWD_" -ch {o.charset} -i "$DIR/{sql_name}"{redir} "$DB"')
        l.append('echo "Concluido com sucesso."')
        return "\n".join(l) + "\n"

    def build_package(self, sql_body: str, is_dml: bool, opts: PackageOptions,
                      select_output: str | None = None,
                      extra_files: list[str] | None = None) -> str:
        """Gera script.sql + executar.bat[/sh] e devolve o caminho do .zip."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        work = os.path.join(self.output_dir, f"pacote_{ts}")
        os.makedirs(work, exist_ok=True)
        files = []
        try:
            sql_path = os.path.join(work, "script.sql")
            with open(sql_path, "w", encoding="cp1252", errors="replace") as f:
                f.write(self._sql_file(sql_body, is_dml))
            files.append(sql_path)

            bat_path = os.path.join(work, "executar.bat")
            with open(bat_path, "w", encoding="cp1252", errors="replace") as f:
                f.write(self._bat_file(opts, "script.sql", is_dml, select_output))
            files.append(bat_path)

            if opts.make_sh:
                sh_path = os.path.join(work, "executar.sh")
                with open(sh_path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(self._sh_file(opts, "script.sql", is_dml, select_output))
                files.append(sh_path)

            for ef in extra_files or []:
                if os.path.isfile(ef):
                    files.append(ef)

            zip_path = os.path.join(self.output_dir, f"eagle_script_{ts}.zip")
            self._zip(files, zip_path, opts.zip_password)
            log.info("Pacote gerado: %s", zip_path)
            return zip_path
        except Exception as e:
            log.error("Falha ao gerar pacote: %s", e)
            raise

    def _zip(self, files: list[str], zip_path: str, password: str | None):
        if password:
            if pyminizip is None:
                raise RuntimeError("pyminizip não instalado (pip install pyminizip) "
                                   "para compactação com senha.")
            pyminizip.compress_multiple(files, [""] * len(files), zip_path, password, 5)
        else:
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
                for fp in files:
                    z.write(fp, os.path.basename(fp))


def export_rows(headers: list[str], rows: list, path: str):
    """Exporta resultado de SELECT em .csv ou .xlsx conforme a extensão."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".xlsx":
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = "Resultado"
            ws.append(headers)
            for r in rows:
                ws.append(["" if v is None else v for v in r])
            wb.save(path)
        else:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(headers)
                for r in rows:
                    w.writerow(["" if v is None else v for v in r])
        log.info("Exportado %d linhas para %s", len(rows), path)
    except Exception as e:
        log.error("Falha na exportação %s: %s", path, e)
        raise
