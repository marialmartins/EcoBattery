"""EcoBattery — execute: git"""
from pathlib import Path
from math import ceil, isfinite
from openpyxl import load_workbook

ARQUIVO = Path(__file__).with_name('dados_baterias.xlsx')
NOMES = ['Chumbo-ácido', 'Íon-lítio (LFP)']


def ler_excel(arquivo):
    wb = load_workbook(arquivo, read_only=True, data_only=True)
    try:
        s = wb['Dados']
        dados = []
        for col in ('B', 'C'):
            v = [float(s[f'{col}{i}'].value) for i in range(5, 10)]
            if not all(isfinite(x) for x in v) or v[0] <= 0 or v[1] < 1 or v[1] != int(v[1]) or not 0 < v[2] <= 1 or not 0 < v[3] <= 1 or v[4] < 0:
                raise ValueError('Confira capacidade, ciclos inteiros, frações de 0 a 1 e impacto não negativo.')
            dados.append(v)
        alvo = float(s['B10'].value)
        if not isfinite(alvo) or alvo <= 0:
            raise ValueError('A energia-alvo deve ser positiva.')
        return dados, alvo
    finally:
        wb.close()


def calcular(capacidade, ciclos, descarga, fator, impacto, alvo):
    energia = capacidade * ciclos * descarga * fator
    co2 = capacidade * impacto
    quantidade = ceil(alvo / energia - 1e-12)
    return {'Energia útil (kWh)': energia, 'Impacto por bateria (kg CO₂e)': co2,
            'Intensidade (g CO₂e/kWh)': 1000 * co2 / energia,
            'Baterias necessárias': quantidade, 'Impacto total (kg CO₂e)': quantidade * co2}


def app():
    import streamlit as st
    import pandas as pd
    st.set_page_config(page_title='EcoBattery | Eletroquímica', page_icon='🔋', layout='wide')
    st.title('EcoBattery | Energia e sustentabilidade')
    st.caption('Fundamentos de Química para Engenharia II • EEL–USP • Modelo de sensibilidade')
    st.info('Pergunta: um maior impacto de produção e fim de vida pode ser compensado por maior energia entregue ao longo da vida útil?')
    with st.sidebar:
        st.header('Dados do cenário')
        upload = st.file_uploader('Planilha Excel (opcional)', type=['xlsx'])
        if st.button('Recarregar valores do Excel'):
            for chave in list(st.session_state):
                if chave.startswith('param_'):
                    del st.session_state[chave]
        try:
            dados, alvo_base = ler_excel(upload if upload is not None else ARQUIVO)
        except Exception as e:
            st.error(f'Não foi possível ler a planilha: {e}')
            st.stop()
        alvo = st.number_input('Energia-alvo comum (kWh)', min_value=0.01, value=alvo_base, step=100.0, key='param_alvo')
        st.caption('Altere as entradas abaixo para explorar hipóteses. Para usar novos valores do Excel, clique em recarregar.')
        entradas = []
        for i, nome in enumerate(NOMES):
            cap, n, d, f, co2 = dados[i]
            with st.expander(nome, expanded=True):
                a = st.number_input('Capacidade nominal (kWh)', min_value=0.001, value=cap, key=f'param_{i}_a')
                b = st.number_input('Ciclos de vida', min_value=1, value=int(n), step=100, key=f'param_{i}_b')
                c = st.slider('Profundidade de descarga (%)', 0.1, 100.0, float(d*100), step=0.1, key=f'param_{i}_c')/100
                e = st.slider('Fator médio de capacidade (%)', 0.1, 100.0, float(f*100), step=0.1, key=f'param_{i}_e')/100
                g = st.number_input('Produção + fim de vida (kg CO₂e/kWh nominal)', min_value=0.0, value=co2, key=f'param_{i}_g')
                entradas.append((a,b,c,e,g))
    resultados = [calcular(*x, alvo) for x in entradas]
    df = pd.DataFrame(resultados, index=NOMES)
    p, l = resultados
    c1, c2, c3 = st.columns(3)
    c1.metric('Chumbo-ácido | energia útil', f"{p['Energia útil (kWh)']:,.0f} kWh")
    c2.metric('LFP | energia útil', f"{l['Energia útil (kWh)']:,.0f} kWh")
    if p['Intensidade (g CO₂e/kWh)'] > 0:
        reducao = 100*(1-l['Intensidade (g CO₂e/kWh)']/p['Intensidade (g CO₂e/kWh)'])
        c3.metric('Variação da intensidade (LFP vs. chumbo)', f'{-reducao:+.1f}%')
    else:
        c3.metric('Variação relativa', 'Não definida')
    st.subheader('1. Impacto climático por unidade de energia entregue')
    st.bar_chart(df['Intensidade (g CO₂e/kWh)'], color='#16867C', horizontal=True)
    st.caption('Menor valor = menor intensidade climática dentro dos limites do modelo.')
    x,y = st.columns(2)
    with x:
        st.subheader('2. Energia útil na vida (kWh)')
        st.bar_chart(df['Energia útil (kWh)'], color='#3979AE')
    with y:
        st.subheader('3. Impacto para a energia-alvo (kg CO₂e)')
        st.bar_chart(df['Impacto total (kg CO₂e)'], color='#D28A3A')
    st.subheader('4. Resultados detalhados')
    st.dataframe(df.T.style.format('{:,.2f}'), use_container_width=True)
    st.caption('Baterias necessárias: arredondamento para cima. Pode sobrar capacidade de vida útil.')
    vencedor = min(resultados, key=lambda r: r['Intensidade (g CO₂e/kWh)'])
    if abs(p['Intensidade (g CO₂e/kWh)']-l['Intensidade (g CO₂e/kWh)']) < 1e-9:
        st.success('Neste cenário, ambas têm a mesma intensidade climática.')
    else:
        st.success(f"Neste cenário, {NOMES[resultados.index(vencedor)]} apresenta menor intensidade climática de produção + fim de vida por kWh entregue.")
    with st.expander('Metodologia, fontes e limitações'):
        st.latex(r'E_{vida}=C_{nom}\cdot N\cdot D\cdot f')
        st.latex(r'I=\frac{1000\cdot C_{nom}\cdot G}{E_{vida}}')
        st.write('C: capacidade nominal em kWh; N: ciclos; D: profundidade de descarga; f: fator médio de capacidade; G: impacto de produção e fim de vida por kWh nominal. I: g CO₂e por kWh entregue.')
        st.write('Valores de 40 e 50 kg CO₂e/kWh nominal: aproximações arredondadas do estudo de 2025. Os demais valores são hipóteses didáticas independentes, não parâmetros daquele estudo nem medições próprias.')
        st.markdown('[Artigo de referência (2025)](https://doi.org/10.1039/D5YA00057B)')
        st.warning('Modelo parcial, não uma ACV completa. Exclui recarga, perdas de conversão, envelhecimento de calendário, consumo de água, toxicidade e outros impactos. Ciclos e profundidade de descarga dependem entre si na prática.')
    st.download_button('Baixar resultados CSV', df.to_csv(index_label='Tecnologia', sep=';', decimal=',').encode('utf-8-sig'), 'resultados_ecobattery.csv', 'text/csv')


if __name__ == '__main__':
    app()

# maria luiza martins ferreira - fundamentos de química para engenharia 2