# -*- coding: utf-8 -*-
"""
MODELO DE DATOS RELACIONAL (SQLite normalizado) - version 7.

Es la FUENTE DE VERDAD del sistema. Todas las tablas viven en un solo archivo
(datos/sistema.db) y se relacionan por claves foraneas (FK). Los vectores del
RAG siguen en ChromaDB; los PDF siguen en carpetas (datos/docs/...).

REGLA DEL ESQUEMA v7: ninguna clave primaria ni foranea admite NULL. Una
relacion opcional no se guarda como una FK vacia: se guarda como una fila que
existe o no existe en una tabla de vinculo cuyas claves si son obligatorias.

Tablas (20):
  ESTRUCTURA ACADEMICA
    facultades(id, nombre)
    carreras(id, facultad_id -> facultades, nombre)
    cursos(id, carrera_id -> carreras, nombre)
    curso_docente(curso_id -> cursos, usuario_id -> usuarios)          N:M
  IDENTIDAD Y ACTORES
    roles(id, nombre)
    usuarios(id, usuario, nombre, correo, password, rol_id -> roles, activo, creado_en)
    usuario_carrera(usuario_id -> usuarios, carrera_id -> carreras)   N:M
    sesiones(token, usuario_id -> usuarios, creado_en, expira_en)
    actores(id, tipo)        <- QUIEN hizo algo: un usuario, el sistema, alguien
                                sin sesion o un origen historico no identificado
    actor_usuario(actor_id -> actores, usuario_id -> usuarios)
                             <- solo existe para los actores de tipo 'usuario'
  DOCUMENTOS DEL RAG
    documentos(id, carrera_id -> carreras, nombre, ambito, activo, vigencia,
               creado_en)    <- ambito: 'general' (normativa de la carrera) o 'curso'
    documento_curso(documento_id -> documentos, curso_id -> cursos)
                             <- solo existe si el documento es de un curso
    documento_versiones(id, documento_id -> documentos, numero, ruta,
                        fragmentos, actor_id -> actores, subido_en, restaurada_de)
  CHAT
    conversaciones(id, usuario_id -> usuarios, titulo, iniciada_en,
                   resumen, resumen_hasta)   <- memoria conversacional
    mensajes(id, conversacion_id -> conversaciones, rol, texto, creado_en)
    citas_mensaje(id, mensaje_id -> mensajes, documento_version_id ->
                  documento_versiones, pagina, seccion)
                  <- cada cita apunta a la VERSION EXACTA del documento usado
  ANALITICA
    consulta_eventos(id, carrera_id -> carreras, modo, categoria,
                     con_respaldo, origen, dia)
                  <- analitica MINIMIZADA: sin pregunta literal, sin usuario y
                     con la fecha truncada al dia. Es lo unico que lee el panel.
    evento_curso(evento_id -> consulta_eventos, curso_id -> cursos)
                  <- solo existe si la consulta fue sobre un curso
  AUDITORIA Y CONFIGURACION
    logs(id, actor_id -> actores, accion, detalle, creado_en)
    parametros(clave, valor, tipo, minimo, maximo, descripcion,
               actualizado_por_actor_id -> actores, actualizado_en)

`ambito`, `modo` y `tipo` son DISCRIMINADORES: dicen de que clase es la fila y
no cambian despues de crearla. Los disparadores impiden un vinculo que los
contradiga (ver _crear_disparadores).

Migraciones: versionadas con PRAGMA user_version. Una base v5 o v6 pasa a v7
construyendo la base nueva en OTRO archivo; la original solo se reemplaza si
la nueva supera las comprobaciones. Antes se guarda una copia en
datos/respaldos/. La tabla `consultas` (legado v5) y el JSON de citas de
`mensajes` no se pierden: se mueven a datos/archivo_v6.db.
"""
import json
import os
import sqlite3
import time
from contextlib import contextmanager

from nucleo import categorias, config

DB = os.path.join(config.DATOS, "sistema.db")
DOCS = os.path.join(config.DATOS, "docs")
RESPALDOS = os.path.join(config.DATOS, "respaldos")
ARCHIVO = os.path.join(config.DATOS, "archivo_v6.db")
CONSULTAS_VIEJA = os.path.join(config.DATOS, "consultas.db")

VERSION_ESQUEMA = 7
# Tres roles. La coordinacion asume tambien la administracion del sistema
# (carreras, usuarios y configuracion): no hay un rol de administrador aparte.
ROLES = ("estudiante", "docente", "coordinacion")
# actores que no son una cuenta: hay exactamente uno de cada tipo
ACTORES_FIJOS = ("sistema", "anonimo", "historico")
FACULTAD_POR_DEFECTO = "Ingenierías y Arquitectura"
CARRERA_POR_DEFECTO = "computacion"


def conexion():
    """
    Abre una conexion a la BD relacional.
    OJO: SQLite trae las claves foraneas DESACTIVADAS por defecto. Hay que
    encenderlas en CADA conexion con el PRAGMA, si no las FK no se verifican.
    """
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB, check_same_thread=False, timeout=10)
    c.execute("PRAGMA foreign_keys = ON")
    return c


@contextmanager
def transaccion():
    """
    Uso:  with bd.transaccion() as c:  c.execute(...)
    Si todo sale bien hace COMMIT; si algo lanza un error hace ROLLBACK
    (no queda nada a medias) y siempre cierra la conexion.
    """
    c = conexion()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def _fecha(col):
    """Columna de fecha: tipo DATETIME, se llena sola y solo acepta fechas validas."""
    return (f"{col} DATETIME NOT NULL DEFAULT (datetime('now','localtime')) "
            f"CHECK ({col} IS datetime({col}))")


