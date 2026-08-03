"""Monta script.sql, executar.bat/.sh (isql + gbak) e o .zip final (opcionalmente com senha)."""
import csv
import logging
import ntpath
import os
import zipfile
from dataclasses import dataclass, field
from datetime import datetime

log = logging.getLogger(__name__)

try:
    import pyminizip
except ImportError:
    pyminizip = None


PS_LAUNCHER = ("@echo off\r\n"
               "powershell -NoProfile -ExecutionPolicy Bypass "
               "-File \"%~dp0executar.ps1\" %*\r\n"
               "if errorlevel 1 (\r\n"
               "  echo [ERRO] PowerShell terminou com erro. Veja as mensagens acima.\r\n"
               "  echo Alternativa 100%% cmd: executar_cmd.bat\r\n"
               "  pause\r\n"
               ")\r\n")

_PS_TEMPLATE = r"""param([int]$Worker = 0)
trap { Write-Host "[ERRO PS] $_" -ForegroundColor Red; Read-Host 'Pressione ENTER para sair' | Out-Null; exit 1 }
# Gerado por Eagle SQL Builder — logica principal em PowerShell.
# Fallback puro-cmd: executar_cmd.bat
$Dir = Split-Path -Parent $PSCommandPath
$DB  = '@DB@'
$Cands = @(@CANDS@)
$FBBIN = $Cands | Where-Object { Test-Path (Join-Path $_ 'isql.exe') } | Select-Object -First 1
$Log = if ($Worker -gt 0) { Join-Path $Dir "execucao_w$Worker.log" } else { Join-Path $Dir 'execucao.log' }
$Usr = '@USR@'; $Pw = '@PWD@'; $Cs = '@CS@'

function Say($m) {
  $s = '[{0:dd/MM/yyyy HH:mm:ss}] {1}' -f (Get-Date), $m
  Write-Host $s
  Add-Content -Path $Log -Value $s
}
function Fail($m) {
  if ($script:TrigOff) { Say 'Reativando triggers...'; RunIsql 'triggers_on.sql' $null | Out-Null; $script:TrigOff = $false }
  Say "[ERRO] $m"
  if ($Worker -eq 0) { Read-Host 'Pressione ENTER para sair' | Out-Null }
  exit 1
}
if (-not $FBBIN) { Fail 'isql.exe nao encontrado nos caminhos candidatos.' }
$ISQL = Join-Path $FBBIN 'isql.exe'
$GBAK = Join-Path $FBBIN 'gbak.exe'
$GFIX = Join-Path $FBBIN 'gfix.exe'

function RunIsql($file, $out) {
  $a = @('-c','2048','-user',$Usr,'-password',$Pw,'-ch',$Cs,'-i',(Join-Path $Dir $file))
  if ($out) { $a += @('-o',(Join-Path $Dir $out)) }
  $a += $DB
  & $ISQL @a 2>&1 | Add-Content -Path $Log
  return $LASTEXITCODE
}
function ProbeHasRows($file, $txt) {
  if ((RunIsql $file $txt) -ne 0) { Fail 'Sonda retornou erro.' }
  $p = Get-Content (Join-Path $Dir $txt) -ErrorAction SilentlyContinue
  Remove-Item (Join-Path $Dir $txt) -ErrorAction SilentlyContinue
  return [bool]($p -match '\d')
}

if ($Worker -gt 0) {
  Say "Worker $Worker inicio (Firebird: $FBBIN)"
  for ($i = 1; $i -le @ITER@; $i++) {
    Say "Worker $Worker lote $i..."
    $t0 = Get-Date
    if ((RunIsql "script_w$Worker.sql" $null) -ne 0) { Fail "isql erro no lote $i (veja execucao_w$Worker.log)." }
    Say ('Worker {0} lote {1} concluido em {2:n1}s' -f $Worker, $i, ((Get-Date) - $t0).TotalSeconds)
    if (-not (ProbeHasRows "probe_w$Worker.sql" "probe_w$Worker.txt")) { Say "Worker ${Worker}: particao esgotada."; break }
  }
  Say "Worker $Worker concluido."
  exit 0
}

Say '==== Execucao ===='
Say "Firebird em uso: $FBBIN"
# @SETUP_BLOCK@
# @BACKUP_BLOCK@
# @MAIN_BLOCK@
if ($script:TrigOff) { Say 'Reativando triggers...'; if ((RunIsql 'triggers_on.sql' $null) -ne 0) { Fail 'Falha ao reativar triggers.' }; $script:TrigOff = $false }
# @SWEEP_BLOCK@
Say 'Concluido com sucesso.'
Read-Host 'Pressione ENTER para sair' | Out-Null
exit 0
"""

_PS_SETUP = r"""Say 'Preparando tabela de checkpoint...'
RunIsql 'setup.sql' $null | Out-Null   # erro de tabela existente e tolerado
"""

