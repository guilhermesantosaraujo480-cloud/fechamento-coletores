"""Bipagem v14: contas de parceiros (senha criptografada), tipos de aparelho cadastráveis e 1 a 10 aparelhos por OS."""
import tempfile
import unittest

from tests import fakes

ST = fakes.instalar()

from cryptography.fernet import Fernet  # noqa: E402

from bipagem import agente, contas, equipamentos, extracao, fila, historico, listas, regras  # noqa: E402
from tests.test_bipagem import PlataformaFalsa, rodar  # noqa: E402
from tests.test_ui_smoke import Base  # noqa: E402


def cofre():
    return contas.Cofre(Fernet.generate_key().decode())


class TestContas(unittest.TestCase):
    def test_cria_cifrada_e_nao_expoe_senha(self):
        sb, c = fakes.FakeSupabase(), cofre()
        nova = contas.criar(sb, c, " João ", "joao@reintegra", "segredo123", quem="adm")
        self.assertEqual(nova["nome"], "João")
        guardada = sb.tabelas["bipagem_contas"][0]["senha_cifrada"]
        self.assertTrue(guardada.startswith("enc:"))
        self.assertNotIn("segredo123", guardada)
        for linha in contas.listar(sb):
            self.assertNotIn("senha_cifrada", linha)
        self.assertEqual(contas.credenciais(sb, c, nova["id"]), ("joao@reintegra", "segredo123"))

    def test_sem_chave_nao_salva(self):
        sb = fakes.FakeSupabase()
        with self.assertRaises(contas.ErroConta):
            contas.criar(sb, contas.Cofre(""), "A", "a", "s")
        self.assertEqual(sb.tabelas.get("bipagem_contas", []), [])

    def test_validacoes_e_duplicada(self):
        sb, c = fakes.FakeSupabase(), cofre()
        for args in (("", "u", "s"), ("n", "", "s"), ("n", "u", " ")):
            with self.assertRaises(contas.ErroConta):
                contas.criar(sb, c, *args)
        contas.criar(sb, c, "Ana", "ana", "s")
        with self.assertRaises(contas.ErroConta):
            contas.criar(sb, c, "ana", "outra", "s")

    def test_credenciais_erros_claros(self):
        sb, c = fakes.FakeSupabase(), cofre()
        with self.assertRaises(contas.ErroConta):  # não existe
            contas.credenciais(sb, c, 99)
        nova = contas.criar(sb, c, "Ana", "ana", "s")
        with self.assertRaises(contas.ErroConta):  # chave diferente da do site
            contas.credenciais(sb, cofre(), nova["id"])
        contas.definir_ativa(sb, nova["id"], False)
        with self.assertRaises(contas.ErroConta):
            contas.credenciais(sb, c, nova["id"])
        self.assertEqual(contas.listar(sb, so_ativas=True), [])

    def test_trocar_senha(self):
        sb, c = fakes.FakeSupabase(), cofre()
        nova = contas.criar(sb, c, "Ana", "ana", "velha")
        contas.trocar_senha(sb, c, nova["id"], "nova", usuario="ana2")
        self.assertEqual(contas.credenciais(sb, c, nova["id"]), ("ana2", "nova"))

    def test_remover_bloqueada_com_lote_em_uso(self):
        sb, c = fakes.FakeSupabase(), cofre()
        nova = contas.criar(sb, c, "Ana", "ana", "s")
        sb.tabelas["bipagem_lotes"] = [{"id": 1, "conta_id": nova["id"], "status": "pendente"}]
        with self.assertRaises(contas.ErroConta):
            contas.remover(sb, nova["id"])
        sb.tabelas["bipagem_lotes"][0]["status"] = "concluido"
        contas.remover(sb, nova["id"])
        self.assertEqual(sb.tabelas["bipagem_contas"], [])