# ---------- creacion del esquema ----------
def _crear_tablas(c, disparadores=True):
    """
    Esquema v7. Toda clave primaria lleva NOT NULL explicito (en SQLite una
    PRIMARY KEY de texto admitiria NULL si no se declara) y toda clave foranea
    tambien.
    """
    # --- estructura academica ---
    c.execute("""CREATE TABLE IF NOT EXISTS facultades (
        id      INTEGER PRIMARY KEY NOT NULL,
        nombre  TEXT UNIQUE NOT NULL CHECK (length(trim(nombre)) > 0)
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS carreras (
        id           INTEGER PRIMARY KEY NOT NULL,
        facultad_id  INTEGER NOT NULL REFERENCES facultades(id) ON DELETE RESTRICT,
        nombre       TEXT UNIQUE NOT NULL CHECK (length(trim(nombre)) > 0)
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS cursos (
        id          INTEGER PRIMARY KEY NOT NULL,
        carrera_id  INTEGER NOT NULL REFERENCES carreras(id) ON DELETE CASCADE,
        nombre      TEXT NOT NULL CHECK (length(trim(nombre)) > 0),
        UNIQUE (carrera_id, nombre)
    )""")
    # que docentes dictan cada curso (la coordinacion los asigna)
    c.execute("""CREATE TABLE IF NOT EXISTS curso_docente (
        curso_id    INTEGER NOT NULL REFERENCES cursos(id) ON DELETE CASCADE,
        usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
        PRIMARY KEY (curso_id, usuario_id)
    )""")

    # --- identidad y actores ---
    c.execute("""CREATE TABLE IF NOT EXISTS roles (
        id      INTEGER PRIMARY KEY NOT NULL,
        nombre  TEXT UNIQUE NOT NULL
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS usuarios (
        id        INTEGER PRIMARY KEY NOT NULL,
        usuario   TEXT UNIQUE NOT NULL CHECK (length(trim(usuario)) > 0),
        nombre    TEXT NOT NULL,
        correo    TEXT UNIQUE NOT NULL CHECK (correo LIKE '%_@_%._%'),
        password  TEXT NOT NULL,
        rol_id    INTEGER NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
        activo    INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
        {_fecha("creado_en")}
    )""")
    # un usuario puede pertenecer a MUCHAS carreras (relacion N:M)
    c.execute("""CREATE TABLE IF NOT EXISTS usuario_carrera (
        usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
        carrera_id  INTEGER NOT NULL REFERENCES carreras(id) ON DELETE CASCADE,
        PRIMARY KEY (usuario_id, carrera_id)
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS sesiones (
        token       TEXT PRIMARY KEY NOT NULL,
        usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
        {_fecha("creado_en")},
        expira_en   DATETIME NOT NULL CHECK (expira_en IS datetime(expira_en))
    )""")
    # ACTOR: quien hizo una accion que se audita. Puede ser una cuenta
    # ('usuario'), una tarea automatica ('sistema'), alguien sin sesion
    # ('anonimo') o un origen que la base anterior no registro ('historico').
    # Asi la auditoria nunca necesita una FK vacia ni un usuario ficticio.
    tipos = ", ".join(f"'{t}'" for t in ("usuario",) + ACTORES_FIJOS)
    c.execute(f"""CREATE TABLE IF NOT EXISTS actores (
        id    INTEGER PRIMARY KEY NOT NULL,
        tipo  TEXT NOT NULL CHECK (tipo IN ({tipos}))
    )""")
    # de 'sistema', 'anonimo' e 'historico' solo puede haber un actor
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ux_actor_fijo
        ON actores (tipo) WHERE tipo <> 'usuario'""")
    # la cuenta de un actor de tipo 'usuario'. Si la cuenta se elimina, el
    # vinculo cae (CASCADE) y el actor queda como "usuario eliminado": lo que
    # hizo sigue atribuido a alguien distinto del sistema, sin datos personales.
    c.execute("""CREATE TABLE IF NOT EXISTS actor_usuario (
        actor_id    INTEGER PRIMARY KEY NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
        usuario_id  INTEGER NOT NULL UNIQUE REFERENCES usuarios(id) ON DELETE CASCADE
    )""")

    # --- documentos del RAG ---
    # el DOCUMENTO es la entidad estable ("Reglamento de Practicum"); cada vez
    # que se sube de nuevo se agrega una VERSION.
    c.execute(f"""CREATE TABLE IF NOT EXISTS documentos (
        id          INTEGER PRIMARY KEY NOT NULL,
        carrera_id  INTEGER NOT NULL REFERENCES carreras(id) ON DELETE CASCADE,
        nombre      TEXT NOT NULL,
        ambito      TEXT NOT NULL CHECK (ambito IN ('general', 'curso')),
        activo      INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
        vigencia    TEXT,           -- p. ej. "Periodo abril-agosto 2024 (historico)"
        {_fecha("creado_en")}
    )""")
    # dos documentos generales de una carrera no pueden llamarse igual. (Para
    # los de un curso lo comprueba el disparador de documento_curso.)
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ux_documento_general
        ON documentos (carrera_id, nombre) WHERE ambito = 'general'""")
    # el curso de un documento de ambito 'curso'. RESTRICT: no se elimina un
    # curso que tiene documentos (si el vinculo cayera en cascada, su material
    # pasaria a tratarse como normativa general).
    c.execute("""CREATE TABLE IF NOT EXISTS documento_curso (
        documento_id  INTEGER PRIMARY KEY NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,
        curso_id      INTEGER NOT NULL REFERENCES cursos(id) ON DELETE RESTRICT
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS documento_versiones (
        id            INTEGER PRIMARY KEY NOT NULL,
        documento_id  INTEGER NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,
        numero        INTEGER NOT NULL CHECK (numero >= 1),
        ruta          TEXT UNIQUE NOT NULL,
        fragmentos    INTEGER NOT NULL DEFAULT 0 CHECK (fragmentos >= 0),
        actor_id      INTEGER NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
        {_fecha("subido_en")},
        restaurada_de INTEGER,      -- dato informativo: numero de la version copiada
        UNIQUE (documento_id, numero)
    )""")

    # --- chat ---
    # resumen / resumen_hasta: memoria conversacional. Los mensajes antiguos
    # (los que ya no entran en la ventana reciente) se condensan en `resumen`;
    # `resumen_hasta` es una marca de avance: los mensajes con id menor o igual
    # ya estan resumidos (0 = ninguno todavia).
    c.execute(f"""CREATE TABLE IF NOT EXISTS conversaciones (
        id             INTEGER PRIMARY KEY NOT NULL,
        usuario_id     INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
        titulo         TEXT NOT NULL,
        {_fecha("iniciada_en")},
        resumen        TEXT,
        resumen_hasta  INTEGER NOT NULL DEFAULT 0
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS mensajes (
        id               INTEGER PRIMARY KEY NOT NULL,
        conversacion_id  INTEGER NOT NULL REFERENCES conversaciones(id) ON DELETE CASCADE,
        rol              TEXT NOT NULL CHECK (rol IN ('user', 'bot')),
        texto            TEXT NOT NULL,
        {_fecha("creado_en")}
    )""")
    # cita: mensaje -> version exacta del PDF -> pagina.
    # RESTRICT: no se puede borrar una version que respalda una respuesta.
    c.execute("""CREATE TABLE IF NOT EXISTS citas_mensaje (
        id                    INTEGER PRIMARY KEY NOT NULL,
        mensaje_id            INTEGER NOT NULL REFERENCES mensajes(id) ON DELETE CASCADE,
        documento_version_id  INTEGER NOT NULL
                              REFERENCES documento_versiones(id) ON DELETE RESTRICT,
        pagina                INTEGER NOT NULL CHECK (pagina >= 1),
        seccion               TEXT NOT NULL DEFAULT '',
        UNIQUE (mensaje_id, documento_version_id, pagina, seccion)
    )""")

    # --- analitica ---
    # consulta_eventos: lo UNICO que alimenta el panel de metricas. Datos
    # minimizados: categoria de un vocabulario cerrado (nucleo/categorias.py),
    # sin pregunta literal, sin usuario y con la fecha truncada al dia (para
    # que no se pueda cruzar por hora exacta con los mensajes del chat).
    # origen: 'chat' = consulta real; 'migracion' = derivada de la tabla
    # consultas de la v5; 'sintetico' = datos de demostracion.
    lista = ", ".join(f"'{k}'" for k in categorias.CLAVES)
    c.execute(f"""CREATE TABLE IF NOT EXISTS consulta_eventos (
        id            INTEGER PRIMARY KEY NOT NULL,
        carrera_id    INTEGER NOT NULL REFERENCES carreras(id) ON DELETE RESTRICT,
        modo          TEXT NOT NULL CHECK (modo IN ('general', 'curso', 'ambos')),
        categoria     TEXT NOT NULL CHECK (categoria IN ({lista})),
        con_respaldo  INTEGER NOT NULL CHECK (con_respaldo IN (0, 1)),
        origen        TEXT NOT NULL DEFAULT 'chat'
                      CHECK (origen IN ('chat', 'migracion', 'sintetico')),
        dia           DATE NOT NULL DEFAULT (date('now','localtime'))
                      CHECK (dia IS date(dia))
    )""")
    # el curso de una consulta hecha en modo 'curso' o 'ambos'. RESTRICT: no se
    # elimina un curso que tiene consultas registradas.
    c.execute("""CREATE TABLE IF NOT EXISTS evento_curso (
        evento_id  INTEGER PRIMARY KEY NOT NULL REFERENCES consulta_eventos(id) ON DELETE CASCADE,
        curso_id   INTEGER NOT NULL REFERENCES cursos(id) ON DELETE RESTRICT
    )""")

    # --- auditoria y configuracion ---
    # bitacora: quien hizo que y cuando (login, altas, bajas, documentos...)
    c.execute(f"""CREATE TABLE IF NOT EXISTS logs (
        id        INTEGER PRIMARY KEY NOT NULL,
        actor_id  INTEGER NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
        accion    TEXT NOT NULL,
        detalle   TEXT,
        {_fecha("creado_en")}
    )""")
    # parametros que antes estaban escritos en el codigo. tipo + minimo/maximo
    # permiten validar el valor antes de guardarlo.
    c.execute(f"""CREATE TABLE IF NOT EXISTS parametros (
        clave                     TEXT PRIMARY KEY NOT NULL,
        valor                     TEXT NOT NULL,
        tipo                      TEXT NOT NULL CHECK (tipo IN ('entero', 'decimal', 'texto')),
        minimo                    REAL,
        maximo                    REAL,
        descripcion               TEXT NOT NULL,
        actualizado_por_actor_id  INTEGER NOT NULL REFERENCES actores(id) ON DELETE RESTRICT,
        {_fecha("actualizado_en")}
    )""")

    # indices sobre las FK mas consultadas (aceleran los JOIN y filtros)
    for sql in (
        "CREATE INDEX IF NOT EXISTS ix_cursos_carrera ON cursos(carrera_id)",
        "CREATE INDEX IF NOT EXISTS ix_curso_docente_usuario ON curso_docente(usuario_id)",
        "CREATE INDEX IF NOT EXISTS ix_documento_curso ON documento_curso(curso_id)",
        "CREATE INDEX IF NOT EXISTS ix_versiones_doc ON documento_versiones(documento_id)",
        "CREATE INDEX IF NOT EXISTS ix_conv_usuario ON conversaciones(usuario_id)",
        "CREATE INDEX IF NOT EXISTS ix_mensajes_conv ON mensajes(conversacion_id)",
        "CREATE INDEX IF NOT EXISTS ix_logs_fecha ON logs(creado_en)",
        "CREATE INDEX IF NOT EXISTS ix_citas_mensaje ON citas_mensaje(mensaje_id)",
        "CREATE INDEX IF NOT EXISTS ix_citas_version ON citas_mensaje(documento_version_id)",
        "CREATE INDEX IF NOT EXISTS ix_eventos_carrera ON consulta_eventos(carrera_id, dia)",
        "CREATE INDEX IF NOT EXISTS ix_evento_curso ON evento_curso(curso_id)",
    ):
        c.execute(sql)
    if disparadores:
        _crear_disparadores(c)


