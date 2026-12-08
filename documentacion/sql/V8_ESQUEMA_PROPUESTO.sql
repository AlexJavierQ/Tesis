-- =====================================================================
-- ESQUEMA v8 (PROPUESTA) - Asistente de Practicum
-- Modelo de datos normalizado, sin claves ni columnas que admitan NULL.
--
-- ESTADO: propuesta de diseno. NO esta aplicado en nucleo/bd.py ni en la
-- base real (datos/sistema.db). Se verifica sobre una base temporal con
--     python documentacion/sql/verificar_esquema_v8.py
--
-- Reglas del modelo
--   R1. Ninguna clave (primaria, foranea o alterna) admite NULL.
--   R2. Ninguna columna admite NULL: un dato opcional vive en su propia
--       tabla y la fila existe solo cuando el dato existe.
--   R3. Cada dato se guarda una sola vez (formas normales 1FN, 2FN, 3FN y
--       Boyce-Codd); lo que se puede deducir no se repite.
--   R4. Los vocabularios cerrados son un CHECK corto o un catalogo.
--   R5. Todas las tablas son STRICT: la base rechaza un valor de otro tipo.
--   R6. Fechas en texto 'AAAA-MM-DD HH:MM:SS' (orden de ISO 8601), validadas.
--
-- Cambios frente al v7 (20 tablas -> 24 tablas)
--   + ambitos                 entidad generica de carrera y curso
--   + documento_vigencias     antes: documentos.vigencia (admitia NULL)
--   + version_restauraciones  antes: documento_versiones.restaurada_de (NULL)
--   + conversacion_resumenes  antes: conversaciones.resumen (NULL) y
--                                    resumen_hasta (0 = "ninguno")
--   + categorias              antes: lista fija dentro de un CHECK
--   + parametro_rangos        antes: parametros.minimo / maximo (NULL)
--   - documento_curso         lo reemplaza documentos.ambito_id
--   - evento_curso            lo reemplaza consulta_eventos.ambito_id
--   ~ cursos.activo           nuevo: cerrar un curso sin borrarlo
--   ~ logs.detalle            ahora NOT NULL ('' = sin detalle)
-- =====================================================================
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- 1. ESTRUCTURA ACADEMICA
-- ---------------------------------------------------------------------
CREATE TABLE facultades (
    id      INTEGER PRIMARY KEY NOT NULL,
    nombre  TEXT NOT NULL UNIQUE CHECK (length(trim(nombre)) > 0)
) STRICT;

-- AMBITO: "el lugar al que pertenece la informacion". Es la entidad
-- generica de CARRERA (informacion general) y de CURSO (informacion de un
-- curso). Un documento o una consulta apuntan a UN ambito con una clave
-- obligatoria, en vez de llevar "carrera siempre + curso a veces".
CREATE TABLE ambitos (
    id    INTEGER PRIMARY KEY NOT NULL,
    tipo  TEXT NOT NULL CHECK (tipo IN ('carrera', 'curso'))
) STRICT;

-- carreras y cursos son las dos categorias de ambito: comparten su clave
-- primaria con la entidad generica (IDEF1X, regla 3.6.3 d).
CREATE TABLE carreras (
    id           INTEGER PRIMARY KEY NOT NULL REFERENCES ambitos(id) ON DELETE CASCADE,
    facultad_id  INTEGER NOT NULL REFERENCES facultades(id) ON DELETE RESTRICT,
    nombre       TEXT NOT NULL UNIQUE CHECK (length(trim(nombre)) > 0)
) STRICT;

-- activo = 0: curso cerrado. Deja de ofrecerse en el chat, pero conserva sus
-- documentos, sus versiones y sus estadisticas.
CREATE TABLE cursos (
    id          INTEGER PRIMARY KEY NOT NULL REFERENCES ambitos(id) ON DELETE CASCADE,
    carrera_id  INTEGER NOT NULL REFERENCES carreras(id) ON DELETE RESTRICT,
    nombre      TEXT NOT NULL CHECK (length(trim(nombre)) > 0),
    activo      INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    UNIQUE (carrera_id, nombre)
) STRICT;

