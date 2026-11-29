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

1. Carregue uma imagem JPG, JPEG ou PNG, ou selecione uma pasta para processamento em lote.
2. Selecione áreas de palhada e solo para calibrar a classificação. A calibração pode ser salva e carregada em arquivos `.iop.json`.
3. Faça o recorte antes da classificação, se necessário. Use **Processar** ou **Processar todas**, ajuste a sensibilidade e marque áreas para descarte conforme necessário.
4. Em **Salvar Processamento**, escolha imagens PNG, planilha Excel `.xlsx` ou ambos. Para lotes, há opções de imagens individuais e folhas A4.

A planilha é gerada pela opção **Salvar Processamento**. Os percentuais de planta, palhada e solo desconsideram os pixels marcados para descarte.

## Estrutura

- `main.py`: ponto de entrada.
- `ui/`: janela, controles e canvas.
- `processing/`: índices de cor, segmentação e ajustes.
- `directed_classification/`: calibração e classificação dirigida.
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
