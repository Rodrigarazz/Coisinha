/* Cenas do Coisinha (HUD v2): ecrãs de contexto com transições cinematográficas.
   - Ativação: o servidor põe "cena" no /estado (ou ?debug=1 -> botões, ou ?cena=impressora).
   - Fundo realista opcional: cara/cenas/<nome>.jpg (ex.: pedido ao Gemini em 4K). Sem ficheiro, usa fundo desenhado.
   - Tudo escrito com textContent / SVG fixo; nenhum dado externo entra como HTML. */
(function(){
'use strict';
const stage = document.getElementById('stage');
if (!stage) return;

const CENAS = {
  mecanica:  {titulo:'MECÂNICA',        sub:'Oficina e peças',                       trans:'engrenagens'},
  impressora:{titulo:'IMPRESSORA 3D',   sub:'Estado da impressão',                   trans:'fio'},
  email:     {titulo:'CAIXA DE ENTRADA',sub:'Respostas e candidaturas',              trans:'aviao'},
  estudo:    {titulo:'MODO ESTUDO',     sub:'Foco: trabalhos e testes',              trans:'livro'},
};
let atual = '';          // cena visível ('' = cara)
let ocupado = false;
let pendente = null;

/* ---------- DOM ---------- */
const ov = document.createElement('div');
ov.id = 'cena';
ov.style.cssText = 'position:absolute;inset:0;z-index:25;display:none;opacity:0;transition:opacity .45s;overflow:hidden;background:#050506';
stage.appendChild(ov);
const tc = document.createElement('canvas');
tc.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;z-index:30;pointer-events:none;display:none';
stage.appendChild(tc);

const el = (tag, css, txt) => { const e = document.createElement(tag); if (css) e.style.cssText = css; if (txt != null) e.textContent = txt; return e; };
const NS = 'http://www.w3.org/2000/svg';
const sv = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };

function fundoRealista(div, nome, corpo){
  const img = new Image();
  img.onload = () => { if (corpo) corpo.style.display = 'none'; div.style.backgroundImage = `url(cenas/${nome}.jpg)`; div.style.backgroundSize = 'cover'; div.style.backgroundPosition = 'center'; };
  img.src = `cenas/${nome}.jpg?t=${Date.now() % 100000}`;
}

function cabecalho(c){
  const h = el('div', 'position:absolute;left:28px;top:22px;right:28px;display:flex;justify-content:space-between;align-items:flex-end;z-index:3;text-shadow:0 2px 14px #000');
  const l = el('div');
  l.appendChild(el('div', 'font-size:34px;font-weight:800;letter-spacing:.12em;color:#e2e8f0', c.titulo));
  l.appendChild(el('div', 'font-size:14px;color:#94a3b8;letter-spacing:.2em;margin-top:2px', c.sub.toUpperCase()));
  h.appendChild(l);
  const b = el('button', 'cursor:pointer;background:rgba(239,68,68,.14);border:1px solid rgba(239,68,68,.5);color:#ef4444;border-radius:999px;padding:8px 18px;font-size:13px;letter-spacing:.1em', 'VOLTAR À CARA');
  b.onclick = () => irParaCena('');
  h.appendChild(b);
  return h;
}

function cartao(titulo, linhas){
  const c = el('div', 'background:rgba(10,6,8,.78);backdrop-filter:blur(8px);border:1px solid rgba(239,68,68,.28);border-radius:14px;padding:16px 20px;min-width:260px');
  c.appendChild(el('div', 'font-size:12px;letter-spacing:.18em;color:#ef4444;margin-bottom:8px', titulo));
  linhas.forEach(t => c.appendChild(el('div', 'font-size:15px;color:#cbd5e1;margin:5px 0', t)));
  return c;
}

/* ---------- cenários desenhados (SVG animado) ---------- */
function svgImpressora(){
  const s = sv('svg', {viewBox:'0 0 600 400', style:'position:absolute;left:50%;top:54%;width:min(78%,880px);transform:translate(-50%,-50%);filter:drop-shadow(0 20px 40px #000)'});
  s.innerHTML = '';
  const g = (t, a) => { const e = sv(t, a); s.appendChild(e); return e; };
  g('rect', {x:90,y:40,width:420,height:300,rx:14,fill:'none',stroke:'#ef4444','stroke-width':3,opacity:.9});
  g('rect', {x:90,y:300,width:420,height:40,rx:8,fill:'#1a0a0d',stroke:'#ef4444','stroke-width':2});
  g('line', {x1:90,y1:90,x2:510,y2:90,stroke:'#475569','stroke-width':6});
  const cab = sv('g', {}); s.appendChild(cab);
  cab.appendChild(sv('rect', {x:260,y:78,width:60,height:26,rx:5,fill:'#1e293b',stroke:'#fbbf24','stroke-width':2}));
  cab.appendChild(sv('polygon', {points:'280,104 300,104 290,122',fill:'#fbbf24'}));
  const pe = g('path', {d:'M150 300 L150 270 L300 270 L300 236 L230 236 L230 300 Z',fill:'rgba(52,211,153,.35)',stroke:'#34d399','stroke-width':2});
  const anim = (node, attr, vals, dur) => { const a = sv('animate', {attributeName:attr,values:vals,dur:dur,repeatCount:'indefinite'}); node.appendChild(a); };
  const t = sv('animateTransform', {attributeName:'transform',type:'translate',values:'-120 0;120 0;-120 0',dur:'3.6s',repeatCount:'indefinite'}); cab.appendChild(t);
  anim(pe, 'opacity', '.5;1;.5', '3.6s');
  return s;
}
function svgEnvelope(){
  const s = sv('svg', {viewBox:'0 0 400 300', style:'position:absolute;left:50%;top:54%;width:min(60%,640px);transform:translate(-50%,-50%);filter:drop-shadow(0 20px 40px #000)'});
  const add = (t, a) => { const e = sv(t, a); s.appendChild(e); return e; };
  add('rect', {x:30,y:80,width:340,height:200,rx:10,fill:'#e2e8f0'});
  add('polygon', {points:'30,280 200,180 370,280',fill:'#cbd5e1'});
  const flap = add('polygon', {points:'30,80 200,200 370,80',fill:'#f8fafc',stroke:'#94a3b8','stroke-width':2});
  flap.appendChild(sv('animate', {attributeName:'points',values:'30,80 200,200 370,80;30,80 200,20 370,80;30,80 200,200 370,80',dur:'5s',repeatCount:'indefinite'}));
  add('rect', {x:90,y:120,width:220,height:10,rx:3,fill:'#ef4444',opacity:.7});
  add('rect', {x:90,y:145,width:160,height:8,rx:3,fill:'#94a3b8',opacity:.7});
  return s;
}
function svgEngrenagem(cx, cy, r, dentes, cor, dur, rev){
  let d = '';
  for (let i = 0; i < dentes * 2; i++){
    const a = i * Math.PI / dentes, rr = (i % 2 ? r * .82 : r);
    d += (i ? 'L' : 'M') + (cx + Math.cos(a) * rr).toFixed(1) + ' ' + (cy + Math.sin(a) * rr).toFixed(1);
  }
  const g = sv('g', {});
  g.appendChild(sv('path', {d:d + 'Z', fill:'rgba(15,27,45,.85)', stroke:cor, 'stroke-width':3}));
  g.appendChild(sv('circle', {cx,cy,r:r*.28,fill:'none',stroke:cor,'stroke-width':3}));
  g.appendChild(sv('animateTransform', {attributeName:'transform',type:'rotate',from:`0 ${cx} ${cy}`,to:`${rev?-360:360} ${cx} ${cy}`,dur:dur+'s',repeatCount:'indefinite'}));
  return g;
}
function svgMecanica(){
  const s = sv('svg', {viewBox:'0 0 800 400', style:'position:absolute;left:50%;top:54%;width:min(80%,900px);transform:translate(-50%,-50%)'});
  s.appendChild(svgEngrenagem(250,200,150,14,'#ef4444',14,false));
  s.appendChild(svgEngrenagem(520,150,100,10,'#f59e0b',9.5,true));
  s.appendChild(svgEngrenagem(600,300,70,8,'#34d399',6.6,false));
  return s;
}
function svgEstudo(){
  const w = el('div', 'position:absolute;left:50%;top:56%;transform:translate(-50%,-50%);width:min(70%,760px);height:56%;background:rgba(248,250,252,.96);border-radius:6px;box-shadow:0 30px 60px #000;padding:28px 36px;overflow:hidden');
  w.appendChild(el('div', 'font-size:22px;font-weight:700;color:#0f172a;margin-bottom:14px', 'Documento em curso'));
  for (let i = 0; i < 9; i++){
    const l = el('div', `height:9px;border-radius:4px;background:#cbd5e1;margin:12px 0;width:0%;transition:width ${0.7 + i * 0.12}s ease ${i * 0.35}s`);
    w.appendChild(l);
    setTimeout(() => { l.style.width = (55 + (i * 37) % 40) + '%'; }, 80);
  }
  return w;
}

function montarCena(nome){
  ov.replaceChildren();
  const c = CENAS[nome];
  ov.style.backgroundColor = '#050506';
  ov.style.backgroundImage = 'radial-gradient(circle at 50% 30%,#1a0a0d 0%,#050506 75%)';
  const corpo = {impressora:svgImpressora, email:svgEnvelope, mecanica:svgMecanica, estudo:svgEstudo}[nome]();
  fundoRealista(ov, nome, corpo);
  const fundo = el('div', 'position:absolute;inset:0;background:linear-gradient(180deg,rgba(5,5,6,.35),rgba(5,5,6,0) 40%,rgba(5,5,6,.55))');
  ov.append(fundo, corpo, cabecalho(c));
  const info = {
    impressora: ['Sem dados da Bambu ligados ainda', 'Quando o módulo estiver feito: progresso, tempo restante e fotografia'],
    email:      ['Sem leitura de e-mail ligada ainda', 'Os rascunhos continuam a precisar da tua aprovação no Telegram'],
    mecanica:   ['Cena de demonstração', 'Aqui podem entrar peças, medidas e projetos'],
    estudo:     ['Modo estudo ativo', 'Diz-me o trabalho ou o teste e eu organizo o plano'],
  }[nome];
  const b = cartao(c.titulo, info);
  b.style.cssText += ';position:absolute;left:28px;bottom:26px;z-index:3';
  ov.appendChild(b);
  if (nome === 'impressora') ligarImpressora(b, ov);
}

/* estado real da Bambu (só leitura): atualiza o cartão enquanto a cena estiver aberta */
function ligarImpressora(card, ov){
  const linhas = card.querySelectorAll('div');           // [0] título, resto = texto
  const escrever = (a, b) => { linhas[1].textContent = a; linhas[2].textContent = b || ''; };
  const ler = async () => {
    if (!ov.isConnected) { clearInterval(t); return; }
    try {
      const d = await (await fetch('/api/impressora', {cache:'no-store'})).json();
      if (!d.ok) { escrever('Sem dados da Bambu', d.motivo || ''); return; }
      const prog = (d.progresso != null && /imprimir|pausa|preparar/.test(d.estado)) ? ` · ${d.progresso}%` : '';
      escrever(`Impressora ${d.estado}${prog}`,
        [d.ficheiro, d.restante_min != null && prog ? `faltam ~${d.restante_min} min` : '',
         d.bico != null ? `bico ${Math.round(d.bico)}°  mesa ${Math.round(d.mesa)}°` : ''].filter(Boolean).join(' · '));
    } catch (e) { escrever('Sem ligação ao Coisinha', ''); }
  };
  const t = setInterval(ler, 4000); ler();
}

/* ---------- transições (canvas) ---------- */
function dimensionar(){
  const r = stage.getBoundingClientRect();
  tc.width = Math.max(1, Math.round(r.width)); tc.height = Math.max(1, Math.round(r.height));
  return [tc.width, tc.height, tc.getContext('2d')];
}
function anim(dur, desenhar, meio, fim){
  const [w, h, ctx] = dimensionar();
  tc.style.display = 'block';
  const t0 = performance.now(); let feitoMeio = false;
  (function frame(now){
    const p = Math.min(1, (now - t0) / dur);
    ctx.clearRect(0, 0, w, h);
    desenhar(ctx, w, h, p);
    if (p >= .5 && !feitoMeio){ feitoMeio = true; meio(); }
    if (p < 1) requestAnimationFrame(frame);
    else { ctx.clearRect(0, 0, w, h); tc.style.display = 'none'; fim(); }
  })(t0);
}
const suave = p => p < .5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;

function transFio(meio, fim){            // fios de filamento descem do topo e enchem o ecrã
  const N = 26, cores = ['#fb923c','#38bdf8','#34d399','#f472b6','#fbbf24'];
  const fios = Array.from({length:N}, (_, i) => ({x:(i + .5) / N, atraso:Math.random() * .25, amp:8 + Math.random() * 18, f:2 + Math.random() * 3, cor:cores[i % cores.length], e:7 + Math.random() * 5}));
  anim(1500, (ctx, w, h, p) => {
    fios.forEach(f => {
      const sub = Math.min(1, Math.max(0, (p * 1.0 - f.atraso) / .6));      // enche
      const sai = Math.min(1, Math.max(0, (p - .62) / .38));               // recolhe pelo fundo
      const y0 = h * suave(sai), y1 = h * suave(sub);
      if (y1 <= y0) return;
      ctx.strokeStyle = f.cor; ctx.lineWidth = f.e * (w / 900 + .4); ctx.lineCap = 'round';
      ctx.shadowColor = f.cor; ctx.shadowBlur = 10;
      ctx.beginPath();
      for (let y = y0; y <= y1; y += 8){
        const x = f.x * w + Math.sin(y / h * f.f * 6 + f.x * 20) * f.amp * (1 - sub * .6);
        y === y0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
      }
      ctx.stroke();
    });
    ctx.shadowBlur = 0;
  }, meio, fim);
}

function transAviao(meio, fim){          // avião de papel cresce até encher o ecrã
  anim(1300, (ctx, w, h, p) => {
    const q = suave(Math.min(1, p / .55));
    const s = .12 + q * (Math.max(w, h) / 70);
    const cx = w * (.2 + .3 * q), cy = h * (.75 - .25 * q);
    const sair = Math.max(0, (p - .6) / .4);
    ctx.save(); ctx.globalAlpha = 1 - sair;
    ctx.translate(cx, cy); ctx.rotate(-.35 * (1 - q)); ctx.scale(s, s);
    ctx.fillStyle = '#f8fafc'; ctx.beginPath(); ctx.moveTo(-30, 8); ctx.lineTo(40, 0); ctx.lineTo(-30, -8); ctx.lineTo(-18, 0); ctx.closePath(); ctx.fill();
    ctx.fillStyle = '#cbd5e1'; ctx.beginPath(); ctx.moveTo(-18, 0); ctx.lineTo(40, 0); ctx.lineTo(-30, 8); ctx.closePath(); ctx.fill();
    ctx.restore();
    if (p > .45){ ctx.fillStyle = `rgba(248,250,252,${Math.min(1, (p - .45) / .15) * (1 - sair)})`; ctx.fillRect(0, 0, w, h); }
  }, meio, fim);
}

function transLivro(meio, fim){          // cortina de páginas
  anim(1000, (ctx, w, h, p) => {
    const n = 7;
    for (let i = 0; i < n; i++){
      const a = Math.min(1, Math.max(0, p * 1.5 - i * .08)), b = Math.min(1, Math.max(0, (p - .5) * 2 - i * .05));
      const x0 = w * b, x1 = w * a;
      if (x1 > x0){ ctx.fillStyle = i % 2 ? '#e2e8f0' : '#cbd5e1'; ctx.fillRect(x0, 0, x1 - x0, h); }
    }
  }, meio, fim);
}

function engrenagemCanvas(ctx, cx, cy, r, dentes, rot){
  ctx.beginPath();
  for (let i = 0; i < dentes * 2; i++){
    const a = rot + i * Math.PI / dentes, rr = (i % 2 ? r * .86 : r);
    const x = cx + Math.cos(a) * rr, y = cy + Math.sin(a) * rr;
    i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
  }
  ctx.closePath();
  const g = ctx.createRadialGradient(cx, cy, r * .2, cx, cy, r);
  g.addColorStop(0, '#3b4350'); g.addColorStop(1, '#10141a');
  ctx.fillStyle = g; ctx.fill();
  ctx.lineWidth = Math.max(2, r * .03); ctx.strokeStyle = '#94a3b8'; ctx.shadowColor = '#e2e8f0'; ctx.shadowBlur = 8; ctx.stroke();
  ctx.shadowBlur = 0;
  ctx.beginPath(); ctx.arc(cx, cy, r * .3, 0, 7); ctx.strokeStyle = '#64748b'; ctx.stroke();
  ctx.beginPath(); ctx.arc(cx, cy, r * .08, 0, 7); ctx.fillStyle = '#cbd5e1'; ctx.fill();
}
function transEngrenagens(meio, fim){     // engrenagens pretas/vermelhas giram e tapam tudo; depois abrem
  anim(1500, (ctx, w, h, p) => {
    const m = Math.max(w, h);
    const entra = suave(Math.min(1, p / .5)), sai = suave(Math.max(0, (p - .5) / .5));
    const cob = entra * (1 - sai);                       // 0 -> 1 -> 0
    ctx.fillStyle = `rgba(6,3,4,${Math.min(1, cob * 1.4)})`; ctx.fillRect(0, 0, w, h);
    const gs = [[.18,.25,.42,16,1],[.5,.7,.5,20,-1],[.84,.3,.4,14,1],[.55,.12,.26,10,-1],[.12,.85,.3,12,-1]];
    gs.forEach(([x, y, r, d, sg], i) => {
      ctx.globalAlpha = Math.min(1, cob * 1.6);
      engrenagemCanvas(ctx, w * x, h * y, m * r * .62 * (.35 + .65 * cob), d, sg * p * 5 + i);
    });
    ctx.globalAlpha = 1;
  }, meio, fim);
}

/* ---------- transições em vídeo (Gemini/Veo), com reserva em código ---------- */
const VIDEO = {   // t = segundo em que o ecrã está todo tapado (aí troca-se a cena)
  mecanica:  {f:'Transicoes/cena_mecanica.mp4',   t:2.14},
  impressora:{f:'Transicoes/cena_impressora.mp4', t:2.31},
  email:     {f:'Transicoes/cena_email.mp4',      t:1.87},
  estudo:    {f:'Transicoes/cena_estudo.mp4',     t:2.25},
};
function transVideo(nome, codigo, meio, fim){
  const cfg = VIDEO[nome];
  if (!cfg) return codigo(meio, fim);
  const v = document.createElement('video');
  v.muted = true; v.playsInline = true; v.preload = 'auto'; v.src = cfg.f + '?v=1';
  v.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:30;pointer-events:none;opacity:0;transition:opacity .25s;background:#000';
  let estado = 0, meioFeito = false, timer = 0;                 // 0 a arrancar, 1 a tocar, 2 acabou/falhou
  const falhar = () => { if (estado) return; estado = 2; clearTimeout(timer); v.remove(); codigo(meio, fim); };
  const fazMeio = () => { if (!meioFeito){ meioFeito = true; meio(); } };
  v.onerror = falhar;
  timer = setTimeout(falhar, 3000);
  v.onplaying = () => { if (estado) return; estado = 1; clearTimeout(timer); v.style.opacity = '1'; };
  v.ontimeupdate = () => { if (v.currentTime >= cfg.t) fazMeio(); };
  v.onended = () => { fazMeio(); v.style.opacity = '0'; setTimeout(() => { v.remove(); fim(); }, 280); };
  stage.appendChild(v);
  const pr = v.play(); if (pr && pr.catch) pr.catch(falhar);
}

const TRANS = {fio:transFio, aviao:transAviao, livro:transLivro, engrenagens:transEngrenagens};

/* ---------- navegação ---------- */
function irParaCena(nome){
  nome = CENAS[nome] ? nome : '';
  if (ocupado){ pendente = nome; return; }
  if (nome === atual) return;
  ocupado = true;
  const t = nome ? CENAS[nome].trans : (CENAS[atual] || {}).trans;
  const trocar = () => {
    if (nome){ montarCena(nome); ov.style.display = 'block'; requestAnimationFrame(() => { ov.style.opacity = '1'; }); }
    else { ov.style.opacity = '0'; ov.style.display = 'none'; ov.replaceChildren(); }
    atual = nome;
  };
  transVideo(nome || atual, TRANS[t] || transLivro, trocar, () => {
    ocupado = false;
    if (pendente !== null){ const p = pendente; pendente = null; irParaCena(p); }
  });
}
window.irParaCena = irParaCena;

let ultimaCenaServidor = '';
window.onEstado = function(e){
  const c = (e && typeof e.cena === 'string') ? e.cena : '';
  if (c !== ultimaCenaServidor){ ultimaCenaServidor = c; irParaCena(c); }
};

const q = new URLSearchParams(location.search);
if (q.get('cena')) setTimeout(() => irParaCena(q.get('cena')), 600);
if (q.get('debug') === '1'){
  const bar = el('div', 'position:fixed;left:8px;bottom:8px;z-index:99;display:flex;gap:6px;flex-wrap:wrap');
  Object.keys(CENAS).concat(['']).forEach(n => {
    const b = el('button', 'cursor:pointer;background:#1a0a0d;color:#ef4444;border:1px solid #ef4444;border-radius:8px;padding:4px 10px', n || 'cara');
    b.onclick = () => irParaCena(n); bar.appendChild(b);
  });
  document.body.appendChild(bar);
}
})();
