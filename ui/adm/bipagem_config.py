"""Bipagem · abas de configuração: contas da plataforma (parceiros) e tipos de aparelho."""
import streamlit as st

from bipagem import contas, equipamentos
from bipagem.regras import EQUIPAMENTOS
from core import auditoria, sessao
from core.config import cfg
from ui.componentes import cartao, confirmar, vazio


def _cofre():
    return contas.Cofre(cfg("CHAVE_CRIPTO"))


# ------------------------------------------------------------------------------------------ contas
def contas_render(sb):
    usuario_site = sessao.usuario_atual()["usuario"]
    cofre = _cofre()
    st.caption("Cadastre aqui as contas da Reintegra de outros parceiros. Na hora de criar um lote você escolhe qual conta o robô vai usar. "
               "A conta do seu computador (arquivo .env) continua funcionando como sempre.")
    if not cofre.ativo:
        st.warning("🔐 A `CHAVE_CRIPTO` não está configurada nos secrets do site. Por segurança, não é possível salvar senhas sem ela (veja o README).")
    else:
        st.info("🔐 A senha é guardada criptografada e nunca aparece de novo. Para o robô usar a conta, coloque no arquivo **.env do seu computador** "
                "a linha `CHAVE_CRIPTO=` com a **mesma chave** dos secrets do site.")
    try:
        lista = contas.listar(sb)
    except Exception as erro:
        st.error(f"Não consegui ler as contas (rodou o `migracao_v14.sql`?): {erro}")
        return

    with cartao():
        st.markdown("**➕ Nova conta**")
        with st.form("bip_form_conta", clear_on_submit=True):
            a, b, c = st.columns(3)
            nome = a.text_input("Nome da conta", placeholder="Ex.: Parceiro João")
            usuario = b.text_input("Usuário na Reintegra", placeholder="Ex.: joao@reintegra")
            senha = c.text_input("Senha na Reintegra", type="password")
            salvar = st.form_submit_button("Salvar conta", type="primary", use_container_width=True)
        if salvar:
            try:
                nova = contas.criar(sb, cofre, nome, usuario, senha, quem=usuario_site)
            except contas.ErroConta as erro:
                st.error(str(erro))
            except Exception as erro:  # noqa: BLE001
                st.error(f"Não foi possível salvar agora: {erro}")
            else:
                auditoria.registrar(sb, usuario_site, "bipagem_conta_criada", f"{nova['nome']} ({nova['usuario']})")  # nunca a senha
                st.toast(f"Conta '{nova['nome']}' salva.", icon="✅")
                st.rerun()

    if not lista:
        vazio("Nenhuma conta de parceiro ainda. O robô usa a conta do arquivo .env do seu computador.")
        return
    for conta in lista:
        with cartao():
            situacao = "🟢 Ativa" if conta.get("ativa") else "⚪ Desativada"
            st.markdown(f"**{conta['nome']}** · {conta['usuario']} · {situacao}")
            c1, c2, c3 = st.columns(3)
            if c1.button("⏸️ Desativar" if conta.get("ativa") else "▶️ Ativar", key=f"bc_at_{conta['id']}", use_container_width=True):
                contas.definir_ativa(sb, conta["id"], not conta.get("ativa"))
                auditoria.registrar(sb, usuario_site, "bipagem_conta_ativa" if not conta.get("ativa") else "bipagem_conta_desativada", conta["nome"])
                st.rerun()
            with st.expander("🔑 Trocar senha ou usuário"):
                with st.form(f"bc_form_senha_{conta['id']}", clear_on_submit=True):
                    novo_usuario = st.text_input("Usuário", value=conta["usuario"], key=f"bc_usu_{conta['id']}")
                    nova_senha = st.text_input("Nova senha", type="password", key=f"bc_sen_{conta['id']}")
                    if st.form_submit_button("Salvar"):
                        try:
                            contas.trocar_senha(sb, cofre, conta["id"], nova_senha, usuario=novo_usuario)
                        except contas.ErroConta as erro:
                            st.error(str(erro))
                        else:
                            auditoria.registrar(sb, usuario_site, "bipagem_conta_senha_trocada", conta["nome"])
                            st.toast("Conta atualizada.", icon="✅")
                            st.rerun()
            with st.expander("🗑️ Remover conta"):
                if confirmar(f"Confirmo remover a conta {conta['nome']}", f"bc_conf_{conta['id']}") and st.button(
                        "Remover", key=f"bc_rm_{conta['id']}"):
                    try:
                        contas.remover(sb, conta["id"])
                    except contas.ErroConta as erro:
                        st.error(str(erro))
                    else:
                        auditoria.registrar(sb, usuario_site, "bipagem_conta_removida", conta["nome"])
                        st.rerun()


