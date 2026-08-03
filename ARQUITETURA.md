# Arquitetura

## Estrutura

```
app/
├── config.py                  Config/DevConfig/ProdConfig + logging
├── models/                    CAMADA DE DADOS — sem dependência de Qt
│   ├── ddl_parser.py          DDL -> Table/Column/ForeignKey + triggers
│   ├── firebird_connection.py conexão fdb + metadados via RDB$
│   ├── fb_aliases.py          leitura do aliases.conf
│   ├── query_generator.py     SQL FB 2.5: WHERE, DML, EXECUTE BLOCK, cascata
│   ├── cleanup_flows.py       fluxos ARECEBER/APAGAR/SAIDAS/ENTRADAS
│   └── script_packager.py     script.sql + .bat/.ps1/.sh + zip
├── controllers/               ORQUESTRAÇÃO
│   ├── connection_controller.py
│   └── query_controller.py
└── views/                     APRESENTAÇÃO
    ├── main_window.py         carrega main_window.ui e liga tudo
    ├── ui/                    *.ui EDITÁVEIS NO QT DESIGNER
    │   ├── main_window.ui     conexão + abas + parâmetros avançados
    │   ├── select_tab.ui
    │   ├── dml_tab.ui         serve a INSERT, UPDATE e DELETE
    │   └── cleanup_tab.ui
    ├── tabs/                  uma classe por aba (carrega seu .ui)
    │   ├── base.py            TabBase + AppContext (injeção de dependências)
    │   ├── select_tab.py  dml_tab.py  cleanup_tab.py
    └── widgets/               widgets reutilizáveis e PROMOVÍVEIS
        ├── common.py          helpers de largura/combo (31 chars do FB)
        ├── where_builder.py  order_by_builder.py  column_value_mapper.py
        ├── limit_bar.py  results_view.py  dialogs.py
```

## Editando a interface no Qt Designer

### Instalando o Designer (NÃO use `pyqt6-tools`)

O pacote `pyqt6-tools` está abandonado: ele fixa PyQt6 6.1.0 e tenta **compilar do
código-fonte**, exigindo `qmake` — falha em Python 3.12+ e é irrecuperável no 3.14.

Use o Designer do PySide6, que edita o mesmo formato `.ui`:

```bash
pip install pyside6-essentials     # wheel abi3: instala em 3.10 … 3.14, sem compilar
pyside6-designer app/views/ui/main_window.ui
```

Ou, no Windows, pelo atalho do projeto:

```bat
abrir_designer.bat
```

PySide6 aqui é **só a ferramenta de edição** — a aplicação continua rodando em
PyQt6 e não passa a depender dele. Alternativas: o Qt Designer avulso do
instalador oficial do Qt, ou editar o XML do `.ui` num editor de texto.

### Editando

1. Abra qualquer arquivo de `app/views/ui/`.
2. Os widgets customizados já vêm **promovidos** (aparecem como caixas cinza com o
   nome da classe — o Designer não executa Python, então não renderiza o conteúdo;
   ele aparece normalmente ao rodar a aplicação). Para adicionar outro, insira um
   `QWidget`, botão direito → *Promote to...* e informe:

   | Classe promovida    | Header (arquivo de cabeçalho)          |
   |---------------------|----------------------------------------|
   | `WhereBuilder`      | `app.views.widgets.where_builder`      |
   | `OrderByBuilder`    | `app.views.widgets.order_by_builder`   |
   | `ColumnValueMapper` | `app.views.widgets.column_value_mapper`|
   | `LimitBar`          | `app.views.widgets.limit_bar`          |
   | `ResultsView`       | `app.views.widgets.results_view`       |

3. Salve o `.ui`. Não há passo de compilação: `uic.loadUi` lê o XML em tempo de
   execução. Rode `python3 run.py` e a mudança já aparece.
4. **Nomes dos objetos são o contrato** com o código (`edFdb`, `cbFlow`,
   `btnPack`...). Renomear no Designer exige ajustar o `.py` da aba.

Regra para novos widgets promovíveis: o construtor aceita **apenas `parent`**.
Dependências entram por setter (`set_controller`, `set_context`, `set_title`).


### Receita: botão flutuante com ícone (ex.: alternar tema)

O toggle de tema **não vive em nenhum layout** — é filho direto da `MainWindow`,
posicionado por coordenadas. Essa é a forma correta de um botão "flutuar" sobre
o conteúdo sem herdar margens de layout (o problema do "quebra margem" que
motivou essa mudança: dentro de um `QHBoxLayout`, o botão ficava colado no
canto, a zero pixels da borda).

**1. Não desenhe o botão no `.ui`.** Ele é criado em código, depois do
`uic.loadUi`, como filho de `self` (a janela), não do `centralwidget`:

```python
self.btnTheme = QToolButton(self)      # parent = janela, NÃO um layout
self.btnTheme.setFixedSize(34, 34)
self.btnTheme.raise_()                 # garante que fica por cima do resto
self._position_floating_button()       # posição inicial — ver passo 3
```

**2. Ícones como arquivos SVG**, carregados por caminho (sem `.qrc`, que exigiria
recompilar a cada mudança de ícone):
```python
QIcon(os.path.join(self.cfg.STATIC_DIR, "icons", "sun.svg"))
```

**3. Posicione manualmente e reaja ao resize.** Um widget fora de layout não
se recoloca sozinho — você precisa fazer isso a cada redimensionamento da
janela, e também **uma vez logo após criar o botão** (o `resizeEvent` só
dispara em resize de verdade; entre a construção e a primeira exibição ele
não roda):

```python
def _position_floating_button(self):
    margem = 12
    self.btnTheme.move(self.width() - self.btnTheme.width() - margem, margem)

def resizeEvent(self, ev):
    super().resizeEvent(ev)
    if hasattr(self, "btnTheme"):
        self._position_floating_button()
```

**4. Uma `QAction` continua sendo a fonte da verdade** (dá o atalho Ctrl+D e
evita laço de sinais — ver seção anterior desta mesma receita se for a
primeira vez implementando):
```python
self.btnTheme.clicked.connect(self.actDark.toggle)
self.actDark.toggled.connect(self.apply_theme)
```

**5. QSS com fundo semi-translúcido permanente** (não só no hover) — como o
botão sobrepõe conteúdo, um fundo sempre visível o destaca como um "chip"
flutuante em vez de parecer mal posicionado:
```css
QToolButton#btnTheme { border: 1px solid #d5d9df; border-radius: 17px;
                       background: rgba(255,255,255,0.92); }
```

**Por que não deixar no Designer, promovido dentro do `.ui`?** Você pode —
basta soltar o widget diretamente sobre o `QMainWindow` no Designer (fora de
qualquer layout) e definir a `geometry` fixa ali. A desvantagem é que essa
geometria não se adapta ao redimensionar a janela; o `resizeEvent` em Python
continua sendo necessário de qualquer forma, então centralizei tudo em código
para manter as duas partes (criação e reposicionamento) juntas e fáceis de
achar.


## Testes

```
python3 tests/run_all.py     # 4 suítes (SQL, limpezas, sweep, UI headless)
```
A suíte de UI sobe a aplicação com `QT_QPA_PLATFORM=offscreen`, valida que todo
`.ui` carrega, que os widgets promovem e que cada aba gera SQL.
