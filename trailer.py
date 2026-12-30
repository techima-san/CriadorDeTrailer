"""Gerador de trailer. Requisitos: ffmpeg no PATH, Ollama rodando,
pip install flask numpy pillow requests   ->   python trailer.py"""
import base64, json, re, shutil, subprocess, threading, uuid, wave, webbrowser
from pathlib import Path
import numpy as np
import requests
from flask import Flask, jsonify, request, send_from_directory
from PIL import Image, ImageDraw, ImageFont

SERVIDOR = "http://127.0.0.1:11434"
OLLAMA = SERVIDOR + "/api/generate"
# famílias com visão, da mais para a menos indicada para esta tarefa
PREFERENCIA = ["gemma4", "qwen3-vl", "qwen2.5vl", "gemma3", "minicpm-v", "llama3.2-vision", "llava"]
BASE = Path(__file__).parent / "trabalhos"
FORMATOS = {"16x9": (1920, 1080), "9x16": (1080, 1920)}
FADE, FPS = 0.6, 30
TRANSICOES = ["fade", "wipeleft", "slideup", "circleopen", "fadeblack", "smoothright"]
app, JOBS, FILA = Flask(__name__), {}, threading.Lock()

def run(args):
    p = subprocess.run(args, capture_output=True, text=True, errors="ignore")
    if p.returncode:
        raise RuntimeError(p.stderr[-600:])
    return p.stdout

def memoria_video():
    """Memória da maior placa NVIDIA em bytes, ou 0 se não for detectada."""
    try:
        saida = run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"])
        return max(int(x) for x in saida.split()) * 1024 ** 2
    except (OSError, RuntimeError, ValueError):
        return 0

def listar_modelos():
    """Modelos locais do Ollama, indicando quais leem imagens e o recomendado."""
    r = requests.get(SERVIDOR + "/api/tags", timeout=30)
    r.raise_for_status()
    modelos = []
    for m in r.json()["models"]:
        if m.get("remote_host"):  # ignora modelos em nuvem
            continue
        try:
            info = requests.post(SERVIDOR + "/api/show", json={"model": m["name"]}, timeout=30).json()
            visao = "vision" in info.get("capabilities", [])
        except (requests.RequestException, ValueError):
            visao = False
        modelos.append(dict(nome=m["name"], tamanho=m["size"], visao=visao, recomendado=False))

    vram = memoria_video()

    def pontos(m):
        familia = m["nome"].split(":")[0].split("/")[-1]
        posicao = PREFERENCIA.index(familia) if familia in PREFERENCIA else len(PREFERENCIA)
        if vram:
            cabe = m["tamanho"] * 1.2 <= vram
            # se couber na placa, prefere o maior; se não, o menor
            return (not cabe, posicao, -m["tamanho"] if cabe else m["tamanho"])
        return (m["nome"] != "gemma4:12b", posicao, m["tamanho"])

    com_visao = [m for m in modelos if m["visao"]]
    if com_visao:
        min(com_visao, key=pontos)["recomendado"] = True
    return modelos

def duracao(f):
    return float(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                      "format=duration", "-of", "csv=p=0", str(f)]))