class TestEquipamentos(unittest.TestCase):
    def test_todos_inclui_padrao_e_cadastrados(self):
        sb = fakes.FakeSupabase()
        equipamentos.criar(sb, "005 DECODER", "005", quem="adm")
        t = equipamentos.todos(sb)
        for rotulo, codigo in regras.EQUIPAMENTOS.items():
            self.assertEqual(t[rotulo], codigo)
        self.assertEqual(t["005 DECODER"], "005")
        self.assertEqual(equipamentos.codigos_para(sb, ["002 HGU", "005 DECODER"]), [regras.EQUIPAMENTOS["002 HGU"], "005"])

    def test_validacao_e_duplicado(self):
        sb = fakes.FakeSupabase()
        for rotulo, codigo in (("", "1"), ("X", ""), ("X", "a;b"), ("002 HGU", "9")):
            with self.assertRaises(equipamentos.ErroEquipamento):
                equipamentos.criar(sb, rotulo, codigo)
        equipamentos.criar(sb, "X", "7")
        with self.assertRaises(equipamentos.ErroEquipamento):
            equipamentos.criar(sb, "x", "8")

    def test_desativado_some_da_lista(self):
        sb = fakes.FakeSupabase()
        e = equipamentos.criar(sb, "X", "7")
        equipamentos.definir_ativo(sb, e["id"], False)
        self.assertNotIn("X", equipamentos.todos(sb))

    def test_sem_tabela_cai_no_padrao(self):
        class Quebrado:
            def table(self, *_):
                raise RuntimeError("sem tabela")
        self.assertEqual(equipamentos.todos(Quebrado()), dict(regras.EQUIPAMENTOS))


class TestLoteComNAparelhos(unittest.TestCase):
    def test_criar_lote_10_aparelhos_guarda_codigos_e_conta(self):
        sb = fakes.FakeSupabase()
        rot = list(regras.EQUIPAMENTOS)
        equips = [rot[i % len(rot)] for i in range(10)]
        cods = [regras.EQUIPAMENTOS[e] for e in equips]
        lote = fila.criar_lote(sb, "adm", "L", [f"S{i}" for i in range(20)], 10, equips[0], equips[1], 2,
                               equips=equips, codigos=cods, conta_id=5, conta_nome="Ana")
        self.assertEqual((lote["qtd_aparelhos"], lote["equips"], lote["codigos"], lote["conta_id"], lote["conta_nome"]),
                         (10, equips, cods, 5, "Ana"))

    def test_limites(self):
        sb = fakes.FakeSupabase()
        rot = list(regras.EQUIPAMENTOS)
        with self.assertRaises(ValueError):
            fila.criar_lote(sb, "adm", "L", ["S1"] * 30, 11, rot[0], rot[0], 1, equips=[rot[0]] * 11, codigos=["1"] * 11)
        with self.assertRaises(ValueError):
            fila.criar_lote(sb, "adm", "L", ["S1"], 3, rot[0], rot[0], 1, equips=[rot[0]] * 2, codigos=["1"] * 2)

    def test_motor_com_tres_aparelhos_por_os(self):
        l = {"id": 1, "seriais": [f"S{i}" for i in range(6)], "qtd_aparelhos": 3, "equip1": "a", "equip2": "b",
             "equips": ["a", "b", "c"], "codigos": ["11", "22", "33"], "limite_ordens": 2, "indice_pool": 0,
             "ordens_ok": 0, "ordens_erro": 0}
        plat = PlataformaFalsa(["OS1", "OS2"])
        (status, _), api = rodar(plat, l)
        self.assertEqual(status, "concluido")
        self.assertEqual([c for c, _ in plat.por_os["OS1"]], ["11", "22", "33"])
        self.assertEqual(plat.por_os["OS2"][2], ("33", "S5"))
        self.assertEqual(api.itens[0]["todos"], ["S0", "S1", "S2"])

    def test_motor_com_dez_aparelhos(self):
        l = {"id": 1, "seriais": [f"S{i}" for i in range(10)], "qtd_aparelhos": 10, "equip1": "a", "equip2": "b",
             "equips": list("abcdefghij"), "codigos": [str(i) for i in range(10)], "limite_ordens": 1, "indice_pool": 0,
             "ordens_ok": 0, "ordens_erro": 0}
        plat = PlataformaFalsa(["OS1"])
        (status, _), _ = rodar(plat, l)
        self.assertEqual(status, "concluido")
        self.assertEqual(len(plat.por_os["OS1"]), 10)

    def test_lote_antigo_sem_codigos_usa_equip1_equip2(self):
        l = {"qtd_aparelhos": 2, "equip1": "002 HGU", "equip2": "001 IPTV"}
        self.assertEqual(regras.codigos_do_lote(l), [regras.EQUIPAMENTOS["002 HGU"], regras.EQUIPAMENTOS["001 IPTV"]])


