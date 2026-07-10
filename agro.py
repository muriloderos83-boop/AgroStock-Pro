import streamlit as st
import sqlite3
import uuid
import pandas as pd
from datetime import datetime

# --- CONFIGURAÇÃO DA PÁGINA ---
st.set_page_config(page_title="AgroStock Pro", layout="wide")

# --- FUNÇÃO DE FORMATAÇÃO BRASILEIRA (BLINDADA) ---
def fmt_br(valor, moeda=False):
    try:
        if pd.isna(valor) or valor == "" or valor is None:
            v = 0.0
        else:
            v_str = str(valor).replace(",", ".")
            v = float(v_str)
        
        texto = f"{v:,.2f}"
        texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")
        
        return f"R$ {texto}" if moeda else texto
    except:
        return str(valor)

# --- BANCO DE DADOS LOCAL (SQLITE3) ---
def get_db():
    return sqlite3.connect("agrostock.db", check_same_thread=False)

def init_db():
    conn = get_db()
    conn.execute("CREATE TABLE IF NOT EXISTS usuarios (nome TEXT PRIMARY KEY, senha TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS safras (id TEXT PRIMARY KEY, nome TEXT, usuario TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS produtos (id TEXT PRIMARY KEY, nome TEXT, categoria TEXT, usuario TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS estoque (id TEXT PRIMARY KEY, safra_id TEXT, nome_item TEXT, categoria TEXT, qtd REAL, unidade TEXT, valor REAL, fornecedor TEXT, nf TEXT, data TEXT, tipo TEXT, destino TEXT, cultura TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS talhoes (id TEXT PRIMARY KEY, safra_id TEXT, nome TEXT, area REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS culturas (id TEXT PRIMARY KEY, safra_id TEXT, nome TEXT)")
    conn.commit()
    conn.close()

init_db()

# --- CONTROLE DE SESSÃO (LOGIN) ---
if 'logado' not in st.session_state: 
    st.session_state.logado = False

if not st.session_state.logado:
    st.markdown("# 🌾 AgroStock - Acesso")
    aba1, aba2 = st.tabs(["Entrar", "Criar Conta"])
    
    with aba1:
        u = st.text_input("Usuário", key="login_u")
        s = st.text_input("Senha", type="password", key="login_s")
        if st.button("Entrar"):
            conn = get_db()
            user = conn.execute("SELECT * FROM usuarios WHERE nome=? AND senha=?", (u.lower(), s)).fetchone()
            conn.close()
            
            if user:
                st.session_state.logado = True
                st.session_state.user = u.lower()
                st.rerun()
            else: 
                st.error("Dados incorretos!")
                
    with aba2:
        nu = st.text_input("Novo Usuário", key="cad_u")
        ns = st.text_input("Nova Senha", type="password", key="cad_s")
        if st.button("Criar Conta"):
            if nu and ns:
                try:
                    conn = get_db()
                    conn.execute("INSERT INTO usuarios VALUES (?, ?)", (nu.lower(), ns))
                    conn.commit()
                    conn.close()
                    st.success("Conta criada! Pode entrar.")
                except: 
                    st.error("Erro: Usuário já existe.")
            else:
                st.error("Preencha todos os campos!")
    st.stop()

# --- PAINEL LATERAL (LOGOUT) ---
st.sidebar.markdown(f"### 👤 Usuário: **{st.session_state.user}**")
if st.sidebar.button("Sair da Conta"):
    st.session_state.logado = False
    if 'safra_ativa' in st.session_state: 
        del st.session_state.safra_ativa
    st.rerun()

