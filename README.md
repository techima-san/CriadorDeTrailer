# Forja de trailer

Aplicação web local que junta vários clipes de jogo em um trailer, em 16:9 (1920×1080) e 9:16 (1080×1920), com transições, avatar, link e trilha de rock pesado.

## O que instalar

| Item | Para que serve |
|---|---|
| Python 3.10 ou superior | Executar o programa |
| FFmpeg 4.3 ou superior (com `ffprobe` e `libx264`) | Cortar, juntar e exportar os vídeos |
| Ollama | Rodar a IA localmente |
| Pelo menos um modelo local com visão (ex.: `gemma4:12b`) | Analisar os clipes |
| Flask, NumPy, Pillow (10.1+), Requests | Bibliotecas Python |

No Windows (PowerShell):

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
winget install Ollama.Ollama
```

Feche e abra o terminal, depois:

```powershell
ollama pull gemma4:12b
pip install flask numpy "pillow>=10.1" requests
```

Confira com `python --version`, `ffmpeg -version` e `ollama list`.

## Como rodar

1. Deixe o Ollama aberto.
2. Na pasta do projeto, execute `python trailer.py`.
3. O navegador padrão abre sozinho em http://localhost:5000 (se não abrir, digite o endereço).
4. Preencha o formulário e clique em **Criar trailers**.

## Campos do formulário

| Campo | Obrigatório | Descrição |
|---|---|---|
| Clipes | Sim | Pelo menos 2 vídeos |
| Avatar | Não | Imagem recortada em círculo |
| Link a ser visitado | Sim | Começa vazio. Sem `http://` ou `https://`, o programa adiciona `https://`. O formato e o acesso são verificados, e um link inválido exibe erro |
| Segundos de cada clipe | Não | De 2 a 30 (padrão: 5) |
| Jogos prováveis | Não | Começa vazio. Nomes separados por vírgula ajudam a IA a acertar |
| Modelo de IA | Sim | Lista dos modelos instalados. O mais indicado já vem selecionado |
| Deixar a IA ordenar | Não | Marcado por padrão; coloca a maior nota no final |

## Escolha da IA

A página lista os modelos locais instalados no Ollama, com o tamanho de cada um. Modelos em nuvem não aparecem.

- **★ mais indicado:** sugestão entre os modelos com visão.
- **não lê imagens:** o modelo aparece desabilitado.

Ordem de preferência das famílias: `gemma4`, `qwen3-vl`, `qwen2.5vl`, `gemma3`, `minicpm-v`, `llama3.2-vision` e `llava`.

- **Com placa NVIDIA detectada:** prioriza os modelos que cabem na VRAM, depois a família. Na mesma família, escolhe o maior que cabe (ou o menor, se nenhum couber).
- **Sem placa detectada:** prioriza o `gemma4:12b`; na falta dele, segue a família e o menor tamanho.

A indicação é uma estimativa, não um teste de desempenho. Após instalar um modelo novo, recarregue a página.

## Como funciona

1. **Envio:** os arquivos são salvos em `trabalhos/<código>/`.
2. **Análise:** o FFmpeg extrai 5 quadros de cada clipe (se o Ollama falhar, tenta com menos). A IA escolhida aponta o mais empolgante, dá uma nota de 0 a 10 e identifica o jogo.
3. **Ordem:** com a opção marcada, da menor para a maior nota; desmarcada, a ordem de envio.
4. **Corte:** o trecho é centralizado no quadro escolhido. O vídeo aparece inteiro sobre um fundo desfocado.
5. **Título:** o nome do jogo aparece no topo. Se a IA não tiver certeza, o clipe deve ficar sem título.
6. **Transições:** fade, deslizamento, círculo e outros efeitos de cerca de 0,6 s.
7. **Avatar e link:** ficam no canto inferior esquerdo (no 9:16, um pouco mais acima, para não ficar sob os botões dos apps).
8. **Trilha:** riff, baixo e bateria são sintetizados pelo programa e substituem o áudio original. A IA não gera música.
9. **Exportação:** `trailer_16x9.mp4` e `trailer_9x16.mp4` (H.264 e AAC), para assistir e baixar na página.

## Limitações

- O link é clicável apenas no player da página, na área do avatar. No MP4, é só texto.
- A IA vê 5 quadros por clipe, então pode perder o melhor momento ou errar o jogo.
- Se a IA falhar, o programa usa o meio do clipe, sem título, e mostra um aviso.
- Os trabalhos são processados um por vez. Reiniciar o programa apaga o status, mas mantém os arquivos.
- A pasta `trabalhos/` não é limpa automaticamente.
- É um servidor para uso local: não o exponha na internet.

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| "Instale o ffmpeg e coloque no PATH" | Reabra o terminal e teste `ffmpeg -version` |
| Lista de modelos vazia ou erro ao consultar | Abra o Ollama, confira com `ollama list` e recarregue a página |
| "Nenhum modelo com visão" | Rode `ollama pull gemma4:12b` e recarregue a página |
| "`<modelo>` falhou" | Veja o motivo no aviso ou escolha outro modelo |
| Análise lenta ou erro de memória | Feche programas que usam a placa de vídeo ou escolha um modelo menor |
| Porta 5000 ocupada | Troque `port=5000` no final de `trailer.py` e no endereço aberto automaticamente, logo acima dele |

## Erro 500 do Ollama

Significa que o Ollama falhou ao processar o pedido. A causa mais comum é falta de memória, mas confira o motivo exibido no aviso.

1. Feche o jogo, o OBS e outros programas que usem a placa de vídeo.
2. Reinicie o Ollama.
3. Teste no terminal (troque pelo modelo escolhido): `ollama run gemma4:12b "oi"`. Se falhar, o problema está no Ollama ou no modelo, não no programa.
4. Reinicie o `trailer.py` e envie os clipes novamente.
5. Se continuar, copie o texto completo do aviso para investigar.

O programa tenta analisar cada clipe com 5 quadros, depois com 3 e depois com 1. Se todas as tentativas falharem, a montagem continua: o clipe usa o trecho do meio, sem título, e recebe nota 0.