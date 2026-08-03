"""Leitura do aliases.conf do Firebird (2.5: fica na raiz da instalação)."""
import logging
import os
import re

log = logging.getLogger(__name__)

_LINE = re.compile(r"^\s*([^#;=\s][^=]*?)\s*=\s*(.+?)\s*$")


def read_aliases(fb_bin: str) -> dict[str, str]:
    """{alias: caminho} a partir do aliases.conf. Procura na pasta pai do bin
    (padrão do FB 2.5), no próprio bin e em fbdatabases.conf como fallback."""
    fb_bin = (fb_bin or "").replace("/", os.sep).rstrip("\\/")
    roots = [os.path.dirname(fb_bin), fb_bin]
    names = ["aliases.conf", "fbdatabases.conf", "databases.conf"]
    for root in roots:
        for name in names:
            path = os.path.join(root, name)
            if not os.path.isfile(path):
                continue
            out: dict[str, str] = {}
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    for ln in f:
                        m = _LINE.match(ln)
                        if m:
                            out[m.group(1).strip()] = m.group(2).strip()
            except OSError as e:
                log.warning("Falha lendo %s: %s", path, e)
                continue
            if out:
                log.info("%d alias(es) em %s", len(out), path)
                return out
    return {}