# --- GESTÃO E SELEÇÃO DE SAFRAS ---
if 'safra_ativa' not in st.session_state:
    st.markdown("# 🌾 Seletor de Safra")
    st.markdown("## 📂 Gerenciar Safras")
    
    with st.expander("➕ Adicionar Nova Safra"):
        nome_nova = st.text_input("Nome da nova safra (Ex: Safra 2025/2026)")
        if st.button("Salvar Safra"):
            if nome_nova:
                conn = get_db()
                conn.execute("INSERT INTO safras VALUES (?, ?, ?)", (str(uuid.uuid4()), nome_nova, st.session_state.user))
                conn.commit()
                conn.close()
                st.success("Safra salva com sucesso!")
                st.rerun()
            else:
                st.error("Insira o nome da safra!")
                
    st.write("---")
    conn = get_db()
    safras = conn.execute("SELECT id, nome FROM safras WHERE usuario=?", (st.session_state.user,)).fetchall()
    conn.close()
    
    if not safras:
        st.info("Nenhuma safra encontrada. Registre uma safra acima para começar.")
    else:
        for id_s, nome in safras:
            c1, c2 = st.columns([4, 1])
            if c1.button(f"🚜 Entrar na Safra: {nome}", key=f"entrar_{id_s}", use_container_width=True):
                st.session_state.safra_ativa = (id_s, nome)
                st.rerun()
            with c2.popover("🗑️"):
                st.warning(f"Apagar a safra '{nome}' apagará todos os dados vinculados a ela!")
                if st.button("Confirmar Exclusão", key=f"del_{id_s}"):
                    conn = get_db()
                    conn.execute("DELETE FROM safras WHERE id=?", (id_s,))
                    conn.execute("DELETE FROM estoque WHERE safra_id=?", (id_s,))
                    conn.execute("DELETE FROM talhoes WHERE safra_id=?", (id_s,))
                    conn.execute("DELETE FROM culturas WHERE safra_id=?", (id_s,))
                    conn.commit()
                    conn.close()
                    st.rerun()
    st.stop()

# --- SE A SAFRA ESTIVER ATIVA, SEGUE O FLUXO DO SISTEMA ---
id_s, nome_s = st.session_state.safra_ativa

st.sidebar.markdown(f"### 🌾 Safra Ativa:\n**{nome_s}**")
if st.sidebar.button("🔄 Trocar de Safra"):
    del st.session_state.safra_ativa
    st.rerun()

st.sidebar.write("---")
menu = st.sidebar.radio("📌 Menu Principal", ["📊 Dashboard", "📥 Entrada de Produtos", "📤 Saída Manual", "🚜 Nova Aplicação", "🗺️ Visão por Talhão", "⚙️ Cadastros Básicos", "📄 Relatórios"])

# --- PROCESSAMENTO GLOBAL DOS DADOS DE ESTOQUE ---
conn = get_db()
df_mov = pd.read_sql("SELECT * FROM estoque WHERE safra_id=?", conn, params=(id_s,))
conn.close()

if not df_mov.empty:
    df_saldo = df_mov.groupby(['nome_item', 'categoria', 'unidade']).agg(qtd_atual=('qtd', 'sum')).reset_index()
    df_entradas = df_mov[df_mov['tipo'] == 'ENTRADA']
    if not df_entradas.empty:
        df_pm = df_entradas.groupby('nome_item').agg(total_valor=('valor', 'sum'), total_qtd=('qtd', 'sum')).reset_index()
        df_pm['preco_medio'] = df_pm['total_valor'] / df_pm['total_qtd']
        df_saldo = df_saldo.merge(df_pm[['nome_item', 'preco_medio']], on='nome_item', how='left')
        df_saldo['preco_medio'] = df_saldo['preco_medio'].fillna(0)
        df_saldo['valor_estoque'] = df_saldo['qtd_atual'] * df_saldo['preco_medio']
    else:
        df_saldo['preco_medio'] = 0.0
        df_saldo['valor_estoque'] = 0.0
else:
    df_saldo = pd.DataFrame(columns=['nome_item', 'categoria', 'unidade', 'qtd_atual', 'preco_medio', 'valor_estoque'])

