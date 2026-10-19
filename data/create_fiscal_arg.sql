

CREATE TABLE fiscal_argentina (
  period DATE PRIMARY KEY,

  -- INGRESOS CORRIENTES
  ingresos_corrientes_total DECIMAL(20,2),

  ingresos_tributarios_total DECIMAL(20,2),
  ingresos_tributarios_iva DECIMAL(20,2),
  ingresos_tributarios_ganancias DECIMAL(20,2),
  ingresos_tributarios_debitos_creditos DECIMAL(20,2),
  ingresos_tributarios_bienes_personales DECIMAL(20,2),
  ingresos_tributarios_combustibles DECIMAL(20,2),
  ingresos_tributarios_derechos_exportacion DECIMAL(20,2),
  ingresos_tributarios_derechos_importacion DECIMAL(20,2),
  ingresos_tributarios_impuestos_internos DECIMAL(20,2),
  ingresos_tributarios_resto DECIMAL(20,2),

  -- IMIG: COMPOSICION DEL GASTO CORRIENTE PRIMARIO
  imig_gasto_funcionamiento_salarios DECIMAL(20,2),
  imig_gasto_funcionamiento_otros DECIMAL(20,2),
  imig_gasto_prestaciones_jubilaciones DECIMAL(20,2),
  imig_gasto_prestaciones_pensiones_no_contributivas DECIMAL(20,2),
  imig_gasto_prestaciones_asignaciones DECIMAL(20,2),
  imig_gasto_prestaciones_otros_programas DECIMAL(20,2),
  imig_gasto_prestaciones_inssjp DECIMAL(20,2),
  imig_gasto_subsidios_energia DECIMAL(20,2),
  imig_gasto_subsidios_transporte DECIMAL(20,2),
  imig_gasto_subsidios_otras_funciones DECIMAL(20,2),
  imig_gasto_provincias_desarrollo_social DECIMAL(20,2),
  imig_gasto_provincias_educacion DECIMAL(20,2),
  imig_gasto_provincias_salud DECIMAL(20,2),
  imig_gasto_provincias_seguridad_social DECIMAL(20,2),
  imig_gasto_provincias_otras DECIMAL(20,2),
  imig_gasto_transferencias_universidades DECIMAL(20,2),
  imig_gasto_otros_deficit_empresas_publicas DECIMAL(20,2),
  imig_gasto_otros_resto DECIMAL(20,2),

  ingresos_aportes_contribuciones_seguridad_social DECIMAL(20,2),
  ingresos_no_tributarios DECIMAL(20,2),
  ingresos_ventas_bienes_servicios_adm_publica DECIMAL(20,2),
  ingresos_operacion DECIMAL(20,2),
  ingresos_rentas_propiedad_netas DECIMAL(20,2),
  ingresos_transferencias_corrientes DECIMAL(20,2),
  ingresos_otros DECIMAL(20,2),
  ingresos_superavit_operativo_empresas_publicas DECIMAL(20,2),

  -- GASTOS CORRIENTES
  gastos_corrientes_total DECIMAL(20,2),

  gastos_consumo_operacion_total DECIMAL(20,2),
  gastos_consumo_operacion_remuneraciones DECIMAL(20,2),
  gastos_consumo_operacion_bienes_servicios DECIMAL(20,2),
  gastos_consumo_operacion_otros DECIMAL(20,2),

  gastos_intereses_otras_rentas_total DECIMAL(20,2),
  gastos_intereses_netos DECIMAL(20,2),
  gastos_otras_rentas DECIMAL(20,2),

  gastos_prestaciones_seguridad_social DECIMAL(20,2),
  gastos_otros_corrientes DECIMAL(20,2),

  gastos_transferencias_corrientes_total DECIMAL(20,2),
  gastos_transferencias_sector_privado DECIMAL(20,2),
  gastos_transferencias_sector_publico_total DECIMAL(20,2),
  gastos_transferencias_provincias_caba DECIMAL(20,2),
  gastos_transferencias_universidades DECIMAL(20,2),
  gastos_transferencias_sector_publico_otras DECIMAL(20,2),
  gastos_transferencias_sector_externo DECIMAL(20,2),

  gastos_otros DECIMAL(20,2),
  gastos_deficit_operativo_empresas_publicas DECIMAL(20,2),

  -- RESULTADO ECONOMICO
  resultado_economico DECIMAL(20,2),

  -- CAPITAL
  recursos_capital DECIMAL(20,2),

  gastos_capital_total DECIMAL(20,2),
  gastos_capital_inversion_real_directa DECIMAL(20,2),

  gastos_capital_transferencias_total DECIMAL(20,2),
  gastos_capital_transferencias_provincias_caba DECIMAL(20,2),
  gastos_capital_transferencias_otras DECIMAL(20,2),

  gastos_capital_inversion_financiera_total DECIMAL(20,2),
  gastos_capital_inversion_financiera_provincias_caba DECIMAL(20,2),
  gastos_capital_inversion_financiera_resto DECIMAL(20,2),

  -- ANTES DE FIGURATIVOS
  ingresos_antes_figurativos DECIMAL(20,2),
  gastos_antes_figurativos DECIMAL(20,2),
  resultado_financiero_antes_figurativos DECIMAL(20,2),

  -- FIGURATIVOS
  contribuciones_figurativas_total DECIMAL(20,2),
  contribuciones_figurativas_tesoro_nacional DECIMAL(20,2),
  contribuciones_figurativas_recursos_afectados DECIMAL(20,2),
  contribuciones_figurativas_organismos_descentralizados DECIMAL(20,2),
  contribuciones_figurativas_seguridad_social DECIMAL(20,2),
  contribuciones_figurativas_pami_fondos_otros DECIMAL(20,2),

  gastos_figurativos DECIMAL(20,2),

  -- RESULTADOS DESPUES DE FIGURATIVOS
  ingresos_despues_figurativos DECIMAL(20,2),
  gastos_primarios_despues_figurativos DECIMAL(20,2),
  gastos_despues_figurativos DECIMAL(20,2),

  resultado_primario DECIMAL(20,2),
  resultado_financiero DECIMAL(20,2),

  -- MEMO ITEMS
  rentas_percibidas_bcra DECIMAL(20,2),
  rentas_publicas_fgs_otros DECIMAL(20,2),
  intereses_pagados_intrasector_publico DECIMAL(20,2)
);
