

create table fx_rate (
  DATE DATE NOT NULL,
  pair varchar(10) NOT NULL,
  kind varchar(10) NOT NULL,
  rate decimal(10, 8),
  PRIMARY KEY (DATE, pair),
  FOREIGN KEY (pair) REFERENCES pair(pair)
);

create table pair(
  pair varchar(10) PRIMARY KEY,
  description text NOT NULL
);

insert into pair (pair, description) values 
('USD_ARS', 'Dólar Oficial medido en pesos argentinos'),
('USDM_ARS', 'Dólar MEP medido en pesos argentinos'),
('USDB_ARS', 'Dólar Blue medido en pesos argentinos'),
('USDC_ARS', 'Dólar Cripto medido en pesos argentinos'),
('UVA_ARS', 'UVA medida en pesos argentinos'),
('UVA_USD', 'UVA medida en dólares estadounidenses'),
('UVA_USDM', 'UVA medida en dólares mep'),
('UVA_USDB', 'UVA medida en dólares blue'),
('UVA_USDC', 'UVA medida en dólares cripto');

create table emae (
  periodo DATE PRIMARY KEY,

  indice DECIMAL(12,4),
  indice_desestacionalizado DECIMAL(12,4),
  indice_tendencia_ciclo DECIMAL(12,4),

  agricultura_ganaderia_caza_silvicultura DECIMAL(12,4),
  pesca DECIMAL(12,4),
  explotacion_minas_canteras DECIMAL(12,4),
  industria_manufacturera DECIMAL(12,4),
  electricidad_gas_agua DECIMAL(12,4),
  construccion DECIMAL(12,4),
  comercio_mayorista_minorista_reparaciones DECIMAL(12,4),
  hoteles_restaurantes DECIMAL(12,4),
  transporte_comunicaciones DECIMAL(12,4),
  intermediacion_financiera DECIMAL(12,4),
  actividades_inmobiliarias_empresariales_alquiler DECIMAL(12,4),
  administracion_publica_defensa_seguridad_social DECIMAL(12,4),
  ensenanza DECIMAL(12,4),
  servicios_sociales_salud DECIMAL(12,4),
  otras_actividades_servicios_comunitarios DECIMAL(12,4),
  impuestos_netos_subsidios DECIMAL(12,4)
)

create table trade_argentina (
  period DATE PRIMARY KEY,
  exportaciones_usd DECIMAL(12,4),
  importaciones_usd DECIMAL(12,4),
  balanza_comercial_usd DECIMAL(12,4),
  exportaciones_pp_valor DECIMAL(12,4),
  exportaciones_moa_valor DECIMAL(12,4),
  exportaciones_moi_valor DECIMAL(12,4),
  exportaciones_cye_valor DECIMAL(12,4),
  importaciones_bienes_capital_valor DECIMAL(12,4),
  importaciones_bienes_intermedios_valor DECIMAL(12,4),
  importaciones_combustibles_lubricantes_valor DECIMAL(12,4),
  importaciones_piezas_accesorios_capital_valor DECIMAL(12,4),
  importaciones_bienes_consumo_valor DECIMAL(12,4),
  importaciones_vehiculos_pasajeros_valor DECIMAL(12,4),
  importaciones_resto_valor DECIMAL(12,4)
);