class TestAmbienteDoLote(unittest.TestCase):
    def test_sem_conta_usa_o_env(self):
        env = {"USUARIO": "renilton", "SENHA": "x"}
        self.assertIs(agente._ambiente_do_lote(None, {"conta_id": None}, env), env)

    def test_com_conta_troca_usuario_e_senha(self):
        sb = fakes.FakeSupabase()
        chave = Fernet.generate_key().decode()
        c = contas.Cofre(chave)
        nova = contas.criar(sb, c, "Ana", "ana@r", "pw")
        env = {"USUARIO": "renilton", "SENHA": "x", "CHAVE_CRIPTO": chave}
        r = agente._ambiente_do_lote(sb, {"conta_id": nova["id"]}, env)
        self.assertEqual((r["USUARIO"], r["SENHA"]), ("ana@r", "pw"))
        self.assertEqual(env["USUARIO"], "renilton")  # original intacto

    def test_sem_chave_no_env_da_erro_claro(self):
        sb = fakes.FakeSupabase()
        nova = contas.criar(sb, cofre(), "Ana", "ana", "pw")
        with self.assertRaises(contas.ErroConta):
            agente._ambiente_do_lote(sb, {"conta_id": nova["id"]}, {"USUARIO": "r", "SENHA": "x"})


class TestTelasConfig(Base):

    def test_abas_novas_com_banco_vazio_e_quebrado(self):
        from ui.adm import bipagem
        class Quebrado:
            def table(self, *_):
                raise RuntimeError("sem migração")
        for db in (fakes.FakeSupabase(), Quebrado()):
            ST.avisos.clear()
            for secao in bipagem.SECOES[2:]:
                ST.respostas["nav_bipagem"] = secao
                bipagem.render(db)

    def test_novo_lote_com_quatro_aparelhos_pela_tela(self):
        import pandas as pd
        from io import BytesIO
        from ui.adm import bipagem
        buf = BytesIO()
        pd.DataFrame({"Numero": [f"S{i}" for i in range(8)]}).to_excel(buf, index=False)

        from tests.test_novidades import Arquivo
        Arq = lambda: Arquivo("Os.xlsx", buf.getvalue())  # noqa: E731
        db = fakes.FakeSupabase()
        ST.respostas.update({"nav_bipagem": bipagem.SECOES[0], "bip_arquivo": Arq(), "bip_qtd": 4, "bip_eq1": "002 HGU",
                             "bip_eq2": "001 IPTV", "bip_confirma": True, "bip_enfileirar": True})
        bipagem.render(db)
        lote = db.tabelas.get("bipagem_lotes", [{}])[0]
        self.assertEqual(lote.get("qtd_aparelhos"), 4)
        self.assertEqual(len(lote.get("codigos", [])), 4)


