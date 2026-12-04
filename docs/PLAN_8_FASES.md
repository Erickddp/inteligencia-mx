# Plan de 8 fases: de base fiscal a base legal-contable completa

Fecha: 4-dic-2026 · Base de partida: v0.8.0 (27 leyes, 142 cifras, 134 reglas).

**Diagnóstico.** Lo fiscal federal está casi completo (CFF, LISR, LIVA, LIEPS, LFD, reglamentos, RMF 2026), pero:

- Las leyes federales no traen **materia**: el sitio no puede agrupar por área (fiscal, aduanera, civil, contable).
- **Comercio exterior** solo tiene la Ley Aduanera (y desactualizada: no trae el decreto DOF 23-oct-2026).
- **Civil federal** no existe (solo el Código Civil de la CDMX).
- **Contabilidad y estados financieros**: solo hay índices de NIF/NIIF/NIA; faltan las leyes que obligan a llevar contabilidad y a presentar estados financieros (Código de Comercio, LGSM, LGCG).
- **Reglas**: casi todas son de ISR, IVA y nómina; faltan reglas de aduanas, sociedades y contabilidad.
- El sitio público muestra leyes y cifras, pero **no el texto de los artículos**.

Cada fase cierra con pruebas en verde (`pytest`, `validar_oro.py`, `validar_aportacion.py`), datos abiertos regenerados y un commit firmado.

| Fase | Qué | Entregable | Estado |
|---|---|---|---|
| 1 | **Áreas y materias** | Materia `comercio_exterior`; cada ley federal del catálogo trae su materia; el sitio filtra por área | Hecha |
| 2 | **Fiscal: cerrar huecos** | LIF 2027, Ley Federal de los Derechos del Contribuyente, Ley Federal de Procedimiento Contencioso Administrativo, Ley del SAT, Reglamento de la LSS (afiliación y recaudación) | Hecha |
| 3 | **Comercio exterior y aduanas** | Ley Aduanera regenerada, Reglamento de la Ley Aduanera, Ley de Comercio Exterior y su Reglamento, LIGIE | Hecha |
| 4 | **Área civil** | Código Civil Federal, Código Nacional de Procedimientos Civiles y Familiares, Código Federal de Procedimientos Civiles, Ley Federal de Protección al Consumidor | Hecha |
| 5 | **Contabilidad y estados financieros** | Código de Comercio, LGSM, LGTOC, Ley General de Contabilidad Gubernamental; índice de presentación de estados financieros (NIF serie B) ligado a los artículos que obligan | Hecha |
| 6 | **Reglas nuevas con casos** | Reserva legal (LGSM 20), DTA (LFD 49), IVA de importación (LIVA 27) y estados financieros ante la asamblea (LGSM 172, 181, 272), interés legal civil y mercantil (CCF 2395, CCom 362) y conservación de documentos (CFF 30, CCom 38): R-200 a R-204 | Hecha |
| 7 | **Artículos en el sitio** | Cada ley con su texto artículo por artículo y búsqueda dentro del texto, cargado bajo demanda | Hecha |
| 8 | **Calidad y release** | Cotejo pendiente actualizado, backlog (M-501 a M-504), CHANGELOG y versión 0.9.0 preparada | Hecha; el tag y el release los crea quien mantiene el repositorio |

## Resultado (4-dic-2026)

| | v0.8.0 | v0.9.0 |
|---|---|---|
| Leyes, códigos y reglamentos | 27 | 44 |
| Artículos | 10,830 | 19,428 |
| Fracciones arancelarias leídas (LIGIE) | 0 | 6,126 (más ~2,000 a revisar) |
| Cifras de ley (parámetros) | 142 | 152 |
| Reglas | 134 | 139 |
| Casos al centavo | 389 | 409 |

## Segundo bloque (mismo día, después de las 8 fases)