CREATE TABLE fiscal_argentina (
  period DATE PRIMARY KEY,

  -- Capital expenditure
  gasto_capital_agua_nacion DECIMAL(20,2),
  gasto_capital_agua_transferencias_provincias DECIMAL(20,2),
  gasto_capital_educacion_nacion DECIMAL(20,2),
  gasto_capital_educacion_transferencias_provincias DECIMAL(20,2),
  gasto_capital_energia_nacion DECIMAL(20,2),
  gasto_capital_energia_transferencias_provincias DECIMAL(20,2),
  gasto_capital_fondo_federal_solidario DECIMAL(20,2),
  gasto_capital_otros_nacion DECIMAL(20,2),
  gasto_capital_otros_transferencias_provincias DECIMAL(20,2),
  gasto_capital_transporte_nacion DECIMAL(20,2),
  gasto_capital_transporte_transferencias_provincias DECIMAL(20,2),
  gasto_capital_vivienda_nacion DECIMAL(20,2),
  gasto_capital_vivienda_transferencias_provincias DECIMAL(20,2),

  -- Primary current expenditure
  gasto_funcionamiento_otros DECIMAL(20,2),
  gasto_salarios DECIMAL(20,2),

  gasto_otros_corrientes_deficit_empresas_publicas DECIMAL(20,2),
  gasto_otros_corrientes_resto DECIMAL(20,2),
  gasto_transferencias_universidades DECIMAL(20,2),

  -- Social benefits
  gasto_asignaciones DECIMAL(20,2),
  gasto_jubilaciones_pensiones_contributivas DECIMAL(20,2),
  gasto_otros_programas_sociales DECIMAL(20,2),
  gasto_pensiones_no_contributivas DECIMAL(20,2),
  gasto_prestaciones_inssjp DECIMAL(20,2),

  -- Economic subsidies
  gasto_subsidios_energia DECIMAL(20,2),
  gasto_subsidios_otras_funciones DECIMAL(20,2),
  gasto_subsidios_transporte DECIMAL(20,2),

  -- Current transfers to provinces
  gasto_transferencias_provincias_desarrollo_social DECIMAL(20,2),
  gasto_transferencias_provincias_educacion DECIMAL(20,2),
  gasto_transferencias_provincias_otras DECIMAL(20,2),
  gasto_transferencias_provincias_salud DECIMAL(20,2),
  gasto_transferencias_provincias_seguridad_social DECIMAL(20,2),

  -- Revenues


  ADD COLUMN aif_ingresos_totales DECIMAL(20,2),
  ADD COLUMN aif_ingresos_corrientes DECIMAL(20,2),
  ADD COLUMN aif_ingresos_impositivos DECIMAL(20,2),
  ADD COLUMN aif_aportes_contribuciones_seguridad_social DECIMAL(20,2),
  ADD COLUMN aif_ingresos_no_impositivos DECIMAL(20,2),
  ADD COLUMN aif_ventas_bienes_servicios DECIMAL(20,2),
  ADD COLUMN aif_ingresos_operacion DECIMAL(20,2),
  ADD COLUMN aif_rentas_propiedad_netas DECIMAL(20,2),
  ADD COLUMN aif_transferencias_corrientes_ingresos DECIMAL(20,2),
  ADD COLUMN aif_otros_ingresos DECIMAL(20,2),
  ADD COLUMN aif_superavit_operativo_empresas_publicas DECIMAL(20,2),
  ADD COLUMN aif_recursos_capital DECIMAL(20,2),


  ingresos_capital DECIMAL(20,2),

  ingresos_aportes_seguridad_social DECIMAL(20,2),
  ingresos_bienes_personales DECIMAL(20,2),
  ingresos_combustibles DECIMAL(20,2),
  ingresos_derechos_exportacion DECIMAL(20,2),
  ingresos_derechos_importacion DECIMAL(20,2),
  ingresos_debitos_creditos DECIMAL(20,2),
  ingresos_ganancias DECIMAL(20,2),
  ingresos_iva_neto_reintegros DECIMAL(20,2),
  ingresos_impuestos_internos DECIMAL(20,2),
  ingresos_resto_tributarios DECIMAL(20,2),

  ingresos_no_tributarios DECIMAL(20,2),
  ingresos_resto_corrientes DECIMAL(20,2),
  ingresos_transferencias_corrientes DECIMAL(20,2),

  -- Property income
  ingresos_fgs DECIMAL(20,2),
  ingresos_resto_rentas_propiedad DECIMAL(20,2),

  -- Fiscal results
  intereses_netos DECIMAL(20,2),
  programa_inversiones_prioritarias DECIMAL(20,2),
  resultado_financiero DECIMAL(20,2),
  resultado_primario DECIMAL(20,2),
  resultado_primario_pip DECIMAL(20,2)
);


CREATE TABLE consumer_confidence_argentina (
  period DATE PRIMARY KEY,

  icc_nacional DECIMAL(12,4),

  icc_capital DECIMAL(12,4),
  icc_gba DECIMAL(12,4),
  icc_interior DECIMAL(12,4),

  icc_situacion_personal DECIMAL(12,4),
  icc_situacion_macro DECIMAL(12,4),
  icc_bienes_durables_inmuebles DECIMAL(12,4)
);


