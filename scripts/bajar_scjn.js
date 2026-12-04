// Baja el texto vigente de leyes estatales del buscador de legislación de la SCJN (legislacion.scjn.gob.mx).
//
//   node scripts/bajar_scjn.js lote.json carpeta_salida
//
// lote.json: [{"clave": "QUE-LH", "titulo": "LEY DE HACIENDA DEL ESTADO DE QUERETARO", "estado": "QUERETARO",
//              "q": "texto a buscar (opcional; por defecto el título)", "materia": "fiscal"}, ...]
//
// El buscador es una aplicación ASP.NET sin enlaces directos: se maneja con un navegador (Playwright). Para cada ley busca
// el título EXACTO, VIGENTE y de esa entidad («Estado: X» o, en la CDMX, «Ambito: CIUDAD DE MÉXICO»), baja el Word de
// «Texto completo de la última publicación» a <salida>/<CLAVE>.docx y deja en <salida>/<CLAVE>.json la ficha del
// ordenamiento (la URL que se registra) y su fecha de actualización. Después:
//
//   python scripts/extraer_ley.py QUE-LH --pdf <salida>/QUE-LH.docx --url <ficha> --nombre "…" --ambito estatal \
//       --entidad QUE --materia fiscal --emisor "Suprema Corte de Justicia de la Nación (buscador de legislación)" --diario "…"
//
// Si no encuentra el título exacto, imprime los candidatos y no baja nada: nunca se toma «el más parecido».
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const norm = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase().replace(/\s+/g, ' ').trim();
const CAMPO = '#ctl00_MainContentPlaceHolder_ucBusqueda1_txtPalabra';

(async () => {
  const [archivo, salida] = process.argv.slice(2);
  if (!archivo || !salida) { console.error('uso: node scripts/bajar_scjn.js lote.json carpeta_salida'); process.exit(1); }
  const lote = JSON.parse(fs.readFileSync(archivo, 'utf8'));
  fs.mkdirSync(salida, { recursive: true });
  const proxy = process.env.HTTPS_PROXY || process.env.https_proxy;
  const b = await chromium.launch(proxy ? { proxy: { server: proxy } } : {});
  const ctx = await b.newContext({ acceptDownloads: true });
  let fallas = 0;
  for (const L of lote) {
    const docx = path.join(salida, `${L.clave}.docx`);
    if (fs.existsSync(docx)) { console.log(L.clave, 'ya está'); continue; }
    const p = await ctx.newPage();
    try {
      await p.goto('https://legislacion.scjn.gob.mx/Buscador/Paginas/Buscar.aspx', { timeout: 120000 });
      await p.fill(CAMPO, L.q || L.titulo);
      await p.press(CAMPO, 'Enter');
      await p.waitForTimeout(14000);
      const res = await p.$$eval('a', as => as.map(a => ({ t: (a.innerText || '').trim(), h: a.href })));
      const t = norm(L.titulo), e = norm(L.estado);
      const ok = r => {
        const n = norm(r.t);
        return (n.startsWith(t + ' ULTIMA ACTUALIZACION') || n.startsWith(t + ' -- ANTES')) && / VIGENCIA: VIGENTE/.test(n) &&
               (n.includes('ESTADO: ' + e) || n.includes('AMBITO: ' + e));
      };
      const i = res.findIndex(ok);
      if (i < 0) {
        fallas++;
        console.log(L.clave, 'NO ENCONTRADO; candidatos:');
        console.log(res.filter(r => /OrdenamientoDetalle/.test(r.h)).map(r => '   ' + r.t.replace(/\s+/g, ' ').slice(0, 170)).slice(0, 12).join('\n'));
        continue;
      }
      const doc = res.slice(i + 1).find(r => /AbrirDocArticulo/.test(r.h));
      const [dl] = await Promise.all([p.waitForEvent('download', { timeout: 120000 }), p.goto(doc.h).catch(() => {})]);
      await dl.saveAs(docx);
      const info = res[i].t.replace(/\s+/g, ' ');
      const act = (info.match(/Última actualización: (\d{2})\/(\d{2})\/(\d{4})/) || []).slice(1);
      fs.writeFileSync(path.join(salida, `${L.clave}.json`), JSON.stringify({ ...L, ficha: res[i].h, info,
        actualizacion: act.length ? `${act[2]}-${act[1]}-${act[0]}` : null, archivo: dl.suggestedFilename() }, null, 1));
      console.log(L.clave, 'OK', info.slice(0, 150));
    } catch (err) { fallas++; console.log(L.clave, 'ERROR', err.message.slice(0, 120)); }
    await p.close();
  }
  await b.close();
  process.exit(fallas ? 2 : 0);
})();