- **16 leyes más:** Constitución, Ley de Amparo, Ley Federal de Procedimiento Administrativo, Ley Orgánica del TFJA, Código Penal Federal, Código Nacional de Procedimientos Penales, Concursos Mercantiles, Sociedades Cooperativas, Instituciones de Crédito, Protección al Usuario de Servicios Financieros, Firma Electrónica Avanzada, Datos Personales, Sistemas de Ahorro para el Retiro, ISSSTE, Trabajadores al Servicio del Estado y Presupuesto y Responsabilidad Hacendaria.
- **Extractor corregido:** la LFPCA tenía pegados a otro artículo la vía sumaria (58-1 a 58-16) y el juicio de resolución exclusiva de fondo (58-17 a 58-29).
- **5 reglas más:** R-205 medios de defensa (revocación con vencimiento, nulidad sumaria u ordinaria, amparo), R-206 horas extra con el tope gradual de la reforma de 40 horas, R-207 prima dominical, R-208 multa por omisión según el momento del pago, R-209 IEPS ad valorem 2026.
- **Total:** 60 leyes, 23,007 artículos, 168 cifras, 144 reglas, 436 casos.
- **Pendiente:** el Código Fiscal de la CDMX tiene el mismo defecto (arts. 449-1 a 449-34, e-Revocación), pero su sitio oficial no está en la red permitida de esta sesión: hay que regenerarlo con el extractor corregido.

## Tercer bloque: leyes estatales (CDMX, Estado de México, Chihuahua y Querétaro)

- **Chihuahua (12):** Código Fiscal, Ley de Hacienda, Ley de Coordinación Fiscal, Ley de Catastro, Ley de Deuda Pública, Ley de Presupuesto, Contabilidad y Gasto Público, Código Civil, Código de Procedimientos Civiles, Código Administrativo, Ley de Procedimiento Administrativo, Ley de Justicia Administrativa y Ley Orgánica del Tribunal Estatal de Justicia Administrativa. Texto del Congreso del Estado.
- **Estado de México (6):** Código Financiero, Código Civil, Código de Procedimientos Civiles, Código de Procedimientos Administrativos, Ley de Ingresos del Estado 2026 y Ley de Ingresos de los Municipios 2026.
- **Querétaro (7):** Ley de Hacienda del Estado, Código Fiscal, Ley de Hacienda de los Municipios, Código Civil, Código de Procedimientos Civiles, Ley de Procedimientos Administrativos y Ley de Ingresos 2026.
- **Ciudad de México (4):** Código Fiscal regenerado (M-505: los arts. 449-1 a 449-34 ya van cada uno en su archivo), Ley de Ingresos 2026, Ley de Procedimiento Administrativo y Ley de Justicia Administrativa.
- **Fuente:** los sitios de la Consejería Jurídica de la CDMX, de la Legislatura del Edomex y de la de Querétaro cortan la conexión desde la red de esta sesión. Edomex, Querétaro y CDMX salen del **buscador de legislación de la SCJN** (`legislacion.scjn.gob.mx`, fuente oficial), que entrega el texto vigente en Word: `scripts/bajar_scjn.js` lo baja (busca el título exacto, vigente y de esa entidad; nunca «el más parecido») y `extraer_ley.py --pdf ley.docx` lo lee. El Word se genera en cada descarga, así que la huella que cuenta es `sha256_texto`.
- **Extractor:** lee la numeración libro.artículo del Edomex («Artículo 1.5 Bis.-», «4. 189»), las notas de reforma de la SCJN que van **arriba** del artículo («(REFORMADO, G.G. …)» y su epígrafe pasan al artículo que reforman), «69 S Ter», erratas del texto oficial («Artículo. 724.», «Artículo 2009 Cuando…» sin «.-», «Quinquiés») y descarta citas («Artículo 16 Constitucional», «Artículo 7.1144 Ter;»). Regenerar CCF, LFT, CFF, LFPCA y LGTOC da la misma huella: lo anterior no cambió.
- **Reglas:** R-210 ISN de Chihuahua (3 % más 6 % adicional universitario, 3.18 % efectivo) y R-211 ISN de Querétaro (3 % sobre la nómina menos 8 UMA mensuales, Ley de Hacienda art. 72; la deducción no estaba modelada). La tabla de ISN suma QUE; Edomex y CDMX ya citan artículos que están en la biblioteca.
- **Hallazgo sin regla todavía:** el Código Financiero del Edomex (art. 57, adición G.G. 17-dic-2025) da a las personas físicas con hasta 4 trabajadores una cuota de $250 por trabajador, aplicable hasta 1.5 salarios mínimos mensuales por trabajador. No dice con claridad cómo se grava lo que excede: queda para cotejo antes de hacer regla.
- **Total:** 88 leyes (53 federales y 35 estatales), 37,563 artículos, 170 cifras, 146 reglas, 443 casos.