-- ---------------------------------------------------------------------
-- 2. IDENTIDAD Y ACTORES
-- ---------------------------------------------------------------------
CREATE TABLE roles (
    id      INTEGER PRIMARY KEY NOT NULL,
    nombre  TEXT NOT NULL UNIQUE CHECK (nombre IN ('estudiante', 'docente', 'coordinacion'))
) STRICT;

CREATE TABLE usuarios (
    id         INTEGER PRIMARY KEY NOT NULL,
    usuario    TEXT NOT NULL UNIQUE CHECK (length(trim(usuario)) > 0),
    nombre     TEXT NOT NULL CHECK (length(trim(nombre)) > 0),
    correo     TEXT NOT NULL UNIQUE CHECK (correo LIKE '%_@_%._%'),
    password   TEXT NOT NULL CHECK (length(password) > 0),          -- hash, nunca la clave
    rol_id     INTEGER NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
    activo     INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    creado_en  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
               CHECK (creado_en IS datetime(creado_en))
) STRICT;

CREATE TABLE usuario_carrera (
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    carrera_id  INTEGER NOT NULL REFERENCES carreras(id) ON DELETE CASCADE,
    PRIMARY KEY (usuario_id, carrera_id)
) STRICT, WITHOUT ROWID;

-- que docentes llevan cada curso
CREATE TABLE curso_docente (
    curso_id    INTEGER NOT NULL REFERENCES cursos(id) ON DELETE CASCADE,
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    PRIMARY KEY (curso_id, usuario_id)
) STRICT, WITHOUT ROWID;

CREATE TABLE sesiones (
    token       TEXT PRIMARY KEY NOT NULL CHECK (length(token) > 0),
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    creado_en   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                CHECK (creado_en IS datetime(creado_en)),
    expira_en   TEXT NOT NULL CHECK (expira_en IS datetime(expira_en)),
    CHECK (expira_en > creado_en)
) STRICT, WITHOUT ROWID;

-- ACTOR: quien hizo una accion que se audita. Una cuenta ('usuario'), una
-- tarea automatica ('sistema'), alguien sin sesion ('anonimo') o un origen
-- que la base anterior no registro ('historico').
CREATE TABLE actores (
    id    INTEGER PRIMARY KEY NOT NULL,
    tipo  TEXT NOT NULL CHECK (tipo IN ('usuario', 'sistema', 'anonimo', 'historico'))
) STRICT;
CREATE UNIQUE INDEX ux_actor_fijo ON actores (tipo) WHERE tipo <> 'usuario';

-- la cuenta de un actor de tipo 'usuario' (categoria de actores)
CREATE TABLE actor_usuario (
    actor_id    INTEGER PRIMARY KEY NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
    usuario_id  INTEGER NOT NULL UNIQUE REFERENCES usuarios(id) ON DELETE CASCADE
) STRICT;

-- ---------------------------------------------------------------------
-- 3. DOCUMENTOS
-- ---------------------------------------------------------------------
-- Un documento pertenece a UN ambito: a la carrera (documento general, lo
-- administra la coordinacion) o a un curso (lo administra su docente).
-- RESTRICT: no se elimina una carrera o un curso que tiene documentos.
CREATE TABLE documentos (
    id         INTEGER PRIMARY KEY NOT NULL,
    ambito_id  INTEGER NOT NULL REFERENCES ambitos(id) ON DELETE RESTRICT,
    nombre     TEXT NOT NULL CHECK (length(trim(nombre)) > 0),
    activo     INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    creado_en  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
               CHECK (creado_en IS datetime(creado_en)),
    UNIQUE (ambito_id, nombre)
) STRICT;

-- nota de vigencia de un documento ("Periodo abril-agosto 2024 (historico)").
-- Solo existe la fila si el documento tiene nota.
CREATE TABLE documento_vigencias (
    documento_id  INTEGER PRIMARY KEY NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,
    descripcion   TEXT NOT NULL CHECK (length(trim(descripcion)) > 0)
) STRICT;

