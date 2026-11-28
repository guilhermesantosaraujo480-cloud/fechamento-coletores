"""Tipos de aparelho da bipagem: os 4 originais (no código) + os que o administrador cadastra (banco). Sem Streamlit."""
import re

from .regras import EQUIPAMENTOS

TABELA = "bipagem_equipamentos"
CODIGO_VALIDO = re.compile(r"^[A-Za-z0-9 ._/-]{1,20}$")


class ErroEquipamento(ValueError):
    """Mensagem pronta para mostrar ao administrador."""


def cadastrados(sb, so_ativos=True):
    consulta = sb.table(TABELA).select("id,rotulo,codigo,ativo")
    if so_ativos:
        consulta = consulta.eq("ativo", True)
    return consulta.order("rotulo").execute().data or []


def todos(sb):
    """{rótulo: código}: originais primeiro, depois os cadastrados. Se o banco não responder, devolve só os originais."""
    mapa = dict(EQUIPAMENTOS)
    try:
        for e in cadastrados(sb):
            mapa.setdefault(e["rotulo"], e["codigo"])
    except Exception:  # noqa: BLE001 — sem a tabela (migracao_v14) ou sem rede: os originais continuam funcionando
        pass
    return mapa


def criar(sb, rotulo, codigo, quem=""):
    rotulo, codigo = (rotulo or "").strip(), (codigo or "").strip()
    if not rotulo or len(rotulo) > 60:
        raise ErroEquipamento("Informe o nome do aparelho (como aparece no menu da plataforma), até 60 letras.")
    if not CODIGO_VALIDO.match(codigo):
        raise ErroEquipamento("O código é o que o robô digita para achar o aparelho no menu (ex.: 002). "
                              "Use até 20 letras, números, espaço, ponto, barra ou hífen.")
    if rotulo.lower() in {r.lower() for r in EQUIPAMENTOS} or any(e["rotulo"].lower() == rotulo.lower() for e in cadastrados(sb, so_ativos=False)):
        raise ErroEquipamento(f"Já existe um aparelho chamado '{rotulo}'.")
    linha = sb.table(TABELA).insert({"rotulo": rotulo, "codigo": codigo, "ativo": True, "criado_por": quem or None}).execute().data[0]
    return {k: linha.get(k) for k in ("id", "rotulo", "codigo")}


def definir_ativo(sb, equipamento_id, ativo):
    sb.table(TABELA).update({"ativo": bool(ativo)}).eq("id", int(equipamento_id)).execute()


def remover(sb, equipamento_id):
    """Apaga um tipo cadastrado. Lotes já criados guardam o código, então não são afetados."""
    sb.table(TABELA).delete().eq("id", int(equipamento_id)).execute()


def codigos_para(sb, rotulos):
    """Códigos na mesma ordem dos rótulos escolhidos. Levanta ErroEquipamento se algum tipo não existir mais."""
    mapa = todos(sb)
    faltando = [r for r in rotulos if r not in mapa]
    if faltando:
        raise ErroEquipamento("Tipo de aparelho não encontrado: " + ", ".join(faltando))
    return [mapa[r] for r in rotulos]