_PS_BACKUP = r"""$ts = Get-Date -Format 'yyyyMMdd_HHmmss'
$Bkp = Join-Path $Dir ('@BASE@_' + $ts + '.fbk')
$GLog = Join-Path $Dir ('gbak_' + $ts + '.log')
Remove-Item $GLog -ErrorAction SilentlyContinue
Say 'Gerando backup...'
$gargs = @('-b','-g','-user',$Usr,'-password',$Pw,$DB,$Bkp,'-y',$GLog)
& $GBAK @gargs 2>&1 | Add-Content -Path $Log
if ($LASTEXITCODE -ne 0) {
  if (Test-Path $GLog) { Get-Content $GLog | Add-Content -Path $Log }
  Fail 'Backup falhou. Execucao abortada (detalhes em execucao.log).'
}
if (Test-Path $GLog) { Get-Content $GLog | Add-Content -Path $Log; Remove-Item $GLog }
Say "Backup gerado: $Bkp"
"""

_PS_SWEEP = r"""Say 'Sweep gfix — coletando versoes mortas, pode demorar...'
$t0 = Get-Date
& $GFIX '-sweep' $DB '-user' $Usr '-password' $Pw 2>&1 | Add-Content -Path $Log
if ($LASTEXITCODE -ne 0) { Say '[AVISO] Sweep retornou erro; veja execucao.log. Dados NAO afetados.' }
else { Say ('Sweep concluido em {0:n1}s' -f ((Get-Date) - $t0).TotalSeconds) }
"""

_PS_TRIGOFF = r"""Say 'Inativando triggers...'
if ((RunIsql 'triggers_off.sql' $null) -ne 0) { Fail 'Falha ao inativar triggers.' }
$script:TrigOff = $true
"""

_PS_MAIN_SINGLE = r"""for ($i = 1; $i -le @ITER@; $i++) {
  Say "Lote $i de @ITER@..."
  $t0 = Get-Date
  if ((RunIsql 'script.sql' @SELOUT@) -ne 0) { Fail "isql erro no lote $i." }
  Say ('Lote {0} concluido em {1:n1}s' -f $i, ((Get-Date) - $t0).TotalSeconds)
  @PROBE_LINE@
}
"""

_PS_MAIN_ONESHOT = r"""Say 'Executando script.sql...'
$t0 = Get-Date
if ((RunIsql 'script.sql' @SELOUT@) -ne 0) { Fail 'isql retornou erro (veja execucao.log).' }
Say ('Concluido em {0:n1}s' -f ((Get-Date) - $t0).TotalSeconds)
"""

_PS_MAIN_PARALLEL = r"""Say 'Disparando @NW@ workers...'
$procs = 1..@NW@ | ForEach-Object {
  Start-Process -FilePath 'powershell' -PassThru -ArgumentList @(
    '-NoProfile','-ExecutionPolicy','Bypass',
    '-File', $PSCommandPath, '-Worker', $_)
}
$procs | Wait-Process
foreach ($k in 1..@NW@) {
  $wl = Join-Path $Dir ('execucao_w' + $k + '.log')
  if (Test-Path $wl) { Get-Content $wl | Add-Content -Path $Log }
}
$bad = @($procs | Where-Object { $_.ExitCode -ne 0 })
if ($bad.Count -gt 0) { Fail ('{0} worker(s) falharam. Veja execucao_w*.log.' -f $bad.Count) }
Say 'Todos os workers concluidos com sucesso.'
"""

SETUP_CTL_SQL = """-- Tabela de controle do checkpoint (criacao tolerante: erro se ja existe e ok)
CREATE TABLE EAGLE_PURGE_CTL (
  JOB VARCHAR(31) NOT NULL,
  LAST_KEY BIGINT,
  CONSTRAINT PK_EAGLE_PURGE_CTL PRIMARY KEY (JOB)
);
COMMIT;
"""