CREATE TABLE documento_versiones (
    id            INTEGER PRIMARY KEY NOT NULL,
    documento_id  INTEGER NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,
    numero        INTEGER NOT NULL CHECK (numero >= 1),
    ruta          TEXT NOT NULL UNIQUE CHECK (length(trim(ruta)) > 0),
    fragmentos    INTEGER NOT NULL DEFAULT 0 CHECK (fragmentos >= 0),
    actor_id      INTEGER NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
    subido_en     TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                  CHECK (subido_en IS datetime(subido_en)),
    UNIQUE (documento_id, numero)
) STRICT;

-- una version que nacio al restaurar otra anterior DEL MISMO documento. Las
-- dos claves foraneas comparten documento_id: la base garantiza que la
-- version de origen existe y que es del mismo documento.
CREATE TABLE version_restauraciones (
    documento_id   INTEGER NOT NULL,
    numero         INTEGER NOT NULL,
    numero_origen  INTEGER NOT NULL,
    PRIMARY KEY (documento_id, numero),
    FOREIGN KEY (documento_id, numero)
        REFERENCES documento_versiones (documento_id, numero) ON DELETE CASCADE,
    FOREIGN KEY (documento_id, numero_origen)
        REFERENCES documento_versiones (documento_id, numero) ON DELETE CASCADE,
    CHECK (numero_origen < numero)
) STRICT, WITHOUT ROWID;

-- ---------------------------------------------------------------------
-- 4. CONVERSACIONES Y CITAS
-- ---------------------------------------------------------------------
CREATE TABLE conversaciones (
    id           INTEGER PRIMARY KEY NOT NULL,
    usuario_id   INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    titulo       TEXT NOT NULL CHECK (length(trim(titulo)) > 0),
    iniciada_en  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                 CHECK (iniciada_en IS datetime(iniciada_en))
) STRICT;

-- UNIQUE (conversacion_id, id): destino de la clave foranea compuesta de
-- conversacion_resumenes (el mensaje marcado debe ser de ESA conversacion).
CREATE TABLE mensajes (
    id               INTEGER PRIMARY KEY NOT NULL,
    conversacion_id  INTEGER NOT NULL REFERENCES conversaciones(id) ON DELETE CASCADE,
    rol              TEXT NOT NULL CHECK (rol IN ('user', 'bot')),
    texto            TEXT NOT NULL,
    creado_en        TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                     CHECK (creado_en IS datetime(creado_en)),
    UNIQUE (conversacion_id, id)
) STRICT;

-- memoria de la conversacion: resumen de los mensajes antiguos y hasta que
-- mensaje llega. La fila existe solo cuando ya hay un resumen.
CREATE TABLE conversacion_resumenes (
    conversacion_id   INTEGER PRIMARY KEY NOT NULL
                      REFERENCES conversaciones(id) ON DELETE CASCADE,
    texto             TEXT NOT NULL CHECK (length(trim(texto)) > 0),
    hasta_mensaje_id  INTEGER NOT NULL,
    FOREIGN KEY (conversacion_id, hasta_mensaje_id)
        REFERENCES mensajes (conversacion_id, id) ON DELETE CASCADE
) STRICT;

-- cita: mensaje -> version exacta del PDF -> pagina. RESTRICT: no se borra
-- una version que respalda una respuesta. seccion = '' cuando el PDF no
-- tiene titulos de seccion (es un valor valido, no un dato desconocido).
CREATE TABLE citas_mensaje (
    id                    INTEGER PRIMARY KEY NOT NULL,
    mensaje_id            INTEGER NOT NULL REFERENCES mensajes(id) ON DELETE CASCADE,
    documento_version_id  INTEGER NOT NULL
                          REFERENCES documento_versiones(id) ON DELETE RESTRICT,
    pagina                INTEGER NOT NULL CHECK (pagina >= 1),
    seccion               TEXT NOT NULL DEFAULT '',
    UNIQUE (mensaje_id, documento_version_id, pagina, seccion)
) STRICT;

