-- =====================================================================
-- EXTENSION DEL ESQUEMA v8 (SOLO PROPUESTA) - mejoras de experiencia
--
-- Se aplica DESPUES de V8_ESQUEMA_PROPUESTO.sql. Ninguna de estas tablas
-- esta comprometida: cada una acompana una mejora de la propuesta de
-- experiencia y solo se crearia si esa mejora se aprueba.
--
--   E1  ambito_presentaciones       mensaje de bienvenida del curso (o de la carrera)
--   E2  ambito_preguntas_sugeridas  preguntas de ejemplo que escribe el docente
--   E3  conversacion_ambito         la conversacion recuerda su curso
--   E4  mensaje_valoraciones        "me sirvio / no me sirvio" de una respuesta
--       valoracion_eventos          el mismo dato, minimizado, para las estadisticas
--
-- Cumplen las mismas reglas del esquema base: sin NULL, STRICT, 3FN.
-- =====================================================================
PRAGMA foreign_keys = ON;

-- E1. Personalizacion: texto con el que el asistente saluda en ese ambito.
-- La fila existe solo si el docente (o la coordinacion) escribio uno; si no,
-- el asistente usa el saludo general.
CREATE TABLE ambito_presentaciones (
    ambito_id                 INTEGER PRIMARY KEY NOT NULL
                              REFERENCES ambitos(id) ON DELETE CASCADE,
    bienvenida                TEXT NOT NULL CHECK (length(trim(bienvenida)) BETWEEN 1 AND 600),
    actualizado_por_actor_id  INTEGER NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
    actualizado_en            TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                              CHECK (actualizado_en IS datetime(actualizado_en))
) STRICT;

-- E2. Personalizacion: hasta 6 preguntas sugeridas por ambito, en orden.
CREATE TABLE ambito_preguntas_sugeridas (
    ambito_id  INTEGER NOT NULL REFERENCES ambitos(id) ON DELETE CASCADE,
    orden      INTEGER NOT NULL CHECK (orden BETWEEN 1 AND 6),
    texto      TEXT NOT NULL CHECK (length(trim(texto)) BETWEEN 1 AND 200),
    PRIMARY KEY (ambito_id, orden),
    UNIQUE (ambito_id, texto)
) STRICT, WITHOUT ROWID;

-- E3. El ambito en el que se abrio la conversacion. Asi, al volver a ella, el
-- estudiante no tiene que elegir otra vez su curso. Las conversaciones
-- anteriores a esta mejora simplemente no tienen fila.
CREATE TABLE conversacion_ambito (
    conversacion_id  INTEGER PRIMARY KEY NOT NULL
                     REFERENCES conversaciones(id) ON DELETE CASCADE,
    ambito_id        INTEGER NOT NULL REFERENCES ambitos(id) ON DELETE CASCADE,
    modo             TEXT NOT NULL CHECK (modo IN ('general', 'curso', 'ambos'))
) STRICT;

-- E4. Valoracion de una respuesta del asistente. Se registra una sola vez.
CREATE TABLE mensaje_valoraciones (
    mensaje_id  INTEGER PRIMARY KEY NOT NULL REFERENCES mensajes(id) ON DELETE CASCADE,
    util        INTEGER NOT NULL CHECK (util IN (0, 1)),
    creado_en   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                CHECK (creado_en IS datetime(creado_en))
) STRICT;

-- Lo que ve el docente: cuantas respuestas sirvieron, por tema y por dia. Sin
-- mensaje, sin estudiante y sin hora (igual que consulta_eventos).
CREATE TABLE valoracion_eventos (
    id            INTEGER PRIMARY KEY NOT NULL,
    ambito_id     INTEGER NOT NULL REFERENCES ambitos(id) ON DELETE RESTRICT,
    categoria_id  INTEGER NOT NULL REFERENCES categorias(id) ON DELETE RESTRICT,
    util          INTEGER NOT NULL CHECK (util IN (0, 1)),
    dia           TEXT NOT NULL DEFAULT (date('now', 'localtime')) CHECK (dia IS date(dia))
) STRICT;

CREATE INDEX ix_presentaciones_actor     ON ambito_presentaciones (actualizado_por_actor_id);
CREATE INDEX ix_conversacion_ambito      ON conversacion_ambito (ambito_id);
CREATE INDEX ix_valoraciones_ambito_dia  ON valoracion_eventos (ambito_id, dia);
CREATE INDEX ix_valoraciones_categoria   ON valoracion_eventos (categoria_id);

CREATE TRIGGER trg_conversacion_ambito_ins BEFORE INSERT ON conversacion_ambito BEGIN
    SELECT RAISE(ABORT, 'El modo general exige una carrera; los modos curso y ambos, un curso.')
    WHERE NOT EXISTS (
        SELECT 1 FROM ambitos a
        WHERE a.id = NEW.ambito_id
          AND ((NEW.modo = 'general' AND a.tipo = 'carrera')
            OR (NEW.modo IN ('curso', 'ambos') AND a.tipo = 'curso')));
END;
CREATE TRIGGER trg_conversacion_ambito_fijo BEFORE UPDATE ON conversacion_ambito BEGIN
    SELECT RAISE(ABORT, 'El ambito de una conversacion no se cambia.');
END;
CREATE TRIGGER trg_mensaje_valoraciones_ins BEFORE INSERT ON mensaje_valoraciones BEGIN
    SELECT RAISE(ABORT, 'Solo se valora una respuesta del asistente.')
    WHERE NOT EXISTS (SELECT 1 FROM mensajes WHERE id = NEW.mensaje_id AND rol = 'bot');
END;
CREATE TRIGGER trg_mensaje_valoraciones_fijo BEFORE UPDATE ON mensaje_valoraciones BEGIN
    SELECT RAISE(ABORT, 'Una valoracion registrada no se cambia.');
END;