## Cuarto bloque: T-MEC (México – Estados Unidos)

- **Texto completo** (`fuentes/leyes/TMEC/`, `scripts/extraer_tratado.py`): la publicación consolidada de la Secretaría de Economía (2021, con el Protocolo modificatorio), 555 artículos de los 34 capítulos sin huecos de numeración, 73 anexos (entre ellos el 4-B de reglas de origen con su Apéndice automotriz, el 2-C de autos México–EE. UU., el 31-A del mecanismo laboral de respuesta rápida México–EE. UU. y las listas de medidas disconformes I a IV de México y de EE. UU.) y las cartas paralelas México–EE. UU.
- **Listas arancelarias del Anexo 2-B** en CSV: México (12,526 fracciones de la TIGIE 2018; 10 con columnas pegadas quedan apartadas) y EE. UU. (11,227 fracciones HTSUS 2017). Entre México y EE. UU. **todas** tienen categoría «0»: la mercancía originaria entra sin arancel en los dos sentidos; el «*» (Apéndice 1, lácteos, aves, azúcar) solo toca a Canadá.
- **Reglas:** R-212 valor de contenido regional (4.5), R-213 de minimis 10 % (4.12), R-214 importación desde EE. UU. con T-MEC (arancel 0 y DTA de cuota fija de la LFD 49 fr. IV, porque el art. 2.16.3 prohíbe cobrar DTA sobre el valor de mercancía originaria), R-215 plazos de certificación, solicitud posterior y registros (5.3, 5.11, 5.8) y R-216 envíos de mensajería (7.8).
- **Hallazgo:** R-200 tenía un caso llamado «con T-MEC» que cobraba 8 al millar: con mercancía originaria la diferencia en 1 M de pesos es 8,000 contra 461.61. Se renombró el caso (su cálculo es correcto para arancel 0 sin trato preferencial).
- **No cubierto todavía:** la ley interna de EE. UU. (Código de los EE. UU. título 19, HTSUS vigente, reglamentos de CBP); sus sitios oficiales no son `.gob.mx` ni están en la red de esta sesión. EE. UU. suspendió su de minimis de 800 USD en 2025: queda por confirmar en su fuente oficial. Tampoco está cargado el resultado de la revisión conjunta del art. 34.7 (julio de 2026), ni las Reglamentaciones Uniformes ni las Reglas del T-MEC (DOF 30-jun-2020).
- **Total:** 89 leyes y tratados, 38,118 artículos, 176 cifras, 151 reglas, 461 casos.

## Lo que sigue (después de estas 8 fases)

- **Cotejo humano contra el DOF** de las leyes nuevas: ninguna trae firma; sus artículos son orientación.
- **T-MEC, siguiente paso:** las Reglas del T-MEC (DOF 30-jun-2020) y las Reglamentaciones Uniformes; correlacionar las listas del Anexo 2-B (TIGIE 2018) con la LIGIE 2022 y sus NICO; y, si se agregan dominios oficiales de EE. UU. (uscode.house.gov, hts.usitc.gov, cbp.gov, federalregister.gov), su ley interna.
- **Leyes aduaneras de otros países** (China, Unión Europea): fuera del alcance por ahora; EE. UU. va primero (ver T-MEC).
- **Estados**: leyes de hacienda e ISN de los 28 estados restantes con `/inteligencia-fiscal` (el buscador de la SCJN los tiene todos); en el Edomex y Querétaro faltan sus leyes de hacienda municipal por municipio y sus códigos penales.
- **NIF**: su texto es del CINIF con derechos reservados; aquí solo va el índice y un resumen propio.
