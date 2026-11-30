"""Orquestração da bipagem: decide a ordem, o ponto no serial, as repetições e quando parar.

Não conhece o navegador: fala com uma `plataforma` (ver reintegra.py) e com uma `api` (progresso/parada).
Por isso dá para testar tudo sem abrir o Chrome."""
import time

from .historico import primeiro_livre
from .regras import MAX_PONTOS, Pool, codigos_do_lote, mais_um_ponto, pontos

ETAPAS = ("inicio", "aberta", "retirada", "bipado1", "bipado2", "finalizando")
SEGURA_ATE = ETAPAS.index("retirada")  # até aqui nada foi gravado na OS: dá para tentar de novo sozinho


class ErroSerial(Exception):
    pass


def _hoje():
    return time.strftime("%d/%m/%Y")  # a data da coleta é o dia da bipagem (confirmado)


def _lembrar(historico, registrar, serial, origem):
    """Guarda o serial na memória e no banco (uma vez só). Falha ao gravar nunca derruba a bipagem."""
    if serial in historico:
        return
    historico.add(serial)
    if registrar:
        try:
            registrar(serial, origem)
        except Exception:  # noqa: BLE001
            pass


def colocar_serial(plataforma, pool, historico=None, registrar=None):
    """Digita o serial da vez; se a plataforma recusar (duplicado), acrescenta um ponto e tenta de novo.
    `historico` (conjunto) = seriais já usados: pula direto para a primeira versão livre. `registrar(serial, origem)` é
    chamado para o que a plataforma aceitou ('aceito') e para o que recusou ('recusado'), para nunca mais repetir."""
    historico = historico if historico is not None else set()
    serial = primeiro_livre(pool.atual(), historico)
    esgotados = 0
    while serial in historico and pontos(serial) >= MAX_PONTOS:  # todas as versões desse serial já foram usadas: próximo da lista
        esgotados += 1
        if esgotados > len(pool.seriais):
            raise ErroSerial(f"Todos os seriais da lista (com até {MAX_PONTOS} pontos) já constam no histórico de usados "
                             f"({getattr(plataforma, 'ultimo_alerta', '') or 'sem aviso da plataforma'}).")
        pool.consumir()
        serial = primeiro_livre(pool.atual(), historico)
    tentativas = 1
    resultado = plataforma.tentar_serial(serial, forte=False)
    while resultado != "ok":
        _lembrar(historico, registrar, serial, "recusado")
        if pontos(serial) >= MAX_PONTOS:
            raise ErroSerial(f"Plataforma recusou '{serial}' mesmo com {MAX_PONTOS} pontos "
                             f"({getattr(plataforma, 'ultimo_alerta', '') or 'sem texto'}).")
        serial = mais_um_ponto(serial)
        tentativas += 1
        resultado = plataforma.tentar_serial(serial, forte=True)
    _lembrar(historico, registrar, serial, "aceito")
    return serial, tentativas


def processar_os(plataforma, numero, pool, codigos, estado, hoje, historico=None, registrar=None):
    """Uma OS inteira. `estado["etapa"]` diz até onde chegou (usado para decidir se pode tentar de novo)."""
    estado["etapa"] = "inicio"
    plataforma.abrir_os(numero)
    estado["etapa"] = "aberta"
    plataforma.iniciar_retirada()
    estado["etapa"] = "retirada"
    usados, tentativas = [], 0
    for i, codigo in enumerate(codigos):
        plataforma.selecionar_equipamento(codigo)
        serial, tent = colocar_serial(plataforma, pool, historico, registrar)
        pool.consumir()  # a plataforma aceitou: este serial está gasto
        usados.append(serial)
        tentativas += tent
        estado["etapa"] = "bipado1" if i == 0 else "bipado2"
        plataforma.salvar_perifericos()
    estado["etapa"] = "finalizando"
    plataforma.finalizar(hoje)
    return usados, tentativas