class TestListas(Base):
    def test_criar_avancar_nunca_volta_e_livres(self):
        sb = fakes.FakeSupabase()
        nova = listas.criar(sb, "Mês", [f"S{i}" for i in range(10)], quem="adm")
        listas.avancar(sb, nova["id"], 4)
        listas.avancar(sb, nova["id"], 2)  # aviso atrasado não pode voltar o ponto
        self.assertEqual(listas.obter(sb, nova["id"])["livres"], 6)
        self.assertNotIn("seriais", listas.listar(sb)[0])
        listas.reiniciar(sb, nova["id"])
        self.assertEqual(listas.obter(sb, nova["id"])["livres"], 10)

    def test_validacoes_e_remocao_bloqueada(self):
        sb = fakes.FakeSupabase()
        with self.assertRaises(listas.ErroLista):
            listas.criar(sb, "", ["a"])
        with self.assertRaises(listas.ErroLista):
            listas.criar(sb, "X", [])
        nova = listas.criar(sb, "X", ["a", "b"])
        with self.assertRaises(listas.ErroLista):
            listas.criar(sb, "x", ["c"])
        sb.tabelas["bipagem_lotes"] = [{"id": 1, "lista_id": nova["id"], "status": "pendente"}]
        with self.assertRaises(listas.ErroLista):
            listas.remover(sb, nova["id"])
        sb.tabelas["bipagem_lotes"][0]["status"] = "concluido"
        listas.remover(sb, nova["id"])
        self.assertEqual(sb.tabelas["bipagem_listas"], [])

    def test_segundo_lote_continua_de_onde_o_primeiro_parou(self):
        sb = fakes.FakeSupabase()
        seriais = [f"S{i}" for i in range(10)]
        nova = listas.criar(sb, "Mês", seriais)
        rot = list(regras.EQUIPAMENTOS)
        # os dois lotes são criados ANTES de rodar nenhum (fila cheia)
        a = fila.criar_lote(sb, "adm", "A", seriais, 2, rot[0], rot[1], 3, lista_id=nova["id"], lista_nome="Mês")
        b = fila.criar_lote(sb, "adm", "B", seriais, 1, rot[0], None, 2, lista_id=nova["id"], lista_nome="Mês")
        la = agente._continuar_da_lista(sb, a, log=lambda *x: None)
        self.assertEqual(la["indice_pool"], 0)
        api = agente.ApiLote(sb, a["id"], pasta_logs=tempfile.mkdtemp(), log=lambda *x: None, lista_id=a["lista_id"])
        plat = PlataformaFalsa(["OS1", "OS2", "OS3"])
        (status, _), _ = rodar(plat, la, api=api)
        self.assertEqual(status, "concluido")
        self.assertEqual(listas.obter(sb, nova["id"])["indice"], 6)  # 3 OS x 2 aparelhos
        lb = agente._continuar_da_lista(sb, b, log=lambda *x: None)
        self.assertEqual(lb["indice_pool"], 6)
        plat2 = PlataformaFalsa(["OS4", "OS5"])
        rodar(plat2, lb)
        usados_b = [s for lista in plat2.por_os.values() for _, s in lista]
        self.assertEqual(usados_b, ["S6", "S7"])  # sem repetir nenhum do lote A

    def test_lote_sem_lista_ou_lista_removida_segue_normal(self):
        sb = fakes.FakeSupabase()
        l = {"id": 1, "indice_pool": 3}
        self.assertIs(agente._continuar_da_lista(sb, l), l)
        l2 = {"id": 2, "lista_id": 99, "indice_pool": 3}
        self.assertEqual(agente._continuar_da_lista(sb, l2, log=lambda *x: None)["indice_pool"], 3)

    def test_tela_listas_e_novo_lote_a_partir_de_lista(self):
        from ui.adm import bipagem
        db = fakes.FakeSupabase()
        nova = listas.criar(db, "Mês", [f"S{i}" for i in range(8)])
        listas.avancar(db, nova["id"], 2)
        ST.respostas.update({"nav_bipagem": bipagem.SECOES[4]})
        bipagem.render(db)
        ST.respostas.update({"nav_bipagem": bipagem.SECOES[0], "bip_origem": "📚 Mês — 6 livres de 8", "bip_qtd": 2,
                             "bip_confirma": True, "bip_enfileirar": True})
        bipagem.render(db)
        lote = db.tabelas["bipagem_lotes"][0]
        self.assertEqual((lote["lista_id"], lote["lista_nome"], len(lote["seriais"])), (nova["id"], "Mês", 8))


