import html
import json
import re
import time
from datetime import datetime

import streamlit as st
import streamlit.components.v1 as components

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
    .brand-title {
        font-size: 2.2rem;
        font-weight: 800;
        color: white;
        line-height: 1;
        margin: 0;
        text-shadow: 0 4px 18px rgba(59, 130, 246, 0.35);
    }
    .brand-subtitle { font-size: 0.85rem; color: #94a3b8; margin: 0 0 16px 0; }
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


def renderizar_palco_3d(resultados: dict | None):
    """Renderiza bobinas de aço em 3D (Three.js) no tema SomaAço."""
    itens = []
    cores_lotes = ["#3b82f6", "#38bdf8", "#818cf8", "#60a5fa", "#0ea5e9"]

    if resultados:
        for idx, lote in enumerate(resultados["lotes"]):
            if lote["status"] == "✅" and lote["rolos"]:
                cor = cores_lotes[idx % len(cores_lotes)]
                for peso in lote["rolos"]:
                    itens.append({"peso": peso, "cor": cor, "grupo": lote["id"]})
        for peso in resultados.get("sobras", []):
            itens.append({"peso": peso, "cor": "#f59e0b", "grupo": "SOBRA"})
        legenda = "Visualização 3D da Carga Alocada"
    else:
        # Estado inicial decorativo (3 bobinas industriais)
        itens = [
            {"peso": 1200, "cor": "#3b82f6", "grupo": "AÇO"},
            {"peso": 1600, "cor": "#60a5fa", "grupo": "AÇO"},
            {"peso": 1000, "cor": "#1d4ed8", "grupo": "AÇO"},
        ]
        legenda = "Simulador 3D de Bobinas • Arraste para girar"

    dados_json = json.dumps(itens[:24])  # Limite para manter 60 FPS fluidos

    html_3d = f"""
    <div style="position:relative; width:100%; height:250px; border-radius:12px; overflow:hidden;
                border:1px solid #334155; background:#020617; box-shadow: inset 0 0 30px rgba(29,78,216,0.18);">
        <canvas id="soma3d" style="width:100%; height:100%; display:block; cursor:grab;"></canvas>
        <div style="position:absolute; top:10px; left:14px; font-family:sans-serif; font-size:11px;
                    font-weight:700; letter-spacing:0.06em; color:#94a3b8; text-transform:uppercase;
                    pointer-events:none; background:rgba(15,23,42,0.75); padding:4px 8px; border-radius:6px;
                    border:1px solid #1e293b;">
            {html.escape(legenda)}
        </div>
        <div style="position:absolute; bottom:8px; right:12px; font-family:sans-serif; font-size:10px;
                    color:#64748b; pointer-events:none;">
            Arraste: girar • Scroll: zoom
        </div>
    </div>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
    <script>
    (function() {{
        if (typeof THREE === "undefined") return;
        const canvas = document.getElementById("soma3d");
        const w = canvas.clientWidth || 500;
        const h = canvas.clientHeight || 250;

        const scene = new THREE.Scene();
        scene.background = new THREE.Color("#020617");

        const camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 100);
        camera.position.set(0, 3.2, 8.2);
        camera.lookAt(0, 0.4, 0);

        const renderer = new THREE.WebGLRenderer({{ canvas, antialias: true }});
        renderer.setSize(w, h);
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

        // Iluminação industrial
        scene.add(new THREE.AmbientLight(0xffffff, 0.55));
        const keyLight = new THREE.DirectionalLight(0xe2e8f0, 1.3);
        keyLight.position.set(5, 8, 6);
        scene.add(keyLight);

        const rimLight = new THREE.DirectionalLight(0x3b82f6, 1.4);
        rimLight.position.set(-6, 3, -4);
        scene.add(rimLight);

        // Grade estilo CAD
        const grid = new THREE.GridHelper(18, 18, 0x3b82f6, 0x1e293b);
        grid.position.y = -0.05;
        scene.add(grid);

        // Grupo de bobinas
        const group = new THREE.Group();
        scene.add(group);

        const itens = {dados_json};
        const maxPeso = Math.max(...itens.map(i => i.peso), 1);

        function criarBobina(raioExt, largura, corHex) {{
            const shape = new THREE.Shape();
            shape.absarc(0, 0, raioExt, 0, Math.PI * 2, false);
            const furo = new THREE.Path();
            furo.absarc(0, 0, raioExt * 0.36, 0, Math.PI * 2, true);
            shape.holes.push(furo);

            const geo = new THREE.ExtrudeGeometry(shape, {{
                depth: largura,
                bevelEnabled: true,
                bevelSegments: 2,
                steps: 1,
                bevelSize: 0.03,
                bevelThickness: 0.03,
                curveSegments: 36
            }});
            geo.center();

            const mat = new THREE.MeshStandardMaterial({{
                color: new THREE.Color(corHex),
                metalness: 0.82,
                roughness: 0.24
            }});
            return new THREE.Mesh(geo, mat);
        }}

        const cols = Math.min(itens.length, 6);
        const espacoX = 1.65;
        const espacoZ = 1.55;

        itens.forEach((item, idx) => {{
            const escala = 0.45 + 0.35 * (item.peso / maxPeso);
            const bobina = criarBobina(escala, 0.72, item.cor);
            const col = idx % cols;
            const row = Math.floor(idx / cols);
            const totalRows = Math.ceil(itens.length / cols);

            bobina.position.x = (col - (cols - 1) / 2) * espacoX;
            bobina.position.z = (row - (totalRows - 1) / 2) * espacoZ;
            bobina.position.y = escala;
            group.add(bobina);
        }});

        // Controles de mouse/toque
        let dragging = false;
        let prevX = 0, prevY = 0;
        let autoRotate = true;

        canvas.addEventListener("pointerdown", (e) => {{
            dragging = true;
            autoRotate = false;
            prevX = e.clientX;
            prevY = e.clientY;
            canvas.style.cursor = "grabbing";
        }});
        window.addEventListener("pointerup", () => {{
            dragging = false;
            canvas.style.cursor = "grab";
        }});
        window.addEventListener("pointermove", (e) => {{
            if (!dragging) return;
            group.rotation.y += (e.clientX - prevX) * 0.01;
            group.rotation.x = Math.max(-0.5, Math.min(0.8, group.rotation.x + (e.clientY - prevY) * 0.008));
            prevX = e.clientX;
            prevY = e.clientY;
        }});
        canvas.addEventListener("wheel", (e) => {{
            e.preventDefault();
            camera.position.z = Math.max(4, Math.min(15, camera.position.z + e.deltaY * 0.005));
        }}, {{ passive: false }});

        function animate() {{
            requestAnimationFrame(animate);
            if (autoRotate) group.rotation.y += 0.004;
            renderer.render(scene, camera);
        }}
        animate();
    }})();
    </script>
    """
    components.html(html_3d, height=265)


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
        # Palco 3D integrado à identidade visual
        renderizar_palco_3d(st.session_state.resultados_atuais)

        st.markdown("<h4 style='color:#94a3b8; font-size:0.9rem;'>FILA / RESULTADOS:</h4>", unsafe_allow_html=True)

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
