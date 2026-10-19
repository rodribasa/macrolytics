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