class ApiComHistorico:
    """Api falsa que também recebe o histórico de seriais (como o agente de verdade)."""
    def __init__(self):
        self.itens, self.gravados = [], []
    def deve_parar(self): return False
    def progresso(self, **c): pass
    def item(self, **c): self.itens.append(c)
    def sinal(self, info=""): pass
    def serial_usado(self, serial, origem="aceito", os=None): self.gravados.append((serial, origem, os))


class TestHistorico(unittest.TestCase):
    def test_primeiro_livre_pula_versoes_usadas_e_para_no_limite(self):
        usados = {"A", "A.", "A.."}
        self.assertEqual(historico.primeiro_livre("A", usados), "A...")
        self.assertEqual(historico.primeiro_livre("B", usados), "B")
        todos = {"X" + "." * k for k in range(regras.MAX_PONTOS + 1)}
        self.assertEqual(historico.primeiro_livre("X", todos), "X" + "." * regras.MAX_PONTOS)

    def test_carregar_pagina_e_registrar(self):
        sb = fakes.FakeSupabase()
        for i in range(2300):
            sb.tabelas.setdefault("bipagem_seriais_usados", []).append({"serial": f"S{i:05d}"})
        self.assertEqual(len(historico.carregar(sb)), 2300)
        historico.registrar(sb, "NOVO.", "recusado", 7, "OS1")
        self.assertIn("NOVO.", historico.carregar(sb))

    def test_motor_vai_direto_ao_ponto_livre_sem_tentar_um_por_um(self):
        hist = {"S0", "S0.", "S0.."}
        plat = PlataformaFalsa(["OS1"])
        api = ApiComHistorico()
        l = {"id": 1, "seriais": ["S0", "S1"], "qtd_aparelhos": 1, "equip1": "002 HGU", "equip2": None, "limite_ordens": 1,
             "indice_pool": 0, "ordens_ok": 0, "ordens_erro": 0}
        status, _ = __import__("bipagem.motor", fromlist=["x"]).executar(l, plat, api, log=lambda *a: None, hoje=lambda: "01/01/2026",
                                                                         historico=hist)
        self.assertEqual(status, "concluido")
        self.assertEqual(plat.digitados, ["S0..."])  # uma tentativa só
        self.assertEqual(api.gravados[0][:2], ("S0...", "aceito"))
        self.assertIn("S0...", hist)

    def test_recusa_nova_e_aprendida_e_registrada(self):
        plat = PlataformaFalsa(["OS1"], duplicados={"S0", "S0."})  # a plataforma recusa, mas o histórico não sabia
        api = ApiComHistorico()
        l = {"id": 1, "seriais": ["S0"], "qtd_aparelhos": 1, "equip1": "002 HGU", "equip2": None, "limite_ordens": 1,
             "indice_pool": 0, "ordens_ok": 0, "ordens_erro": 0}
        from bipagem import motor
        motor.executar(l, plat, api, log=lambda *a: None, hoje=lambda: "01/01/2026", historico=set())
        self.assertEqual([g[:2] for g in api.gravados], [("S0", "recusado"), ("S0.", "recusado"), ("S0..", "aceito")])

    def test_serial_esgotado_passa_para_o_proximo_da_lista(self):
        hist = {"S0" + "." * k for k in range(regras.MAX_PONTOS + 1)}
        plat = PlataformaFalsa(["OS1"])
        l = {"id": 1, "seriais": ["S0", "S1"], "qtd_aparelhos": 1, "equip1": "002 HGU", "equip2": None, "limite_ordens": 1,
             "indice_pool": 0, "ordens_ok": 0, "ordens_erro": 0}
        from bipagem import motor
        status, _ = motor.executar(l, plat, ApiComHistorico(), log=lambda *a: None, hoje=lambda: "01/01/2026", historico=hist)
        self.assertEqual((status, plat.digitados), ("concluido", ["S1"]))

    def test_api_antiga_sem_serial_usado_continua_funcionando(self):
        plat = PlataformaFalsa(["OS1"])
        l = {"id": 1, "seriais": ["S0"], "qtd_aparelhos": 1, "equip1": "002 HGU", "equip2": None, "limite_ordens": 1,
             "indice_pool": 0, "ordens_ok": 0, "ordens_erro": 0}
        (status, _), _ = rodar(plat, l)
        self.assertEqual(status, "concluido")

    def test_agente_carrega_historico_e_segue_sem_ele_se_falhar(self):
        sb = fakes.FakeSupabase(bipagem_seriais_usados=[{"serial": "A"}, {"serial": "A."}])
        self.assertEqual(agente._carregar_historico(sb, log=lambda *x: None), {"A", "A."})
        class Quebrado:
            def table(self, *_): raise RuntimeError("sem rede")
        self.assertEqual(agente._carregar_historico(Quebrado(), log=lambda *x: None), set())

    def test_apilote_grava_no_historico(self):
        sb = fakes.FakeSupabase()
        api = agente.ApiLote(sb, 5, pasta_logs=tempfile.mkdtemp(), log=lambda *x: None)
        api.serial_usado("Z1.", "recusado", "OS9")
        self.assertEqual(sb.tabelas["bipagem_seriais_usados"][0]["serial"], "Z1.")


