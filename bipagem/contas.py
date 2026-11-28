"""Contas da plataforma Reintegra (parceiros). Sem Streamlit nem navegador: usada pela tela E pelo agente local.

A senha é guardada CRIPTOGRAFADA com a CHAVE_CRIPTO (a mesma dos e-mails/SMS). Nunca é mostrada depois de salva
e nunca vai para auditoria ou para o log. O agente abre a senha no computador do administrador (precisa da CHAVE_CRIPTO no .env)."""
from disparador.crypto import Cofre  # noqa: F401 — reexportado: o agente usa contas.Cofre

TABELA = "bipagem_contas"
STATUS_EM_USO = ("pendente", "executando", "parando", "parado")


class ErroConta(ValueError):
    """Mensagem pronta para mostrar ao administrador."""


def listar(sb, so_ativas=False):
    """Contas SEM a senha (nem a cifrada)."""
    consulta = sb.table(TABELA).select("id,nome,usuario,ativa,criado_em,criado_por")
    if so_ativas:
        consulta = consulta.eq("ativa", True)
    return consulta.order("nome").execute().data or []


def _validar(nome, usuario, senha=None):
    nome, usuario = (nome or "").strip(), (usuario or "").strip()
    if not nome or len(nome) > 60:
        raise ErroConta("Dê um nome para a conta (até 60 letras). Ex.: Renilton, Parceiro João.")
    if not usuario or len(usuario) > 120:
        raise ErroConta("Informe o usuário (login) da plataforma.")
    if senha is not None and not str(senha).strip():
        raise ErroConta("Informe a senha da plataforma.")
    return nome, usuario


def criar(sb, cofre, nome, usuario, senha, quem=""):
    """Cadastra a conta. Sem CHAVE_CRIPTO não grava (a senha nunca vai para o banco em texto puro)."""
    nome, usuario = _validar(nome, usuario, senha)
    if not cofre.ativo:
        raise ErroConta("A `CHAVE_CRIPTO` não está configurada nos secrets do site: por segurança, não salvo senha sem ela (veja o README).")
    if any(c["nome"].lower() == nome.lower() for c in listar(sb)):
        raise ErroConta(f"Já existe uma conta chamada '{nome}'.")
    linha = sb.table(TABELA).insert({"nome": nome, "usuario": usuario, "senha_cifrada": cofre.proteger(str(senha).strip()),
                                     "ativa": True, "criado_por": quem or None}).execute().data[0]
    return {k: linha.get(k) for k in ("id", "nome", "usuario", "ativa")}


def trocar_senha(sb, cofre, conta_id, senha, usuario=None):
    if not cofre.ativo:
        raise ErroConta("A `CHAVE_CRIPTO` não está configurada nos secrets do site.")
    if not str(senha or "").strip():
        raise ErroConta("Informe a nova senha.")
    mudancas = {"senha_cifrada": cofre.proteger(str(senha).strip())}
    if usuario is not None and str(usuario).strip():
        mudancas["usuario"] = str(usuario).strip()
    sb.table(TABELA).update(mudancas).eq("id", int(conta_id)).execute()


def definir_ativa(sb, conta_id, ativa):
    sb.table(TABELA).update({"ativa": bool(ativa)}).eq("id", int(conta_id)).execute()


def lotes_usando(sb, conta_id):
    """Lotes que ainda podem rodar com esta conta (fila, em execução ou parados)."""
    linhas = sb.table("bipagem_lotes").select("id,status").eq("conta_id", int(conta_id)).execute().data or []
    return [l for l in linhas if l.get("status") in STATUS_EM_USO]


def remover(sb, conta_id):
    """Apaga a conta. Bloqueia se algum lote que ainda pode rodar depende dela."""
    usando = lotes_usando(sb, conta_id)
    if usando:
        raise ErroConta(f"A conta é usada por {len(usando)} lote(s) na fila/parados. Cancele ou conclua esses lotes antes de remover "
                        "(ou apenas desative a conta).")
    sb.table(TABELA).delete().eq("id", int(conta_id)).execute()


def credenciais(sb, cofre, conta_id):
    """(usuário, senha) da conta para o agente. Levanta ErroConta com mensagem clara se não der."""
    linhas = sb.table(TABELA).select("*").eq("id", int(conta_id)).execute().data or []
    if not linhas:
        raise ErroConta("A conta escolhida para este lote não existe mais (foi removida).")
    conta = linhas[0]
    if conta.get("ativa") is False:
        raise ErroConta(f"A conta '{conta['nome']}' está desativada. Ative-a na aba Contas ou escolha outra conta.")
    senha = cofre.revelar(conta.get("senha_cifrada"))
    if not senha:
        raise ErroConta(f"Não consegui abrir a senha da conta '{conta['nome']}': confira se a `CHAVE_CRIPTO` do arquivo .env "
                        "do computador é a MESMA dos secrets do site (e instale `cryptography`).")
    return conta["usuario"], senha
