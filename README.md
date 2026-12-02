# BackgroundRGB

Aplicativo desktop para classificar a cobertura do solo em imagens: planta, palhada e solo. Permite calibrar palhada e solo com amostras selecionadas na imagem, ajustar a sensibilidade, processar lotes, recortar e descartar áreas e exportar os resultados.

## Requisitos

- Python 3.10 ou superior
- Dependências de `requirements.txt`
- Interface gráfica com Tkinter (`python3-tk` em distribuições Linux que o fornecem separadamente)

## Executar

No Windows, a partir da raiz do projeto, use o PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

No Linux, em uma sessão gráfica:

```bash
python3 -m venv .venv-linux
source .venv-linux/bin/activate
python -m pip install -r requirements.txt
python main.py
```

## Fluxo de uso

1. Na barra de ferramentas, abra uma imagem JPG, JPEG ou PNG (**Imagem**), uma pasta para processamento em lote (**Lote**) ou uma parcela do Google Drive (**Drive**). Num lote, as miniaturas aparecem abaixo da imagem; clique numa delas para abrir.
2. Na aba **Classificação**, use **Amostrar** em Palhada e em Solo, desenhe retângulos sobre a imagem e clique em **Concluir**. A calibração pode ser salva e carregada em arquivos `.iop.json`.
3. Use **Processar** (com um lote carregado, processa todas as imagens do lote) e ajuste a sensibilidade. As ferramentas da barra à esquerda servem para mover a imagem, recortar (com proporção livre, quadrada, 4:3 ou 16:9, na aba **Edição**) e marcar ou apagar áreas de descarte.
4. Os modos **Original**, **Sobreposição**, **Mapa** e **Comparar** (original ao lado do mapa, com zoom sincronizado) ficam acima da imagem. Na Sobreposição, o controle de opacidade muda só a visualização.
5. Na aba **Exportar**, escolha imagens PNG, planilha Excel `.xlsx` e/ou dados CSV e clique em **Salvar** (ou Ctrl+S). Para lotes, as opções de imagens individuais, agrupadas e comparativas podem ser combinadas.
6. Para imagens locais, marque **Dados CSV para análise** e escolha uma pasta própria para os CSVs. O arquivo recebe o nome da pasta original das imagens: `talhao_1/` gera `talhao_1.csv`.
7. Para analisar esses arquivos, reúna os CSV e/ou as planilhas `.xlsx` dos talhões na mesma pasta, com um arquivo por talhão e nomes distintos. Abra **Análise de dados**, selecione essa pasta e escolha os gráficos. A janela mostra a composição média empilhada e painéis A4 por talhão. **Salvar análise** grava os gráficos, o resumo por talhão e os dados consolidados na pasta escolhida.

Os percentuais de planta, palhada e solo desconsideram os pixels marcados para descarte. A calibração ativa continua valendo ao trocar de imagem, de lote ou de parcela; ela só muda quando você carrega ou cria outra. As calibrações salvas ou abertas recentemente ficam na lista **Calibrações recentes** da aba Classificação.

Os atalhos do teclado estão em **Ajuda › Atalhos do teclado** (por exemplo, Ctrl+O, Ctrl+S, Ctrl+Z/Ctrl+Y, 1 a 4 para os modos de visualização e as setas para navegar no lote).

### Google Drive

O BackgroundRGB tem login próprio no Google. Antes do primeiro uso, salve o JSON do cliente OAuth (tipo "App para computador", do Google Cloud Console) em `%APPDATA%\BackgroundRGB\google_client_secret.json`. No primeiro clique em **Drive**, o navegador abre para o login. O token fica em `%APPDATA%\BackgroundRGB\google_token.json` e, nas aberturas seguintes, o app se conecta sozinho; a barra de status mostra a conta conectada. Para trocar de conta, apague esse arquivo.

Permissões: leitura de todo o Drive (para as fotos) e escrita apenas nos arquivos criados pelo próprio BackgroundRGB (o banco de resultados). As fotos nunca são alteradas.

Estrutura esperada, criada pelo app de coleta: `Field Collector v1/BackgroundRGB/Experimento/Leitura/Talhão/Parcela/fotos`, com nomes como `E771cb3ec_TESTES`, `L01_2026-11-30`, `B1_TALHÃO_1` e `P1_PARCELA_1`. A data da leitura vem do nome da pasta. O seletor abre direto na pasta BackgroundRGB (caminho em `backgroundrgb/config.py`). Pastas repetidas com o mesmo nome são tratadas como uma só, e fotos idênticas são consideradas uma vez.

Ao abrir uma parcela, a barra de ferramentas mostra uma lista com as parcelas desse talhão para troca rápida (‹ ›) e a barra de status mostra o caminho da parcela; só a parcela aberta é baixada (para `data/drive_cache/`). As parcelas já salvas no banco aparecem com ✓.

### Banco de resultados

Na aba **Exportar**, as parcelas do Drive têm a opção **Salvar no banco de dados do Drive**, marcada por padrão; salvar no computador (PNG, Excel, CSV) é opcional. Se a parcela já estiver salva, o software pergunta antes de sobrescrever. O processamento de imagens locais continua salvando apenas no computador.