# ================= MÓDULO: DASHBOARD =================
if menu == "📊 Dashboard":
    st.markdown(f"# 📊 Painel de Controle - {nome_s}")
    
    valor_total = df_saldo['valor_estoque'].sum() if not df_saldo.empty else 0.0
    
    c1, c2 = st.columns(2)
    c1.metric("💰 Valor Financeiro Atual do Estoque", fmt_br(valor_total, True))
    
    st.write("---")
    col_a, col_b = st.columns(2)
    
    with col_a:
        st.markdown("### ⚠️ Alerta de Estoque Baixo (< 10 unidades)")
        if not df_saldo.empty:
            baixos = df_saldo[df_saldo['qtd_atual'] < 10].copy()
            if baixos.empty:
                st.success("Todos os produtos estão com níveis seguros em estoque!")
            else:
                baixos['qtd_atual'] = baixos['qtd_atual'].apply(lambda x: fmt_br(x))
                st.dataframe(baixos[['nome_item', 'categoria', 'qtd_atual', 'unidade']], hide_index=True, use_container_width=True)
        else:
            st.info("Estoque completamente vazio.")
            
    with col_b:
        st.markdown("### 🕒 Últimas Atividades")
        if not df_mov.empty:
            ultimas = df_mov.sort_values(by='data', ascending=False).head(5).copy()
            ultimas['qtd'] = ultimas['qtd'].apply(lambda x: fmt_br(x))
            st.dataframe(ultimas[['data', 'tipo', 'nome_item', 'qtd', 'unidade']], hide_index=True, use_container_width=True)
        else:
            st.info("Nenhuma movimentação registrada.")

    st.write("---")
    st.markdown("### 📦 Estoque Atual Disponível (Saldos Totais)")
    if not df_saldo.empty:
        df_visualizacao = df_saldo.copy()
        df_visualizacao.columns = ['Produto', 'Categoria', 'Unidade', 'Qtd Disponível', 'Preço Médio (R$)', 'Valor Total (R$)']
        df_visualizacao = df_visualizacao[['Produto', 'Categoria', 'Qtd Disponível', 'Unidade', 'Preço Médio (R$)', 'Valor Total (R$)']]
        
        df_visualizacao['Qtd Disponível'] = df_visualizacao['Qtd Disponível'].apply(lambda x: fmt_br(x))
        df_visualizacao['Preço Médio (R$)'] = df_visualizacao['Preço Médio (R$)'].apply(lambda x: fmt_br(x, True))
        df_visualizacao['Valor Total (R$)'] = df_visualizacao['Valor Total (R$)'].apply(lambda x: fmt_br(x, True))
        
        st.dataframe(df_visualizacao, hide_index=True, use_container_width=True)
    else:
        st.info("Nenhum saldo acumulado. Realize uma entrada de produtos para abastecer o estoque.")

# ================= MÓDULO: ENTRADA DE PRODUTOS =================
elif menu == "📥 Entrada de Produtos":
    st.markdown("# 📥 Registrar Entrada de Produtos")
    
    conn = get_db()
    prods_cadastrados = [p[0] for p in conn.execute("SELECT nome FROM produtos WHERE usuario=?", (st.session_state.user,)).fetchall()]
    cats_cadastradas = {p[0]: p[1] for p in conn.execute("SELECT nome, categoria FROM produtos WHERE usuario=?", (st.session_state.user,)).fetchall()}
    conn.close()
    
    if not prods_cadastrados:
        st.warning("⚠️ Cadastre primeiro os seus produtos no menu '⚙️ Cadastros Básicos'.")
    else:
        with st.form("f_entrada"):
            c1, c2, c3 = st.columns(3)
            data_in = c1.date_input("Data de Compra/Entrada")
            p_sel = c2.selectbox("Produto", prods_cadastrados)
            q_add = c3.number_input("Quantidade Adquirida", min_value=0.01, step=0.1)
            
            c4, c5, c6, c7 = st.columns(4)
            u_add = c4.selectbox("Unidade de Medida", ["L", "kg", "mL", "g", "Bag", "Unid"])
            valor = c5.number_input("Valor Total Investido (R$)", min_value=0.0)
            fornecedor = c6.text_input("Fornecedor")
            nf = c7.text_input("Número da Nota Fiscal (Opcional)")
            
            st.write("")
            conf_entrada = st.checkbox("👉 Confirmo que os dados digitados acima estão corretos e prontos para salvar.")
            
            if st.form_submit_button("Lançar no Estoque"):
                if not conf_entrada:
                    st.error("❌ Erro: Você precisa marcar a caixinha de confirmação acima antes de salvar!")
                else:
                    cat = cats_cadastradas.get(p_sel, "Outros")
                    data_str = data_in.strftime("%Y-%m-%d")
                    
                    conn = get_db()
                    conn.execute("INSERT INTO estoque VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", 
                                 (str(uuid.uuid4()), id_s, p_sel, cat, q_add, u_add, valor, fornecedor, nf, data_str, "ENTRADA", "Estoque Central", ""))
                    conn.commit()
                    conn.close()
                    
                    st.success(f"Entrada de {fmt_br(q_add)} {u_add} de {p_sel} registrada com sucesso!")
                    st.rerun()

