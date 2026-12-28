import html
import re
import time
from datetime import datetime

import streamlit as st

# 1. Configuração da Página
st.set_page_config(
    page_title="SomaAço | Gestão Industrial",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# 2. Session State
if "lista_lotes" not in st.session_state:
    st.session_state.lista_lotes = []
if "historico_operacoes" not in st.session_state:
    st.session_state.historico_operacoes = []
if "resultados_atuais" not in st.session_state:
    st.session_state.resultados_atuais = None

# 3. CSS
st.markdown(
    """
    <style>
    #MainMenu, footer, header { visibility: hidden; }
    .stApp { background-color: #0f172a; color: #f8fafc; }
    .lote-item {
        background-color: #1e293b;
        padding: 10px 14px;
        border-radius: 8px;
        margin-bottom: 6px;
        border-left: 4px solid #3b82f6;
    }
    input, textarea {
        background-color: #020617 !important;
        border: 1px solid #334155 !important;
        color: #f1f5f9 !important;
    }
    .stButton > button {
        width: 100%;
        background: linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%);
        color: white;
        border: none;
        border-radius: 8px;
        font-weight: 700;
        padding: 10px;
    }
    .brand-title { font-size: 2.2rem; font-weight: 800; color: white; line-height: 1; margin: 0; }
    .brand-subtitle { font-size: 0.85rem; color: #94a3b8; margin: 0 0 16px 0; }
    .resultado-balao {
        background-color: #1d4ed8;
        padding: 15px;
        border-radius: 12px;
        color: white;
        margin-bottom: 10px;
        border: 1px solid #60a5fa;
    }
    .resultado-balao-falha {
        background-color: #991b1b;
        padding: 15px;
        border-radius: 12px;
        color: #fecaca;
        margin-bottom: 10px;
        border: 1px solid #f87171;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# 4. Motor de Cálculo Otimizado (Branch-and-Bound + Deduplicação)
def _gerar_subconjuntos_alvo(pesos_ord: list[int], alvo: int, qtd_exata: int, deadline: float):
    """Gera combinações únicas que somam exatamente `alvo`, com poda por sufixo."""
    n = len(pesos_ord)
    sufixo = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        sufixo[i] = sufixo[i + 1] + pesos_ord[i]

    def dfs(idx: int, soma_atual: int, escolhidos: list[int], indices: tuple[int, ...]):
        if time.monotonic() > deadline:
            raise TimeoutError("Tempo limite de cálculo excedido.")

        if soma_atual == alvo:
            if qtd_exata == 0 or len(escolhidos) == qtd_exata:
                yield escolhidos, set(indices)
            return

        if idx == n or soma_atual + sufixo[idx] < alvo:
            return

        if qtd_exata > 0:
            faltam = qtd_exata - len(escolhidos)
            if faltam <= 0 or (n - idx) < faltam:
                return

        for i in range(idx, n):
            # Evita testar combinações idênticas quando há rolos com mesmo peso
            if i > idx and pesos_ord[i] == pesos_ord[i - 1]:
                continue

            peso = pesos_ord[i]
            if soma_atual + peso > alvo:
                continue

            yield from dfs(i + 1, soma_atual + peso, escolhidos + [peso], indices + (i,))

    yield from dfs(0, 0, [], ())


def resolver_carregamento(
    pesos: list[int], lotes: list[dict], timeout_seg: float = 5.0
) -> tuple[list[dict] | None, list[int], bool]:
    """Retorna (solucao_na_ordem_original, sobras, atingiu_timeout)."""
    if sum(pesos) < sum(l["meta"] for l in lotes):
        return None, pesos, False

    pesos_ord = sorted(pesos, reverse=True)
    # Processa lotes mais restritos primeiro (qtd fixa e maior meta)
    lotes_ordenados = sorted(
        enumerate(lotes),
        key=lambda item: (0 if item[1]["qtd"] > 0 else 1, -item[1]["meta"]),
    )
    deadline = time.monotonic() + timeout_seg

    def backtrack(pos: int, disponiveis: list[int]):
        if pos == len(lotes_ordenados):
            return {}, disponiveis

        orig_idx, lote = lotes_ordenados[pos]
        alvo = lote["meta"]
        qtd = lote["qtd"]

        for combo, indices_usados in _gerar_subconjuntos_alvo(disponiveis, alvo, qtd, deadline):
            restantes = [p for i, p in enumerate(disponiveis) if i not in indices_usados]
            res_post, sobra_final = backtrack(pos + 1, restantes)
            if res_post is not None:
                res_post[orig_idx] = {
                    "id": lote["id"],
                    "meta": alvo,
                    "rolos": combo,
                    "status": "✅",
                }
                return res_post, sobra_final

        return None, None

    try:
        mapa_res, sobras = backtrack(0, pesos_ord)
        if mapa_res is None:
            return None, pesos, False
        solucao = [mapa_res[i] for i in range(len(lotes))]
        return solucao, sobras, False
    except TimeoutError:
        return None, pesos, True


def extrair_pesos(texto: str) -> tuple[list[int], list[str]]:
    """Extrai pesos inteiros positivos e alerta sobre possíveis decimais."""
    decimais = re.findall(r"\d+[.,]\d+", texto)
    pesos = [int(n) for n in re.findall(r"\b\d+\b", texto) if int(n) > 0]
    return pesos, decimais


# --- HEADER ---
st.markdown(
    '<h1 class="brand-title">SOMA AÇO</h1>'
    '<p class="brand-subtitle">SISTEMA DE GESTÃO E CONFERÊNCIA DE CARGAS</p>',
    unsafe_allow_html=True,
)

tab_painel, tab_hist = st.tabs(["Painel", "Histórico"])

with tab_painel:
    col_in, col_out = st.columns([1, 1], gap="large")

    with col_in:
        # ADICIONAR LOTE (usando form nativo com clear_on_submit)
        with st.container(border=True):
            st.markdown("<h4 style='color:#3b82f6; margin-top:0; font-size:0.9rem;'>ADICIONAR LOTE</h4>", unsafe_allow_html=True)
            with st.form("form_adicionar_lote", clear_on_submit=True):
                c_id = st.text_input("ID DO LOTE")
                c_meta = st.number_input("PESO TOTAL (KG)", min_value=0, step=1)
                c_qtd = st.number_input("QTD ROLOS (OPCIONAL)", min_value=0, step=1)
                submitted = st.form_submit_button("➕ ADICIONAR À FILA")

                if submitted:
                    id_limpo = c_id.strip().upper()
                    if not id_limpo or c_meta <= 0:
                        st.warning("Informe um ID válido e peso maior que zero.")
                    else:
                        st.session_state.lista_lotes.append(
                            {"id": id_limpo, "meta": int(c_meta), "qtd": int(c_qtd)}
                        )
                        st.rerun()

        # PROCESSAR
        with st.container(border=True):
            st.markdown("<h4 style='color:#3b82f6; margin-top:0; font-size:0.9rem;'>PROCESSAR</h4>", unsafe_allow_html=True)
            pesos_input = st.text_area("PESOS DOS ROLOS RECEBIDOS", height=120, placeholder="Digite ou cole os pesos (ex: 1200, 850, 900)...")

            if st.button("▶ INICIAR CONFERÊNCIA"):
                if not st.session_state.lista_lotes:
                    st.error("Adicione pelo menos um lote na fila.")
                elif not pesos_input.strip():
                    st.error("Insira os pesos dos rolos.")
                else:
                    estoque, decimais = extrair_pesos(pesos_input)
                    if decimais:
                        st.error(f"Valores decimais detectados ({', '.join(decimais)}). Use apenas pesos inteiros em KG.")
                    elif not estoque:
                        st.error("Nenhum peso válido (> 0) foi encontrado.")
                    else:
                        solucao, sobras, timed_out = resolver_carregamento(estoque, st.session_state.lista_lotes)

                        if solucao:
                            res_final = {"lotes": solucao, "sobras": sobras}
                            st.session_state.lista_lotes = []  # Limpa a fila apenas no sucesso
                        else:
                            res_final = {
                                "lotes": [
                                    {"id": l["id"], "meta": l["meta"], "status": "❌", "rolos": None}
                                    for l in st.session_state.lista_lotes
                                ],
                                "sobras": estoque,
                            }
                            if timed_out:
                                st.warning("A busca atingiu o tempo limite. Tente informar a QTD de rolos para acelerar.")

                        st.session_state.historico_operacoes.insert(
                            0,
                            {
                                "hora": datetime.now().strftime("%H:%M:%S"),
                                "detalhes": res_final["lotes"],
                                "sobras": res_final["sobras"],
                            },
                        )
                        st.session_state.resultados_atuais = res_final
                        st.rerun()

        if st.button("🧹 LIMPAR TELA"):
            st.session_state.lista_lotes = []
            st.session_state.resultados_atuais = None
            st.rerun()

    with col_out:
        st.markdown("<h4 style='color:#94a3b8; font-size:0.9rem;'>FILA / RESULTADOS:</h4>", unsafe_allow_html=True)

        # Fila de espera com remoção individual
        for idx, l in enumerate(st.session_state.lista_lotes):
            c_txt, c_del = st.columns([6, 1])
            qtd_info = f" ({l['qtd']} rolos)" if l["qtd"] > 0 else ""
            c_txt.markdown(
                f'<div class="lote-item"><b>{html.escape(l["id"])}</b>: {l["meta"]}kg{qtd_info}</div>',
                unsafe_allow_html=True,
            )
            if c_del.button("✕", key=f"del_lote_{idx}", help="Remover lote"):
                st.session_state.lista_lotes.pop(idx)
                st.rerun()

        # Resultados do último processamento
        if st.session_state.resultados_atuais:
            for r in st.session_state.resultados_atuais["lotes"]:
                safe_id = html.escape(r["id"])
                if r["status"] == "✅":
                    st.markdown(
                        f"""
                        <div class="resultado-balao">
                            <b>✅ Lote: {safe_id} ({r["meta"]}kg)</b><br>
                            <small>{len(r["rolos"])} rolos: {r["rolos"]}</small>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        f'<div class="resultado-balao-falha"><b>❌ Lote: {safe_id}</b>: Não foi possível fechar {r["meta"]}kg.</div>',
                        unsafe_allow_html=True,
                    )

            if st.session_state.resultados_atuais["sobras"]:
                st.warning(f"SOBRAS NÃO ALOCADAS: {st.session_state.resultados_atuais['sobras']}")

with tab_hist:
    if not st.session_state.historico_operacoes:
        st.info("Nenhuma conferência registrada ainda.")
    else:
        if st.button("🗑️ LIMPAR HISTÓRICO"):
            st.session_state.historico_operacoes = []
            st.rerun()
        for op in st.session_state.historico_operacoes:
            with st.expander(f"Carga às {op['hora']}"):
                for d in op["detalhes"]:
                    st.write(f"{d['status']} {d['id']} ({d['meta']}kg): {d['rolos']}")
                if op["sobras"]:
                    st.write(f"Sobras: {op['sobras']}")

st.markdown(
    "<p style='text-align: center; color: #475569; font-size: 0.7rem; margin-top: 40px;'>"
    "© 2026 SomaAço. Desenvolvido por Laureano Romagnole 38.</p>",
    unsafe_allow_html=True,
)