def _crear_disparadores(c):
    """
    Reglas de integridad que una clave foranea sola no expresa. La base las
    exige aunque el codigo de la aplicacion falle:

      - el vinculo documento-curso solo existe para un documento de ambito
        'curso', con un curso de su misma carrera y sin repetir el nombre
        dentro del curso;
      - el vinculo evento-curso solo existe para una consulta que no es de
        modo 'general', con un curso de su misma carrera;
      - el vinculo actor-usuario solo existe para un actor de tipo 'usuario';
      - los vinculos no se modifican ni se quitan sueltos (solo desaparecen
        junto con la fila a la que pertenecen);
      - `ambito`, `modo`, `tipo`, la carrera y el nombre de un documento no
        cambian despues de creados;
      - solo se asigna a un curso a un DOCENTE que pertenece a su carrera.

    Lo que NO se puede exigir aqui: que una fila de ambito 'curso' TENGA su
    vinculo (la fila madre se inserta primero). Eso lo garantiza el codigo
    dentro de una transaccion y lo comprueba revisar_integridad().
    """
    def regla(nombre, cuando, *comprobaciones):
        cuerpo = " ".join(f"SELECT RAISE(ABORT, '{mensaje}') WHERE {condicion};"
                          for mensaje, condicion in comprobaciones)
        c.execute(f"CREATE TRIGGER IF NOT EXISTS {nombre} BEFORE {cuando} BEGIN {cuerpo} END")

    # --- documento_curso ---
    regla("trg_documento_curso_ins", "INSERT ON documento_curso",
          ("El vinculo exige un documento de ambito curso y un curso de su misma carrera.",
           """NOT EXISTS (SELECT 1 FROM documentos d JOIN cursos cu ON cu.carrera_id = d.carrera_id
                          WHERE d.id = NEW.documento_id AND cu.id = NEW.curso_id
                            AND d.ambito = 'curso')"""),
          ("Ya existe un documento con ese nombre en el curso.",
           """EXISTS (SELECT 1 FROM documento_curso dc JOIN documentos d ON d.id = dc.documento_id
                      WHERE dc.curso_id = NEW.curso_id
                        AND d.nombre = (SELECT nombre FROM documentos WHERE id = NEW.documento_id))"""))
    regla("trg_documento_curso_upd", "UPDATE ON documento_curso",
          ("El curso de un documento no se cambia.", "1"))
    regla("trg_documento_curso_del", "DELETE ON documento_curso",
          ("El vinculo con el curso solo se quita al eliminar el documento.",
           "EXISTS (SELECT 1 FROM documentos WHERE id = OLD.documento_id)"))
    regla("trg_documentos_fijo", "UPDATE OF carrera_id, nombre, ambito ON documentos",
          ("La carrera, el nombre y el ambito de un documento no cambian.",
           """NEW.carrera_id IS NOT OLD.carrera_id OR NEW.nombre IS NOT OLD.nombre
              OR NEW.ambito IS NOT OLD.ambito"""))

    # --- evento_curso ---
    regla("trg_evento_curso_ins", "INSERT ON evento_curso",
          ("El vinculo exige una consulta con curso y un curso de su misma carrera.",
           """NOT EXISTS (SELECT 1 FROM consulta_eventos e JOIN cursos cu ON cu.carrera_id = e.carrera_id
                          WHERE e.id = NEW.evento_id AND cu.id = NEW.curso_id
                            AND e.modo <> 'general')"""))
    regla("trg_evento_curso_upd", "UPDATE ON evento_curso",
          ("El curso de una consulta registrada no se cambia.", "1"))
    regla("trg_evento_curso_del", "DELETE ON evento_curso",
          ("El vinculo con el curso solo se quita al eliminar el evento.",
           "EXISTS (SELECT 1 FROM consulta_eventos WHERE id = OLD.evento_id)"))
    regla("trg_consulta_eventos_fijo", "UPDATE OF carrera_id, modo ON consulta_eventos",
          ("La carrera y el modo de una consulta registrada no cambian.",
           "NEW.carrera_id IS NOT OLD.carrera_id OR NEW.modo IS NOT OLD.modo"))

    # --- actores ---
    regla("trg_actor_usuario_ins", "INSERT ON actor_usuario",
          ("Solo un actor de tipo usuario se vincula con una cuenta.",
           "NOT EXISTS (SELECT 1 FROM actores WHERE id = NEW.actor_id AND tipo = 'usuario')"))
    regla("trg_actor_usuario_upd", "UPDATE ON actor_usuario",
          ("El vinculo entre un actor y su cuenta no se cambia.", "1"))
    regla("trg_actor_usuario_del", "DELETE ON actor_usuario",
          ("El vinculo con la cuenta solo se quita al eliminar la cuenta.",
           "EXISTS (SELECT 1 FROM usuarios WHERE id = OLD.usuario_id)"))
    regla("trg_actores_fijo", "UPDATE OF tipo ON actores",
          ("El tipo de un actor no cambia.", "NEW.tipo IS NOT OLD.tipo"))

    # --- curso_docente ---
    regla("trg_curso_docente_ins", "INSERT ON curso_docente",
          ("Solo se asigna un docente de la carrera del curso.",
           """NOT EXISTS (
                SELECT 1 FROM usuarios u
                JOIN roles r            ON r.id = u.rol_id
                JOIN usuario_carrera uc ON uc.usuario_id = u.id
                JOIN cursos cu          ON cu.carrera_id = uc.carrera_id
                WHERE u.id = NEW.usuario_id AND r.nombre = 'docente' AND cu.id = NEW.curso_id)"""))