# ================= MÓDULO: SAÍDA MANUAL =================
elif menu == "📤 Saída Manual":
    st.markdown("# 📤 Lançar Saída Manual (Empréstimos, Ajustes, Perdas)")
    
    if df_saldo.empty or df_saldo['qtd_atual'].sum() <= 0:
        st.warning("Não existem produtos com saldo disponível para dar saída.")
    else:
        with st.form("f_saida_manual"):
            c1, c2, c3 = st.columns(3)
            tipo_s = c1.selectbox("Motivo / Modalidade", ["Empréstimo", "Transferência", "Avaria/Perda", "Ajuste de Inventário"])
            p_out = c2.selectbox("Produto", df_saldo[df_saldo['qtd_atual'] > 0]['nome_item'].unique())
            q_out = c3.number_input("Quantidade de Saída", min_value=0.01, step=0.1)
            
            destino = st.text_input("Destinatário / Quem realizou / Detalhes do Destino")
            
            st.write("")
            conf_saida = st.checkbox("👉 Confirmo os dados desta saída manual.")
            
            if st.form_submit_button("Confirmar Saída Manual"):
                if not conf_saida:
                    st.error("❌ Erro: Você precisa marcar a caixinha de confirmação acima antes de salvar!")
                else:
                    row = df_saldo[df_saldo['nome_item'] == p_out].iloc[0]
                    disp = row['qtd_atual']
                    unid = row['unidade']
                    cat = row['categoria']
                    
                    if q_out > disp:
                        st.error(f"Saldo insuficiente! Quantidade máxima disponível: {fmt_br(disp)} {unid}")
                    else:
                        data_str = datetime.now().strftime("%Y-%m-%d")
                        conn = get_db()
                        conn.execute("INSERT INTO estoque VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", 
                                     (str(uuid.uuid4()), id_s, p_out, cat, -q_out, unid, 0.0, "", "", data_str, f"SAÍDA: {tipo_s}", destino, ""))
                        conn.commit()
                        conn.close()
                        
                        st.success("Saída processada com sucesso!")
                        st.rerun()

