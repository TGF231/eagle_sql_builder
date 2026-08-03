# Eagle SQL Builder — Firebird 2.5

Gerador visual de scripts SQL/ISQL (estilo IBExpert) para o banco Eagle.

## Instalação
```
pip install -r requirements.txt
python run.py
```

## Fluxo
1. **Conexão**: informe o caminho do `.FDB` (local ou `host:caminho`) e conecte — os metadados
   reais (tabelas, colunas, tipos, PK/FK) são lidos das tabelas `RDB$`. Sem conexão, a app já
   inicia com as 368 tabelas mapeadas de `diagrama_tables_eagle.txt`.
2. **SELECT**: tabela + colunas (checkbox) + WHERE visual + ORDER BY + FIRST/SKIP. Pré-visualize, edite o SQL, execute e navegue pelo resultado com **paginação** (100–5000 linhas/página, Anterior/Próxima) — cada página é buscada no servidor embrulhando o SELECT em derived table com `FIRST/SKIP`, sem carregar tudo em memória. Exportação XLSX/CSV salva a página exibida.
   (equivalente FB 2.5 de LIMIT/OFFSET). Pré-visualize, edite o SQL, execute e exporte XLSX/CSV.
3. **INSERT/UPDATE/DELETE**: mapeador coluna→valor (aspas automáticas por tipo; aceita
   `NULL`, `CURRENT_TIMESTAMP`, `GEN_ID(gen,1)`), WHERE visual, SQL editável. DML sem WHERE
   pede confirmação.
4. **Pacote**: gera `.zip` com `script.sql` + `executar.bat` (e opcional `executar.sh`)
   chamando `isql.exe` com `-user/-password/-ch WIN1252 -i`.

## Parâmetros avançados
- **Loop de Commit** (UPDATE/DELETE): repete o DML com `ROWS <lote>` + `COMMIT` por N
  iterações — o padrão seguro no FB 2.5, que não permite COMMIT dentro de EXECUTE BLOCK.
  Iterações excedentes são no-ops.
- **Backup automático**: o `.bat` roda `gbak -b -g` gerando `NOME_TIMESTAMP.gbak` e **aborta
  o DML se o backup falhar**.
- **Compactar com senha**: usa `pyminizip` (zip AES/zipcrypto).

## Configuração
`app/config.py`: caminho do Firebird (`FB_BIN`), charset, diretório de saída
(`~/eagle_scripts`, onde também fica `eagle_builder.log`). `EAGLE_ENV=dev` ativa log DEBUG.

## Estrutura (MVC)

Detalhes e guia do Qt Designer: **ARQUITETURA.md**
```
app/models       firebird_connection.py (fdb + RDB$), ddl_parser.py, query_generator.py, script_packager.py
app/views        main_window.py, query_builder_view.py, results_view.py
app/controllers  connection_controller.py, query_controller.py
```

## Subselect por FK (WHERE)
Quando a coluna escolhida numa condição WHERE participa de uma FK, o botão **Sub…** é
habilitado e os operadores `IN/NOT IN/EXISTS/NOT EXISTS (SUBSELECT)` aparecem. A subjanela
abre o construtor de WHERE **da tabela referenciada** (recursivo: FKs dela também abrem
subselects) e gera, por exemplo:
`DELETE FROM RECEBIMENTOS WHERE ARECEBER_ID IN (SELECT ARECEBER_ID FROM ARECEBER WHERE ARECEBER_SALDO = 0)`.
`EXISTS/NOT EXISTS` geram subconsulta correlacionada (`SELECT 1 ... WHERE ref.col = pai.col`).

## executar.bat
O `.bat` valida a existência do `isql.exe` antes de rodar, registra gbak em `execucao.log`
(gerado ao lado do script) e termina com `pause` em todos os caminhos (sucesso e erro) —
o console não fecha sozinho no duplo clique.

### Loop de commit otimizado
O `script.sql` contém **uma única instância** do DML (`ROWS <lote>; COMMIT;`). O loop fica no
`executar.bat` (`for /L`) / `executar.sh` (`while`), que roda o script até N vezes. A cada lote,
uma sonda (`probe.sql`: `SELECT FIRST 1 1` com o mesmo WHERE) verifica se ainda há linhas e
**encerra o loop antecipadamente** quando o trabalho acaba — as N iterações viram apenas um teto
de segurança. O backup gbak roda uma única vez, antes do loop.

### Layout do construtor
Todas as colunas das grades (WHERE, ORDER BY, mapeador) são redimensionáveis (modo
Interactive). Os combos dentro das células têm política de tamanho flexível — nunca
sobrepõem colunas vizinhas ao redimensionar; apenas a **lista suspensa** (popup) tem
largura mínima garantida: 31 caracteres (identificador FB) nos combos de coluna/tabela
e o rótulo mais longo nos combos de operador.
