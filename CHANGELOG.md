# Changelog

Generado por `scripts/release.py --changelog` al preparar cada versión. Cada entrada sale de la comparación contra la versión anterior.

## [v0.11.0] - 2026-12-29

Pruebas: 502 pasan · 0 fallan · 0 pendientes   (* = pasa contra un esperado aún no confirmado).

### Estados cambiados

- RESICO_PF_TABLA_ANUAL desde 2027-01-01: por_confirmar -> vigente

### Vigencias cambiadas

- SM_GENERAL_DIARIO desde 2026-01-01: hasta None -> 2026-12-31
- SM_ZLFN_DIARIO desde 2026-01-01: hasta None -> 2026-12-31
- SUBSIDIO_EMPLEO_LIMITE_INGRESO desde 2026-01-01: hasta None -> 2026-12-31
- SUBSIDIO_EMPLEO_PCT_UMA desde 2026-02-01: hasta None -> 2026-12-31

### Tramos nuevos

- FRONTERA_ISR_DIVISOR desde 2027-01-01 (vigente)
- FRONTERA_ISR_PROPORCION_MIN desde 2027-01-01 (vigente)
- IVA_TASA_FRONTERA_NORTE desde 2027-01-01 (vigente)
- IVA_TASA_FRONTERA_SUR desde 2027-01-01 (vigente)
- SM_GENERAL_DIARIO desde 2027-01-01 (vigente)
- SM_ZLFN_DIARIO desde 2027-01-01 (vigente)
- SUBSIDIO_EMPLEO_LIMITE_INGRESO desde 2027-01-01 (vigente)
- SUBSIDIO_EMPLEO_PCT_UMA desde 2027-01-01 (vigente)
- SUBSIDIO_EMPLEO_PCT_UMA desde 2027-02-01 (vigente)

### Reglas nuevas

- R-218

### Valores 2027 cotejados contra el DOF (29-dic-2026)

| Parámetro | 2026 | 2027 | Fuente |
|---|---|---|---|
| SM_GENERAL_DIARIO | 315.04 | 348.12 | CONASAMI, DOF 21-dic-2026 (nota 5808309) |
| SM_ZLFN_DIARIO | 440.87 | 462.91 | CONASAMI, DOF 21-dic-2026 (nota 5808309) |
| SUBSIDIO_EMPLEO_PCT_UMA | 15.02 (ene: 15.59) | 17.13 (ene: 17.82 sobre la UMA 2026) | Decreto DOF 28-dic-2026 (nota 5809124) |
| SUBSIDIO_EMPLEO_LIMITE_INGRESO | 11,492.66 | 12,699.39 | Decreto DOF 28-dic-2026 (nota 5809124) |
| IVA_TASA_FRONTERA_NORTE / SUR | 8 | 8 (prórroga al 31-dic-2027) | Decreto DOF 28-dic-2026 (nota 5809123) |
| FRONTERA_ISR_DIVISOR / PROPORCION_MIN | 3 / 90 | 3 / 90 (prórroga al 31-dic-2027) | Decreto DOF 28-dic-2026 (nota 5809123) |
| RESICO_PF_TABLA_ANUAL | tope 3.5 M | último renglón 5 M (pasa a vigente) | Reforma LISR, DOF 13-nov-2026 (nota 5803758) |

Los tramos 2027 de la LIF 2027 y la reforma a la LISR (DOF 13-nov-2026) que ya estaban en `main` se cotejaron contra el texto: coinciden.

### Casos que cambian de fecha

R-15, R-103 y R-175 probaban «sin prórroga en 2027». El decreto del 28-dic-2026 los volvió falsos: ahora prueban 2028 (cuando vence la prórroga) y se agregaron casos de 2027 y del 31-dic-2027.

### Pendiente (sin publicación oficial)

- Anexo 8 de la RMF 2027 (todas las ISR_TARIFA_*): la RMF 2027 no se ha publicado. Las tarifas de 2026 salen como estimación (arrastrado) o SinValor desde el 1-ene-2027.
- UMA 2027: el INEGI la publica en enero; la de 2026 rige hasta el 31-ene-2027.

## [v0.10.0] - 2026-12-07

Pruebas: 480 pasan · 0 fallan · 0 pendientes   (* = pasa contra un esperado aún no confirmado).

### Parámetros nuevos

- PLATAFORMAS_IVA_COBRO_DIRECTO_TASA
- PLATAFORMAS_IVA_PD_TOPE_ANUAL

### Reglas nuevas