class TestSeriaisManuais(Base):
    def test_texto_livre_separadores_e_repetidos(self):
        self.assertEqual(extracao.seriais_manuais("A1, B2;C3\nA1  d4\t"), ["A1", "B2", "C3", "d4"])
        self.assertEqual(extracao.seriais_manuais(None), [])

    def test_listas_acrescentar_no_inicio_no_fim_e_sem_repetir(self):
        sb = fakes.FakeSupabase()
        nova = listas.criar(sb, "L", ["a", "b", "c", "d"])
        listas.avancar(sb, nova["id"], 2)
        r = listas.acrescentar(sb, nova["id"], ["x", "a", "y", "x"], no_inicio=True)
        self.assertEqual(r["seriais"], ["a", "b", "x", "y", "c", "d"])  # entram na posição do ponto
        obtida = listas.obter(sb, nova["id"])
        self.assertEqual((obtida["total"], obtida["livres"], obtida["indice"]), (6, 4, 2))
        r = listas.acrescentar(sb, nova["id"], ["z"], no_inicio=False)
        self.assertEqual(r["seriais"][-1], "z")

    def test_tela_novo_lote_soma_extras_colados(self):
        import pandas as pd
        from io import BytesIO
        from tests.test_novidades import Arquivo
        from ui.adm import bipagem
        buf = BytesIO()
        pd.DataFrame({"Numero": ["AAA", "BBB"]}).to_excel(buf, index=False)
        db = fakes.FakeSupabase()
        ST.respostas.update({"nav_bipagem": bipagem.SECOES[0], "bip_arquivo": Arquivo("Os.xlsx", buf.getvalue()),
                             "bip_extra_texto": "OLD1\nOLD2\nAAA", "bip_extra_pos": "Primeiro (antes dos da lista)",
                             "bip_qtd": 1, "bip_confirma": True, "bip_enfileirar": True})
        bipagem.render(db)
        lote = db.tabelas["bipagem_lotes"][0]
        self.assertEqual(lote["seriais"], ["OLD1", "OLD2", "AAA", "BBB"])

    def test_tela_lista_guardada_com_extras_entra_na_lista(self):
        from ui.adm import bipagem
        db = fakes.FakeSupabase()
        nova = listas.criar(db, "Mês", ["a", "b", "c"])
        ST.respostas.update({"nav_bipagem": bipagem.SECOES[0], "bip_origem": "📚 Mês — 3 livres de 3",
                             "bip_extra_texto": "OLD1", "bip_extra_pos": "Depois (no fim da lista)", "bip_qtd": 1,
                             "bip_confirma": True, "bip_enfileirar": True})
        bipagem.render(db)
        self.assertEqual(db.tabelas["bipagem_lotes"][0]["seriais"], ["a", "b", "c", "OLD1"])
        self.assertEqual(listas.obter(db, nova["id"])["total"], 4)


if __name__ == "__main__":
    unittest.main()