RESET_CTL_SQL = """-- Zera o checkpoint para reprocessar desde a primeira chave
DELETE FROM EAGLE_PURGE_CTL;
COMMIT;
"""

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
    loop_iterations: int | None = None  # loop de commit: nº de execuções do script no .bat
    probe_sql: str | None = None        # sonda de parada antecipada (SELECT FIRST 1 1 ...)
    fb_bin_candidates: list[str] = field(default_factory=list)  # fallbacks p/ autodetecção
    with_checkpoint: bool = False  # inclui setup/reset da EAGLE_PURGE_CTL e roda setup
    use_powershell: bool = False   # executar.ps1 + launcher; cmd puro vira fallback
    triggers: list[str] = field(default_factory=list)  # inativar antes / reativar depois
    do_sweep: bool = False  # gfix -sweep ao final (garbage collection)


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

    def _sweep_lines(self, o: PackageOptions) -> list[str]:
        """gfix -sweep: força a coleta das versões mortas deixadas pelo expurgo.

        Online (não exige acesso exclusivo) e pode demorar em base grande. Falha
        aqui é AVISO, não erro: os dados já foram gravados e commitados.
        """
        if not o.do_sweep:
            return []
        return [
            "call :say Sweep gfix — coletando versoes mortas, pode demorar...",
            '"%GFIX%" -sweep "%DB%" -user %USR% -password %PWD% >>"%LOG%" 2>&1',
            "if errorlevel 1 call :say [AVISO] Sweep retornou erro; veja execucao.log."
            " Os dados NAO foram afetados.",
            "if not errorlevel 1 call :say Sweep concluido.",
        ]

    def _bat_file(self, o: PackageOptions, sql_name: str, is_dml: bool,
                  select_output: str | None) -> str:
        """Gera o .bat com: tratamento de erro via goto (parenteses em echo quebram
        blocos do cmd), caminhos so por variavel, e log completo — stdout/stderr de
        isql/gbak redirecionados para execucao.log e mensagens de progresso duplicadas
        console+log pela sub-rotina :say."""
        # Qt devolve caminhos com '/', mesmo no Windows: normaliza tudo para '\\'
        db = o.fdb_path.replace("/", "\\")
        fb_bin = o.fb_bin.replace("/", "\\").rstrip("\\")
        base = ntpath.splitext(ntpath.basename(db))[0]
        redir = f' -o "%~dp0{select_output}"' if select_output else ""
        run = (f'"%ISQL%" -c 2048 -user %USR% -password %PWD% -ch {o.charset} '
               f'-i "%~dp0{sql_name}"{redir} "%DB%" >>"%LOG%" 2>&1')
        loop = bool(o.loop_iterations and o.loop_iterations > 1)
        candidates = [fb_bin] + [c.replace("/", "\\").rstrip("\\")
                                 for c in getattr(o, "fb_bin_candidates", [])
                                 if c and c.replace("/", "\\").rstrip("\\") != fb_bin]
        l = [
            "@echo off",
            "chcp 1252 >nul",
            "setlocal",
            f'set "DB={db}"',
        ]
        for c in candidates:
            l += [f'set "FBBIN={c}"', 'if exist "%FBBIN%\\isql.exe" goto fb_ok']
        l += [
            "goto err_noisql",
            ":fb_ok",
            'set "ISQL=%FBBIN%\\isql.exe"',
            'set "GBAK=%FBBIN%\\gbak.exe"',
            'set "GFIX=%FBBIN%\\gfix.exe"',
            f'set "USR={o.user}"',
            f'set "PWD={o.password}"',
            'set "LOG=%~dp0execucao.log"',
            'call :say ==== Execucao %date% %time% ====',
            'call :say Firebird em uso: "%FBBIN%"',
        ]
        if o.do_backup and is_dml:
            l += [
                "",
                "rem ===== Backup automatico (gbak) antes do DML =====",
                "rem gbak -y exige arquivo INEXISTENTE: usa log proprio e mescla depois",
                "set TS=%date:~6,4%%date:~3,2%%date:~0,2%_%time:~0,2%%time:~3,2%%time:~6,2%",
                "set TS=%TS: =0%",
                f'set "BKP=%~dp0{base}_%TS%.fbk"',
                'set "GLOG=%~dp0gbak_%TS%.log"',
                'if exist "%GLOG%" del "%GLOG%"',
                'call :say Gerando backup...',
                '"%GBAK%" -b -g -user %USR% -password %PWD% "%DB%" "%BKP%" -y "%GLOG%" 2>>"%LOG%"',
                "if errorlevel 1 goto err_bkp",
                'type "%GLOG%">>"%LOG%" 2>nul',
                'del "%GLOG%" 2>nul',
                'call :say Backup gerado: "%BKP%"',
            ]
        if getattr(o, "with_checkpoint", False):
            l += [
                "rem ===== Setup do checkpoint (erro de tabela existente e ignorado) =====",
                "call :say Preparando tabela de checkpoint...",
                f'"%ISQL%" -c 256 -user %USR% -password %PWD% -ch {o.charset} '
                f'-i "%~dp0setup.sql" "%DB%" >>"%LOG%" 2>&1',
            ]
        if o.triggers:
            l += [
                "rem ===== Inativar triggers (reativados no fim e em erro) =====",
                "call :say Inativando %NTRIG% triggers...".replace("%NTRIG%", str(len(o.triggers))),
                f'"%ISQL%" -c 256 -user %USR% -password %PWD% -ch {o.charset} '
                f'-i "%~dp0triggers_off.sql" "%DB%" >>"%LOG%" 2>&1',
                "if errorlevel 1 goto err_run",
                "set TRIGOFF=1",
            ]
        if loop:
            l += [
                "",
                f"rem ===== Loop de commit: ate {o.loop_iterations} lotes =====",
                f"set ITER={o.loop_iterations}",
                "for /L %%I in (1,1,%ITER%) do (",
                "  call :say Lote %%I de %ITER%...",
                f"  {run}",
                "  if errorlevel 1 goto err_run",
                "  call :say Lote %%I concluido.",
            ]
            if o.probe_sql:
                l += [
                    f'  "%ISQL%" -c 2048 -user %USR% -password %PWD% -ch {o.charset} '
                    f'-i "%~dp0probe.sql" -o "%~dp0probe.txt" "%DB%" 2>>"%LOG%"',
                    '  findstr /r "[0-9]" "%~dp0probe.txt" >nul || goto fim',
                ]
            l += [")", "goto fim"]
        else:
            l += [
                "",
                "rem ===== Execucao do script via isql =====",
                "call :say Executando script.sql...",
                run,
                "if errorlevel 1 goto err_run",
                "goto fim",
            ]
        l += [
            "",
            ":err_noisql",
            'set "LOG=%~dp0execucao.log"',
            'call :say [ERRO] isql.exe nao encontrado. Ultimo caminho testado: "%FBBIN%"',
            "call :say Ajuste o campo Firebird bin na aplicacao e gere o pacote novamente.",
            "goto fail",
            ":err_bkp",
            'if exist "%GLOG%" type "%GLOG%">>"%LOG%" 2>nul',
            'if exist "%GLOG%" del "%GLOG%" 2>nul',
            "call :say [ERRO] Backup falhou. Execucao abortada. Detalhes abaixo:",
            "goto showlog",
            ":err_run",
            "call :reon",
            "call :say [ERRO] isql retornou erro. Detalhes abaixo:",
            "goto showlog",
            ":showlog",
            "echo ----------------------------------------",
            'type "%LOG%"',
            "echo ----------------------------------------",
            "goto fail",
            ":fim",
            "call :reon",
            'if exist "%~dp0probe.txt" del "%~dp0probe.txt"',
        ] + self._sweep_lines(o) + [
            "call :say Concluido com sucesso.",
            "pause",
            "exit /b 0",
            ":fail",
            "pause",
            "exit /b 1",
            "",
            "rem ---- imprime no console e registra no log ----",
            ":say",
            "echo [%time%] %*",
            '>>"%LOG%" echo [%date% %time%] %*',
            "goto :eof",
            "",
        ]
        return "\r\n".join(l)

    def _sh_file(self, o: PackageOptions, sql_name: str, is_dml: bool,
                 select_output: str | None) -> str:
        base = ntpath.splitext(ntpath.basename(o.fdb_path))[0]
        redir = f' -o "$DIR/{select_output}"' if select_output else ""
        run = (f'isql -user "$USR" -password "$PWD_" -ch {o.charset} '
               f'-i "$DIR/{sql_name}"{redir} "$DB" >>"$LOG" 2>&1')
        l = [
            "#!/bin/sh",
            "set -e",
            f'DB="{o.fdb_path}"',
            'DIR="$(cd "$(dirname "$0")" && pwd)"',
            'LOG="$DIR/execucao.log"',
            f'USR="{o.user}"; PWD_="{o.password}"',
            'say() { echo "[$(date +%H:%M:%S)] $1"; echo "[$(date \'+%d/%m/%Y %H:%M:%S\')] $1" >>"$LOG"; }',
            'say "==== Execucao $(date) ===="',
        ]
        if o.do_backup and is_dml:
            l += [
                'TS=$(date +%Y%m%d_%H%M%S)',
                'GLOG="$DIR/gbak_$TS.log"; rm -f "$GLOG"',
                'say "Gerando backup..."',
                f'gbak -b -g -user "$USR" -password "$PWD_" "$DB" "$DIR/{base}_$TS.fbk" '
                f'-y "$GLOG" 2>>"$LOG"',
                'cat "$GLOG" >>"$LOG" 2>/dev/null; rm -f "$GLOG"',
            ]
        if o.loop_iterations and o.loop_iterations > 1:
            l += [f"i=1; while [ $i -le {o.loop_iterations} ]; do",
                  f'  say "Lote $i de {o.loop_iterations}..."',
                  '  T0=$(date +%s)',
                  f"  {run}",
                  '  say "Lote $i concluido em $(( $(date +%s) - T0 ))s"']
            if o.probe_sql:
                l += [f'  isql -user "$USR" -password "$PWD_" -ch {o.charset} '
                      f'-i "$DIR/probe.sql" -o "$DIR/probe.txt" "$DB" 2>>"$LOG"',
                      '  grep -q "[0-9]" "$DIR/probe.txt" || break']
            l += ["  i=$((i+1))", "done", 'rm -f "$DIR/probe.txt"']
        else:
            l += ['say "Executando script.sql..."', run]
        l.append('say "Concluido com sucesso."')
        return "\n".join(l) + "\n"

    def _fb_detect_lines(self, o: PackageOptions) -> list[str]:
        fb_bin = o.fb_bin.replace("/", "\\").rstrip("\\")
        cands = [fb_bin] + [c.replace("/", "\\").rstrip("\\")
                            for c in getattr(o, "fb_bin_candidates", [])
                            if c and c.replace("/", "\\").rstrip("\\") != fb_bin]
        l = []
        for c in cands:
            l += [f'set "FBBIN={c}"', 'if exist "%FBBIN%\\isql.exe" goto fb_ok']
        l += ["goto err_noisql", ":fb_ok",
              'set "ISQL=%FBBIN%\\isql.exe"', 'set "GBAK=%FBBIN%\\gbak.exe"',
              'set "GFIX=%FBBIN%\\gfix.exe"']
        return l

    def _worker_bat(self, o: PackageOptions, iterations: int) -> str:
        """worker.bat %1: loop de lotes sobre a particao %1, log e flags proprios."""
        l = [
            "@echo off",
            "chcp 1252 >nul",
            "setlocal",
            "set K=%1",
            f'set "DB={o.fdb_path.replace("/", chr(92))}"',
        ] + self._fb_detect_lines(o) + [
            f'set "USR={o.user}"',
            f'set "PWD={o.password}"',
            'set "LOG=%~dp0execucao_w%K%.log"',
            "call :say ==== Worker %K% inicio ====",
            f"for /L %%I in (1,1,{iterations}) do (",
            "  call :say Worker %K% lote %%I...",
            f'  "%ISQL%" -c 2048 -user %USR% -password %PWD% -ch {o.charset} '
            f'-i "%~dp0script_w%K%.sql" "%DB%" >>"%LOG%" 2>&1',
            "  if errorlevel 1 goto err",
            "  call :say Worker %K% lote %%I concluido.",
            f'  "%ISQL%" -c 2048 -user %USR% -password %PWD% -ch {o.charset} '
            f'-i "%~dp0probe_w%K%.sql" -o "%~dp0probe_w%K%.txt" "%DB%" 2>>"%LOG%"',
            '  findstr /r "[0-9]" "%~dp0probe_w%K%.txt" >nul || goto fim',
            ")",
            "goto fim",
            ":err_noisql",
            'set "LOG=%~dp0execucao_w%K%.log"',
            "call :say [ERRO] isql.exe nao encontrado.",
            ":err",
            "call :say Worker %K% FALHOU.",
            'echo fail>"%~dp0fail_w%K%.flag"',
            "exit /b 1",
            ":fim",
            'if exist "%~dp0probe_w%K%.txt" del "%~dp0probe_w%K%.txt"',
            "call :say Worker %K% concluido.",
            'echo ok>"%~dp0done_w%K%.flag"',
            "exit /b 0",
            ":say",
            "echo [%time%] %*",
            '>>"%LOG%" echo [%date% %time%] %*',
            "goto :eof",
            "",
        ]
        return "\r\n".join(l)

    def _parallel_main_bat(self, o: PackageOptions, workers: int) -> str:
        """executar.bat paralelo: backup unico, dispara N workers, espera flags."""
        base = ntpath.splitext(ntpath.basename(o.fdb_path.replace("/", "\\")))[0]
        l = [
            "@echo off",
            "chcp 1252 >nul",
            "setlocal",
            f'set "DB={o.fdb_path.replace("/", chr(92))}"',
            f"set NW={workers}",
        ] + self._fb_detect_lines(o) + [
            f'set "USR={o.user}"',
            f'set "PWD={o.password}"',
            'set "LOG=%~dp0execucao.log"',
            "call :say ==== Execucao paralela com %NW% workers ====",
            'call :say Firebird em uso: "%FBBIN%"',
            "for /L %%K in (1,1,%NW%) do (",
            '  if exist "%~dp0done_w%%K.flag" del "%~dp0done_w%%K.flag"',
            '  if exist "%~dp0fail_w%%K.flag" del "%~dp0fail_w%%K.flag"',
            ")",
        ]
        if o.do_backup:
            l += [
                "set TS=%date:~6,4%%date:~3,2%%date:~0,2%_%time:~0,2%%time:~3,2%%time:~6,2%",
                "set TS=%TS: =0%",
                f'set "BKP=%~dp0{base}_%TS%.fbk"',
                'set "GLOG=%~dp0gbak_%TS%.log"',
                'if exist "%GLOG%" del "%GLOG%"',
                "call :say Gerando backup...",
                '"%GBAK%" -b -g -user %USR% -password %PWD% "%DB%" "%BKP%" -y "%GLOG%" 2>>"%LOG%"',
                "if errorlevel 1 goto err_bkp",
                'type "%GLOG%">>"%LOG%" 2>nul',
                'del "%GLOG%" 2>nul',
                'call :say Backup gerado: "%BKP%"',
            ]
        if getattr(o, "with_checkpoint", False):
            l += [
                "call :say Preparando tabela de checkpoint...",
                f'"%ISQL%" -c 256 -user %USR% -password %PWD% -ch {o.charset} '
                f'-i "%~dp0setup.sql" "%DB%" >>"%LOG%" 2>&1',
            ]
        if o.triggers:
            l += [
                "call :say Inativando triggers...",
                f'"%ISQL%" -c 256 -user %USR% -password %PWD% -ch {o.charset} '
                f'-i "%~dp0triggers_off.sql" "%DB%" >>"%LOG%" 2>&1',
                "if errorlevel 1 goto err_bkp",
                "set TRIGOFF=1",
            ]
        l += [
            "call :say Disparando workers...",
            "for /L %%K in (1,1,%NW%) do (",
            '  start "Eagle worker %%K" cmd /c ""%~dp0worker.bat" %%K"',
            ")",
            ":wait",
            "timeout /t 3 /nobreak >nul",
            "for /L %%K in (1,1,%NW%) do (",
            '  if exist "%~dp0fail_w%%K.flag" goto err_worker',
            ")",
            "for /L %%K in (1,1,%NW%) do (",
            '  if not exist "%~dp0done_w%%K.flag" goto wait',
            ")",
            "for /L %%K in (1,1,%NW%) do (",
            '  type "%~dp0execucao_w%%K.log">>"%LOG%" 2>nul',
            ")",
            "call :reon",
        ] + self._sweep_lines(o) + [
            "call :say Todos os workers concluidos com sucesso.",
            "pause",
            "exit /b 0",
            ":err_noisql",
            "call :say [ERRO] isql.exe nao encontrado em nenhum caminho candidato.",
            "goto fail",
            ":err_bkp",
            'if exist "%GLOG%" type "%GLOG%">>"%LOG%" 2>nul',
            "call :say [ERRO] Backup falhou. Workers NAO foram disparados.",
            "goto showlog",
            ":err_worker",
            "call :reon",
            "call :say [ERRO] Um worker falhou. Veja execucao_w*.log. Demais workers",
            "call :say podem continuar rodando em suas janelas; feche-os se desejar.",
            "goto showlog",
            ":showlog",
            "echo ----------------------------------------",
            'type "%LOG%"',
            "echo ----------------------------------------",
            ":fail",
            "pause",
            "exit /b 1",
            ":reon",
            'if not "%TRIGOFF%"=="1" goto :eof',
            "call :say Reativando triggers...",
            f'"%ISQL%" -c 256 -user %USR% -password %PWD% -ch {o.charset} '
            '-i "%~dp0triggers_on.sql" "%DB%" >>"%LOG%" 2>&1',
            "set TRIGOFF=",
            "goto :eof",
            ":say",
            "echo [%time%] %*",
            '>>"%LOG%" echo [%date% %time%] %*',
            "goto :eof",
            "",
        ]
        return "\r\n".join(l)

    def _phase_bat(self, o: PackageOptions, phases: list[dict]) -> str:
        db = o.fdb_path.replace("/", "\\")
        base = ntpath.splitext(ntpath.basename(db))[0]
        l = ["@echo off", "chcp 1252 >nul", "setlocal", f'set "DB={db}"']
        l += self._fb_detect_lines(o)
        l += [f'set "USR={o.user}"', f'set "PWD={o.password}"',
              'set "LOG=%~dp0execucao.log"',
              "call :say ==== Reconstrucao de tabela ====",
              'call :say Firebird em uso: "%FBBIN%"']
        if o.do_backup:
            l += ["set TS=%date:~6,4%%date:~3,2%%date:~0,2%_%time:~0,2%%time:~3,2%%time:~6,2%",
                  "set TS=%TS: =0%", f'set "BKP=%~dp0{base}_%TS%.fbk"',
                  'set "GLOG=%~dp0gbak_%TS%.log"', 'if exist "%GLOG%" del "%GLOG%"',
                  "call :say Backup obrigatorio antes de reconstruir...",
                  '"%GBAK%" -b -g -user %USR% -password %PWD% "%DB%" "%BKP%" -y "%GLOG%" 2>>"%LOG%"',
                  "if errorlevel 1 goto err_bkp",
                  'type "%GLOG%">>"%LOG%" 2>nul', 'del "%GLOG%" 2>nul',
                  'call :say Backup gerado: "%BKP%"']
        if o.triggers:
            l += ["call :say Inativando triggers...",
                  f'"%ISQL%" -c 256 -user %USR% -password %PWD% -ch {o.charset} '
                  f'-i "%~dp0triggers_off.sql" "%DB%" >>"%LOG%" 2>&1',
                  "if errorlevel 1 goto err_run", "set TRIGOFF=1"]
        for p in phases:
            n = p["name"]
            if p.get("triggers_on") and o.triggers:
                l += ["call :say Reativando triggers ANTES desta fase - "
                      "o ajuste depende deles...", "call :reon"]
            l.append(f"call :say Fase {n}...")
            if p.get("gate"):
                l += [f'"%ISQL%" -c 256 -user %USR% -password %PWD% -ch {o.charset} '
                      f'-i "%~dp0{n}.sql" -o "%~dp0gate.txt" "%DB%" 2>>"%LOG%"',
                      'type "%~dp0gate.txt">>"%LOG%" 2>nul',
                      'findstr /c:"GATE_OK" "%~dp0gate.txt" >nul || goto err_gate',
                      f"call :say Fase {n}: OK."]
            else:
                l += [f'"%ISQL%" -c 2048 -user %USR% -password %PWD% -ch {o.charset} '
                      f'-i "%~dp0{n}.sql" "%DB%" >>"%LOG%" 2>&1']
                if not p.get("tolerant"):
                    l.append("if errorlevel 1 goto err_run")
        l += ["goto fim", "",
              ":err_noisql", 'set "LOG=%~dp0execucao.log"',
              "call :say [ERRO] isql.exe nao encontrado.", "goto fail",
              ":err_bkp", 'if exist "%GLOG%" type "%GLOG%">>"%LOG%" 2>nul',
              "call :say [ERRO] Backup falhou. NADA foi alterado.", "goto showlog",
              ":err_gate", "call :reon",
              "call :say [ERRO] Verificacao falhou. Confira execucao.log.",
              "call :say Se as FKs ja foram removidas, rode 09_fk_add.sql para recria-las",
              "call :say ou restaure o backup .fbk gerado nesta pasta.", "goto showlog",
              ":err_run", "call :reon",
              "call :say [ERRO] Fase falhou. Detalhes abaixo:",
              "call :say Estado pode estar parcial: veja o backup .fbk desta pasta.",
              "goto showlog",
              ":showlog", "echo ----------------------------------------",
              'type "%LOG%"', "echo ----------------------------------------", "goto fail",
              ":fim", "call :reon",
              'if exist "%~dp0gate.txt" del "%~dp0gate.txt"',
              ] + self._sweep_lines(o) + [
              "call :say Reconstrucao concluida com sucesso.",
              "call :say A tabela de retencao _KEEP foi mantida para conferencia.",
              "pause", "exit /b 0",
              ":fail", "pause", "exit /b 1",
              ":reon", 'if not "%TRIGOFF%"=="1" goto :eof',
              "call :say Reativando triggers...",
              f'"%ISQL%" -c 256 -user %USR% -password %PWD% -ch {o.charset} '
              f'-i "%~dp0triggers_on.sql" "%DB%" >>"%LOG%" 2>&1',
              "set TRIGOFF=", "goto :eof",
              ":say", "echo [%time%] %*", '>>"%LOG%" echo [%date% %time%] %*',
              "goto :eof", ""]
        return "\r\n".join(l)

    def build_rebuild_package(self, phases: list[dict], opts: PackageOptions) -> str:
        """Pacote de reconstrução: uma fase por .sql + orquestrador com gates."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        work = os.path.join(self.output_dir, f"pacote_rebuild_{ts}")
        os.makedirs(work, exist_ok=True)
        files = []
        try:
            for p in phases:
                fp = os.path.join(work, f"{p['name']}.sql")
                with open(fp, "w", encoding="cp1252", errors="replace") as f:
                    f.write(self._sql_file(p["sql"], True))
                files.append(fp)
            if getattr(opts, "triggers", None):
                self._write_trigger_scripts(work, files, opts.triggers)
            bat = os.path.join(work, "executar.bat")
            with open(bat, "w", encoding="cp1252", errors="replace") as f:
                f.write(self._phase_bat(opts, phases))
            files.append(bat)
            zip_path = os.path.join(self.output_dir, f"eagle_rebuild_{ts}.zip")
            self._zip(files, zip_path, opts.zip_password)
            log.info("Pacote de reconstrução: %s", zip_path)
            return zip_path
        except Exception as e:
            log.error("Falha no pacote de reconstrução: %s", e)
            raise

    def build_parallel_package(self, worker_scripts: list[tuple[str, str]],
                               opts: PackageOptions, iterations: int) -> str:
        """Pacote paralelo: script_wK.sql + probe_wK.sql + worker.bat + executar.bat."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        work = os.path.join(self.output_dir, f"pacote_par_{ts}")
        os.makedirs(work, exist_ok=True)
        files = []
        try:
            for k, (blk, probe) in enumerate(worker_scripts, start=1):
                sp = os.path.join(work, f"script_w{k}.sql")
                with open(sp, "w", encoding="cp1252", errors="replace") as f:
                    f.write(self._sql_file(blk, True))
                pp = os.path.join(work, f"probe_w{k}.sql")
                with open(pp, "w", encoding="cp1252", errors="replace") as f:
                    f.write("SET HEADING OFF;\n" + probe.rstrip().rstrip(";") + ";\n")
                files += [sp, pp]
            if getattr(opts, "with_checkpoint", False):
                for nm, body in (("setup.sql", SETUP_CTL_SQL),
                                 ("reset_checkpoint.sql", RESET_CTL_SQL)):
                    fp = os.path.join(work, nm)
                    with open(fp, "w", encoding="cp1252", errors="replace") as f:
                        f.write(body)
                    files.append(fp)
            wb = os.path.join(work, "worker.bat")
            with open(wb, "w", encoding="cp1252", errors="replace") as f:
                f.write(self._worker_bat(opts, iterations))
            if getattr(opts, "triggers", None):
                self._write_trigger_scripts(work, files, opts.triggers)
            fallback = self._parallel_main_bat(opts, len(worker_scripts))
            files.append(wb)
            if getattr(opts, "use_powershell", False):
                self._write_ps_family(
                    work, opts, files, iterations, len(worker_scripts),
                    True, None, fallback)
            else:
                mb = os.path.join(work, "executar.bat")
                with open(mb, "w", encoding="cp1252", errors="replace") as f:
                    f.write(fallback)
                files.append(mb)
            zip_path = os.path.join(self.output_dir, f"eagle_script_par_{ts}.zip")
            self._zip(files, zip_path, opts.zip_password)
            log.info("Pacote paralelo gerado: %s", zip_path)
            return zip_path
        except Exception as e:
            log.error("Falha no pacote paralelo: %s", e)
            raise

    @staticmethod
    def _ps_cand(c: str) -> str:
        """Candidato FBBIN em sintaxe PS: %VAR% vira "${env:VAR}" (aspas duplas)."""
        import re as _re
        if "%" in c:
            return '"' + _re.sub(r"%([^%]+)%", r"${env:\1}", c) + '"'
        return "'" + c.replace("'", "''") + "'"

    def _ps1_file(self, o: PackageOptions, iterations: int | None,
                  workers: int, has_probe: bool,
                  select_output: str | None) -> str:
        db = o.fdb_path.replace("/", "\\")
        fb_bin = o.fb_bin.replace("/", "\\").rstrip("\\")
        cands = [fb_bin] + [c.replace("/", "\\").rstrip("\\")
                            for c in getattr(o, "fb_bin_candidates", [])
                            if c and c.replace("/", "\\").rstrip("\\") != fb_bin]
        base = ntpath.splitext(ntpath.basename(db))[0]
        q = lambda s: s.replace("'", "''")
        setup = _PS_SETUP if getattr(o, "with_checkpoint", False) else ""
        backup = (_PS_BACKUP.replace("@BASE@", base)
                  if (o.do_backup) else "")
        selout = f"'{q(select_output)}'" if select_output else "$null"
        if workers > 1:
            main = _PS_MAIN_PARALLEL.replace("@NW@", str(workers))
        elif iterations and iterations > 1:
            probe_line = ("if (-not (ProbeHasRows 'probe.sql' 'probe.txt')) "
                          "{ Say 'Nada mais a processar.'; break }") if has_probe else ""
            main = (_PS_MAIN_SINGLE.replace("@ITER@", str(iterations))
                    .replace("@SELOUT@", selout).replace("@PROBE_LINE@", probe_line))
        else:
            main = _PS_MAIN_ONESHOT.replace("@SELOUT@", selout)
        txt = (_PS_TEMPLATE
               .replace("@DB@", q(db))
               .replace("@CANDS@", ", ".join(self._ps_cand(c) for c in cands))
               .replace("@USR@", q(o.user)).replace("@PWD@", q(o.password))
               .replace("@CS@", o.charset)
               .replace("@ITER@", str(iterations or 1))
               .replace("# @SETUP_BLOCK@", setup)
               .replace("# @BACKUP_BLOCK@", backup +
                        (_PS_TRIGOFF if getattr(o, "triggers", None) else ""))
               .replace("# @MAIN_BLOCK@", main)
               .replace("# @SWEEP_BLOCK@",
                        _PS_SWEEP if getattr(o, "do_sweep", False) else ""))
        return txt

    def _write_ps_family(self, work: str, o: PackageOptions, files: list,
                         iterations: int | None, workers: int, has_probe: bool,
                         select_output: str | None, fallback_bat: str):
        """executar.ps1 + executar.bat (launcher Bypass) + executar_cmd.bat (fallback)."""
        ps = os.path.join(work, "executar.ps1")
        with open(ps, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(self._ps1_file(o, iterations, workers, has_probe, select_output))
        ln = os.path.join(work, "executar.bat")
        with open(ln, "w", encoding="cp1252") as f:
            f.write(PS_LAUNCHER)
        fb = os.path.join(work, "executar_cmd.bat")
        with open(fb, "w", encoding="cp1252", errors="replace") as f:
            f.write(fallback_bat)
        files += [ps, ln, fb]

    def _write_trigger_scripts(self, work: str, files: list, triggers: list[str]):
        off = "\n".join([f"ALTER TRIGGER {t} INACTIVE;" for t in triggers] + ["COMMIT;", ""])
        on = "\n".join([f"ALTER TRIGGER {t} ACTIVE;" for t in triggers] + ["COMMIT;", ""])
        for nm, body in (("triggers_off.sql", off), ("triggers_on.sql", on)):
            fp = os.path.join(work, nm)
            with open(fp, "w", encoding="cp1252", errors="replace") as f:
                f.write(f"-- {len(triggers)} trigger(s)\n" + body)
            files.append(fp)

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
            body = sql_body
            if opts.loop_iterations and opts.loop_iterations > 1:
                body = (f"-- Loop de commit: o executavel roda este script ate "
                        f"{opts.loop_iterations}x (um lote ROWS + COMMIT por execucao).\n"
                        + body)
            with open(sql_path, "w", encoding="cp1252", errors="replace") as f:
                f.write(self._sql_file(body, is_dml))
            files.append(sql_path)

            if getattr(opts, "with_checkpoint", False):
                for nm, body in (("setup.sql", SETUP_CTL_SQL),
                                 ("reset_checkpoint.sql", RESET_CTL_SQL)):
                    fp = os.path.join(work, nm)
                    with open(fp, "w", encoding="cp1252", errors="replace") as f:
                        f.write(body)
                    files.append(fp)
            if getattr(opts, "triggers", None):
                self._write_trigger_scripts(work, files, opts.triggers)
            if opts.loop_iterations and opts.probe_sql:
                probe_path = os.path.join(work, "probe.sql")
                with open(probe_path, "w", encoding="cp1252", errors="replace") as f:
                    f.write("-- Sonda de parada do loop (1 = ainda ha linhas a afetar)\n"
                            "SET HEADING OFF;\n" + opts.probe_sql.rstrip().rstrip(";") + ";\n")
                files.append(probe_path)

            fallback = self._bat_file(opts, "script.sql", is_dml, select_output)
            if getattr(opts, "use_powershell", False):
                self._write_ps_family(
                    work, opts, files, opts.loop_iterations, 1,
                    bool(opts.probe_sql), select_output, fallback)
            else:
                bat_path = os.path.join(work, "executar.bat")
                with open(bat_path, "w", encoding="cp1252", errors="replace") as f:
                    f.write(fallback)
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