# ---------- migraciones ----------
def _respaldar(version):
    """
    Copia consistente de sistema.db ANTES de migrarla (API de backup de SQLite,
    no una copia del archivo a medias). Devuelve la ruta del respaldo.
    """
    os.makedirs(RESPALDOS, exist_ok=True)
    destino = os.path.join(RESPALDOS, f"sistema_v{version}_{time.strftime('%Y%m%d_%H%M%S')}.db")
    origen, copia = sqlite3.connect(DB), sqlite3.connect(destino)
    try:
        origen.backup(copia)
    finally:
        copia.close()
        origen.close()
    print(f"[bd] Respaldo previo a la migracion: {destino}")
    return destino


def _version_en_disco():
    """(user_version, hay tablas) de la base que ya existe, o (0, False)."""
    if not os.path.exists(DB):
        return 0, False
    c = sqlite3.connect(DB)
    try:
        version = c.execute("PRAGMA user_version").fetchone()[0]
        hay = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0] > 0
    finally:
        c.close()
    return version, hay


def _recrear_v1():
    """El esquema v1 era otro modelo y solo tenia datos demo: se descarta."""
    print("[bd] Esquema v1 detectado: se recrea sistema.db.")
    c = sqlite3.connect(DB)
    try:
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' "
                              "AND name NOT LIKE 'sqlite_%'").fetchall():
            c.execute(f'DROP TABLE IF EXISTS "{t}"')
        c.execute("PRAGMA user_version = 0")
        c.commit()
    finally:
        c.close()


def _subir_a_v5(version):
    """Columnas que agregaron las versiones 3, 4 y 5 (cambios aditivos, en sitio)."""
    if version >= 5:
        return
    c = sqlite3.connect(DB)
    try:
        if version == 2:
            c.execute("ALTER TABLE documento_versiones ADD COLUMN restaurada_de INTEGER")
        if version in (2, 3):
            c.execute("ALTER TABLE conversaciones ADD COLUMN resumen TEXT")
            c.execute("ALTER TABLE conversaciones ADD COLUMN resumen_hasta INTEGER NOT NULL DEFAULT 0")
        c.execute("ALTER TABLE documentos ADD COLUMN vigencia TEXT")
        c.commit()
    finally:
        c.close()


def _migrar_a_v7(version):
    """
    Pasa una base v5 o v6 al esquema v7 SIN tocar el archivo original: la base
    nueva se arma en otro archivo, se llenan sus tablas desde la anterior y
    solo si supera las comprobaciones reemplaza a sistema.db. Si algo falla,
    la base original queda exactamente como estaba.

    Que cambia en los datos:
      - documentos.curso_id       -> documentos.ambito + fila en documento_curso
      - consulta_eventos.curso_id -> fila en evento_curso
      - subido_por / usuario_id / actualizado_por -> actor_id. Cada cuenta
        recibe su actor; lo que no tenia autor queda a nombre del actor
        'historico' (no se le atribuye a nadie lo que no se sabe quien hizo).
      - mensajes.citas (JSON) -> ya vive en citas_mensaje; el JSON se archiva.
      - consultas (legado v5)  -> se archiva; si la base era v5, de ella se
        derivan los eventos (categoria, sin pregunta ni usuario).
    Los `id` se conservan: ChromaDB guarda documento_id y version en cada
    fragmento, asi que el indice vectorial no cambia.
    """
    print(f"[bd] Migrando sistema.db de v{version} a v7 (claves sin valores nulos).")
    nueva, archivo_tmp = DB + ".v7", ARCHIVO + ".tmp"
    for ruta in (nueva, archivo_tmp):
        if os.path.exists(ruta):
            os.remove(ruta)
    n = sqlite3.connect(nueva)
    try:
        _crear_tablas(n, disparadores=False)     # los disparadores van al final
        n.execute("ATTACH DATABASE ? AS vieja", (DB,))

        def hay(tabla):
            return n.execute("SELECT 1 FROM vieja.sqlite_master WHERE type='table' AND name=?",
                             (tabla,)).fetchone() is not None

        def copiar(tabla, columnas, donde=""):
            if hay(tabla):
                n.execute(f"INSERT INTO {tabla} ({columnas}) SELECT {columnas} FROM vieja.{tabla} {donde}")

        copiar("facultades", "id, nombre")
        copiar("carreras", "id, facultad_id, nombre")
        copiar("cursos", "id, carrera_id, nombre")
        copiar("roles", "id, nombre")
        copiar("usuarios", "id, usuario, nombre, correo, password, rol_id, activo, creado_en")
        copiar("usuario_carrera", "usuario_id, carrera_id")
        copiar("curso_docente", "curso_id, usuario_id")
        if not hay("curso_docente"):
            # en la v2 un docente gestionaba todos los cursos de su carrera
            n.execute("""INSERT OR IGNORE INTO curso_docente (curso_id, usuario_id)
                         SELECT cu.id, u.id FROM usuarios u
                         JOIN roles r ON u.rol_id = r.id
                         JOIN usuario_carrera uc ON uc.usuario_id = u.id
                         JOIN cursos cu ON cu.carrera_id = uc.carrera_id
                         WHERE r.nombre = 'docente'""")
        copiar("sesiones", "token, usuario_id, creado_en, expira_en", "WHERE token IS NOT NULL")
        copiar("conversaciones", "id, usuario_id, titulo, iniciada_en, resumen, resumen_hasta")
        copiar("mensajes", "id, conversacion_id, rol, texto, creado_en")

        # actores: los fijos y uno por cada cuenta
        for tipo in ACTORES_FIJOS:
            n.execute("INSERT INTO actores (tipo) VALUES (?)", (tipo,))
        historico = n.execute("SELECT id FROM actores WHERE tipo='historico'").fetchone()[0]
        for (uid,) in n.execute("SELECT id FROM usuarios ORDER BY id").fetchall():
            _crear_actor(n, uid)

        def actor(columna):
            # `columna` va con el alias de su tabla (v.subido_por): sin alias, un nombre como
            # usuario_id se confundiria con la columna de actor_usuario dentro de la subconsulta
            return (f"IFNULL((SELECT au.actor_id FROM actor_usuario au WHERE au.usuario_id = {columna}), "
                    f"{historico})")

        # documentos: el curso pasa a la tabla de vinculo
        n.execute("""INSERT INTO documentos (id, carrera_id, nombre, ambito, activo, vigencia, creado_en)
                     SELECT id, carrera_id, nombre,
                            CASE WHEN curso_id IS NULL THEN 'general' ELSE 'curso' END,
                            activo, vigencia, creado_en
                     FROM vieja.documentos""")
        n.execute("""INSERT INTO documento_curso (documento_id, curso_id)
                     SELECT id, curso_id FROM vieja.documentos WHERE curso_id IS NOT NULL""")
        n.execute(f"""INSERT INTO documento_versiones
                      (id, documento_id, numero, ruta, fragmentos, actor_id, subido_en, restaurada_de)
                      SELECT v.id, v.documento_id, v.numero, v.ruta, v.fragmentos, {actor('v.subido_por')},
                             v.subido_en, v.restaurada_de
                      FROM vieja.documento_versiones v""")

        # citas: las normalizadas (v6) y, por si alguna quedo solo en el JSON, esas tambien
        copiar("citas_mensaje", "id, mensaje_id, documento_version_id, pagina, seccion")
        for mid, crudo in n.execute(
                "SELECT id, citas FROM vieja.mensajes WHERE citas IS NOT NULL").fetchall():
            try:
                citas = json.loads(crudo) or []
            except ValueError:
                continue
            for ci in citas:
                vid = _id(n, "SELECT id FROM documento_versiones WHERE documento_id=? AND numero=?",
                          (ci.get("documento_id"), ci.get("version")))
                if vid and isinstance(ci.get("pagina"), int) and ci["pagina"] >= 1:
                    n.execute("""INSERT OR IGNORE INTO citas_mensaje
                                 (mensaje_id, documento_version_id, pagina, seccion)
                                 VALUES (?,?,?,?)""", (mid, vid, ci["pagina"], ci.get("seccion") or ""))

        # analitica: un evento sin curso es, por definicion, de modo 'general'
        if hay("consulta_eventos"):
            n.execute("""INSERT INTO consulta_eventos (id, carrera_id, modo, categoria, con_respaldo, origen, dia)
                         SELECT id, carrera_id, CASE WHEN curso_id IS NULL THEN 'general' ELSE modo END,
                                categoria, con_respaldo, origen, dia
                         FROM vieja.consulta_eventos""")
            n.execute("""INSERT INTO evento_curso (evento_id, curso_id)
                         SELECT id, curso_id FROM vieja.consulta_eventos
                         WHERE curso_id IS NOT NULL AND modo <> 'general'""")
        elif hay("consultas"):                     # base v5: los eventos se derivan del legado
            for caid, cuid, modo, pregunta, respondida, creado in n.execute(
                    """SELECT carrera_id, curso_id, modo, pregunta, respondida, creado_en
                       FROM vieja.consultas ORDER BY id""").fetchall():
                _insertar_evento(n, caid, cuid, modo, categorias.clasificar(pregunta),
                                 respondida, "migracion", creado)

        if hay("logs"):
            n.execute(f"""INSERT INTO logs (id, actor_id, accion, detalle, creado_en)
                          SELECT l.id, {actor('l.usuario_id')}, l.accion, l.detalle, l.creado_en
                          FROM vieja.logs l""")
        if hay("parametros"):
            n.execute(f"""INSERT INTO parametros (clave, valor, tipo, minimo, maximo, descripcion,
                                                  actualizado_por_actor_id, actualizado_en)
                          SELECT p.clave, p.valor, p.tipo, p.minimo, p.maximo, p.descripcion,
                                 {actor('p.actualizado_por')}, p.actualizado_en
                          FROM vieja.parametros p WHERE p.clave IS NOT NULL""")

        _archivar_legado(n, archivo_tmp, hay)
        _crear_disparadores(n)
        n.execute(f"PRAGMA user_version = {VERSION_ESQUEMA}")
        n.commit()
        n.execute("DETACH DATABASE vieja")

        rotas = n.execute("PRAGMA foreign_key_check").fetchall()
        estado = n.execute("PRAGMA integrity_check").fetchone()[0]
        if rotas or estado != "ok":
            raise RuntimeError(f"La base migrada no supera las comprobaciones: {rotas or estado}")
    except Exception:
        n.close()
        for ruta in (nueva, archivo_tmp):
            if os.path.exists(ruta):
                os.remove(ruta)
        print("[bd] La migracion a v7 fallo: sistema.db queda como estaba.")
        raise
    n.close()
    if os.path.exists(archivo_tmp):
        os.replace(archivo_tmp, ARCHIVO)
        print(f"[bd] Datos de legado archivados en: {ARCHIVO}")
    os.replace(nueva, DB)
    print("[bd] Migracion a v7 completa.")


