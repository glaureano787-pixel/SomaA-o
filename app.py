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

# 3. CSS (Identidade SomaAço + profundidade 3D sutil)
st.markdown(
    """
    <style>
    #MainMenu, footer, header { visibility: hidden; }
    .stApp {
        background: radial-gradient(circle at 20% 0%, #172554 0%, #0f172a 45%, #020617 100%);
        color: #f8fafc;
    }
    [data-testid="stVerticalBlockBorderWrapper"] {
        background: linear-gradient(180deg, rgba(30, 41, 59, 0.92) 0%, rgba(15, 23, 42, 0.95) 100%);
        border: 1px solid #334155 !important;
        border-top: 1px solid #475569 !important;
        border-radius: 14px !important;
        box-shadow: 0 12px 28px rgba(2, 6, 23, 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.05);
    }
    .brand-header {
        display: flex;
        align-items: center;
        gap: 14px;
        margin-bottom: 14px;
    }
    .brand-icon {
        width: 50px;
        height: 50px;
        filter: drop-shadow(0 6px 14px rgba(59, 130, 246, 0.45));
        transition: transform 0.25s ease;
    }
    .brand-icon:hover {
        transform: rotate(12deg) scale(1.05);
    }
    .brand-title {
        font-size: 2.2rem;
        font-weight: 800;
        color: white;
        line-height: 1;
        margin: 0;
        text-shadow: 0 4px 18px rgba(59, 130, 246, 0.35);
    }
    .brand-subtitle { font-size: 0.85rem; color: #94a3b8; margin: 4px 0 0 0; }
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 10px;
        margin-bottom: 14px;
    }
    .kpi-card {
        background: linear-gradient(180deg, #1e293b 0%, #0f172a 100%);
        border: 1px solid #334155;
        border-top: 1px solid #475569;
        border-radius: 10px;
        padding: 10px 12px;
        box-shadow: 0 6px 14px rgba(2, 6, 23, 0.4);
    }
    .kpi-label { font-size: 0.7rem; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.05em; }
    .kpi-value { font-size: 1.15rem; font-weight: 800; color: #f8fafc; margin-top: 2px; }
    .lote-item {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        padding: 10px 14px;
        border-radius: 8px;
        margin-bottom: 6px;
        border-left: 4px solid #3b82f6;
        box-shadow: 0 4px 12px rgba(2, 6, 23, 0.4);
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
        border-top: 1px solid #60a5fa;
        border-radius: 8px;
        font-weight: 700;
        padding: 10px;
        box-shadow: 0 6px 16px rgba(29, 78, 216, 0.35);
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 10px 22px rgba(59, 130, 246, 0.45);
    }
    .resultado-balao {
        background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
        padding: 15px;
        border-radius: 12px;
        color: white;
        margin-bottom: 10px;
        border: 1px solid #60a5fa;
        box-shadow: 0 8px 20px rgba(29, 78, 216, 0.35);
    }
    .resultado-balao-falha {
        background: linear-gradient(135deg, #991b1b 0%, #7f1d1d 100%);
        padding: 15px;
        border-radius: 12px;
        color: #fecaca;
        margin-bottom: 10px;
        border: 1px solid #f87171;
        box-shadow: 0 8px 20px rgba(127, 29, 29, 0.35);
    }
    .empty-state {
        border: 1px dashed #334155;
        border-radius: 12px;
        padding: 28px 20px;
        text-align: center;
        color: #64748b;
        background: rgba(15, 23, 42, 0.45);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# 4. Motor de Cálculo Otimizado (Branch-and-Bound + Deduplicação)
def _gerar_subconjuntos_alvo(pesos_ord: list[int], alvo: int, qtd_exata: int, deadline: float):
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
    if sum(pesos) < sum(l["meta"] for l in lotes):
        return None, pesos, False

    pesos_ord = sorted(pesos, reverse=True)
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
    decimais = re.findall(r"\d+[.,]\d+", texto)
    pesos = [int(n) for n in re.findall(r"\b\d+\b", texto) if int(n) > 0]
    return pesos, decimais


# --- HEADER COM ÍCONE 3D DE BOBINA ---
st.markdown(
    """
    <div class="brand-header">
        <svg class="brand-icon" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="steelOuter" x1="8" y1="8" x2="56" y2="56" gradientUnits="userSpaceOnUse">
                    <stop offset="0%" stop-color="#93c5fd"/>
                    <stop offset="45%" stop-color="#3b82f6"/>
                    <stop offset="100%" stop-color="#1e3a8a"/>
                </linearGradient>
                <linearGradient id="steelInner" x1="16" y1="16" x2="48" y2="48" gradientUnits="userSpaceOnUse">
                    <stop offset="0%" stop-color="#e2e8f0"/>
                    <stop offset="50%" stop-color="#64748b"/>
                    <stop offset="100%" stop-color="#0f172a"/>
                </linearGradient>
            </defs>
            <circle cx="32" cy="32" r="28" fill="url(#steelOuter)" stroke="#60a5fa" stroke-width="2"/>
            <circle cx="32" cy="32" r="21" fill="none" stroke="rgba(255,255,255,0.22)" stroke-width="1.5"/>
            <circle cx="32" cy="32" r="15" fill="none" stroke="rgba(15,23,42,0.55)" stroke-width="1.5"/>
            <circle cx="32" cy="32" r="10" fill="#020617" stroke="url(#steelInner)" stroke-width="3"/>
        </svg>
        <div>
            <h1 class="brand-title">SOMA AÇO</h1>
            <p class="brand-subtitle">SISTEMA DE GESTÃO E CONFERÊNCIA DE CARGAS</p>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

tab_painel, tab_hist = st.tabs(["Painel", "Histórico"])

with tab_painel:
    col_in, col_out = st.columns([1, 1], gap="large")

    with col_in:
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

        with st.container(border=True):
            st.markdown("<h4 style='color:#3b82f6; margin-top:0; font-size:0.9rem;'>PROCESSAR</h4>", unsafe_allow_html=True)
            pesos_input = st.text_area("PESOS DOS ROLOS RECEBIDOS", height=120, placeholder="Digite ou cole os pesos (ex: 1200, 850, 900)...")

            # Prévia instantânea dos pesos digitados
            if pesos_input.strip():
                estoque_prev, dec_prev = extrair_pesos(pesos_input)
                if dec_prev:
                    st.caption(f"⚠️ Decimais detectados: {', '.join(dec_prev)}")
                elif estoque_prev:
                    st.caption(f"📦 {len(estoque_prev)} rolos lidos • Total: {sum(estoque_prev):,} kg".replace(",", "."))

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
                            st.session_state.lista_lotes = []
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
        st.markdown("<h4 style='color:#94a3b8; font-size:0.9rem; margin-top:0;'>FILA / RESULTADOS</h4>", unsafe_allow_html=True)

        # KPIs rápidos da fila ou do último resultado
        if st.session_state.lista_lotes:
            total_meta_fila = sum(l["meta"] for l in st.session_state.lista_lotes)
            st.markdown(
                f"""
                <div class="kpi-grid">
                    <div class="kpi-card"><div class="kpi-label">Lotes na Fila</div><div class="kpi-value">{len(st.session_state.lista_lotes)}</div></div>
                    <div class="kpi-card"><div class="kpi-label">Meta Total</div><div class="kpi-value">{total_meta_fila:,} kg</div></div>
                    <div class="kpi-card"><div class="kpi-label">Status</div><div class="kpi-value" style="color:#60a5fa;">Aguardando</div></div>
                </div>
                """.replace(",", "."),
                unsafe_allow_html=True,
            )
        elif st.session_state.resultados_atuais:
            lotes_res = st.session_state.resultados_atuais["lotes"]
            ok_count = sum(1 for r in lotes_res if r["status"] == "✅")
            sobras_kg = sum(st.session_state.resultados_atuais["sobras"])
            alocado_kg = sum(r["meta"] for r in lotes_res if r["status"] == "✅")
            st.markdown(
                f"""
                <div class="kpi-grid">
                    <div class="kpi-card"><div class="kpi-label">Lotes Fechados</div><div class="kpi-value">{ok_count}/{len(lotes_res)}</div></div>
                    <div class="kpi-card"><div class="kpi-label">Peso Alocado</div><div class="kpi-value">{alocado_kg:,} kg</div></div>
                    <div class="kpi-card"><div class="kpi-label">Sobras</div><div class="kpi-value" style="color:{'#f59e0b' if sobras_kg else '#34d399'};">{sobras_kg:,} kg</div></div>
                </div>
                """.replace(",", "."),
                unsafe_allow_html=True,
            )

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
        elif not st.session_state.lista_lotes:
            st.markdown(
                '<div class="empty-state">Adicione os lotes à esquerda e informe os pesos dos rolos para iniciar a conferência.</div>',
                unsafe_allow_html=True,
            )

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