-- ---------------------------------------------------------------------
-- 5. ANALITICA (datos minimizados)
-- ---------------------------------------------------------------------
-- catalogo de temas de consulta (antes: lista fija en un CHECK)
CREATE TABLE categorias (
    id      INTEGER PRIMARY KEY NOT NULL,
    clave   TEXT NOT NULL UNIQUE CHECK (clave = lower(clave) AND length(trim(clave)) > 0),
    nombre  TEXT NOT NULL UNIQUE CHECK (length(trim(nombre)) > 0)
) STRICT;

-- lo UNICO que alimenta las estadisticas. No guarda la pregunta, ni quien la
-- hizo, ni la hora: solo el ambito, el tema, si hubo respaldo y el dia.
--   modo 'general'          -> el ambito es una carrera
--   modo 'curso' o 'ambos'  -> el ambito es un curso
CREATE TABLE consulta_eventos (
    id            INTEGER PRIMARY KEY NOT NULL,
    ambito_id     INTEGER NOT NULL REFERENCES ambitos(id) ON DELETE RESTRICT,
    modo          TEXT NOT NULL CHECK (modo IN ('general', 'curso', 'ambos')),
    categoria_id  INTEGER NOT NULL REFERENCES categorias(id) ON DELETE RESTRICT,
    con_respaldo  INTEGER NOT NULL CHECK (con_respaldo IN (0, 1)),
    origen        TEXT NOT NULL DEFAULT 'chat'
                  CHECK (origen IN ('chat', 'migracion', 'sintetico')),
    dia           TEXT NOT NULL DEFAULT (date('now', 'localtime')) CHECK (dia IS date(dia))
) STRICT;

-- ---------------------------------------------------------------------
-- 6. BITACORA Y CONFIGURACION
-- ---------------------------------------------------------------------
-- detalle = '' cuando la accion no necesita explicacion
CREATE TABLE logs (
    id         INTEGER PRIMARY KEY NOT NULL,
    actor_id   INTEGER NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
    accion     TEXT NOT NULL CHECK (length(trim(accion)) > 0),
    detalle    TEXT NOT NULL DEFAULT '',
    creado_en  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
               CHECK (creado_en IS datetime(creado_en))
) STRICT;

CREATE TABLE parametros (
    clave                     TEXT PRIMARY KEY NOT NULL CHECK (length(trim(clave)) > 0),
    valor                     TEXT NOT NULL,
    tipo                      TEXT NOT NULL CHECK (tipo IN ('entero', 'decimal', 'texto')),
    descripcion               TEXT NOT NULL CHECK (length(trim(descripcion)) > 0),
    actualizado_por_actor_id  INTEGER NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
    actualizado_en            TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                              CHECK (actualizado_en IS datetime(actualizado_en))
) STRICT, WITHOUT ROWID;

-- rango permitido de un parametro numerico (los de texto no tienen rango)
CREATE TABLE parametro_rangos (
    clave   TEXT PRIMARY KEY NOT NULL REFERENCES parametros(clave) ON DELETE CASCADE,
    minimo  REAL NOT NULL,
    maximo  REAL NOT NULL,
    CHECK (minimo <= maximo)
) STRICT, WITHOUT ROWID;

-- ---------------------------------------------------------------------
-- 7. INDICES sobre las claves foraneas mas consultadas
-- ---------------------------------------------------------------------
CREATE INDEX ix_carreras_facultad      ON carreras (facultad_id);
CREATE INDEX ix_usuarios_rol           ON usuarios (rol_id);
CREATE INDEX ix_usuario_carrera_car    ON usuario_carrera (carrera_id);
CREATE INDEX ix_curso_docente_usuario  ON curso_docente (usuario_id);
CREATE INDEX ix_sesiones_usuario       ON sesiones (usuario_id);
CREATE INDEX ix_versiones_actor        ON documento_versiones (actor_id);
CREATE INDEX ix_restauraciones_origen  ON version_restauraciones (documento_id, numero_origen);
CREATE INDEX ix_conv_usuario           ON conversaciones (usuario_id);
CREATE INDEX ix_citas_version          ON citas_mensaje (documento_version_id);
CREATE INDEX ix_eventos_ambito_dia     ON consulta_eventos (ambito_id, dia);
CREATE INDEX ix_eventos_categoria      ON consulta_eventos (categoria_id);
CREATE INDEX ix_logs_actor             ON logs (actor_id);
CREATE INDEX ix_logs_fecha             ON logs (creado_en);
CREATE INDEX ix_parametros_actor       ON parametros (actualizado_por_actor_id);