- R-217: IVA definitivo de la persona física en plataformas (LIVA 18-L y 18-M; RMF 2026 12.3.3, 12.3.8, 12.3.10, 12.3.12, 12.3.14 y 12.3.15), calculadora `iva_plataformas_pf_mensual`, 16 casos. Para la Previa del régimen 625 de Timbra.

### Reglas que cambian

- R-187 (`obligaciones_625_pf`): nueva salida `declaracion_iva` (ninguna, plataformas_pago_definitivo, plataformas, iva o iva_rf) y entradas opcionales cobros_directos, frontera y otra_actividad_gravada. Los 4 casos de antes conservan sus salidas y suman `declaracion_iva`; 3 casos nuevos.

### Pendiente

- Cotejar con el DOF LIVA 18-J a 18-M y las reglas 12.3.x de la RMF 2026; los dos parámetros nuevos quedan por_confirmar y sin firma.

## [v0.9.0] - 2026-12-04

Pruebas: 436 pasan · 0 fallan · 0 pendientes   (* = pasa contra un esperado aún no confirmado).

### Parámetros nuevos

- CCF_INTERES_LEGAL_PCT
- CCOM_CONSERVACION_ANIOS
- CCOM_INTERES_MORATORIO_LEGAL_PCT
- CFF_CONSERVACION_ANIOS
- DTA_CUOTA_MINIMA
- DTA_TASA_ACTIVO_FIJO_IMMEX_MILLAR
- DTA_TASA_GENERAL_MILLAR
- LGSM_ASAMBLEA_ANUAL_MESES
- LGSM_RESERVA_LEGAL_PCT
- LGSM_RESERVA_LEGAL_TOPE_PCT_CAPITAL
- CFF_REVOCACION_PLAZO_DIAS, LFPCA_DEMANDA_PLAZO_DIAS, LFPCA_SUMARIA_VECES_UMA_ANUAL, LAMP_PLAZO_DIAS
- LFT_HORAS_EXTRA_DOBLES_SEMANA, LFT_HORAS_EXTRA_TRIPLES_MAX_SEMANA, LISR_EXENTO_TIEMPO_EXTRA_PCT, LISR_EXENTO_TIEMPO_EXTRA_VECES_UMA, LFT_PRIMA_DOMINICAL_PCT, EXENTO_PRIMA_DOMINICAL_VECES_UMA
- CFF_MULTA_OMISION_MIN_PCT, CFF_MULTA_OMISION_MAX_PCT, CFF_MULTA_REDUCCION_45_DIAS_PCT, LFDC_MULTA_AUTOCORRECCION_PCT, LFDC_MULTA_DESPUES_ACTA_PCT
- IEPS_TASAS_AD_VALOREM
- TMEC_DE_MINIMIS_PCT, TMEC_CONSERVACION_REGISTROS_ANIOS, TMEC_SOLICITUD_POSTERIOR_ANIOS, TMEC_CERTIFICACION_VIGENCIA_ANIOS, TMEC_CERTIFICACION_PERIODO_MAX_MESES, TMEC_ENTREGA_RAPIDA_TABLA, DTA_CUOTA_FIJA_TRATADO
- ISN_ADICIONAL_TABLA, ISN_DEDUCCION_BASE_TABLA; ISN_TASA_TABLA suma QUE y CHH pasa de 4 a 3 (Ley de Hacienda art. 75)

### Reglas nuevas

- R-200
- R-201
- R-202
- R-203
- R-204
- R-205 (medios de defensa), R-206 (horas extra), R-207 (prima dominical), R-208 (multa por omisión), R-209 (IEPS ad valorem)
- R-210 (ISN de Chihuahua con el adicional universitario), R-211 (ISN de Querétaro con deducción de 8 UMA mensuales)
- R-212 a R-216 (T-MEC: contenido regional, de minimis, importación desde EE. UU. con DTA de cuota fija, plazos de certificación y registros, envíos de mensajería)

### Biblioteca (plan de 8 fases, docs/PLAN_8_FASES.md)

