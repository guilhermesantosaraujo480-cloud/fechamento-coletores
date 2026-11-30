"""Listas de seriais da bipagem: guardam o ponto onde parou, para o lote seguinte continuar dali (sem repetir serial).
Sem Streamlit nem navegador: usada pela tela E pelo agente local."""

TABELA = "bipagem_listas"


class ErroLista(ValueError):
    """Mensagem pronta para mostrar ao administrador."""


def _livres(l):
    return max(int(l.get("total") or 0) - int(l.get("indice") or 0), 0)


def listar(sb):
    """Listas SEM os seriais (leve). `livres` = quantos ainda não foram usados."""
    linhas = sb.table(TABELA).select("id,nome,total,indice,criado_em,criado_por").order("id", desc=True).execute().data or []
    for l in linhas:
        l["livres"] = _livres(l)
    return linhas


def obter(sb, lista_id):
    linhas = sb.table(TABELA).select("*").eq("id", int(lista_id)).execute().data or []
    if not linhas:
        return None
    l = linhas[0]
    l["seriais"] = list(l.get("seriais") or [])
    l["livres"] = _livres(l)
    return l


def criar(sb, nome, seriais, quem=""):
    nome = (nome or "").strip()
    seriais = [str(s).strip() for s in seriais if str(s).strip()]
    if not nome or len(nome) > 60:
        raise ErroLista("Dê um nome para a lista (até 60 letras).")
    if not seriais:
        raise ErroLista("A lista não tem nenhum serial.")
    if any(l["nome"].lower() == nome.lower() for l in listar(sb)):
        raise ErroLista(f"Já existe uma lista chamada '{nome}'.")
    linha = sb.table(TABELA).insert({"nome": nome, "seriais": seriais, "total": len(seriais), "indice": 0,
                                     "criado_por": quem or None}).execute().data[0]
    return {"id": linha["id"], "nome": nome, "total": len(seriais), "indice": 0}


def avancar(sb, lista_id, indice):
    """Grava o ponto atual (só para frente: nunca volta por um aviso atrasado)."""
    sb.table(TABELA).update({"indice": int(indice)}).eq("id", int(lista_id)).lt("indice", int(indice)).execute()


def reiniciar(sb, lista_id):
    sb.table(TABELA).update({"indice": 0}).eq("id", int(lista_id)).execute()


def lotes_usando(sb, lista_id):
    linhas = (sb.table("bipagem_lotes").select("id,status").eq("lista_id", int(lista_id)).execute().data or [])
    return [l for l in linhas if l.get("status") in ("pendente", "executando", "parando", "parado")]


def remover(sb, lista_id):
    if lotes_usando(sb, lista_id):
        raise ErroLista("Há lote na fila, rodando ou parado usando esta lista. Termine ou cancele esses lotes antes de remover.")
    sb.table(TABELA).delete().eq("id", int(lista_id)).execute()


def acrescentar(sb, lista_id, extras, no_inicio=True):
    """Soma seriais (que ainda não estão na lista) à lista guardada. `no_inicio` = serão os PRIMEIROS a serem usados
    (entram na posição atual do ponto, sem mexer no que já foi usado); senão vão para o fim. Devolve a lista completa."""
    lista = obter(sb, lista_id)
    if not lista:
        raise ErroLista("A lista não existe mais.")
    existentes = set(lista["seriais"])
    novos = []
    for s in extras:
        s = str(s).strip()
        if s and s not in existentes and s not in novos:
            novos.append(s)
    if novos:
        ponto = min(int(lista.get("indice") or 0), len(lista["seriais"])) if no_inicio else len(lista["seriais"])
        lista["seriais"] = lista["seriais"][:ponto] + novos + lista["seriais"][ponto:]
        lista["total"] = len(lista["seriais"])
        sb.table(TABELA).update({"seriais": lista["seriais"], "total": lista["total"]}).eq("id", int(lista_id)).execute()
    return lista