O banco é um arquivo SQLite, `backgroundrgb_dados.db`, na pasta BackgroundRGB do Drive. O software trabalha numa cópia local (`%APPDATA%\BackgroundRGB\dados`): antes de gravar, baixa a versão do Drive se ela mudou; depois de gravar, envia o arquivo de volta. Sem internet, a gravação fica pendente e é enviada na próxima conexão. Se a cópia local e a do Drive tiverem mudado ao mesmo tempo, a do Drive prevalece e a local é guardada com `_conflito` no nome.

Cada registro guarda experimento, leitura (com a data), talhão, parcela, os percentuais de cada imagem, a calibração e os ajustes usados.

### Análise de dados

Fonte **Banco de dados do Drive**: escolha o experimento e a visualização.

- **Variação temporal**: curvas de planta, palhada e solo ao longo das leituras selecionadas, com o eixo do tempo pelas datas reais. Compare **entre talhões** (cada talhão é a média das suas parcelas; a faixa é o desvio padrão entre parcelas) ou **as parcelas de um talhão** (média das imagens; a faixa é o desvio entre imagens).
- **Leitura única**: composição média e painéis A4 de uma leitura, entre talhões ou entre as parcelas de um talhão.

**Salvar análise** grava os gráficos e dois CSVs (dados por imagem e resumo). **Exportar CSV** exporta os dados da seleção atual. **Gerenciar dados** lista tudo o que está salvo e permite excluir parcelas, leituras ou experimentos. **Atualizar do Drive** sincroniza o banco.

Fonte **Pasta de CSV/XLSX**: o modo anterior, para arquivos gerados em **Exportar › Dados CSV para análise** (um arquivo por talhão, dados do mesmo dia).

## Estrutura

O código fica no pacote `backgroundrgb/`, organizado em camadas. As regras de classificação (`core/`) não dependem da interface, e a interface (`ui/`) apenas chama as outras camadas.

```
background_rgb/
├── main.py                 ponto de entrada (python main.py)
├── pyproject.toml          metadados e dependências do pacote
├── requirements.txt        dependências para pip install -r
├── docs/                   anotações do projeto
├── referencia_drive/       SevSearch, de onde vem o token do Google Drive
└── backgroundrgb/
    ├── app.py              inicia a janela principal
    ├── config.py           caminhos e constantes compartilhados
    ├── assets/             logo (canvas e rodapé) e ícone da janela
    ├── core/               classificação, sem interface
    │   ├── indices.py                 índices de cor (ExG, ExGR, CIVE, NDI, palhada)
    │   ├── segmentation.py            segmentação base em solo, palhada e planta
    │   ├── postprocessing.py          limpeza morfológica do mapa
    │   ├── directed_classification.py calibração dirigida (Mahalanobis em Lab)
    │   ├── metrics.py                 percentuais, inversão e descarte
    │   └── rendering.py               sobreposição, mapa colorido e destaque do descarte
    ├── storage/            arquivos locais
    │   ├── images.py                  leitura, redução e orientação das imagens
    │   ├── calibration_profile.py     arquivos .iop.json
    │   ├── results_db.py              banco de resultados (SQLite)
    │   └── user_settings.py           preferências (calibrações recentes)
    ├── export/             arquivos salvos: PNG, folhas A4, Excel e CSV
    │   ├── result_image.py            imagem processada com rodapé
    │   ├── a4_sheets.py               folhas A4 agrupadas e comparativas
    │   ├── tables.py                  CSV e planilha Excel
    │   └── files.py                   nomes de arquivo sem sobrescrever
    ├── analysis/           "Análise de dados"
    │   ├── loader.py                  leitura dos CSV e XLSX dos talhões
    │   ├── statistics.py              resumo estatístico por talhão
    │   ├── database_views.py          agrupamentos espaciais e temporais do banco
    │   ├── charts.py                  gráficos
    │   └── report.py                  tabelas salvas pela análise
    ├── integrations/
    │   ├── google_drive.py            login e acesso ao Drive
    │   ├── field_collector.py         convenções das pastas do app de coleta
    │   └── results_sync.py            sincronização do banco com o Drive
    └── ui/
        ├── main_window.py             janela principal: menus, layout, atalhos e tema
        ├── theme.py                   cores e estilos dos temas claro e escuro
        ├── icons.py                   ícones da fonte Segoe Fluent Icons / MDL2 do Windows
        ├── widgets/                   imagem (canvas_view), vista do Comparar, menus, barra de status,
        │                              painel rolável e dicas de ferramenta
        ├── dialogs/                   Análise de dados, gerenciar dados e seletor do Drive
        └── controls/                  controles da janela principal, divididos por responsabilidade
            ├── panel.py               montagem do painel direito (ControlsFrame)
            ├── toolbar.py             barra de ferramentas, ferramentas e barra de visualização
            ├── tools.py               ferramentas: mover, recortar, descarte e borracha
            ├── filmstrip.py           miniaturas do lote
            ├── status.py              barra de status
            ├── image_loading.py       carregar e recortar imagem
            ├── processing.py          classificar a imagem atual
            ├── calibration.py         amostras, ajustes finos e calibração salva
            ├── batch.py               lotes e processamento do lote
            ├── drive.py               lotes vindos do Google Drive
            ├── metrics_display.py     percentuais da imagem e média do lote
            ├── view.py                modos de visualização, Comparar, opacidade e inversão
            └── export.py              aba Exportar e gravação dos resultados
```

Também é possível iniciar com `python -m backgroundrgb`.