- Cada ley federal trae su materia; materia nueva `comercio_exterior`.
- Fiscal: LIF2027, LFDC, LFPCA, LSAT, RLSS-ACERF.
- Comercio exterior: LA regenerada con la reforma DOF 23-10-2026, RLA, LCE, RLCE y LIGIE (tarifa por capítulo y `tarifa.csv`).
- Civil: CCF, CNPCF, CFPC, LFPC.
- Mercantil y contable: CCOM, LGSM, LGTOC, LGCG; las NIF de presentación apuntan (`obliga`) a los artículos que obligan.
- Segundo bloque: CPEUM, Ley de Amparo, LFPA, LOTFJA, CPF, CNPP, LCM, LGSC, LIC, LPDUSF, LFEA, LFPDPPP, LSAR, LISSSTE, LFTSE, LFPRH.
- El extractor ya lee «58-1.» y «69 C Bis.-»: la LFPCA recupera la vía sumaria y el juicio de resolución exclusiva de fondo.
- De 27 a 60 leyes y de 10,830 a 23,007 artículos, todos sin cotejar con el DOF.
- Sitio: texto de cada artículo con búsqueda dentro de la ley y filtro por área.
- Leyes estatales: Chihuahua (12, del Congreso), Estado de México (6), Querétaro (7) y CDMX (4, con el Código Fiscal regenerado: M-505), estas del buscador de legislación de la SCJN (`scripts/bajar_scjn.js`). En total 88 leyes y 37,563 artículos.
- T-MEC completo (`scripts/extraer_tratado.py`): 555 artículos, 73 anexos, cartas paralelas y las listas arancelarias de México y EE. UU. del Anexo 2-B en CSV.
- El extractor lee Word (`--pdf ley.docx`), la numeración libro.artículo del Edomex y las notas de reforma de la SCJN, y acepta `--ultima-reforma` cuando el texto no la trae.

## [v0.8.0] - 2026-11-24

Pruebas: 389 pasan · 0 fallan · 0 pendientes   (* = pasa contra un esperado aún no confirmado).

### Parámetros nuevos

- CFF_113BIS_PENA
- CFF_69B_PLAZOS_DIAS
- CFF_DEFRAUDACION_AJUSTES_PCT
- CFF_DEFRAUDACION_PENAS
- CFF_DEFRAUDACION_TOPES

### Reglas nuevas

- R-195
- R-196
- R-197
- R-198
- R-199


## [v0.7.0] - 2026-11-21

Pruebas: 358 pasan · 0 fallan · 0 pendientes   (* = pasa contra un esperado aún no confirmado).

### Valores cambiados (firmas que se caen)

- CONTA_CONCEPTO_AGRUPADOR desde 2026-01-01
- LFT_VACACIONES_TABLA desde 2023-01-01

### Vigencias cambiadas

- CONTA_CODIGO_AGRUPADOR desde 2015-01-01: hasta None -> 2025-12-31
- LFT_VACACIONES_TABLA desde 2023-01-01: hasta None -> None

### Tramos nuevos

- CONTA_CODIGO_AGRUPADOR desde 2026-01-01 (vigente)

### Parámetros nuevos

- DIVIDENDOS_FACTOR_PIRAMIDACION
- DIVIDENDOS_RETENCION_ADICIONAL_PCT
- DONATARIA_PERDIDA_AUTORIZACION_PCT
- OBLIGACIONES_625_PF
- RESICO_PF_TABLA_ANUAL

### Reglas nuevas

- R-180
- R-181
- R-182
- R-183
- R-184
- R-185
- R-186
- R-187
- R-188
- R-189
- R-190
- R-191
- R-192
- R-193
- R-194



## [v0.6.0] - 2026-11-14

Pruebas: 261 pasan · 0 fallan · 0 pendientes   (* = pasa contra un esperado aún no confirmado).

Pedido 03 de Timbra, bloques 1 a 6. Cae UNA firma de valor (DEPRECIACION_TASAS_ART34, completada sin mover ninguna tasa) y cambian vigencias porque el paquete 2027 ya salió en el DOF.

- **Inversiones RESICO PM (R-172):** porcientos del LISR 209 con tope de 3 M, meses completos de uso, terreno fuera. Tramo 2027 con la reforma (construcciones 26 %, cómputo 100 %...).
- **Depreciación completa (R-121, R-173):** arts. 33, 34 (15 fracciones) y 35 (por actividad); topes de auto eléctrico (250,000) y avión (8,600,000); tasas contables de referencia por tipo de activo de Timbra (CRITERIO, por_confirmar).
- **IVA acreditable por destino (R-174) y R-17:** gravado 100 %, exento 0 %, indistinto por proporción; caso de consultorio.
- **Frontera (R-103, R-175):** RESICO PF sin crédito de ISR (RMF 11.9.23, cotejada contra el DOF); IVA 8 % norte y sur hasta el 31-dic-2026 y 16 % con aviso después. Sin prórroga publicada al 14-nov-2026.
- **Días inhábiles (R-176 a R-178):** festivos del CFF 12, serie `dias_inhabiles` del SAT (RMF 2.1.6 y modificaciones 1a. y 4a.), vencimiento recorrido con la regla del viernes en banco y plazos en días hábiles. El paquete trae ahora dos series.
- **Paquete 2027 publicado en el DOF el 13-nov-2026:** LIF 2027 (recargos 1.38/1.42/1.63/1.97, retención por intereses 0.68 %, IVA opcional 7 % para RESICO PF y PM) y reforma a la LISR (tope RESICO PF 5 M, RESICO PM 50 M, intereses netos 20 %, art. 209 duplicado). Sus tramos pasan de pendiente_dof a vigentes desde el 1-ene-2027. Nuevo: deducción inmediata Plan México 2027-2030 (R-179), que también alcanza a la RESICO PM.
- **Pendiente para la siguiente versión:** UMA 2027 (INEGI, enero), salario mínimo 2027 (CONASAMI, diciembre), Anexo 8 y RMF 2027, ISN que cambie, prórroga de frontera, y cargar a la biblioteca las 4 modificaciones de la RMF 2026 y la LIF 2027.