# ================= MÓDULO: NOVA APLICAÇÃO (CUSTOS INTELIGENTES) =================
elif menu == "🚜 Nova Aplicação":
    st.markdown("# 🚜 Nova Aplicação de Campo e Custos")
    st.markdown("Preencha as informações para calcular o custo e abater do estoque em tempo real.")
    
    conn = get_db()
    talhoes = conn.execute("SELECT nome, area FROM talhoes WHERE safra_id=?", (id_s,)).fetchall()
    culturas = [c[0] for c in conn.execute("SELECT nome FROM culturas WHERE safra_id=?", (id_s,)).fetchall()]
    conn.close()
    
    if not talhoes:
        st.warning("⚠️ Cadastre primeiro os seus talhões em '⚙️ Cadastros Básicos'.")
    elif not culturas:
        st.warning("⚠️ Cadastre as suas culturas cultivadas em '⚙️ Cadastros Básicos'.")
    elif df_saldo.empty:
        st.warning("⚠️ Sem produtos no estoque. Realize uma entrada de produtos primeiro.")
    else:
        st.markdown("### 📋 Informações Gerais da Operação")
        c1, c2, c3 = st.columns(3)
        data_ap = c1.date_input("Data da Aplicação")
        dic_talhoes = {t[0]: t[1] for t in talhoes}
        t_sel = c2.selectbox("Talhão / Área de Destino", list(dic_talhoes.keys()))
        area_calc = c3.number_input("Área Tratada Efetiva (ha)", value=float(dic_talhoes[t_sel]), min_value=0.1, step=0.1)
        
        c4, c5, c6 = st.columns(3)
        cultura_sel = c4.selectbox("Cultura Alvo", culturas)
        tipo_op = c5.selectbox("Tipo de Manejo / Operação", ["Dessecação", "Plantio", "Adubação Base", "Adubação de Cobertura", "Aplicação de Herbicida", "Aplicação de Fungicida", "Aplicação de Inseticida", "Outros"])
        responsavel = c6.text_input("Operador / Responsável (Opcional)")
        
        st.markdown("---")
        st.markdown("### 🧪 Definição da Calda e Cálculo Financeiro")
        p_apl = st.multiselect("Selecione os Produtos Usados nesta Aplicação", df_saldo[df_saldo['qtd_atual'] > 0]['nome_item'].unique())
        
        doses = {}
        custo_total_hectare = 0.0
        
        if p_apl:
            for p in p_apl:
                unid = df_saldo[df_saldo['nome_item'] == p]['unidade'].values[0]
                disp = df_saldo[df_saldo['nome_item'] == p]['qtd_atual'].values[0]
                preco_medio = df_saldo[df_saldo['nome_item'] == p]['preco_medio'].values[0]
                
                col_d1, col_d2 = st.columns([3, 1])
                dose_input = col_d1.number_input(f"Dose de '{p}' ({unid}/ha) | Disp: {fmt_br(disp)} {unid} | Custo Médio Ref.: {fmt_br(preco_medio, True)}/{unid}", min_value=0.000, format="%.3f", step=0.1)
                
                custo_p_ha = dose_input * preco_medio
                custo_total_hectare += custo_p_ha
                
                col_d2.info(f"Custo: **{fmt_br(custo_p_ha, True)} /ha**")
                doses[p] = dose_input
                
            st.markdown(f"#### 💰 Resumo Financeiro da Operação")
            st.write(f"- **Custo Total por Hectare:** {fmt_br(custo_total_hectare, True)} /ha")
            st.write(f"- **Custo Total da Aplicação (Área Total):** {fmt_br(custo_total_hectare * area_calc, True)}")

        st.write("")
        conf_ap = st.checkbox("👉 Confirmo que as doses e áreas estão corretas para lançar os custos e baixar o estoque.")
        
        if st.button("🚀 Registrar Operação e Abater Estoque"):
            if not conf_ap:
                st.error("❌ Erro: Você precisa marcar a caixinha de confirmação acima!")
            elif not p_apl:
                st.error("Selecione pelo menos um produto para a aplicação!")
            else:
                erro_estoque = False
                lista_baixas = []
                
                for p, dose in doses.items():
                    total_gasto = dose * area_calc
                    disp = df_saldo[df_saldo['nome_item'] == p]['qtd_atual'].values[0]
                    unid = df_saldo[df_saldo['nome_item'] == p]['unidade'].values[0]
                    cat = df_saldo[df_saldo['nome_item'] == p]['categoria'].values[0]
                    preco_medio = df_saldo[df_saldo['nome_item'] == p]['preco_medio'].values[0]
                    custo_total_produto = total_gasto * preco_medio
                    
                    if total_gasto > disp:
                        st.error(f"❌ Erro: Estoque insuficiente de '{p}'. Gasto Necessário: {fmt_br(total_gasto)} {unid} | Disponível: {fmt_br(disp)} {unid}")
                        erro_estoque = True
                    else:
                        lista_baixas.append((p, cat, total_gasto, unid, custo_total_produto))
                        
                if not erro_estoque:
                    data_str = data_ap.strftime("%Y-%m-%d")
                    conn = get_db()
                    for p, cat, total_gasto, unid, custo_total_produto in lista_baixas:
                        conn.execute("INSERT INTO estoque VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", 
                                     (str(uuid.uuid4()), id_s, p, cat, -total_gasto, unid, custo_total_produto, responsavel, "", data_str, f"APLICAÇÃO: {tipo_op}", f"{t_sel}", cultura_sel))
                    conn.commit()
                    conn.close()
                    
                    st.success(f"✅ Sucesso! Operação registrada, custos alocados ao talhão e estoque descontado.")
                    st.rerun()