def _archivar_legado(n, destino, hay):
    """
    Lo que sale del esquema principal no se borra: se copia a un archivo
    SQLite aparte, sin relaciones, hasta que se defina su retencion.
      - consultas_v5: pregunta literal y usuario de cada consulta antigua.
      - mensajes_citas_json: copia en JSON de las citas de cada respuesta.
    Solo se crea el archivo si hay algo que guardar.
    """
    consultas = n.execute("""
        SELECT co.id, ca.nombre, cu.nombre, u.usuario, co.modo, co.pregunta, co.respondida, co.creado_en
        FROM vieja.consultas co
        LEFT JOIN vieja.carreras ca ON ca.id = co.carrera_id
        LEFT JOIN vieja.cursos cu   ON cu.id = co.curso_id
        LEFT JOIN vieja.usuarios u  ON u.id = co.usuario_id
        ORDER BY co.id""").fetchall() if hay("consultas") else []
    citas = n.execute("SELECT id, citas FROM vieja.mensajes WHERE citas IS NOT NULL ORDER BY id").fetchall()
    if not consultas and not citas:
        return
    a = sqlite3.connect(destino)
    try:
        a.execute("""CREATE TABLE consultas_v5 (id INTEGER, carrera TEXT, curso TEXT, usuario TEXT,
                     modo TEXT, pregunta TEXT, respondida INTEGER, creado_en TEXT)""")
        a.execute("CREATE TABLE mensajes_citas_json (mensaje_id INTEGER, citas TEXT)")
        a.executemany("INSERT INTO consultas_v5 VALUES (?,?,?,?,?,?,?,?)", consultas)
        a.executemany("INSERT INTO mensajes_citas_json VALUES (?,?)", citas)
        a.commit()
    finally:
        a.close()


# ---------- actores ----------
def _crear_actor(c, usuario_id):
    """Da de alta el actor de una cuenta (se llama al crear el usuario)."""
    aid = c.execute("INSERT INTO actores (tipo) VALUES ('usuario')").lastrowid
    c.execute("INSERT INTO actor_usuario (actor_id, usuario_id) VALUES (?,?)", (aid, usuario_id))
    return aid


def _actor(c, usuario=None, si_no_hay="sistema"):
    """
    id del actor de una accion: el de la cuenta `usuario` o, si no hay cuenta,
    el actor fijo indicado ('sistema' para tareas automaticas, 'anonimo' para
    alguien sin sesion).
    """
    if usuario:
        aid = _id(c, """SELECT au.actor_id FROM actor_usuario au
                        JOIN usuarios u ON u.id = au.usuario_id WHERE u.usuario=?""", (usuario,))
        if aid:
            return aid
    return _id(c, "SELECT id FROM actores WHERE tipo=?", (si_no_hay,))


# nombre que se muestra de un actor; requiere en el FROM los alias a (actores),
# au (actor_usuario) y u (usuarios)
_NOMBRE_ACTOR = """CASE a.tipo WHEN 'usuario'  THEN IFNULL(u.usuario, 'usuario eliminado')
                               WHEN 'sistema'  THEN 'sistema'
                               WHEN 'anonimo'  THEN 'sin sesión'
                               ELSE '—' END"""
_JOIN_ACTOR = """JOIN actores a             ON a.id = {columna}
                 LEFT JOIN actor_usuario au ON au.actor_id = a.id
                 LEFT JOIN usuarios u       ON u.id = au.usuario_id"""


def _insertar_evento(c, carrera_id, curso_id, modo, categoria, con_respaldo, origen="chat", dia=None):
    """
    Un evento de analitica y, si la consulta fue sobre un curso, su vinculo.
    Sin curso el modo es 'general' (igual que decide rag.modo_efectivo).
    """
    if not curso_id:
        modo = "general"
    eid = c.execute("""INSERT INTO consulta_eventos (carrera_id, modo, categoria, con_respaldo, origen, dia)
                       VALUES (?,?,?,?,?, IFNULL(date(?), date('now','localtime')))""",
                    (carrera_id, modo, categoria, int(bool(con_respaldo)), origen, dia)).lastrowid
    if modo != "general":
        c.execute("INSERT INTO evento_curso (evento_id, curso_id) VALUES (?,?)", (eid, curso_id))
    return eid