### Valores cambiados (firmas que se caen)

- DEPRECIACION_TASAS_ART34 desde 2014-01-01

### Estados cambiados

- INTERESES_NETOS_LIMITE_PCT desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente
- ISR_RET_INTERESES desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente
- IVA_RESICO_PF_OPCION_TASA desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente
- RECARGOS_PARCIALIDADES_12M desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente
- RECARGOS_PARCIALIDADES_24M desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente
- RECARGOS_PARCIALIDADES_MAS24M desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente
- RECARGOS_PRORROGA_MENSUAL desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente
- RESICO_PF_TOPE_ANUAL desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente
- RESICO_PM_TOPE_ANUAL desde 2027-01-01: aprobado_congreso_pendiente_dof -> vigente

### Vigencias cambiadas

- INTERESES_NETOS_LIMITE_PCT desde 2020-01-01: hasta None -> 2026-12-31
- INTERESES_NETOS_LIMITE_PCT desde 2027-01-01: hasta None -> None
- IVA_RESICO_PF_OPCION_TASA desde 2027-01-01: hasta None -> 2027-12-31
- RESICO_PF_TABLA desde 2022-01-01: hasta None -> 2026-12-31
- RESICO_PF_TOPE_ANUAL desde 2022-01-01: hasta None -> 2026-12-31
- RESICO_PF_TOPE_ANUAL desde 2027-01-01: hasta None -> None
- RESICO_PM_TOPE_ANUAL desde 2022-01-01: hasta None -> 2026-12-31
- RESICO_PM_TOPE_ANUAL desde 2027-01-01: hasta None -> None

### Tramos nuevos

- ISR_RET_INTERESES desde 2026-01-01 (vigente)
- RESICO_PF_TABLA desde 2027-01-01 (vigente)

### Parámetros nuevos

- AUTO_TOPE_DEDUCCION_ELECTRICO
- AVION_TOPE_DEDUCCION
- CFF_DIAS_INHABILES
- DEDUCCION_INMEDIATA_PLAN_MEXICO
- DEPRECIACION_CONTABLE_REFERENCIA
- DEPRECIACION_TASAS_ART33
- DEPRECIACION_TASAS_ART35
- IVA_TASA_FRONTERA_SUR
- RESICO_PM_INVERSIONES
- RESICO_PM_INVERSIONES_TOPE

### Reglas nuevas

- R-172
- R-173
- R-174
- R-175
- R-176
- R-177
- R-178
- R-179




## [v0.5.0] - 2026-11-13

Pruebas: 193 pasan · 0 fallan · 0 pendientes   (* = pasa contra un esperado aún no confirmado).

Para Timbra: toma lo que estaba en main sin publicar desde la v0.4.2 (pedido 02: factura global, servicios médicos, retención RESICO y comisión de la terminal; código agrupador). Ningún valor que ya existía cambia: no cae ninguna firma.

- **Contabilidad:** código agrupador del SAT completo y mapa de conceptos de las pólizas (R-163 y R-164).
- **Pedido 02 de Timbra (R-165 a R-171):** periodicidad de la factura global por régimen, comprobante mínimo, cancelación de la global en RESICO, IVA exento de servicios médicos (prestadores y profesiones), retención de ISR a RESICO y comisión de la terminal en el cobro.
- **INPC oct-2026 = 147.026** (DOF 10-nov-2026, nota 5803352), cruzado con Banxico SIE SP1: la serie cubre oct-2021 a oct-2026. El caso de R-162 que usaba «el último publicado (sep-2026)» pasa a pago en dic-2026 y se agrega el de pago en nov-2026, que ya usa octubre.
- **NIF cotejadas contra el CINIF (13-nov-2026):** la NIF A-1, *Marco Conceptual*, sustituyó desde 2023 a las A-1 a A-8 anteriores (pasan a `derogadas`); la A-2 vigente desde 2026 es *Incertidumbres sobre negocio en marcha*. 18 de 47 quedan cotejadas con su documento del CINIF; las demás siguen `cotejado: false` porque el listado completo es de pago. La B-1 y la B-3 tienen versión nueva en el libro 2026, con fecha de vigencia por confirmar. R-152 citaba la A-2 para la devengación: ahora cita la A-1 (cambia `citas`, no valores).
- **Citas estructuradas, `que_dice` y `correcto_si`** en 25 reglas más; leyes de la CDMX en la biblioteca; datos abiertos regenerables y capa de búsqueda.

