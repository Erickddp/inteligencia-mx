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

## Lo que sigue (después de estas 8 fases)

- **Cotejo humano contra el DOF** de las leyes nuevas: ninguna trae firma; sus artículos son orientación.
- **Tratados de comercio** (T-MEC y reglas de origen): el texto oficial está en el DOF, no en Diputados; requiere un extractor por anexos.
- **Leyes aduaneras de otros países** (por ejemplo, para importar desde EE. UU. o China): fuera del alcance de una base mexicana; se puede abrir un índice de referencia con enlaces oficiales.
- **Estados**: leyes de hacienda e ISN de los 31 estados restantes con `/inteligencia-fiscal`.
- **NIF**: su texto es del CINIF con derechos reservados; aquí solo va el índice y un resumen propio.
