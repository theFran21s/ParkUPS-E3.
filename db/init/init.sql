CREATE TABLE IF NOT EXISTS eventos (
    id SERIAL PRIMARY KEY,
    garita VARCHAR(64) NOT NULL,
    zona VARCHAR(16) NOT NULL,
    movimiento VARCHAR(16) NOT NULL,
    placa VARCHAR(32) NOT NULL,
    resultado VARCHAR(16) NOT NULL,
    motivo VARCHAR(64),
    timestamp_evento VARCHAR(40) NOT NULL,
    creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