# ================= MÓDULO NOVO: VISÃO POR TALHÃO =================
elif menu == "🗺️ Visão por Talhão":
    st.markdown("# 🗺️ Visão Detalhada por Talhão")
    st.write("Acompanhe o histórico de aplicações e o custo acumulado em cada área.")

    conn = get_db()
    df_talhoes = pd.read_sql("SELECT nome, area FROM talhoes WHERE safra_id=?", conn, params=(id_s,))
    conn.close()

    if df_talhoes.empty:
        st.warning("⚠️ Cadastre primeiro os seus talhões em '⚙️ Cadastros Básicos'.")
    else:
        # Seletor do Talhão
        talhao_sel = st.selectbox("Selecione o Talhão que deseja analisar:", df_talhoes['nome'].tolist())
        area_talhao = df_talhoes[df_talhoes['nome'] == talhao_sel]['area'].values[0]

        st.markdown(f"### 📍 Talhão: **{talhao_sel}** | Área: **{fmt_br(area_talhao)} ha**")

        # Filtra as movimentações apenas para o talhão selecionado (que sejam aplicações)
        if not df_mov.empty:
            df_talhao_mov = df_mov[(df_mov['destino'] == talhao_sel) & (df_mov['tipo'].str.startswith('APLICAÇÃO'))].copy()

            if not df_talhao_mov.empty:
                custo_total = df_talhao_mov['valor'].sum()
                custo_ha = custo_total / area_talhao if area_talhao > 0 else 0

                c1, c2 = st.columns(2)
                c1.metric("💰 Custo Total Acumulado", fmt_br(custo_total, True))
                c2.metric("📏 Custo Médio por Hectare", f"{fmt_br(custo_ha, True)} /ha")

                st.write("---")
                
                col_esq, col_dir = st.columns([1, 2])
                
                with col_esq:
                    st.markdown("#### 🚜 Custos por Operação")
                    # Agrupa os custos pelo tipo de manejo para este talhão
                    resumo_manejo = df_talhao_mov.groupby('tipo').agg(Custo=('valor', 'sum')).reset_index()
                    resumo_manejo.columns = ['Operação', 'Custo (R$)']
                    resumo_manejo['Custo (R$)'] = resumo_manejo['Custo (R$)'].apply(lambda x: fmt_br(x, True))
                    st.dataframe(resumo_manejo, hide_index=True, use_container_width=True)

                with col_dir:
                    st.markdown("#### 📜 Insumos Utilizados")
                    # Prepara a tabela de histórico (usa ABS na qtd pois a saída é salva como negativa)
                    hist = df_talhao_mov[['data', 'tipo', 'nome_item', 'qtd', 'unidade', 'valor']].copy()
                    hist.columns = ['Data', 'Operação', 'Produto', 'Qtd Usada', 'Un', 'Custo Total (R$)']
                    hist['Qtd Usada'] = hist['Qtd Usada'].apply(lambda x: fmt_br(abs(x))) 
                    hist['Custo Total (R$)'] = hist['Custo Total (R$)'].apply(lambda x: fmt_br(x, True))
                    
                    st.dataframe(hist.sort_values(by='Data', ascending=False), hide_index=True, use_container_width=True)
            else:
                st.info(f"Nenhuma operação ou manejo registrado para o '{talhao_sel}' ainda.")
        else:
            st.info("Nenhum dado de estoque/movimentação disponível.")

