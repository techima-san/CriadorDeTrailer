# Forja de trailer

Aplicação web local que junta vários clipes de jogo em um trailer, em 16:9 (1920×1080) e 9:16 (1080×1920), com transições, avatar, link e trilha de rock pesado.

## O que instalar

| Item | Para que serve |
|---|---|
| Python 3.10 ou superior | Executar o programa |
| FFmpeg 4.3 ou superior (com `ffprobe` e `libx264`) | Cortar, juntar e exportar os vídeos |
| Ollama | Rodar o Gemma localmente |
| Modelo `gemma4:12b` | Analisar os clipes |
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
| Jogos prováveis | Não | Começa vazio. Nomes separados por vírgula ajudam o Gemma a acertar |
| Modelo no Ollama | Sim | Padrão: `gemma4:12b` |
| Deixar o Gemma ordenar | Não | Marcado por padrão; coloca a maior nota no final |

## Como funciona

1. **Envio:** os arquivos são salvos em `trabalhos/<código>/`.
2. **Análise:** o FFmpeg extrai 5 quadros de cada clipe (se o Ollama falhar, tenta com menos). O Gemma escolhe o mais empolgante, dá uma nota de 0 a 10 e identifica o jogo.
3. **Ordem:** com a opção marcada, da menor para a maior nota; desmarcada, a ordem de envio.
4. **Corte:** o trecho é centralizado no quadro escolhido. O vídeo aparece inteiro sobre um fundo desfocado.
5. **Título:** o nome do jogo aparece no topo. Se o Gemma não tiver certeza, o clipe deve ficar sem título.
6. **Transições:** fade, deslizamento, círculo e outros efeitos de cerca de 0,6 s.
7. **Avatar e link:** ficam no canto inferior esquerdo (no 9:16, um pouco mais acima, para não ficar sob os botões dos apps).
8. **Trilha:** riff, baixo e bateria são sintetizados pelo programa e substituem o áudio original. O Gemma não gera música.
9. **Exportação:** `trailer_16x9.mp4` e `trailer_9x16.mp4` (H.264 e AAC), para assistir e baixar na página.

## Limitações

- O link é clicável apenas no player da página, na área do avatar. No MP4, é só texto.
- O Gemma vê 5 quadros por clipe, então pode perder o melhor momento ou errar o jogo.
- Se o Gemma falhar, o programa usa o meio do clipe, sem título, e mostra um aviso.
- Os trabalhos são processados um por vez. Reiniciar o programa apaga o status, mas mantém os arquivos.
- A pasta `trabalhos/` não é limpa automaticamente.
- É um servidor para uso local: não o exponha na internet.

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| "Instale o ffmpeg e coloque no PATH" | Reabra o terminal e teste `ffmpeg -version` |
| "Gemma falhou" | Abra o Ollama e confira o modelo com `ollama list` |
| Análise lenta ou erro de memória | Feche programas que usam a placa de vídeo |
| Porta 5000 ocupada | Troque `port=5000` no final de `trailer.py` e no endereço aberto automaticamente, logo acima dele |

## Erro 500 do Ollama ("Gemma falhou")

Significa que o Ollama falhou ao processar o pedido. A causa mais comum é falta de memória, mas confira o motivo exibido no aviso.

1. Feche o jogo, o OBS e outros programas que usem a placa de vídeo.
2. Reinicie o Ollama.
3. Teste no terminal: `ollama run gemma4:12b "oi"`. Se falhar, o problema está no Ollama ou no modelo, não no programa.
4. Reinicie o `trailer.py` e envie os clipes novamente.
5. Se continuar, copie o texto completo do aviso para investigar.

O programa tenta analisar cada clipe com 5 quadros, depois com 3 e depois com 1. Se todas as tentativas falharem, a montagem continua: o clipe usa o trecho do meio, sem título, e recebe nota 0.