def _seed(c):
    """
    Datos iniciales:
    - roles fijos, la facultad por defecto y los actores fijos.
    - carreras y cursos que ya existan como carpetas en datos/docs/ (asi no
      se pierde la estructura creada antes, p. ej. el curso 'Practicum 2').
    (La primera cuenta de coordinacion la crea auth.py.)
    """
    for r in ROLES:
        c.execute("INSERT OR IGNORE INTO roles (nombre) VALUES (?)", (r,))
    for tipo in ACTORES_FIJOS:
        c.execute("INSERT INTO actores (tipo) SELECT ? WHERE NOT EXISTS "
                  "(SELECT 1 FROM actores WHERE tipo = ?)", (tipo, tipo))
    c.execute("INSERT OR IGNORE INTO facultades (nombre) VALUES (?)", (FACULTAD_POR_DEFECTO,))
    fid = c.execute("SELECT id FROM facultades WHERE nombre=?",
                    (FACULTAD_POR_DEFECTO,)).fetchone()[0]

    carreras_disco = [CARRERA_POR_DEFECTO]
    if os.path.isdir(DOCS):
        carreras_disco += [d for d in sorted(os.listdir(DOCS))
                           if os.path.isdir(os.path.join(DOCS, d))]
    for carrera in carreras_disco:
        c.execute("INSERT OR IGNORE INTO carreras (facultad_id, nombre) VALUES (?,?)",
                  (fid, carrera))
        cid = c.execute("SELECT id FROM carreras WHERE nombre=?", (carrera,)).fetchone()[0]
        cursos_dir = os.path.join(DOCS, carrera, "cursos")
        if os.path.isdir(cursos_dir):
            for curso in sorted(os.listdir(cursos_dir)):
                if os.path.isdir(os.path.join(cursos_dir, curso)):
                    c.execute("INSERT OR IGNORE INTO cursos (carrera_id, nombre) VALUES (?,?)",
                              (cid, curso))


def _importar_consultas_viejas(c):
    """
    Las consultas de la primera version vivian aisladas en datos/consultas.db.
    Si ese archivo existe, de cada fila se deriva un evento de analitica (su
    categoria, sin la pregunta) y el archivo se renombra para no importarlo dos
    veces. El archivo renombrado conserva los datos originales.
    """
    if not os.path.exists(CONSULTAS_VIEJA):
        return
    vieja = sqlite3.connect(CONSULTAS_VIEJA)
    try:
        filas = vieja.execute("SELECT ts, pregunta, respondida, ambito FROM consultas").fetchall()
    except sqlite3.Error:
        filas = []
    vieja.close()
    for ts, pregunta, respondida, ambito in filas:
        carrera, _, resto = (ambito or "").partition("|")
        caid = _id(c, "SELECT id FROM carreras WHERE nombre=?", (carrera,))
        if not caid or not pregunta:
            continue
        cuid = None
        if resto.startswith("curso:"):
            cuid = _id(c, "SELECT id FROM cursos WHERE carrera_id=? AND nombre=?", (caid, resto[6:]))
        _insertar_evento(c, caid, cuid, "ambos", categorias.clasificar(pregunta),
                         respondida, "migracion", ts)
    os.replace(CONSULTAS_VIEJA, CONSULTAS_VIEJA + ".migrada")


def _hay_rol_administrador():
    """True si la base en disco todavia tiene el rol administrador (linea base anterior)."""
    if not os.path.exists(DB):
        return False
    c = sqlite3.connect(DB)
    try:
        hay_roles = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roles'").fetchone()
        return bool(hay_roles) and c.execute(
            "SELECT 1 FROM roles WHERE nombre='administrador'").fetchone() is not None
    finally:
        c.close()


def _unificar_roles(c):
    """
    Linea base de tres roles: el administrador se integra en coordinacion.
    Quien era administrador conserva su cuenta, su contrasena y su rastro en la
    auditoria; pasa a ser coordinacion de todas las carreras existentes (antes
    trabajaba a nivel de sistema). No hace nada si la base ya tiene tres roles.
    """
    admin = _id(c, "SELECT id FROM roles WHERE nombre='administrador'", ())
    if not admin:
        return
    coord = _id(c, "SELECT id FROM roles WHERE nombre='coordinacion'", ())
    cuentas = c.execute("SELECT COUNT(*) FROM usuarios WHERE rol_id=?", (admin,)).fetchone()[0]
    c.execute("""INSERT OR IGNORE INTO usuario_carrera (usuario_id, carrera_id)
                 SELECT u.id, ca.id FROM usuarios u CROSS JOIN carreras ca WHERE u.rol_id=?""", (admin,))
    c.execute("UPDATE usuarios SET rol_id=? WHERE rol_id=?", (coord, admin))
    c.execute("DELETE FROM roles WHERE id=?", (admin,))
    print(f"[bd] Rol administrador integrado en coordinacion ({cuentas} cuenta(s) actualizada(s)).")


def inicializar():
    en_disco, hay_tablas = _version_en_disco()
    respaldada = False
    if hay_tablas and en_disco < 2:
        _recrear_v1()
    elif hay_tablas and en_disco < VERSION_ESQUEMA:
        _respaldar(en_disco)           # nunca se migra sin copia previa
        respaldada = True
        _subir_a_v5(en_disco)
        _migrar_a_v7(en_disco)
    if not respaldada and _hay_rol_administrador():
        _respaldar(en_disco)           # tampoco se unifican los roles sin copia previa
    with transaccion() as c:
        _crear_tablas(c)
        _seed(c)
        _unificar_roles(c)
        _importar_consultas_viejas(c)
        c.execute(f"PRAGMA user_version = {VERSION_ESQUEMA}")