# ------------------------------------------------------------------------------------- aparelhos
def aparelhos_render(sb):
    usuario_site = sessao.usuario_atual()["usuario"]
    st.caption("Tipos de aparelho que aparecem na hora de criar o lote. O **código** é o que o robô digita no menu da plataforma para achar o aparelho.")
    with cartao():
        st.markdown("**Já disponíveis**")
        st.dataframe([{"Aparelho": r, "Código": c, "Origem": "Padrão"} for r, c in EQUIPAMENTOS.items()], hide_index=True, use_container_width=True)
    try:
        extras = equipamentos.cadastrados(sb, so_ativos=False)
    except Exception as erro:
        st.error(f"Não consegui ler os tipos cadastrados (rodou o `migracao_v14.sql`?): {erro}")
        return

    with cartao():
        st.markdown("**➕ Novo tipo de aparelho**")
        with st.form("bip_form_equip", clear_on_submit=True):
            a, b = st.columns(2)
            rotulo = a.text_input("Nome (como aparece no menu da plataforma)", placeholder="Ex.: 005 DECODER")
            codigo = b.text_input("Código que o robô digita", placeholder="Ex.: 005")
            salvar = st.form_submit_button("Salvar aparelho", type="primary", use_container_width=True)
        if salvar:
            try:
                novo = equipamentos.criar(sb, rotulo, codigo, quem=usuario_site)
            except equipamentos.ErroEquipamento as erro:
                st.error(str(erro))
            except Exception as erro:  # noqa: BLE001
                st.error(f"Não foi possível salvar agora: {erro}")
            else:
                auditoria.registrar(sb, usuario_site, "bipagem_aparelho_criado", f"{novo['rotulo']} ({novo['codigo']})")
                st.toast(f"Aparelho '{novo['rotulo']}' salvo.", icon="✅")
                st.rerun()
        st.caption("💡 Faça o primeiro teste com um lote de **1 ordem** para conferir se o código acha o aparelho certo no menu.")

    if not extras:
        return
    with cartao():
        st.markdown("**Cadastrados por você**")
        for e in extras:
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.write(f"**{e['rotulo']}** · código `{e['codigo']}` · {'🟢 Ativo' if e.get('ativo') else '⚪ Desativado'}")
            if c2.button("⏸️ Desativar" if e.get("ativo") else "▶️ Ativar", key=f"be_at_{e['id']}", use_container_width=True):
                equipamentos.definir_ativo(sb, e["id"], not e.get("ativo"))
                st.rerun()
            if c3.button("🗑️ Remover", key=f"be_rm_{e['id']}", use_container_width=True):
                equipamentos.remover(sb, e["id"])
                auditoria.registrar(sb, usuario_site, "bipagem_aparelho_removido", e["rotulo"])
                st.rerun()


# ----------------------------------------------------------------------------------------- listas
def listas_render(sb):
    from bipagem import listas
    usuario_site = sessao.usuario_atual()["usuario"]
    st.caption("Listas de seriais guardadas. Cada lote ligado a uma lista continua do primeiro serial ainda não usado. "
               "Para criar uma, envie o PDF/planilha em **🆕 Novo lote** e deixe o nome da lista preenchido.")
    try:
        todas = listas.listar(sb)
    except Exception as erro:
        st.error(f"Não consegui ler as listas (rodou o `migracao_v15.sql`?): {erro}")
        return
    if not todas:
        vazio("Nenhuma lista guardada ainda.")
        return
    for l in todas:
        with cartao():
            usados = min(int(l.get("indice") or 0), int(l["total"]))
            st.markdown(f"**{l['nome']}** · {usados} usados · {l['livres']} livres · {l['total']} no total")
            st.progress(usados / max(int(l["total"]), 1))
            c1, c2 = st.columns(2)
            with c1.expander("↩️ Recomeçar do primeiro serial"):
                st.caption("Só use se esses seriais voltaram a ficar livres na plataforma.")
                if confirmar(f"Confirmo recomeçar a lista {l['nome']}", f"bl_conf_{l['id']}") and st.button(
                        "Recomeçar", key=f"bl_rec_{l['id']}"):
                    listas.reiniciar(sb, l["id"])
                    auditoria.registrar(sb, usuario_site, "bipagem_lista_reiniciada", l["nome"])
                    st.rerun()
            with c2.expander("🗑️ Remover lista"):
                if confirmar(f"Confirmo remover a lista {l['nome']}", f"bl_confr_{l['id']}") and st.button(
                        "Remover", key=f"bl_rm_{l['id']}"):
                    try:
                        listas.remover(sb, l["id"])
                    except listas.ErroLista as erro:
                        st.error(str(erro))
                    else:
                        auditoria.registrar(sb, usuario_site, "bipagem_lista_removida", l["nome"])
                        st.rerun()