-- ---------------------------------------------------------------------
-- 8. DISPARADORES: reglas que una clave foranea sola no expresa
-- ---------------------------------------------------------------------
-- 8.1 ambitos: la categoria coincide con el tipo y nada cambia de lugar
CREATE TRIGGER trg_ambitos_fijo BEFORE UPDATE ON ambitos BEGIN
    SELECT RAISE(ABORT, 'Un ambito no se modifica.');
END;
CREATE TRIGGER trg_carreras_ins BEFORE INSERT ON carreras BEGIN
    SELECT RAISE(ABORT, 'Una carrera exige un ambito de tipo carrera.')
    WHERE NOT EXISTS (SELECT 1 FROM ambitos WHERE id = NEW.id AND tipo = 'carrera');
END;
CREATE TRIGGER trg_cursos_ins BEFORE INSERT ON cursos BEGIN
    SELECT RAISE(ABORT, 'Un curso exige un ambito de tipo curso.')
    WHERE NOT EXISTS (SELECT 1 FROM ambitos WHERE id = NEW.id AND tipo = 'curso');
END;
CREATE TRIGGER trg_carreras_fijo BEFORE UPDATE OF id ON carreras BEGIN
    SELECT RAISE(ABORT, 'El identificador de una carrera no cambia.') WHERE NEW.id IS NOT OLD.id;
END;
CREATE TRIGGER trg_cursos_fijo BEFORE UPDATE OF id, carrera_id ON cursos BEGIN
    SELECT RAISE(ABORT, 'Un curso no cambia de identificador ni de carrera.')
    WHERE NEW.id IS NOT OLD.id OR NEW.carrera_id IS NOT OLD.carrera_id;
END;
-- al eliminar una carrera o un curso se elimina tambien su ambito (si tiene
-- documentos o consultas registradas, RESTRICT lo impide y nada se borra)
CREATE TRIGGER trg_carreras_del AFTER DELETE ON carreras BEGIN
    DELETE FROM ambitos WHERE id = OLD.id;
END;
CREATE TRIGGER trg_cursos_del AFTER DELETE ON cursos BEGIN
    DELETE FROM ambitos WHERE id = OLD.id;
END;

-- 8.2 solo se asigna a un curso un DOCENTE que pertenece a su carrera
CREATE TRIGGER trg_curso_docente_ins BEFORE INSERT ON curso_docente BEGIN
    SELECT RAISE(ABORT, 'Solo se asigna un docente de la carrera del curso.')
    WHERE NOT EXISTS (
        SELECT 1 FROM usuarios u
        JOIN roles r            ON r.id = u.rol_id
        JOIN usuario_carrera uc ON uc.usuario_id = u.id
        JOIN cursos cu          ON cu.carrera_id = uc.carrera_id
        WHERE u.id = NEW.usuario_id AND r.nombre = 'docente' AND cu.id = NEW.curso_id);
END;

-- 8.3 actores
CREATE TRIGGER trg_actores_fijo BEFORE UPDATE OF tipo ON actores BEGIN
    SELECT RAISE(ABORT, 'El tipo de un actor no cambia.') WHERE NEW.tipo IS NOT OLD.tipo;
END;
CREATE TRIGGER trg_actor_usuario_ins BEFORE INSERT ON actor_usuario BEGIN
    SELECT RAISE(ABORT, 'Solo un actor de tipo usuario se vincula con una cuenta.')
    WHERE NOT EXISTS (SELECT 1 FROM actores WHERE id = NEW.actor_id AND tipo = 'usuario');
END;
CREATE TRIGGER trg_actor_usuario_upd BEFORE UPDATE ON actor_usuario BEGIN
    SELECT RAISE(ABORT, 'El vinculo entre un actor y su cuenta no se cambia.');
