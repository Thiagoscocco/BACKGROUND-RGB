# SevSearch Software

Aplicativo desktop em ttkbootstrap para carregar experimentos da pasta SevSearch no Google Drive, navegar por blocos, leituras, parcelas e imagens, processar fotos pendentes e guardar resultados localmente. O teste unitário processa imagens selecionadas no computador sem alterar o Drive.

## Instalação

Requer Python 3.10 ou superior e Tkinter instalado no sistema. Em distribuições Debian e Ubuntu, instale Tkinter com `sudo apt install python3-tk` quando necessário.

```bash
cd caminho/para/sevsearch_software
python3 -m venv .venv
.venv/bin/python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

O modelo YOLO roda na CPU. Instalar PyTorch primeiro pelo índice CPU evita baixar as bibliotecas CUDA, que não são usadas pelo aplicativo.

O código e os modelos ficam em `app/processing_engine/`, independentes do aplicativo móvel. Em **Configurações**, escolha a revisão de segmentação:

- **Rev1 (ONNX):** modelo anterior em `models/versions/rev1/`.
- **Rev2 (YOLO):** modelo treinado `2510_v1.pt` em `models/versions/rev2/`; é a opção padrão. Usa Ultralytics `8.4.189`, inferência CPU e tamanho `1280`.

As duas revisões produzem a máscara da folha para a mesma classificação de área sadia e severidade. A sensibilidade da tela permanece no intervalo de 0,05 a 0,95 e é enviada ao modelo selecionado. A revisão usada é salva junto ao resultado, e trocar de revisão faz as imagens serem processadas novamente para aquela revisão.

## Google Drive

1. No projeto Google Cloud usado pelo app de campo, mantenha a Google Drive API ativa e o escopo `https://www.googleapis.com/auth/drive` na tela de consentimento.
2. Em **Google Auth Platform → Clients**, crie um cliente OAuth do tipo **Aplicativo para computador** e baixe o JSON. O cliente Android e o cliente Web não substituem esse cliente desktop.
3. Coloque o JSON com o nome original `client_secret_*.json` em `data/credentials/`. O software encontra o arquivo automaticamente ao iniciar, mesmo quando iniciado a partir de outra pasta. O arquivo também pode ficar na raiz do projeto; não o adicione ao Git.
4. Clique em **Conectar Google Drive** e autorize com uma conta que tenha acesso de editor à pasta SevSearch. Se o app OAuth estiver em teste, inclua a conta entre os usuários de teste.

Após a primeira autorização, o token é guardado localmente em `data/google_token.json` e o software tenta reconectar ao abrir. Se o token expirar ou for removido, será necessário autorizar novamente. O JSON OAuth e o token são credenciais locais e estão cobertos pelo `.gitignore`.

A sensibilidade, o ID da pasta e o caminho de credenciais ficam em `data/settings.json`. O banco local fica em `data/sevsearch.sqlite3`; cache e imagens processadas ficam em `data/cache/` e `data/results/`. Esses dados não são enviados para o repositório.

## Estrutura do Drive

O software lê a estrutura criada pelo aplicativo de campo:

```text
SevSearch/
  E<id>_<Experimento>/
    L<ordem>_<AAAA-MM-DD>/
      B<ordem>_<Bloco>/
        P<ordem>_<Parcela>/
          IMG_0001.jpg
```

Também é possível navegar e processar experimentos antigos organizados como `Experimento/Bloco/Leitura/Parcela/Imagem`.

Na tela inicial, **Novo experimento** cria a pasta `E<id>_<nome>` dentro da raiz configurada. O software guarda cultura, data e descrição no banco local. Experimentos criados pelo app de campo aparecem ao atualizar o Drive; metadados adicionais não estão presentes nos nomes das pastas.

**Processar imagens** percorre o experimento selecionado, baixa imagens novas ou alteradas, aplica a segmentação de folha e a classificação de dano do Attunet Mobile, e salva porcentagens e visualizações. O tipo de dano pode ser definido por leitura. Uma mudança na confiança, no tipo de dano ou na imagem enviada faz a imagem voltar à fila.

Durante o processamento, uma janela mostra a quantidade concluída e pendente por leitura e no experimento, com barra de progresso e opção de cancelamento. É possível continuar usando o software enquanto a tarefa roda. O cancelamento termina a imagem em andamento e interrompe as próximas; os resultados já concluídos são mantidos.

## Integração com o celular

O app de campo grava experimentos criados nele, mas ainda não importa automaticamente experimentos criados no computador. Até essa sincronização ser adicionada ao app Android, crie no celular os experimentos que serão fotografados em campo; eles aparecerão neste software ao atualizar o Drive. Criar uma pasta pelo desktop já usa o mesmo formato, mas o app Android ainda precisa da função de importação para fotografar nela.
