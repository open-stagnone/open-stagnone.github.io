/* Open Stagnone. Nessun server e nessuna chiave: legge i file della cartella dati/. Licenza MIT. */
(async () => {
  const $ = (s) => document.querySelector(s),
    esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const num = (v, d = 1) =>
    Number(v).toLocaleString('it-IT', { minimumFractionDigits: d, maximumFractionDigits: d }).replace('-', '−');
  const leggi = async (u, tipo = 'json', attesa) => {
    const r = await fetch(u, attesa ? { signal: AbortSignal.timeout(attesa) } : {});
    if (!r.ok) throw new Error(u);
    return r[tipo]();
  };
  const STATI = {
    solido: ['Solido', 'Verificato con dati indipendenti'],
    esplorativo: ['Esplorativo', 'Utile per capire e confrontare, non per progettare'],
    da_confermare: ['Da confermare', 'Origine o permesso ancora da chiarire'],
  };
  /* In locale si vedono anche gli strati in preparazione. Con ?pubblico si vede il sito come appare in rete. */
  const BOZZA =
      ['localhost', '127.0.0.1', ''].includes(location.hostname) &&
      !new URLSearchParams(location.search).has('pubblico'),
    calmo = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const avviso = (t) => {
    const a = $('#avviso');
    a.textContent = t;
    a.hidden = !t;
    clearTimeout(avviso.t);
    if (t) avviso.t = setTimeout(() => (a.hidden = true), 6000);
  };

  let cat;
  try {
    cat = await leggi('dati/strati.json');
  } catch {
    avviso('Non trovo i dati. Apri il sito con avvia.cmd oppure da un indirizzo web.');
    return;
  }
  if (BOZZA)
    try {
      const r = await leggi('dati/da_autorizzare/strati.json');
      const unisci = (a, b = []) => [...a, ...b].sort((x, y) => x.pos - y.pos);
      cat.strati = unisci(cat.strati, r.strati);
      cat.gruppi = unisci(cat.gruppi, r.gruppi);
      cat.correnti = r.correnti;
      cat.accesi = r.accesi || cat.accesi;
    } catch {
      /* nessuno strato in preparazione: resta la versione pubblica */
    }
  const strati = cat.strati,
    per = Object.fromEntries(strati.map((s) => [s.id, s]));

  /* ---------- elenco degli strati e scheda ---------- */
  $('#strati').innerHTML = cat.gruppi
    .map((g) => {
      const v = strati.filter((s) => s.gruppo === g.id);
      return v.length
        ? `<h2>${esc(g.titolo)}</h2>${g.testo ? `<p>${esc(g.testo)}</p>` : ''}<div class="gruppo">${v.map((s) => `<label class="strato"><input type="checkbox" id="st-${s.id}"><span><b>${esc(s.titolo)}</b><small>${esc(s.breve)}</small>${s.barra ? `<i class="barra"><i style="width:${s.barra * 100}%"></i></i>` : ''}</span>${s.pubblico ? '' : '<i class="bozza">Da autorizzare</i>'}</label>`).join('')}</div>`
        : '';
    })
    .join('');
  let pronta;
  const attesa = new Promise((ok) => (pronta = ok));
  strati.forEach(
    (s) =>
      (document.getElementById('st-' + s.id).onchange = async (e) => {
        const si = e.target.checked;
        await attesa;
        accendi(s, si);
      }),
  );
  const scheda = $('#scheda');
  const legenda = (s) => {
    const l = s.legenda;
    if (!l) return '';
    if (l.voci)
      return `<ul class="voci">${l.voci.map((v) => `<li><i style="background:${esc(v[0])}"></i>${esc(v[1])}</li>`).join('')}</ul>`;
    return `<div class="scala"><i style="background:linear-gradient(90deg,${l.colori.join(',')})"></i><div><span>${esc(l.da)}</span><span>${esc(l.titolo)}</span><span>${esc(l.a)}</span></div></div>`;
  };
  const meta = (s) =>
    `<dl><dt>Affidabilità</dt><dd><b class="stato ${s.stato}">${STATI[s.stato][0]}</b> ${esc(s.limite || STATI[s.stato][1])}</dd><dt>Fonte</dt><dd>${esc(s.fonte)}</dd><dt>Periodo</dt><dd>${esc(s.periodo)}</dd><dt>Licenza</dt><dd>${esc(s.licenza)}</dd></dl>`;
  const prova = (s) =>
    s.figura
      ? `<figure><img src="${esc(s.figura.file)}" alt="Grafico: ${esc(s.figura.testo)}" loading="lazy"><figcaption>${esc(s.figura.testo)}</figcaption></figure>`
      : '';
  function apriScheda(s) {
    scheda.attuale = s.id;
    scheda.hidden = false;
    scheda.innerHTML = `<button class="chiudi" aria-label="Chiudi la scheda">×</button><h2>${esc(s.titolo)}</h2>${legenda(s)}<p>${esc(s.testo)}</p>${s.tipo === 'raster' ? `<label class="op">Trasparenza<input type="range" min="0" max="1" step=".05" value="${1 - (s.opacita ?? 0.85)}"></label>` : ''}<details><summary>Fonte, affidabilità e licenza</summary>${meta(s)}${prova(s)}${s.scarica ? `<a class="scarica" href="${esc(s.scarica)}" download>Scarica i dati</a>` : ''}</details>`;
    scheda.querySelector('.chiudi').onclick = () => {
      scheda.hidden = true;
    };
    const o = scheda.querySelector('.op input');
    if (o)
      o.oninput = () => {
        s.opacita = 1 - o.value;
        m.setPaintProperty(s.id, 'raster-opacity', s.opacita);
      };
  }
  $('#catalogo').innerHTML = strati
    .map(
      (s) =>
        `<article><h3>${esc(s.titolo)}</h3><p>${esc(s.testo)}</p>${meta(s)}${s.scarica ? `<a class="scarica" href="${esc(s.scarica)}" download>Scarica</a>` : ''}</article>`,
    )
    .join('');
  $('#mancano').innerHTML = cat.mancano.map((v) => `<li><b>${esc(v[0])}</b> ${esc(v[1])}</li>`).join('');

  /* ---------- specie ---------- */
  const IUCN = { CR: 'In pericolo critico', EN: 'In pericolo', VU: 'Vulnerabile', NT: 'Quasi minacciata' };
  let specie,
    filtro = '';
  const mostraSpecie = () => {
    const q = $('#cerca').value.trim().toLowerCase(),
      v = specie.filter((s) => (!filtro || s[2] === filtro) && (!q || (s[0] + ' ' + s[1]).toLowerCase().includes(q)));
    $('#esito').textContent = `${v.length} specie${v.length > 120 ? ', in elenco le prime 120' : ''}`;
    $('#elenco').innerHTML = v
      .slice(0, 120)
      .map(
        (s) =>
          `<li><div><b>${esc(s[1] || s[0])}</b>${s[1] ? `<em>${esc(s[0])}</em>` : ''}</div><span>${s[3]} ${s[3] === 1 ? 'osservazione' : 'osservazioni'}${s[4] ? `, ultima nel ${s[4]}` : ''}</span>${IUCN[s[5]] ? `<i class="iucn ${s[5]}">${IUCN[s[5]]}</i>` : ''}</li>`,
      )
      .join('');
  };
  leggi('dati/specie.json')
    .then((v) => {
      specie = v;
      $('#n-specie').textContent = `${v.length} specie nello Stagnone e dintorni`;
      const g = Object.entries(v.reduce((a, s) => ((a[s[2]] = (a[s[2]] || 0) + 1), a), {})).sort((a, b) => b[1] - a[1]);
      $('#gruppi').innerHTML = [['', 'Tutte'], ...g.map((x) => [x[0], `${x[0]} ${x[1]}`])]
        .map((x) => `<button data-g="${esc(x[0])}" aria-pressed="${!x[0]}">${esc(x[1])}</button>`)
        .join('');
      $('#gruppi').onclick = (e) => {
        const b = e.target.closest('button');
        if (!b) return;
        filtro = b.dataset.g;
        $('#gruppi')
          .querySelectorAll('button')
          .forEach((x) => x.setAttribute('aria-pressed', x === b));
        mostraSpecie();
      };
      $('#cerca').oninput = mostraSpecie;
      mostraSpecie();
    })
    .catch(() => ($('#esito').textContent = 'Elenco non disponibile.'));

  /* ---------- sezioni e pannello ---------- */
  const schede = [...document.querySelectorAll('[role=tab]')],
    vai = (t) => {
      schede.forEach((x) => {
        const s = x === t;
        x.setAttribute('aria-selected', s);
        x.tabIndex = s ? 0 : -1;
        document.getElementById(x.getAttribute('aria-controls')).hidden = !s;
      });
      $('#pannello main').scrollTop = 0;
      if (t.id === 't-specie' && per.specie_celle)
        attesa.then(() => accesi.has('specie_celle') || accendi(per.specie_celle, true));
    };
  schede.forEach((t, i) => {
    t.onclick = () => vai(t);
    t.onkeydown = (e) => {
      const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (k) {
        const n = schede[(i + k + schede.length) % schede.length];
        n.focus();
        vai(n);
      }
    };
  });
  $('#apri').onclick = (e) => {
    const c = document.body.classList.toggle('chiuso');
    e.target.setAttribute('aria-expanded', !c);
    attesa.then(() => setTimeout(() => m.resize(), 260));
  };
  if (innerWidth < 800) {
    document.body.classList.add('chiuso');
    $('#apri').setAttribute('aria-expanded', false);
  }

  /* ---------- mappa ---------- */
  let stile;
  try {
    stile = await leggi('https://tiles.openfreemap.org/styles/positron', 'json', 5000);
  } catch {
    stile = {
      version: 8,
      sources: {},
      layers: [{ id: 'sfondo', type: 'background', paint: { 'background-color': '#e9eef0' } }],
    };
  }
  const m = new maplibregl.Map({
    container: 'mappa',
    style: stile,
    bounds: cat.vista,
    fitBoundsOptions: { padding: 24 },
    minZoom: 10,
    maxZoom: 17,
    locale: {
      'Map.Title': 'Mappa',
      'NavigationControl.ZoomIn': 'Ingrandisci',
      'NavigationControl.ZoomOut': 'Riduci',
      'NavigationControl.ResetBearing': 'Riporta il nord in alto',
      'AttributionControl.ToggleAttribution': 'Mostra le fonti della mappa',
      'Popup.Close': 'Chiudi',
    },
    attributionControl: { compact: true, customAttribution: 'Open Stagnone' },
  });
  m.addControl(new maplibregl.NavigationControl({ visualizePitch: false }), 'top-right');
  m.addControl(new maplibregl.ScaleControl({ maxWidth: 120 }), 'bottom-left');
  await new Promise((ok) => m.once('style.load', ok));
  m.addSource('satellite', {
    type: 'raster',
    tileSize: 256,
    maxzoom: 14,
    tiles: ['https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg'],
    attribution:
      '<a href="https://cloudless.eox.at">EOxCloudless</a> di EOX IT Services GmbH (contiene dati Copernicus Sentinel modificati, 2016), <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>',
  });
  m.addLayer({ id: 'satellite', type: 'raster', source: 'satellite', layout: { visibility: 'none' } });
  let base = 'mappa';
  const sfondi = document.querySelectorAll('[data-base]');
  sfondi.forEach(
    (b) =>
      (b.onclick = () => {
        base = b.dataset.base;
        m.setLayoutProperty('satellite', 'visibility', base === 'satellite' ? 'visible' : 'none');
        document.querySelectorAll('[data-base]').forEach((x) => x.setAttribute('aria-pressed', x === b));
      }),
  );

  const colorata = (s) => s.tipo === 'raster' || s.colorata; // le mappe a colori si mostrano una per volta
  const accesi = new Set(),
    valori = {},
    idl = (s) =>
      ({ fill: [`${s.id}-f`, `${s.id}-l`], line: [`${s.id}-l`], circle: [`${s.id}-c`, `${s.id}-t`] })[
        s.stile?.tipo
      ] || [s.id];
  const tinta = (q) => (q.gradi ? ['interpolate', ['linear'], ['get', q.campo], ...q.gradi.flat()] : q.colore);
  async function crea(s) {
    if (s.creato) return;
    s.creato = true;
    const sopra = (ordine) =>
      strati
        .filter((x) => x.creato && x.ordine > ordine && x.tipo !== 'correnti')
        .sort((a, b) => a.ordine - b.ordine)
        .flatMap(idl)
        .find((i) => m.getLayer(i));
    const prima = sopra(s.ordine);
    if (s.tipo === 'raster') {
      m.addSource(s.id, { type: 'image', url: s.file, coordinates: s.angoli });
      m.addLayer(
        {
          id: s.id,
          type: 'raster',
          source: s.id,
          paint: { 'raster-opacity': s.opacita ?? 0.85, 'raster-resampling': 'linear', 'raster-fade-duration': 0 },
        },
        prima,
      );
    } else if (s.tipo === 'geojson') {
      m.addSource(s.id, { type: 'geojson', data: s.file, attribution: esc(s.fonte) });
      const q = s.stile;
      if (q.tipo === 'fill') {
        m.addLayer(
          {
            id: `${s.id}-f`,
            type: 'fill',
            source: s.id,
            paint: { 'fill-color': tinta(q), 'fill-opacity': q.riempi ?? 0.5 },
          },
          prima,
        );
        m.addLayer(
          {
            id: `${s.id}-l`,
            type: 'line',
            source: s.id,
            paint: {
              'line-color': q.contorno || q.colore,
              'line-width': q.spessore ?? 1,
              ...(q.tratto && { 'line-dasharray': q.tratto }),
            },
          },
          prima,
        );
      }
      if (q.tipo === 'line')
        m.addLayer(
          {
            id: `${s.id}-l`,
            type: 'line',
            source: s.id,
            paint: { 'line-color': q.colore, 'line-width': q.spessore ?? 2 },
          },
          prima,
        );
      if (q.tipo === 'circle') {
        m.addLayer(
          {
            id: `${s.id}-c`,
            type: 'circle',
            source: s.id,
            paint: {
              'circle-color': q.colore,
              'circle-radius': 6,
              'circle-stroke-color': '#fff',
              'circle-stroke-width': 2,
            },
          },
          prima,
        );
        if (stile.glyphs)
          m.addLayer(
            {
              id: `${s.id}-t`,
              type: 'symbol',
              source: s.id,
              minzoom: q.etichette ?? 13,
              layout: {
                'text-field': ['get', 'nome'],
                'text-font': ['Noto Sans Regular'],
                'text-size': 13,
                'text-variable-anchor': q.lato || ['top', 'bottom'],
                'text-radial-offset': 0.8,
                'text-justify': 'auto',
              },
              paint: { 'text-color': '#103441', 'text-halo-color': '#fff', 'text-halo-width': 1.6 },
            },
            prima,
          );
      }
      idl(s).forEach((i) => {
        if (!m.getLayer(i) || (i.endsWith('-l') && q.tipo === 'fill')) return;
        m.on('mouseenter', i, () => (m.getCanvas().style.cursor = 'pointer'));
        m.on('mouseleave', i, () => (m.getCanvas().style.cursor = ''));
      });
    }
  }
  async function accendi(s, si) {
    if (si && colorata(s))
      for (const x of strati) if (x !== s && colorata(x) && accesi.has(x.id)) await accendi(x, false);
    if (si) {
      await crea(s);
      accesi.add(s.id);
    } else accesi.delete(s.id);
    if (s.tipo === 'correnti') correnti.mostra(si);
    else idl(s).forEach((i) => m.getLayer(i) && m.setLayoutProperty(i, 'visibility', si ? 'visible' : 'none'));
    const c = document.getElementById('st-' + s.id);
    if (c) c.checked = si;
    if (si) apriScheda(s);
    else if (scheda.attuale === s.id) {
      const u = [...accesi].pop();
      u ? apriScheda(per[u]) : (scheda.hidden = true);
    }
    history.replaceState(null, '', '#' + [...accesi].join(','));
  }

  /* ---------- lettura dei valori ---------- */
  const pol = (c, a, b) => c[0] + c[1] * a + c[2] * b + c[3] * a * b + c[4] * a * a + c[5] * b * b,
    C0 = cat.centro;
  async function valore(s, p) {
    if (!s.griglia) return null;
    const g = s.griglia;
    valori[s.id] ||= leggi(g.file, 'arrayBuffer').then((b) => new Int16Array(b));
    const v = await valori[s.id],
      c = Math.floor(pol(g.col, p.lng - C0[0], p.lat - C0[1])),
      r = Math.floor(pol(g.riga, p.lng - C0[0], p.lat - C0[1]));
    if (c < 0 || r < 0 || c >= g.nx || r >= g.ny) return null;
    const q = v[r * g.nx + c];
    return q === -32768 ? null : q * g.scala;
  }
  m.on('click', async (e) => {
    const f = m
        .queryRenderedFeatures(e.point)
        .find((x) => strati.some((s) => s.tipo === 'geojson' && idl(s).includes(x.layer.id) && s.popup)),
      r = strati.find((s) => s.tipo === 'raster' && accesi.has(s.id));
    let h = '';
    if (f) {
      const s = strati.find((s) => idl(s).includes(f.layer.id));
      const t = s.popup.replace(/\{(\w+)\}/g, (_, k) => esc(f.properties[k] ?? ''));
      if (t.trim()) h += `<p>${t}</p>`;
    }
    if (r) {
      const v = await valore(r, e.lngLat);
      if (v !== null)
        h += `<p>${esc(r.titolo)}<b>${v > 0 && r.legenda.segno ? '+' : ''}${num(v, r.griglia.decimali)} ${esc(r.legenda.unita)}</b></p>`;
    }
    if (h) new maplibregl.Popup({ maxWidth: '260px' }).setLngLat(e.lngLat).setHTML(h).addTo(m);
  });

  /* ---------- correnti animate ---------- */
  const correnti = (() => {
    let d,
      u8,
      acceso = false,
      va = !calmo,
      t = 0,
      ultimo = 0,
      P = [],
      bagnate;
    const cv = document.createElement('canvas'),
      x = cv.getContext('2d');
    cv.className = 'correnti';
    m.getCanvasContainer().appendChild(cv);
    const misura = () => {
      const k = devicePixelRatio || 1,
        w = m.getContainer().clientWidth,
        h = m.getContainer().clientHeight;
      cv.width = w * k;
      cv.height = h * k;
      cv.style.width = w + 'px';
      cv.style.height = h + 'px';
      x.setTransform(k, 0, 0, k, 0, 0);
    };
    const prendi = async () => {
      if (d) return;
      d = cat.correnti;
      u8 = new Int8Array(await leggi(d.file, 'arrayBuffer'));
      bagnate = [];
      const n = d.nx * d.ny;
      for (let i = 0; i < n; i++) if (u8[i] !== -128) bagnate.push(i);
      const q = innerWidth < 700 ? 800 : 1700;
      P = Array.from({ length: q }, nasce);
    };
    const nasce = () => {
      const i = bagnate[(Math.random() * bagnate.length) | 0];
      return { c: (i % d.nx) + Math.random(), r: ((i / d.nx) | 0) + Math.random(), e: (Math.random() * 160) | 0 };
    };
    const vel = (c, r, o) => {
      const i = r | 0,
        j = c | 0;
      if (i < 0 || j < 0 || i >= d.ny || j >= d.nx) return null;
      const n = d.nx * d.ny,
        k = i * d.nx + j;
      if (u8[k] === -128) return null;
      const a = o | 0,
        b = (a + 1) % 24,
        f = o - a,
        g = (h, z) => u8[(h * 2 + z) * n + k];
      return [(g(a, 0) * (1 - f) + g(b, 0) * f) * d.scala, (g(a, 1) * (1 - f) + g(b, 1) * f) * d.scala];
    };
    const schermo = (p) =>
      m.project([
        C0[0] + pol(d.lon, p.c - d.nx / 2, p.r - d.ny / 2),
        C0[1] + pol(d.lat, p.c - d.nx / 2, p.r - d.ny / 2),
      ]);
    const testo = () => {
      const a = t | 0,
        b = (a + 1) % 24,
        f = t - a,
        w = d.vento[a],
        l = d.livello[a] * (1 - f) + d.livello[b] * f,
        mi = Math.floor((t - a) * 60);
      $('#ora').value = t;
      $('#oratesto').textContent =
        `${String(a).padStart(2, '0')}:${String(mi - (mi % 5)).padStart(2, '0')}  vento ${num(w[0], 0)} m/s da ${w[1]}, mare ${l >= 0 ? '+' : '−'}${num(Math.abs(l * 100), 0)} cm`;
    };
    /* Con le animazioni ridotte le correnti si disegnano ferme: una linea per punto, lunga quanto il percorso di mezz'ora. */
    const ritratto = () => {
      pulisci();
      x.lineWidth = 1.5;
      x.strokeStyle = base === 'satellite' ? 'rgba(255,255,255,.8)' : 'rgba(8,66,84,.75)';
      for (const p of P) {
        let q = { c: p.c, r: p.r },
          a = schermo(q);
        x.beginPath();
        x.moveTo(a.x, a.y);
        for (let k = 0; k < 15; k++) {
          const v = vel(q.c, q.r, t);
          if (!v) break;
          q = { c: q.c + (v[0] * 120) / d.passo, r: q.r - (v[1] * 120) / d.passo };
          a = schermo(q);
          x.lineTo(a.x, a.y);
        }
        x.stroke();
      }
    };
    const passo = (ora) => {
      if (!acceso) return;
      if (calmo && !va) return ritratto();
      const dt = Math.min(0.05, (ora - ultimo) / 1000 || 0);
      ultimo = ora;
      const w = cv.width,
        h = cv.height;
      if (va) {
        t = (t + dt * 0.45) % 24;
        testo();
      }
      x.save();
      x.setTransform(1, 0, 0, 1, 0, 0);
      x.globalCompositeOperation = 'destination-in';
      x.fillStyle = 'rgba(0,0,0,.94)';
      x.fillRect(0, 0, w, h);
      x.restore();
      x.lineWidth = 1.5;
      x.lineCap = 'round';
      const scuro = base === 'satellite' || strati.some((s) => s.tipo === 'raster' && accesi.has(s.id) && s.scuro),
        S = (dt * 0.45 * 3600) / d.passo;
      for (const p of P) {
        const v = vel(p.c, p.r, t);
        if (!v || p.e++ > 170) {
          Object.assign(p, nasce(), { e: 0 });
          continue;
        }
        const a = schermo(p);
        p.c += v[0] * S;
        p.r -= v[1] * S;
        const b = schermo(p),
          q = Math.min(1, Math.hypot(v[0], v[1]) / 0.1);
        x.strokeStyle = scuro ? `rgba(255,255,255,${0.35 + 0.6 * q})` : `rgba(8,66,84,${0.3 + 0.65 * q})`;
        x.beginPath();
        x.moveTo(a.x, a.y);
        x.lineTo(b.x, b.y);
        x.stroke();
      }
      requestAnimationFrame(passo);
    };
    function pulisci() {
      x.save();
      x.setTransform(1, 0, 0, 1, 0, 0);
      x.clearRect(0, 0, cv.width, cv.height);
      x.restore();
    }
    const fermo = () => {
      if (acceso && calmo && !va) ritratto();
    };
    m.on('move', pulisci);
    m.on('moveend', fermo);
    m.on('resize', misura);
    misura();
    $('#gioca').onclick = (e) => {
      va = !va;
      e.target.textContent = va ? 'Pausa' : 'Avvia';
      e.target.setAttribute('aria-pressed', va);
      if (calmo && va) {
        ultimo = performance.now();
        requestAnimationFrame(passo);
      }
    };
    $('#ora').oninput = (e) => {
      t = +e.target.value;
      va = false;
      $('#gioca').textContent = 'Avvia';
      $('#gioca').setAttribute('aria-pressed', false);
      testo();
      fermo();
    };
    return {
      async mostra(si) {
        if (si) await prendi();
        const prima = acceso;
        acceso = si;
        $('#orario').hidden = !si;
        if (!si) return pulisci();
        $('#gioca').textContent = va ? 'Pausa' : 'Avvia';
        testo();
        if (!prima) {
          ultimo = performance.now();
          requestAnimationFrame(passo);
        }
      },
    };
  })();

  /* ---------- avvio ---------- */
  if (cat.sfondo && stile.glyphs) sfondi.forEach((b) => b.dataset.base === cat.sfondo && b.click()); // senza rete resta lo sfondo chiaro
  const iniziali = decodeURIComponent(location.hash.slice(1))
    .split(',')
    .filter((i) => per[i]);
  for (const i of iniziali.length ? iniziali : cat.accesi.filter((i) => per[i])) await accendi(per[i], true);
  if (innerWidth < 800) scheda.hidden = true;
  setTimeout(
    () => document.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show'),
    innerWidth < 800 ? 3000 : 8000,
  ); // le fonti restano a un clic, sul pulsante i
  document.body.classList.add('pronto');
  pronta();
  window.openStagnone = { mappa: m, strati, accendi: (i, s = true) => accendi(per[i], s) };
})();
