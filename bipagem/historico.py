"""Histórico global dos seriais já usados na plataforma (todas as contas juntas). Sem Streamlit nem navegador.

Serve para o robô NÃO ficar tentando ponto por ponto: antes de digitar, pula as versões (com ponto) que já se sabe que existem."""
from .regras import MAX_PONTOS, mais_um_ponto, pontos

TABELA = "bipagem_seriais_usados"
PAGINA = 1000


def carregar(sb):
    """Conjunto de todos os seriais (como digitados, com os pontos) já usados."""
    usados, ini = set(), 0
    while True:
        linhas = sb.table(TABELA).select("serial").order("serial").range(ini, ini + PAGINA - 1).execute().data or []
        usados.update(str(l["serial"]) for l in linhas)
        if len(linhas) < PAGINA:
            return usados
        ini += PAGINA


def primeiro_livre(serial, usados):
    """Primeira versão do serial (acrescentando pontos) que ainda não consta no histórico.
    Para em MAX_PONTOS: dali em diante o robô tenta mesmo assim e a plataforma decide."""
    serial = str(serial)
    while serial in usados and pontos(serial) < MAX_PONTOS:
        serial = mais_um_ponto(serial)
    return serial


def registrar(sb, serial, origem="aceito", lote_id=None, os=None):
    sb.table(TABELA).insert({"serial": str(serial), "origem": origem, "lote_id": lote_id, "os": os}).execute()


def contar(sb):
    r = sb.table(TABELA).select("serial", count="exact").limit(1).execute()
    return int(getattr(r, "count", None) or 0)