def analisar(clipe, pasta, modelo, seg, jogos):
    """A IA escolhe o quadro mais empolgante, dá uma nota e identifica o jogo."""
    d = duracao(clipe)
    tempos = [d * x for x in (0.15, 0.35, 0.55, 0.75, 0.9)]
    imgs = []
    for t in tempos:
        jpg = pasta / "quadro.jpg"
        jpg.unlink(missing_ok=True)
        run(["ffmpeg", "-y", "-ss", str(t), "-i", str(clipe), "-frames:v", "1",
             "-vf", "scale=512:-2", str(jpg)])
        if jpg.exists():
            imgs.append(base64.b64encode(jpg.read_bytes()).decode())
    aviso = ""
    # Se o Ollama falhar (comum: falta de memória), tenta de novo com menos quadros
    for usar in ([0, 1, 2, 3, 4], [0, 2, 4], [2]):
        sel = [imgs[k] for k in usar if k < len(imgs)]
        prompt = (f"São {len(sel)} quadros em ordem de um clipe de jogo. Responda só JSON: "
                  '{"quadro": número do mais empolgante (começa em 1), "nota": 0 a 10, '
                  '"jogo": "nome do jogo, ou vazio se não tiver certeza"}. '
                  + (f"Os jogos mais prováveis são: {jogos}. Use o nome exatamente como na lista."
                     if jogos.strip() else ""))
        try:
            r = requests.post(OLLAMA, timeout=600, json={"model": modelo, "prompt": prompt,
                              "images": sel, "format": "json", "stream": False, "think": False,
                              "options": {"num_ctx": 4096}})
            if not r.ok:
                raise RuntimeError(f"Ollama {r.status_code}: {r.text[:300]}")
            j = json.loads(r.json()["response"])
            i = usar[min(max(int(j["quadro"]) - 1, 0), len(sel) - 1)]
            nota, legenda = float(j["nota"]), str(j.get("jogo") or "").strip()[:40]
            aviso = ""
            break
        except Exception as e:
            i, nota, legenda, aviso = 2, 0.0, "", f"{modelo} falhou, usei o meio do clipe: {e}"
    inicio = max(0, min(tempos[i] - seg / 2, d - seg))
    return dict(arq=clipe, inicio=inicio, nota=nota, legenda=legenda, aviso=aviso)