# ================= MÓDULO: CADASTROS BÁSICOS =================
elif menu == "⚙️ Cadastros Básicos":
    st.markdown("# ⚙️ Configurações e Cadastros")
    aba_p, aba_t, aba_c = st.tabs(["🛠️ Adicionar Produtos", "🗺️ Mapear Talhões", "🌱 Definir Culturas"])
    
    with aba_p:
        with st.form("f_cad_p", clear_on_submit=True):
            c1, c2 = st.columns(2)
            nome_p = c1.text_input("Nome Comercial do Produto")
            cat_p = c2.selectbox("Categoria", ["Semente", "Fertilizante", "Herbicida", "Adjuvante", "Fungicida", "Inseticida", "Inoculante", "Outros"])
            
            if st.form_submit_button("Cadastrar Produto"):
                if nome_p:
                    conn = get_db()
                    conn.execute("INSERT INTO produtos VALUES (?, ?, ?, ?)", (str(uuid.uuid4()), nome_p, cat_p, st.session_state.user))
                    conn.commit()
                    conn.close()
                    st.success(f"'{nome_p}' adicionado à lista global.")
                    st.rerun()
                else:
                    st.error("Insira o nome do produto!")
                    
        st.markdown("### Produtos Ativos")
        conn = get_db()
        prods = conn.execute("SELECT id, nome, categoria FROM produtos WHERE usuario=?", (st.session_state.user,)).fetchall()
        conn.close()
        
        for id_p, np, ct in prods:
            col1, col2 = st.columns([5, 1])
            col1.write(f"▪️ **{np}** — Categoria: *{ct}*")
            if col2.button("Remover", key=f"del_p_{id_p}"):
                conn = get_db()
                conn.execute("DELETE FROM produtos WHERE id=?", (id_p,))
                conn.commit()
                conn.close()
                st.rerun()

    with aba_t:
        with st.form("f_cad_t", clear_on_submit=True):
            c1, c2 = st.columns(2)
            nome_t = c1.text_input("Nome/Número do Talhão")
            area_t = c2.number_input("Tamanho da Área total (ha)", min_value=0.1, step=0.1)
            
            if st.form_submit_button("Cadastrar Talhão"):
                if nome_t:
                    conn = get_db()
                    conn.execute("INSERT INTO talhoes VALUES (?, ?, ?, ?)", (str(uuid.uuid4()), id_s, nome_t, area_t))
                    conn.commit()
                    conn.close()
                    st.success(f"Talhão '{nome_t}' registrado.")
                    st.rerun()
                    
        st.markdown("### Talhões Mapeados")
        conn = get_db()
        df_t = pd.read_sql("SELECT id, nome as Talhão, area as 'Área (ha)' FROM talhoes WHERE safra_id=?", conn, params=(id_s,))
        conn.close()
        
        if not df_t.empty:
            df_t_show = df_t.copy()
            df_t_show['Área (ha)'] = df_t_show['Área (ha)'].apply(lambda x: fmt_br(x))
            st.dataframe(df_t_show[['Talhão', 'Área (ha)']], hide_index=True, use_container_width=True)

    with aba_c:
        with st.form("f_cad_c", clear_on_submit=True):
            nome_c = st.text_input("Nome da Cultura (Ex: Milho Safrinha, Soja Verão)")
            if st.form_submit_button("Cadastrar Cultura"):
                if nome_c:
                    conn = get_db()
                    conn.execute("INSERT INTO culturas VALUES (?, ?, ?)", (str(uuid.uuid4()), id_s, nome_c))
                    conn.commit()
                    conn.close()
                    st.success("Cultura salva com sucesso.")
                    st.rerun()
                    
        st.markdown("### Culturas Ativas")
        conn = get_db()
        df_c = pd.read_sql("SELECT nome as Cultura FROM culturas WHERE safra_id=?", conn, params=(id_s,))
        conn.close()
        
        if not df_c.empty:
            st.dataframe(df_c, hide_index=True, use_container_width=True)