END;
CREATE TRIGGER trg_actor_usuario_del BEFORE DELETE ON actor_usuario BEGIN
    SELECT RAISE(ABORT, 'El vinculo con la cuenta solo se quita al eliminar la cuenta.')
    WHERE EXISTS (SELECT 1 FROM usuarios WHERE id = OLD.usuario_id);
END;

-- 8.4 documentos y versiones
CREATE TRIGGER trg_documentos_fijo BEFORE UPDATE OF ambito_id, nombre ON documentos BEGIN
    SELECT RAISE(ABORT, 'El ambito y el nombre de un documento no cambian.')
    WHERE NEW.ambito_id IS NOT OLD.ambito_id OR NEW.nombre IS NOT OLD.nombre;
END;
CREATE TRIGGER trg_versiones_fijo BEFORE UPDATE OF documento_id, numero ON documento_versiones BEGIN
    SELECT RAISE(ABORT, 'Una version no cambia de documento ni de numero.')
    WHERE NEW.documento_id IS NOT OLD.documento_id OR NEW.numero IS NOT OLD.numero;
END;
CREATE TRIGGER trg_restauraciones_fijo BEFORE UPDATE ON version_restauraciones BEGIN
    SELECT RAISE(ABORT, 'El origen de una version restaurada no se cambia.');
END;

-- 8.5 analitica: el modo de la consulta coincide con el tipo de su ambito
CREATE TRIGGER trg_consulta_eventos_ins BEFORE INSERT ON consulta_eventos BEGIN
    SELECT RAISE(ABORT, 'El modo general exige una carrera; los modos curso y ambos, un curso.')
    WHERE NOT EXISTS (
        SELECT 1 FROM ambitos a
        WHERE a.id = NEW.ambito_id
          AND ((NEW.modo = 'general' AND a.tipo = 'carrera')
            OR (NEW.modo IN ('curso', 'ambos') AND a.tipo = 'curso')));
END;
CREATE TRIGGER trg_consulta_eventos_fijo BEFORE UPDATE OF ambito_id, modo ON consulta_eventos BEGIN
    SELECT RAISE(ABORT, 'El ambito y el modo de una consulta registrada no cambian.')
    WHERE NEW.ambito_id IS NOT OLD.ambito_id OR NEW.modo IS NOT OLD.modo;
END;

-- 8.6 configuracion: solo un parametro numerico tiene rango
CREATE TRIGGER trg_parametro_rangos_ins BEFORE INSERT ON parametro_rangos BEGIN
    SELECT RAISE(ABORT, 'Solo un parametro entero o decimal tiene rango.')
    WHERE NOT EXISTS (SELECT 1 FROM parametros
                      WHERE clave = NEW.clave AND tipo IN ('entero', 'decimal'));
END;
CREATE TRIGGER trg_parametros_fijo BEFORE UPDATE OF clave, tipo ON parametros BEGIN
    SELECT RAISE(ABORT, 'La clave y el tipo de un parametro no cambian.')
    WHERE NEW.clave IS NOT OLD.clave OR NEW.tipo IS NOT OLD.tipo;
END;

-- ---------------------------------------------------------------------
-- 9. DATOS DE REFERENCIA
-- ---------------------------------------------------------------------
INSERT INTO roles (id, nombre) VALUES (1, 'estudiante'), (2, 'docente'), (3, 'coordinacion');
INSERT INTO actores (id, tipo) VALUES (1, 'sistema'), (2, 'anonimo'), (3, 'historico');
INSERT INTO categorias (id, clave, nombre) VALUES
    (1, 'horas',      'Horas y duración'),
    (2, 'plazos',     'Plazos y fechas'),
    (3, 'formatos',   'Formatos, informes y evidencias'),
    (4, 'evaluacion', 'Evaluación y calificaciones'),
    (5, 'requisitos', 'Requisitos'),
    (6, 'tramites',   'Trámites, plazas y convenios'),
    (7, 'otros',      'Otros temas');

PRAGMA user_version = 8;