def fonte(tam):
    for nome in ("impact.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(nome, tam)
        except OSError:
            pass
    return ImageFont.load_default(size=tam)

def texto_png(destino, w, h, legenda):
    img = Image.new("RGBA", (w, h))
    if legenda:
        d, tam = ImageDraw.Draw(img), 76
        while d.textlength(legenda.upper(), font=fonte(tam)) > w * 0.9 and tam > 30:
            tam -= 4
        d.text((w / 2, h * 0.14), legenda.upper(), font=fonte(tam), anchor="mm",
               fill="white", stroke_width=6, stroke_fill="black")
    img.save(destino)

def selo_png(destino, avatar, w, link):
    """Avatar redondo + endereço da Twitch. Devolve a largura do avatar."""
    lado = 150 if w > 1500 else 140
    img = Image.new("RGBA", (w - 80, lado))
    d = ImageDraw.Draw(img)
    if avatar:
        a = Image.open(avatar).convert("RGBA")
        m = min(a.size)
        a = a.crop(((a.width - m) // 2, (a.height - m) // 2,
                    (a.width + m) // 2, (a.height + m) // 2)).resize((lado, lado))
        mask = Image.new("L", (lado * 4, lado * 4))
        ImageDraw.Draw(mask).ellipse((0, 0, lado * 4, lado * 4), fill=255)
        img.paste(a, (0, 0), mask.resize((lado, lado)))
    d.ellipse((2, 2, lado - 3, lado - 3), outline="#9146FF", width=7)
    texto, tam = link.split("://", 1)[-1], 36
    while d.textlength(texto, font=fonte(tam)) > img.width - lado - 30 and tam > 16:
        tam -= 2
    d.text((lado + 20, lado / 2), texto, font=fonte(tam), anchor="lm",
           fill="white", stroke_width=4, stroke_fill="black")
    img.save(destino)

def rock(destino, total, bpm=150):
    """Sintetiza riff distorcido em Mi, baixo e bateria."""
    sr, rng = 44100, np.random.default_rng(7)
    n, passo = int(total * sr), int(sr * 60 / bpm / 2)
    mix = np.zeros(n + sr)
    riff = [0, 0, 12, 0, 0, 10, 0, 7, 0, 0, 12, 0, 3, 5, 6, 5]
    def t(k):
        return np.arange(k) / sr
    def soma(pos, s):
        mix[pos:pos + len(s)] += s[:max(0, len(mix) - pos)]
    for i in range(n // passo + 1):
        pos, nota = i * passo, riff[i % 16]
        f, x = 82.41 * 2 ** (nota / 12), t(passo)
        serra = sum(2 * ((x * f * m) % 1) - 1 for m in (1, 1.004, 1.498, 2.003))
        abafado = np.exp(-x * (18 if nota == 0 else 3))
        soma(pos, 0.34 * np.tanh(serra * 4) * (0.35 + 0.65 * abafado))
        soma(pos, 0.2 * np.sin(2 * np.pi * f / 2 * x))
        k = t(int(sr * 0.18))
        if i % 4 in (0, 3):
            soma(pos, 0.8 * np.sin(2 * np.pi * (50 * k - 3 * np.exp(-30 * k))) * np.exp(-18 * k))
        if i % 4 == 2:
            soma(pos, 0.45 * rng.uniform(-1, 1, len(k)) * np.exp(-22 * k))
        chimbal = np.diff(rng.uniform(-1, 1, len(k) + 1))
        soma(pos, 0.08 * chimbal * np.exp(-60 * k))
        if i % 32 == 0:
            c = t(sr)
            soma(pos, 0.18 * np.diff(rng.uniform(-1, 1, sr + 1)) * np.exp(-3 * c))
    mix = mix[:n]
    fim = min(n, int(1.5 * sr))
    mix[-fim:] *= np.linspace(1, 0, fim)
    mix *= 0.89 / np.abs(mix).max()
    with wave.open(str(destino), "wb") as w:
        w.setparams((1, 2, sr, n, "NONE", ""))
        w.writeframes((mix * 32767).astype(np.int16).tobytes())

def montar(cenas, pasta, nome, avatar, seg, link):
    w, h = FORMATOS[nome]
    partes, durs = [], []
    for i, c in enumerate(cenas):
        png, out = pasta / f"t{nome}{i}.png", pasta / f"p{nome}{i}.mp4"
        texto_png(png, w, h, c["legenda"])
        # Clipe inteiro visível sobre um fundo desfocado (preserva o HUD)
        vf = (f"[0:v]split[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,"
              f"crop={w}:{h},boxblur=30:2[bg];[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
              f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v0];[v0][1:v]overlay,fps={FPS},setsar=1,format=yuv420p[v]")
        run(["ffmpeg", "-y", "-ss", str(c["inicio"]), "-t", str(seg), "-i", str(c["arq"]),
             "-i", str(png), "-filter_complex", vf, "-map", "[v]", "-an", "-c:v", "libx264",
             "-preset", "veryfast", "-crf", "18", str(out)])
        partes.append(out)
        durs.append(duracao(out))
    entradas = [a for p in partes for a in ("-i", str(p))]
    filtro, atual, total = [], "[0:v]", durs[0]
    for i in range(1, len(partes)):
        fade = min(FADE, durs[i] / 2, durs[i - 1] / 2)
        filtro.append(f"{atual}[{i}:v]xfade=transition={TRANSICOES[i % 6]}:"
                      f"duration={fade}:offset={total - fade}[x{i}]")
        atual, total = f"[x{i}]", total + durs[i] - fade
    selo, musica = pasta / f"selo{nome}.png", pasta / f"rock{nome}.wav"
    selo_png(selo, avatar, w, link)
    rock(musica, total)
    n = len(partes)
    margem = 40 if w > h else 260  # no vertical, foge dos botões do app
    filtro.append(f"{atual}[{n}:v]overlay=40:H-h-{margem}[v]")
    saida = pasta / f"trailer_{nome}.mp4"
    run(["ffmpeg", "-y", *entradas, "-i", str(selo), "-i", str(musica),
         "-filter_complex", ";".join(filtro), "-map", "[v]", "-map", f"{n + 1}:a",
         "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(saida)])

def trabalho(job, pasta, clipes, avatar, modelo, seg, ordenar, jogos, link):
    with FILA:
        try:
            cenas = []
            for i, c in enumerate(clipes):
                JOBS[job]["msg"] = f"{modelo} analisando clipe {i + 1} de {len(clipes)}"
                cenas.append(analisar(c, pasta, modelo, seg, jogos))
                if cenas[-1]["aviso"]:
                    JOBS[job]["avisos"].append(cenas[-1]["aviso"])
            if ordenar:  # do mais fraco ao melhor
                cenas.sort(key=lambda c: c["nota"])
            for nome in FORMATOS:
                JOBS[job]["msg"] = f"Montando o trailer {nome.replace('x', ':')}"
                montar(cenas, pasta, nome, avatar, seg, link)
            JOBS[job].update(msg="Trailers prontos", pronto=True)
        except Exception as e:
            JOBS[job].update(msg=f"Não deu certo: {e}", erro=True)

PAGINA = """<!doctype html><html lang="pt-br"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Forja de trailer</title>
<style>
body{margin:0;background:#1b1024;color:#f4eefa;font:16px/1.5 Verdana,sans-serif}
main{max-width:900px;margin:auto;padding:32px 20px}
h1{font:clamp(40px,9vw,84px)/1 Impact,sans-serif;margin:0 0 24px;border-bottom:10px solid #9146ff}
label{display:block;margin:16px 0 4px}
input:not([type=checkbox]),select,button{font:inherit;padding:10px;max-width:100%}
button{background:#9146ff;color:#fff;border:0;margin-top:20px;cursor:pointer}
button:disabled{opacity:.5}
.p{position:relative;margin:24px 0}video{width:100%;max-height:80vh;display:block;background:#000}
.p a.l{position:absolute;left:2%;bottom:14%;width:10%;aspect-ratio:1;border-radius:50%}
a{color:#c9a3ff}
</style><main><h1>Forja de trailer</h1>
<form id="f">
<label>Clipes (selecione dois ou mais)</label><input type="file" name="clipes" accept="video/*" multiple required>
<label>Avatar</label><input type="file" name="avatar" accept="image/*">
<label>Link a ser visitado</label><input name="link" size="50" required>
<div id="el" role="alert" style="color:#ff8a8a"></div>
<label>Segundos de cada clipe</label><input type="number" name="seg" value="5" min="2" max="30">
<label>Jogos prováveis (separados por vírgula)</label><input name="jogos" size="50">
<label for="modelo">Modelo de IA</label><select id="modelo" name="modelo" required></select>
<div id="am" role="status">Consultando o Ollama...</div>
<label><input type="checkbox" name="ordenar" checked> Deixar a IA ordenar (melhor no final)</label>
<button>Criar trailers</button></form>
<p id="s" role="status"></p><div id="r"></div></main>
<script>
const f=document.getElementById('f'),s=document.getElementById('s'),r=document.getElementById('r'),b=f.querySelector('button');
const l=f.elements.link,el=document.getElementById('el');
const sel=document.getElementById('modelo'),am=document.getElementById('am');
(async()=>{try{
 const lista=await(await fetch('/modelos')).json();
 if(lista.erro){am.textContent='Erro ao consultar o Ollama: '+lista.erro;return}
 let rec='';
 for(const m of lista){
  const o=new Option(`${m.nome} (${(m.tamanho/1e9).toFixed(1)} GB)`+(m.recomendado?' ★ mais indicado':'')+(m.visao?'':' - não lê imagens'),m.nome,m.recomendado,m.recomendado);
  o.disabled=!m.visao;sel.add(o);if(m.recomendado)rec=m.nome}
 if(!rec)sel.selectedIndex=-1;
 am.textContent=rec?'Mais indicado: '+rec:'Nenhum modelo com visão. Rode: ollama pull gemma4:12b e recarregue a página.';
}catch{am.textContent='Não foi possível listar os modelos.'}})();
l.oninput=()=>el.textContent='';
l.onchange=async()=>{const v=l.value,j=await(await fetch('/validar?link='+encodeURIComponent(v))).json();
 if(l.value===v)el.textContent=j.erro||''};
f.onsubmit=async e=>{e.preventDefault();b.disabled=true;r.innerHTML='';s.textContent='Enviando clipes';
 const res=await fetch('/criar',{method:'POST',body:new FormData(f)});const j=await res.json();
 if(!res.ok){s.textContent=j.msg;b.disabled=false;return}
 const t=setInterval(async()=>{const e=await(await fetch('/status/'+j.id)).json();
  s.textContent=[e.msg,...e.avisos].join(' | ');
  if(e.pronto||e.erro){clearInterval(t);b.disabled=false}
  if(e.pronto)for(const n of ['16x9','9x16']){const u=`/arquivo/${j.id}/trailer_${n}.mp4`;
   r.insertAdjacentHTML('beforeend',`<div class="p" style="max-width:${n=='9x16'?'360px':'100%'}">
   <video src="${u}" controls></video><a class="l" target="_blank" rel="noopener" aria-label="Abrir o link"></a>
   <a href="${u}" download>Baixar ${n.replace('x',':')}</a></div>`);
   r.lastElementChild.querySelector('a.l').href=e.link}
 },2000)}
</script></html>"""

@app.get("/")
def inicio():
    return PAGINA

@app.get("/modelos")
def modelos():
    try:
        return jsonify(listar_modelos())
    except Exception as e:
        return jsonify(erro=str(e))

def validar_link(texto):
    """Devolve (link, erro): confere o formato e se o endereço responde."""
    link = texto.strip()
    if not link:
        return None, "Digite o link a ser visitado."
    if "://" not in link:
        link = "https://" + link
    if not re.fullmatch(r"(?i)https?://([a-z0-9-]+\.)+[a-z]{2,}(:\d{1,5})?([/?#]\S*)?", link):
        return None, "Link inválido. Exemplo de formato: site.com/pagina"
    try:
        with requests.get(link, timeout=8, stream=True) as r:
            if r.status_code in (404, 410):
                return None, "Link inválido: a página não foi encontrada."
    except requests.RequestException:
        return None, "Não consegui acessar o link. Confira o endereço e a internet."
    return link, None

@app.get("/validar")
def validar():
    _, erro = validar_link(request.args.get("link", ""))
    return jsonify(erro=erro)

@app.post("/criar")
def criar():
    arquivos = [f for f in request.files.getlist("clipes") if f.filename]
    if len(arquivos) < 2:
        return jsonify(msg="Envie pelo menos 2 clipes."), 400
    modelo = request.form.get("modelo", "")
    if not modelo:
        return jsonify(msg="Escolha um modelo com visão."), 400
    link, erro = validar_link(request.form.get("link", ""))
    if erro:
        return jsonify(msg=erro), 400
    job = uuid.uuid4().hex[:8]
    pasta = BASE / job
    pasta.mkdir(parents=True)
    clipes = []
    for i, f in enumerate(arquivos):
        clipes.append(pasta / f"clipe{i}{Path(f.filename).suffix}")
        f.save(clipes[-1])
    avatar, a = None, request.files.get("avatar")
    if a and a.filename:
        avatar = pasta / f"avatar{Path(a.filename).suffix}"
        a.save(avatar)
    seg = min(max(float(request.form.get("seg") or 5), 2), 30)
    JOBS[job] = dict(link=link, msg="Na fila", avisos=[], pronto=False, erro=False)
    threading.Thread(target=trabalho, daemon=True, args=(
        job, pasta, clipes, avatar, modelo, seg, "ordenar" in request.form,
        request.form.get("jogos", ""), link)).start()
    return jsonify(id=job)

@app.get("/status/<job>")
def status(job):
    return jsonify(JOBS[job])

@app.get("/arquivo/<job>/<nome>")
def arquivo(job, nome):
    return send_from_directory(BASE / job, nome)

if __name__ == "__main__":
    if not shutil.which("ffmpeg"):
        raise SystemExit("Instale o ffmpeg e coloque no PATH.")
    print("Abra http://localhost:5000")
    threading.Timer(1.5, webbrowser.open, ["http://localhost:5000"]).start()
    app.run(port=5000)