# ================= MÓDULO: RELATÓRIOS EXPORTÁVEIS =================
elif menu == "📄 Relatórios":
    st.markdown("# 📄 Central de Relatórios Financeiros")
    
    aba_extrato, aba_custos = st.tabs(["📜 Histórico do Estoque", "💰 Custos Gerais da Fazenda"])
    
    with aba_extrato:
        if not df_mov.empty:
            st.markdown("### Extrato Completo de Movimentações")
            df_export = df_mov.copy()
            df_export.columns = ["ID", "Safra ID", "Produto", "Categoria", "Quantidade", "Unidade", "Valor Lançado (R$)", "Fornecedor/Operador", "NF", "Data", "Operação", "Destino/Origem", "Cultura"]
            
            df_view = df_export[["Data", "Operação", "Produto", "Categoria", "Quantidade", "Unidade", "Destino/Origem", "Cultura", "Valor Lançado (R$)", "Fornecedor/Operador"]].copy()
            df_view['Quantidade'] = df_view['Quantidade'].apply(lambda x: fmt_br(x))
            df_view['Valor Lançado (R$)'] = df_view['Valor Lançado (R$)'].apply(lambda x: fmt_br(x, True))
            
            st.dataframe(df_view, hide_index=True, use_container_width=True)
            
            csv = df_export.to_csv(index=False).encode('utf-8')
            st.download_button("📥 Baixar Histórico (Excel / CSV)", data=csv, file_name=f"extrato_agrostock_{nome_s}.csv", mime="text/csv")
        else:
            st.info("Nenhum dado financeiro ou de consumo disponível nesta safra.")
            
    with aba_custos:
        st.markdown("### 🚜 Resumo Financeiro Aplicado na Lavoura")
        st.write("Acompanhe quanto dinheiro em insumos foi investido em cada talhão, separado por tipo de manejo e custo por hectare.")
        
        if not df_mov.empty:
            df_aplicacoes = df_mov[df_mov['tipo'].str.startswith('APLICAÇÃO', na=False)]
            
            if not df_aplicacoes.empty:
                df_resumo = df_aplicacoes.groupby(['destino', 'tipo']).agg(Custo_Total=('valor', 'sum')).reset_index()
                df_resumo.columns = ['Talhão / Área', 'Manejo Realizado', 'Custo Total (R$)']
                
                pivot_custos = df_resumo.pivot(index='Talhão / Área', columns='Manejo Realizado', values='Custo Total (R$)').fillna(0)
                pivot_custos['💰 CUSTO TOTAL DA ÁREA'] = pivot_custos.sum(axis=1)
                
                conn = get_db()
                df_areas = pd.read_sql("SELECT nome as 'Talhão / Área', area as 'Area_ha' FROM talhoes WHERE safra_id=?", conn, params=(id_s,))
                conn.close()
                
                pivot_custos = pivot_custos.reset_index()
                pivot_custos = pivot_custos.merge(df_areas, on='Talhão / Área', how='left')
                pivot_custos['Area_ha'] = pivot_custos['Area_ha'].fillna(1).replace(0, 1)
                pivot_custos['📏 CUSTO POR HECTARE'] = pivot_custos['💰 CUSTO TOTAL DA ÁREA'] / pivot_custos['Area_ha']
                pivot_custos = pivot_custos.drop(columns=['Area_ha']).set_index('Talhão / Área')
                
                for col in pivot_custos.columns:
                    pivot_custos[col] = pivot_custos[col].apply(lambda x: fmt_br(x, True))
                
                st.dataframe(pivot_custos, use_container_width=True)
            else:
                st.info("Ainda não existem aplicações ou manejos registrados nesta safra para gerar os custos.")
        else:
            st.info("O estoque está vazio.")
# streamlit run agro.py