CREATE TABLE IF NOT EXISTS financial_sector_argentina (
  periodo DATE PRIMARY KEY,
  reservas_internacionales_millones_usd DECIMAL(20,4),
  activos_reserva_millones_usd DECIMAL(20,4),
  compras_divisas_millones_usd DECIMAL(20,4),
  repo_externo_millones_usd DECIMAL(20,4),
  asignaciones_deg_2009_millones_usd DECIMAL(20,4),
  m2_millones_ars DECIMAL(20,4),
  base_monetaria_millones_ars DECIMAL(20,4),
  cuentas_corrientes_entidades_bcra_millones_ars DECIMAL(20,4),
  pases_pasivos_bcra_millones_ars DECIMAL(20,4),
  leliq_notalq_millones_ars DECIMAL(20,4),
  tenencias_lefi_entidades_millones_ars DECIMAL(20,4),
  creditos_sector_privado_millones_ars DECIMAL(20,4),
  creditos_sector_privado_millones_usd DECIMAL(20,4),
  depositos_sector_privado_millones_usd DECIMAL(20,4),
  badlar_bancos_privados_tna DECIMAL(12,6),
  tamar_bancos_privados_tna DECIMAL(12,6),
  reservas_netas_liquidez_millones_usd DECIMAL(20,4),
  drenajes_netos_corto_plazo_millones_usd DECIMAL(20,4),
  morosidad_sector_privado_porcentaje DECIMAL(12,6),
  morosidad_empresas_porcentaje DECIMAL(12,6),
  morosidad_familias_porcentaje DECIMAL(12,6)
);

CREATE TABLE IF NOT EXISTS bcra_balance_argentina (
  periodo DATE PRIMARY KEY,
  activos_externos_netos_millones_ars DECIMAL(20,4),
  oro_divisas_netos_millones_ars DECIMAL(20,4),
  aportes_organismos_internacionales_millones_ars DECIMAL(20,4),
  obligaciones_organismos_internacionales_millones_ars DECIMAL(20,4),
  activos_sector_oficial_millones_ars DECIMAL(20,4),
  activos_gobierno_nacional_millones_ars DECIMAL(20,4),
  adelantos_transitorios_millones_ars DECIMAL(20,4),
  titulos_publicos_millones_ars DECIMAL(20,4),
  creditos_entidades_financieras_millones_ars DECIMAL(20,4),
  fuentes_absorcion_millones_ars DECIMAL(20,4),
  depositos_totales_bcra_millones_ars DECIMAL(20,4),
  depositos_oficiales_bcra_millones_ars DECIMAL(20,4),
  depositos_gobierno_nacional_millones_ars DECIMAL(20,4),
  depositos_oficiales_moneda_extranjera_millones_ars DECIMAL(20,4),
  otras_obligaciones_millones_ars DECIMAL(20,4),
  depositos_entidades_moneda_extranjera_millones_ars DECIMAL(20,4),
  titulos_emitidos_bcra_millones_ars DECIMAL(20,4),
  cuentas_varias_netas_millones_ars DECIMAL(20,4),
  base_monetaria_millones_ars DECIMAL(20,4)
);


CREATE TABLE IF NOT EXISTS salarios_argentina (
  periodo DATE PRIMARY KEY,
  indice_privado_registrado DECIMAL(20,6),
  indice_publico DECIMAL(20,6),
  indice_total_registrado DECIMAL(20,6),
  indice_privado_no_registrado DECIMAL(20,6),
  indice_total DECIMAL(20,6)
);


CREATE TABLE IF NOT EXISTS pobreza_argentina (
  periodo DATE PRIMARY KEY,
  pobreza_hogares_pct DECIMAL(12,6),
  pobreza_personas_pct DECIMAL(12,6),
  indigencia_hogares_pct DECIMAL(12,6),
  indigencia_personas_pct DECIMAL(12,6),
  brecha_pobreza_pct DECIMAL(12,6),
  brecha_indigencia_pct DECIMAL(12,6),
  cbt_promedio_hogar_pobre_ars DECIMAL(20,2),
  ingreso_promedio_hogar_pobre_ars DECIMAL(20,2),
  cba_promedio_hogar_indigente_ars DECIMAL(20,2),
  ingreso_promedio_hogar_indigente_ars DECIMAL(20,2)
);

CREATE TABLE IF NOT EXISTS pobreza_regional_argentina (
  periodo DATE NOT NULL,
  region VARCHAR(40) NOT NULL,
  pobreza_hogares_pct DECIMAL(12,6),
  pobreza_personas_pct DECIMAL(12,6),
  indigencia_hogares_pct DECIMAL(12,6),
  indigencia_personas_pct DECIMAL(12,6),
  PRIMARY KEY (periodo, region)
);

CREATE TABLE IF NOT EXISTS canastas_basicas_argentina (
  periodo DATE PRIMARY KEY,
  cba_adulto_equivalente_ars DECIMAL(20,2),
  inversa_coeficiente_engel DECIMAL(12,6),
  cbt_adulto_equivalente_ars DECIMAL(20,2),
  cba_hogar_1_ars DECIMAL(20,2),
  cba_hogar_2_ars DECIMAL(20,2),
  cba_hogar_3_ars DECIMAL(20,2),
  cbt_hogar_1_ars DECIMAL(20,2),
  cbt_hogar_2_ars DECIMAL(20,2),
  cbt_hogar_3_ars DECIMAL(20,2)
);
