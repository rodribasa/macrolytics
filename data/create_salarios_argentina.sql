CREATE TABLE IF NOT EXISTS salarios_argentina (
  periodo DATE PRIMARY KEY,
  indice_privado_registrado DECIMAL(20,6),
  indice_publico DECIMAL(20,6),
  indice_total_registrado DECIMAL(20,6),
  indice_privado_no_registrado DECIMAL(20,6),
  indice_total DECIMAL(20,6)
);
