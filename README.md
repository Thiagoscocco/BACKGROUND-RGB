# BackgroundRGB

Aplicativo desktop para classificar a cobertura do solo em imagens: planta, palhada e solo. Permite calibrar palhada e solo com amostras selecionadas na imagem, ajustar a sensibilidade, processar lotes, recortar e descartar áreas e exportar os resultados.

## Requisitos

- Python 3.10 ou superior
- Dependências de `requirements.txt`
- Interface gráfica com Tkinter (`python3-tk` em distribuições Linux que o fornecem separadamente)

## Executar

No Windows, a partir da raiz do projeto, use o PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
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

1. Carregue uma imagem JPG, JPEG ou PNG, selecione uma pasta para processamento em lote ou use **Carregar do Google Drive**.
2. Selecione áreas de palhada e solo para calibrar a classificação. A calibração pode ser salva e carregada em arquivos `.iop.json`.
3. Faça o recorte antes da classificação, se necessário. Use **Processar** ou **Processar Lote**, ajuste a sensibilidade e marque áreas para descarte conforme necessário.
4. Em **Salvar Processamento**, escolha imagens PNG, planilha Excel `.xlsx` e/ou dados CSV. Para lotes, as opções de imagens individuais, agrupadas e comparativas podem ser combinadas.
5. Para guardar os dados de cada talhão, marque **Dados CSV para análise** e escolha uma pasta própria para os CSVs. O arquivo recebe o nome da pasta original das imagens: `talhao_1/` gera `talhao_1.csv`.
6. Reúna os arquivos CSV e/ou as planilhas `.xlsx` dos talhões na mesma pasta, com um arquivo por talhão e nomes distintos. Abra **Análise de dados**, selecione essa pasta e escolha os gráficos. A janela mostra a composição média empilhada e painéis A4 por talhão. **Salvar análise** grava os gráficos, o resumo por talhão e os dados consolidados na pasta escolhida.

A análise atual reúne dados de uma coleta no mesmo dia; comparações temporais ainda não fazem parte desse fluxo. A planilha e o CSV são gerados por **Salvar Processamento**. Os percentuais de planta, palhada e solo desconsideram os pixels marcados para descarte.

### Google Drive

O botão **Carregar do Google Drive** reutiliza o token criado pelo SevSearch em `referencia_drive/sevsearch_software/data/google_token.json`. Abra o SevSearch e conecte a conta uma vez antes de usar esse recurso no BackgroundRGB. O seletor navega por experimento, leitura e bloco; dentro de um bloco, permite marcar várias parcelas. Cada parcela fica como um lote independente, selecionável no controle exibido após o carregamento. Pastas de parcelas com nomes repetidos dentro do mesmo bloco são exibidas uma única vez.

As imagens são baixadas para `data/drive_cache/` e processadas localmente pelo fluxo de lote existente. O BackgroundRGB não altera arquivos no Drive. Ao salvar CSV, o nome identifica a leitura, o bloco e a parcela selecionada.

## Estrutura

- `main.py`: ponto de entrada.
- `ui/`: janela, controles e canvas.
- `processing/`: índices de cor, segmentação e ajustes.
- `directed_classification/`: calibração e classificação dirigida.
- `analysis/`: leitura dos arquivos CSV e XLSX, resumo estatístico e gráficos.
- `drive_source.py`: acesso de leitura ao Google Drive e seleção de parcelas.
- `utils/`: métricas e conversões de cor.
- `assets/`: `logo_thiago.png` para o canvas e o rodapé; `logo_thiago.ico` para os ícones da janela, do executável e do instalador.
- `installer/`: especificação do PyInstaller e instalador Windows.

## Gerar executável no Windows

Instale o PyInstaller no ambiente virtual e execute a partir da raiz:

```powershell
python -m pip install pyinstaller
pyinstaller installer/pyinstaller/BackgroundRGB.spec
```

O executável é gerado em `dist/BackgroundRGB.exe`. Para criar um instalador, compile `installer/BackgroundRGB_installer.iss` com o Inno Setup após gerar o executável.