### Parámetros nuevos

- CONTA_CODIGO_AGRUPADOR
- CONTA_CONCEPTO_AGRUPADOR
- GLOBAL_COMPROBANTE_MINIMO
- GLOBAL_PERIODICIDAD_POR_REGIMEN
- IVA_EXENTO_PRESTADORES_MEDICOS
- IVA_EXENTO_PROFESIONES_MEDICAS
- RESICO_GLOBAL_CANCELACION_MES

### Reglas nuevas

- R-163
- R-164
- R-165
- R-166
- R-167
- R-168
- R-169
- R-170
- R-171





## [v0.4.2] - 2026-11-07

Pruebas: 149 pasan · 0 fallan · 0 pendientes   (* = pasa contra un esperado aún no confirmado).

Sin cambios de valores: no cae ninguna firma. Se agregan reglas, calculadoras, parámetros por confirmar y los campos de fundamento que lee el círculo de las apps.

- **Contabilidad:** pólizas tipo con casos al centavo (R-150 a R-157): CFDI emitido, cobro (banco, caja y divisa), CFDI recibido, pago, nota de crédito, nómina con provisión, entero de retenciones y acreditamiento del IVA retenido en la declaración siguiente (LIVA 5 fr. IV). Las NIF como referencia en `fuentes/nif/`.
- **Fiscal:** plataformas digitales (R-160) separando personas físicas (LISR 113-A) y morales (LIF 2026 art. 25 fr. VI), con pago definitivo y sin RFC; anual de personas morales (R-161); actualización con INPC real y recargos (R-162) con `serie(id, fecha)` y la serie INPC del DOF.
- **Fundamento:** `citas`, `que_dice` y `correcto_si` en las reglas nuevas y en R-20, R-22, R-110, R-111, R-113, R-114, R-118, R-120 y R-131.
- **Parámetros nuevos, por confirmar contra el DOF:** `PLATAFORMAS_ISR_PF_TABLA`, `PLATAFORMAS_ISR_PM_TABLA` y `PLATAFORMAS_PD_TOPE_ANUAL`. Se corrige además un dato que ya estaba en la base: el 2.5 % de plataformas es de personas morales; a las personas físicas la LISR les retiene 1 %.
- **Paquete:** el paquete plano del release ahora trae `series/*.yaml` además de los 4 archivos (en el release, la serie se publica como `series_<id>.yaml`), con sus huellas en `SHA256SUMS` y en `integracion_vX.json`, y el CI prueba el paquete SOLO, sin el repositorio.
- **Motor:** `integracion_vX.json` en cada release, `exportar` corregido para la tabla acumulada del art. 106 y consola de Windows en UTF-8.

### Estados cambiados

- BANXICO_SERIE_TC_CFF20 desde 1990-01-01: por_confirmar -> vigente
- TIPO_CAMBIO_REGLA desde 1990-01-01: por_confirmar -> vigente

### Parámetros nuevos

- DIAS_POR_MES_SM
- PLATAFORMAS_ISR_PF_TABLA
- PLATAFORMAS_ISR_PM_TABLA
- PLATAFORMAS_PD_TOPE_ANUAL

### Reglas nuevas

- R-150
- R-151
- R-152
- R-153
- R-154
- R-155
- R-156
- R-157
- R-160
- R-161
- R-162

### Reglas que cambiaron de estado

- R-138: CORREGIR -> OK
- R-52: CORREGIR -> OK






## [v0.4.1] - 2026-11-05

Base inicial publicada en este repositorio (90 casos).

- Cotejo contra el PDF oficial del Anexo 8 RMF 2026: tarifas diaria, semanal, decenal, quincenal, mensual y anual 2026 iguales.
- Cargadas las tarifas acumuladas del art. 106 (febrero a noviembre), la trimestral de arrendamiento, la RIF bimestral y la anual 2025.
- Nueva regla R-140: las tarifas de 7, 10 y 15 días son la diaria × días.