# ---------- comprobaciones del esquema ----------
def claves_que_admiten_nulo():
    """
    Claves primarias o foraneas declaradas sin NOT NULL: ["tabla.columna", ...].
    En el esquema v7 debe devolver una lista vacia.
    """
    malas = []
    with transaccion() as c:
        tablas = [f[0] for f in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for t in tablas:
            columnas = {f[1]: f for f in c.execute(f'PRAGMA table_info("{t}")')}
            claves = {nombre for nombre, f in columnas.items() if f[5]}          # pk
            claves |= {f[3] for f in c.execute(f'PRAGMA foreign_key_list("{t}")')}  # fk
            malas += [f"{t}.{col}" for col in sorted(claves) if not columnas[col][3]]
    return malas


def revisar_integridad():
    """
    Reglas que la base no puede exigir sola (ver _crear_disparadores) y estado
    de las claves foraneas. Devuelve {problema: cantidad}; vacio = todo bien.
    """
    comprobaciones = {
        "documentos de curso sin su curso":
            """SELECT COUNT(*) FROM documentos d WHERE d.ambito = 'curso'
               AND NOT EXISTS (SELECT 1 FROM documento_curso WHERE documento_id = d.id)""",
        "consultas con curso sin su curso":
            """SELECT COUNT(*) FROM consulta_eventos e WHERE e.modo <> 'general'
               AND NOT EXISTS (SELECT 1 FROM evento_curso WHERE evento_id = e.id)""",
        "cuentas sin actor":
            """SELECT COUNT(*) FROM usuarios u
               WHERE NOT EXISTS (SELECT 1 FROM actor_usuario WHERE usuario_id = u.id)""",
        "documentos sin ninguna version":
            """SELECT COUNT(*) FROM documentos d
               WHERE NOT EXISTS (SELECT 1 FROM documento_versiones WHERE documento_id = d.id)""",
    }
    with transaccion() as c:
        problemas = {nombre: c.execute(sql).fetchone()[0] for nombre, sql in comprobaciones.items()}
        problemas["claves foraneas rotas"] = len(c.execute("PRAGMA foreign_key_check").fetchall())
    problemas["claves que admiten NULL"] = len(claves_que_admiten_nulo())
    return {nombre: n for nombre, n in problemas.items() if n}


# ---------- helpers de ids ----------
def _id(c, sql, params):
    fila = c.execute(sql, params).fetchone()
    return fila[0] if fila else None


def id_rol(nombre):
    with transaccion() as c:
        return _id(c, "SELECT id FROM roles WHERE nombre=?", (nombre,))


def id_usuario(usuario):
    with transaccion() as c:
        return _id(c, "SELECT id FROM usuarios WHERE usuario=?", (usuario,))


def id_carrera(nombre):
    with transaccion() as c:
        return _id(c, "SELECT id FROM carreras WHERE nombre=?", (nombre,))


def id_curso(carrera, curso):
    with transaccion() as c:
        return _id(c, """SELECT cu.id FROM cursos cu JOIN carreras ca ON cu.carrera_id = ca.id
                         WHERE ca.nombre=? AND cu.nombre=?""", (carrera, curso))


# ---------- estructura: facultades ----------
def facultades():
    """Facultades con sus carreras: [{nombre, carreras: [...]}]."""
    with transaccion() as c:
        filas = c.execute("""
            SELECT f.nombre, ca.nombre
            FROM facultades f LEFT JOIN carreras ca ON ca.facultad_id = f.id
            ORDER BY f.nombre, ca.nombre""").fetchall()
    salida = {}
    for fac, car in filas:
        salida.setdefault(fac, [])
        if car:
            salida[fac].append(car)
    return [{"nombre": f, "carreras": cs} for f, cs in salida.items()]


def crear_facultad(nombre):
    try:
        with transaccion() as c:
            c.execute("INSERT INTO facultades (nombre) VALUES (?)", (nombre,))
    except sqlite3.IntegrityError:
        raise ValueError("Esa facultad ya existe.")


# ---------- estructura: carreras ----------
def carreras():
    """Nombres de todas las carreras (orden alfabetico)."""
    with transaccion() as c:
        return [f[0] for f in c.execute("SELECT nombre FROM carreras ORDER BY nombre")]


def facultad_de(carrera):
    """Nombre de la facultad a la que pertenece una carrera."""
    with transaccion() as c:
        return _id(c, """SELECT f.nombre FROM carreras ca JOIN facultades f
                         ON ca.facultad_id = f.id WHERE ca.nombre=?""", (carrera,))


def crear_carrera(nombre, facultad=FACULTAD_POR_DEFECTO):
    """Alta de una carrera dentro de una facultad."""
    with transaccion() as c:
        fid = _id(c, "SELECT id FROM facultades WHERE nombre=?", (facultad,))
        if not fid:
            raise ValueError("Facultad no encontrada.")
        try:
            c.execute("INSERT INTO carreras (facultad_id, nombre) VALUES (?,?)", (fid, nombre))
        except sqlite3.IntegrityError:
            raise ValueError("Esa carrera ya existe.")


# ---------- estructura: cursos ----------
def cursos(carrera):
    """Nombres de los cursos de una carrera (JOIN cursos-carreras)."""
    with transaccion() as c:
        return [f[0] for f in c.execute("""
            SELECT cu.nombre FROM cursos cu JOIN carreras ca ON cu.carrera_id = ca.id
            WHERE ca.nombre = ? ORDER BY cu.nombre""", (carrera,))]


def crear_curso(carrera, nombre):
    """Alta de un curso dentro de una carrera. ValueError si ya existe."""
    cid = id_carrera(carrera)
    if not cid:
        raise ValueError("Carrera no encontrada.")
    try:
        with transaccion() as c:
            c.execute("INSERT INTO cursos (carrera_id, nombre) VALUES (?,?)", (cid, nombre))
    except sqlite3.IntegrityError:
        raise ValueError("Ese curso ya existe.")


def docentes_de_curso(carrera, curso):
    """Usuarios (docentes) asignados a un curso."""
    with transaccion() as c:
        return [f[0] for f in c.execute("""
            SELECT u.usuario FROM curso_docente cd
            JOIN usuarios u  ON cd.usuario_id = u.id
            JOIN cursos cu   ON cd.curso_id = cu.id
            JOIN carreras ca ON cu.carrera_id = ca.id
            WHERE ca.nombre=? AND cu.nombre=? ORDER BY u.usuario""", (carrera, curso))]


def asignar_docentes(carrera, curso, usuarios):
    """
    Reemplaza la lista de docentes de un curso. Cada uno debe tener rol
    docente y pertenecer a la carrera del curso.
    """
    cuid = id_curso(carrera, curso)
    if not cuid:
        raise ValueError("Curso no encontrado.")
    with transaccion() as c:
        ids = []
        for u in usuarios:
            fila = c.execute("""
                SELECT u.id FROM usuarios u
                JOIN roles r ON u.rol_id = r.id
                JOIN usuario_carrera uc ON uc.usuario_id = u.id
                JOIN carreras ca ON uc.carrera_id = ca.id
                WHERE u.usuario=? AND r.nombre='docente' AND ca.nombre=?""",
                (u, carrera)).fetchone()
            if not fila:
                raise ValueError(f"'{u}' no es docente de {carrera}.")
            ids.append(fila[0])
        c.execute("DELETE FROM curso_docente WHERE curso_id=?", (cuid,))
        c.executemany("INSERT INTO curso_docente (curso_id, usuario_id) VALUES (?,?)",
                      [(cuid, i) for i in ids])


def cursos_de_docente(usuario):
    """Cursos asignados a un docente: [{carrera, curso}]."""
    with transaccion() as c:
        filas = c.execute("""
            SELECT ca.nombre, cu.nombre FROM curso_docente cd
            JOIN usuarios u  ON cd.usuario_id = u.id
            JOIN cursos cu   ON cd.curso_id = cu.id
            JOIN carreras ca ON cu.carrera_id = ca.id
            WHERE u.usuario=? ORDER BY ca.nombre, cu.nombre""", (usuario,)).fetchall()
    return [{"carrera": f[0], "curso": f[1]} for f in filas]


# ---------- documentos y versiones ----------
# documento + su version vigente (la de numero mas alto) + su ambito
_SQL_DOC = """
    SELECT d.id, d.nombre, d.activo, v.numero, v.ruta, v.fragmentos, v.subido_en,
           (SELECT COUNT(*) FROM documento_versiones x WHERE x.documento_id = d.id),
           ca.nombre, cu.nombre, d.vigencia
    FROM documentos d
    JOIN documento_versiones v ON v.documento_id = d.id
    JOIN carreras ca ON d.carrera_id = ca.id
    LEFT JOIN documento_curso dc ON dc.documento_id = d.id
    LEFT JOIN cursos cu ON dc.curso_id = cu.id
    WHERE v.numero = (SELECT MAX(numero) FROM documento_versiones
                      WHERE documento_id = d.id)
"""


def _de_ambito(curso_id):
    """Filtro de ambito para _SQL_DOC: la normativa general, o un curso."""
    return (" AND dc.curso_id=?", [curso_id]) if curso_id else (" AND d.ambito='general'", [])


def _doc_dict(f):
    return {"id": f[0], "nombre": f[1], "activo": bool(f[2]), "version": f[3],
            "ruta": f[4], "fragmentos": f[5], "subido_en": f[6], "versiones": f[7],
            "carrera": f[8], "curso": f[9], "vigencia": f[10] or ""}


def documento(carrera, curso, nombre):
    """El documento (con su version vigente) de un ambito, o None."""
    caid = id_carrera(carrera)
    cuid = id_curso(carrera, curso) if curso else None
    if curso and not cuid:
        return None
    with transaccion() as c:
        ambito, params = _de_ambito(cuid)
        f = c.execute(_SQL_DOC + " AND d.carrera_id=? AND d.nombre=?" + ambito,
                      [caid, nombre] + params).fetchone()
    return _doc_dict(f) if f else None


def documento_por_id(doc_id):
    with transaccion() as c:
        f = c.execute(_SQL_DOC + " AND d.id=?", (doc_id,)).fetchone()
    return _doc_dict(f) if f else None


def documento_de_ruta(ruta):
    """El documento al que pertenece un archivo (de cualquier version), o None."""
    with transaccion() as c:
        doc_id = _id(c, "SELECT documento_id FROM documento_versiones WHERE ruta=?", (ruta,))
    return documento_por_id(doc_id) if doc_id else None


def documentos_de(carrera, curso=None):
    """Documentos de un ambito (global de la carrera, o de un curso), version vigente."""
    caid = id_carrera(carrera)
    if not caid:
        return []
    cuid = id_curso(carrera, curso) if curso else None
    if curso and not cuid:
        return []
    with transaccion() as c:
        ambito, params = _de_ambito(cuid)
        filas = c.execute(_SQL_DOC + " AND d.carrera_id=?" + ambito + " ORDER BY d.nombre",
                          [caid] + params).fetchall()
    return [_doc_dict(f) for f in filas]


def todos_los_documentos():
    """Todos los documentos con su version vigente (para reconciliar con ChromaDB)."""
    with transaccion() as c:
        return [_doc_dict(f) for f in c.execute(_SQL_DOC + " ORDER BY d.id")]


def registrar_version(carrera, curso, nombre, ruta, fragmentos, usuario=None,
                      restaurada_de=None):
    """
    Registra una nueva version de un documento. Si el documento no existe,
    lo crea (version 1) junto con su vinculo al curso, en la misma
    transaccion. Devuelve (id del documento, numero de version).
    `usuario` es quien la sube; sin usuario queda a nombre del actor 'sistema'
    (carga automatica de la carpeta de documentos).
    """
    caid = id_carrera(carrera)
    if not caid:
        raise ValueError("Carrera no encontrada.")
    cuid = id_curso(carrera, curso) if curso else None
    if curso and not cuid:
        raise ValueError("Curso no encontrado.")
    with transaccion() as c:
        ambito, params = _de_ambito(cuid)
        doc_id = _id(c, """SELECT d.id FROM documentos d
                           LEFT JOIN documento_curso dc ON dc.documento_id = d.id
                           WHERE d.carrera_id=? AND d.nombre=?""" + ambito, [caid, nombre] + params)
        if not doc_id:
            doc_id = c.execute("INSERT INTO documentos (carrera_id, nombre, ambito) VALUES (?,?,?)",
                               (caid, nombre, "curso" if cuid else "general")).lastrowid
            if cuid:
                c.execute("INSERT INTO documento_curso (documento_id, curso_id) VALUES (?,?)",
                          (doc_id, cuid))
        numero = 1 + (_id(c, "SELECT MAX(numero) FROM documento_versiones WHERE documento_id=?",
                          (doc_id,)) or 0)
        c.execute("""INSERT INTO documento_versiones
                     (documento_id, numero, ruta, fragmentos, actor_id, restaurada_de)
                     VALUES (?,?,?,?,?,?)""",
                  (doc_id, numero, ruta, fragmentos, _actor(c, usuario), restaurada_de))
    return doc_id, numero


def version_de(doc_id, numero):
    """
    Una version concreta de un documento (vigente o anterior) con su ambito:
    {id, documento_id, numero, ruta, nombre, carrera, curso}, o None.
    Con esto una cita abre SIEMPRE el archivo de la version que se uso.
    """
    with transaccion() as c:
        f = c.execute("""
            SELECT v.id, d.id, v.numero, v.ruta, d.nombre, ca.nombre, cu.nombre
            FROM documento_versiones v
            JOIN documentos d   ON v.documento_id = d.id
            JOIN carreras ca    ON d.carrera_id = ca.id
            LEFT JOIN documento_curso dc ON dc.documento_id = d.id
            LEFT JOIN cursos cu ON dc.curso_id = cu.id
            WHERE d.id=? AND v.numero=?""", (doc_id, numero)).fetchone()
    if not f:
        return None
    return {"id": f[0], "documento_id": f[1], "numero": f[2], "ruta": f[3],
            "nombre": f[4], "carrera": f[5], "curso": f[6]}


def respuestas_que_citan(doc_id):
    """Cuantas respuestas del chat citan alguna version de este documento."""
    with transaccion() as c:
        return _id(c, """SELECT COUNT(DISTINCT cm.mensaje_id) FROM citas_mensaje cm
                         JOIN documento_versiones v ON cm.documento_version_id = v.id
                         WHERE v.documento_id=?""", (doc_id,)) or 0


def quitar_version(doc_id, numero):
    """Deshace el registro de una version (la ingesta lo usa si algo falla a mitad)."""
    with transaccion() as c:
        c.execute("DELETE FROM documento_versiones WHERE documento_id=? AND numero=?", (doc_id, numero))
        if not _id(c, "SELECT 1 FROM documento_versiones WHERE documento_id=?", (doc_id,)):
            c.execute("DELETE FROM documentos WHERE id=?", (doc_id,))


def actualizar_fragmentos(doc_id, numero, fragmentos):
    """Al reindexar, actualiza cuantos fragmentos genero una version."""
    with transaccion() as c:
        c.execute("UPDATE documento_versiones SET fragmentos=? WHERE documento_id=? AND numero=?",
                  (fragmentos, doc_id, numero))


def mover_version(ruta_vieja, ruta_nueva):
    """Una version anterior se archiva en otra carpeta: se actualiza su ruta."""
    with transaccion() as c:
        c.execute("UPDATE documento_versiones SET ruta=? WHERE ruta=?", (ruta_nueva, ruta_vieja))


def versiones_de(doc_id):
    """Historial de versiones de un documento (la mas nueva primero)."""
    with transaccion() as c:
        filas = c.execute(f"""
            SELECT v.numero, v.ruta, v.fragmentos, v.subido_en, {_NOMBRE_ACTOR}, v.restaurada_de
            FROM documento_versiones v {_JOIN_ACTOR.format(columna="v.actor_id")}
            WHERE v.documento_id=? ORDER BY v.numero DESC""", (doc_id,)).fetchall()
    return [{"numero": f[0], "ruta": f[1], "fragmentos": f[2], "subido_en": f[3],
             "subido_por": f[4], "restaurada_de": f[5]} for f in filas]


def cambiar_estado_documento(doc_id, activo):
    with transaccion() as c:
        c.execute("UPDATE documentos SET activo=? WHERE id=?", (int(bool(activo)), doc_id))


def cambiar_vigencia(doc_id, vigencia):
    """Periodo o vigencia de la fuente (texto libre; vacio = sin indicar)."""
    with transaccion() as c:
        c.execute("UPDATE documentos SET vigencia=? WHERE id=?",
                  ((vigencia or "").strip() or None, doc_id))


def vigencias():
    """{id de documento: vigencia} de los documentos que la tienen indicada."""
    with transaccion() as c:
        return {f[0]: f[1] for f in c.execute(
            "SELECT id, vigencia FROM documentos WHERE vigencia IS NOT NULL")}


def borrar_documento(doc_id):
    """Borra el documento (sus versiones caen por CASCADE). Devuelve las rutas de sus archivos."""
    with transaccion() as c:
        rutas = [f[0] for f in c.execute(
            "SELECT ruta FROM documento_versiones WHERE documento_id=?", (doc_id,))]
        c.execute("DELETE FROM documentos WHERE id=?", (doc_id,))
    return rutas


# ---------- bitacora (logs) ----------
def log(accion, detalle="", usuario=None):
    """
    Anota en la bitacora quien hizo que. Sin `usuario`, la accion queda a
    nombre del actor 'anonimo': alguien sin sesion (p. ej. un ingreso fallido).
    """
    with transaccion() as c:
        c.execute("INSERT INTO logs (actor_id, accion, detalle) VALUES (?,?,?)",
                  (_actor(c, usuario, si_no_hay="anonimo"), accion, detalle))


def logs(limite=200):
    """Ultimas entradas de la bitacora."""
    with transaccion() as c:
        filas = c.execute(f"""
            SELECT l.creado_en, {_NOMBRE_ACTOR}, l.accion, IFNULL(l.detalle, '')
            FROM logs l {_JOIN_ACTOR.format(columna="l.actor_id")}
            ORDER BY l.id DESC LIMIT ?""", (limite,)).fetchall()
    return [{"fecha": f[0], "usuario": f[1], "accion": f[2], "detalle": f[3]} for f in filas]


# al importar el modulo se asegura el esquema y los datos iniciales
inicializar()