def executar(lote, plataforma, api, log=print, hoje=_hoje, max_erros_seguidos=3, historico=None):
    """Roda o lote até acabar. Devolve (status_final, mensagem): concluido | parado | erro."""
    codigos = codigos_do_lote(lote)  # de 1 a 10 aparelhos, na ordem escolhida
    limite = int(lote["limite_ordens"])
    ok, erros = int(lote.get("ordens_ok") or 0), int(lote.get("ordens_erro") or 0)
    pool = Pool(lote["seriais"], lote.get("indice_pool") or 0)
    ignoradas, repetidas, seguidos = set(), {}, 0
    historico = historico if historico is not None else set()  # seriais já usados na plataforma (todas as contas)

    def salvar(msg=""):
        api.progresso(ordens_ok=ok, ordens_erro=erros, indice_pool=pool.indice, **({"mensagem": msg} if msg else {}))

    plataforma.abrir_lista()
    while True:
        api.sinal(f"lote {lote['id']}: {ok}/{limite}")
        if api.deve_parar():
            salvar("Parado a pedido. Clique em Retomar para continuar.")
            return "parado", "Parado a pedido."
        if ok >= limite:
            return "concluido", f"{ok} ordens bipadas."
        plataforma.garantir_sessao()
        candidatas = [o for o in plataforma.listar_os() if o not in ignoradas]
        if not candidatas:
            return "concluido", f"Não há mais OS 'Coletado App' na lista ({ok} de {limite} bipadas)."
        numero = candidatas[0]
        log(f"[{ok + 1}/{limite}] OS {numero}")
        estado = {"etapa": "inicio"}
        try:
            registrar = getattr(api, "serial_usado", None)
            usados, tent = processar_os(plataforma, numero, pool, codigos, estado, hoje(), historico,
                                        (lambda s, o, _n=numero: registrar(s, o, _n)) if registrar else None)
            plataforma.aguardar_retorno_lista()
            ainda_na_lista = numero in plataforma.listar_os()
        except Exception as erro:  # noqa: BLE001 — qualquer falha precisa ser tratada, nunca ignorada em silêncio
            msg = f"{type(erro).__name__}: {erro}"[:300]
            etapa = estado["etapa"]
            log(f"   ✖ falhou na etapa '{etapa}': {msg}")
            plataforma.registrar_falha(numero, msg)
            if ETAPAS.index(etapa) <= SEGURA_ATE and repetidas.get(numero, 0) < 1:
                repetidas[numero] = repetidas.get(numero, 0) + 1
                log("   ↻ nada foi gravado nessa OS; vou tentar mais uma vez")
            else:
                ignoradas.add(numero)
                erros += 1
                seguidos += 1
                gravou = ETAPAS.index(etapa) > SEGURA_ATE
                api.item(os=numero, status="verificar" if gravou else "erro", obs=f"etapa {etapa}: {msg}"
                         + (" — CONFIRA ESTA OS NA PLATAFORMA (já tinha serial gravado)" if gravou else ""))
                salvar()
            try:
                plataforma.recuperar()
            except Exception as erro2:  # noqa: BLE001
                salvar()
                return "erro", f"Não consegui voltar para a lista da plataforma: {erro2}"[:300]
            if seguidos >= max_erros_seguidos:
                return "erro", f"{seguidos} OS seguidas com erro: parei para você conferir (veja a coluna Obs)."
            continue

        seguidos = 0
        serial1, serial2 = usados[0], (usados[1] if len(usados) > 1 else "")
        if ainda_na_lista:  # clicou em finalizar, mas a OS continua na lista: não conta como feita
            ignoradas.add(numero)
            erros += 1
            api.item(os=numero, status="verificar", serial1=serial1, serial2=serial2, tentativas=tent, todos=usados,
                     obs="Finalizou, mas a OS continuou na lista — CONFIRE NA PLATAFORMA")
            log("   ⚠ a OS continuou na lista; marcada para conferência")
        else:
            ok += 1
            alterados = [u for u in usados if pontos(u) > 0]
            api.item(os=numero, status="ok", serial1=serial1, serial2=serial2, tentativas=tent, todos=usados,
                     obs=("serial com ponto (repetido)" if alterados else ""))
            log(f"   ✔ {' + '.join(usados)}")
        salvar()
