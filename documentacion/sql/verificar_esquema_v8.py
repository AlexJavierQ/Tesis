# -*- coding: utf-8 -*-
"""
VERIFICADOR DEL ESQUEMA v8 (propuesta).

Crea el esquema en una base SQLite EN MEMORIA (no abre ni modifica
datos/sistema.db) y comprueba, regla por regla, lo que el documento del
modelo afirma:

  A. Estructura      sin NULL, claves, tipos estrictos, nombres, fechas
  B. Normalizacion   1FN, 2FN, 3FN y Boyce-Codd, a partir de las dependencias
                     funcionales declaradas en este archivo
  C. Datos validos   un recorrido completo que la base debe ACEPTAR
  D. Rechazos        operaciones incorrectas que la base debe RECHAZAR
  E. Integridad      comprobaciones globales de SQLite
  F. Comparacion     las mismas medidas sobre el esquema v7 actual

Uso:
    python documentacion/sql/verificar_esquema_v8.py
    python documentacion/sql/verificar_esquema_v8.py --salida informe.txt

Termina con codigo 0 solo si todas las comprobaciones pasan.

Alcance de la parte B: una herramienta no puede descubrir sola que un dato
depende de otro; eso lo decide quien disena. Lo que si comprueba es que, con
las dependencias declaradas (DEPENDENCIAS), cada tabla cumple las formas
normales y que las claves que resultan de esas dependencias son exactamente
las que la base exige (PRIMARY KEY y UNIQUE).
"""
import argparse
import io
import itertools
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = AQUI / "V8_ESQUEMA_PROPUESTO.sql"
EXTENSION = AQUI / "V8_EXTENSION_EXPERIENCIA_PROPUESTA.sql"

# ---------------------------------------------------------------------
# Dependencias funcionales declaradas: "determinante -> dependientes".
# Es el diccionario de datos escrito como reglas: de que depende cada dato.
# ---------------------------------------------------------------------
DEPENDENCIAS = {
    # estructura academica
    "facultades": ["id -> nombre", "nombre -> id"],
    "ambitos": ["id -> tipo"],
    "carreras": ["id -> facultad_id nombre", "nombre -> id"],
    "cursos": ["id -> carrera_id nombre activo", "carrera_id nombre -> id"],
    # identidad y actores
    "roles": ["id -> nombre", "nombre -> id"],
    "usuarios": ["id -> usuario nombre correo password rol_id activo creado_en",
                 "usuario -> id", "correo -> id"],
    "usuario_carrera": [],                       # toda la fila es la clave
    "curso_docente": [],
    "sesiones": ["token -> usuario_id creado_en expira_en"],
    "actores": ["id -> tipo"],
    "actor_usuario": ["actor_id -> usuario_id", "usuario_id -> actor_id"],
    # documentos
    "documentos": ["id -> ambito_id nombre activo creado_en", "ambito_id nombre -> id"],
    "documento_vigencias": ["documento_id -> descripcion"],
    "documento_versiones": ["id -> documento_id numero ruta fragmentos actor_id subido_en",
                            "documento_id numero -> id", "ruta -> id"],
    "version_restauraciones": ["documento_id numero -> numero_origen"],
    # conversaciones y citas
    "conversaciones": ["id -> usuario_id titulo iniciada_en"],
    "mensajes": ["id -> conversacion_id rol texto creado_en"],
    "conversacion_resumenes": ["conversacion_id -> texto hasta_mensaje_id"],
    "citas_mensaje": ["id -> mensaje_id documento_version_id pagina seccion",
                      "mensaje_id documento_version_id pagina seccion -> id"],
    # analitica
    "categorias": ["id -> clave nombre", "clave -> id", "nombre -> id"],
    "consulta_eventos": ["id -> ambito_id modo categoria_id con_respaldo origen dia"],
    # bitacora y configuracion
    "logs": ["id -> actor_id accion detalle creado_en"],
    "parametros": ["clave -> valor tipo descripcion actualizado_por_actor_id actualizado_en"],
    "parametro_rangos": ["clave -> minimo maximo"],
    # extension (solo propuesta)
    "ambito_presentaciones": ["ambito_id -> bienvenida actualizado_por_actor_id actualizado_en"],
    "ambito_preguntas_sugeridas": ["ambito_id orden -> texto", "ambito_id texto -> orden"],
    "conversacion_ambito": ["conversacion_id -> ambito_id modo"],
    "mensaje_valoraciones": ["mensaje_id -> util creado_en"],
    "valoracion_eventos": ["id -> ambito_id categoria_id util dia"],
}
TABLAS_EXTENSION = ("ambito_presentaciones", "ambito_preguntas_sugeridas", "conversacion_ambito",
                    "mensaje_valoraciones", "valoracion_eventos")

# Casos de control: disenos MAL normalizados que el verificador debe detectar.
# Sirven para comprobar que la herramienta no aprueba cualquier cosa.
CONTROLES = [
    ("documento con carrera y curso a la vez (como en el esquema v6)",
     "id carrera_id curso_id nombre",
     ["id -> carrera_id curso_id nombre", "curso_id -> carrera_id"], "3FN"),
    ("consulta que repite el nombre de su categoria",
     "id categoria_id categoria_nombre dia",
     ["id -> categoria_id categoria_nombre dia", "categoria_id -> categoria_nombre"], "3FN"),
    ("asignacion de docente que repite el nombre del docente",
     "curso_id usuario_id nombre_docente",
     ["usuario_id -> nombre_docente"], "2FN"),
]

# columnas permitidas en las tablas de estadisticas (minimizacion de datos)
EVENTOS = {
    "consulta_eventos": {"id", "ambito_id", "modo", "categoria_id", "con_respaldo", "origen", "dia"},
    "valoracion_eventos": {"id", "ambito_id", "categoria_id", "util", "dia"},
}
PERSONALES = ("usuarios", "conversaciones", "mensajes", "sesiones", "actores", "actor_usuario")


# ---------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------
class Informe:
    def __init__(self):
        self.lineas, self.ok, self.mal = [], 0, 0

    def titulo(self, texto):
        self.lineas += ["", texto, "-" * len(texto)]

    def nota(self, texto):
        self.lineas.append("        " + texto)

    def prueba(self, paso, descripcion, detalle=""):
        if paso:
            self.ok += 1
        else:
            self.mal += 1
        self.lineas.append(f"  [{'OK' if paso else 'FALLA'}] {descripcion}" + (f"  ->  {detalle}" if detalle else ""))
        return paso


def crear_base(con_extension=True):
    c = sqlite3.connect(":memory:")
    c.execute("PRAGMA foreign_keys = ON")
    c.executescript(BASE.read_text(encoding="utf-8"))
    if con_extension:
        c.executescript(EXTENSION.read_text(encoding="utf-8"))
    return c


def tablas(c):
    return [f[0] for f in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def columnas(c, tabla):
    """[(nombre, tipo, notnull, pk)]"""
    return [(f[1], f[2], f[3], f[5]) for f in c.execute(f"PRAGMA table_info({tabla})")]


def claves_ddl(c, tabla):
    """Conjuntos de columnas que la base obliga a ser unicos (PK y UNIQUE completos)."""
    claves = set()
    pk = frozenset(col for col, _, _, orden in columnas(c, tabla) if orden)
    if pk:
        claves.add(pk)
    for _, nombre, unico, _origen, parcial in c.execute(f"PRAGMA index_list({tabla})"):
        if unico and not parcial:
            claves.add(frozenset(f[2] for f in c.execute(f"PRAGMA index_info({nombre})")))
    return claves


def foraneas(c, tabla):
    """[(tabla_padre, [cols hija], [cols padre])] agrupadas por clave foranea."""
    grupos = {}
    for fid, _seq, padre, de, a, *_ in c.execute(f"PRAGMA foreign_key_list({tabla})"):
        g = grupos.setdefault(fid, (padre, [], []))
        g[1].append(de)
        g[2].append(a)
    return list(grupos.values())


# ---------------------------------------------------------------------
# teoria de la normalizacion
# ---------------------------------------------------------------------
def leer_df(reglas):
    salida = []
    for regla in reglas:
        izq, der = regla.split("->")
        salida.append((frozenset(izq.split()), frozenset(der.split())))
    return salida


def cierre(atributos, dfs):
    """Todo lo que se puede deducir a partir de `atributos`."""
    total = set(atributos)
    cambio = True
    while cambio:
        cambio = False
        for izq, der in dfs:
            if izq <= total and not der <= total:
                total |= der
                cambio = True
    return frozenset(total)


def subconjuntos(atributos):
    lista = sorted(atributos)
    for n in range(1, len(lista) + 1):
        for combo in itertools.combinations(lista, n):
            yield frozenset(combo)


def claves_candidatas(atributos, dfs):
    claves = []
    for x in subconjuntos(atributos):               # de menor a mayor: salen las minimas
        if cierre(x, dfs) == atributos and not any(k <= x for k in claves):
            claves.append(x)
    return set(claves)


def forma_normal(atributos, dfs):
    """Devuelve (forma alcanzada, lista de problemas). Revisa todas las dependencias implicadas."""
    atributos = frozenset(atributos)
    claves = claves_candidatas(atributos, dfs)
    primos = frozenset().union(*claves)
    falla_2fn, falla_3fn, falla_fnbc = [], [], []
    for x in subconjuntos(atributos):
        deducido = cierre(x, dfs) - x
        if not deducido or cierre(x, dfs) == atributos:
            continue                                  # trivial o x es superclave
        for a in sorted(deducido):
            texto = f"{' + '.join(sorted(x))} -> {a}"
            falla_fnbc.append(texto)
            if a not in primos:
                falla_3fn.append(texto)
                if any(x < k for k in claves):
                    falla_2fn.append(texto)
    if falla_2fn:
        return "1FN", falla_2fn, claves
    if falla_3fn:
        return "2FN", falla_3fn, claves
    if falla_fnbc:
        return "3FN", falla_fnbc, claves
    return "FNBC", [], claves


ORDEN = {"1FN": 1, "2FN": 2, "3FN": 3, "FNBC": 4}


# ---------------------------------------------------------------------
# A. estructura
# ---------------------------------------------------------------------
def medir_estructura(c):
    """Medidas comparables entre esquemas: (tablas, columnas, con_null [lista], estrictas, fk)."""
    con_null, total, n_fk = [], 0, 0
    nombres = tablas(c)
    estrictas = {f[1] for f in c.execute("PRAGMA table_list") if f[5]} if _tiene_strict(c) else set()
    for t in nombres:
        for col, _tipo, notnull, _pk in columnas(c, t):
            total += 1
            if not notnull:
                con_null.append(f"{t}.{col}")
        n_fk += len(foraneas(c, t))
    return {"tablas": len(nombres), "columnas": total, "con_null": con_null,
            "estrictas": len(estrictas & set(nombres)), "fk": n_fk}


def _tiene_strict(c):
    return sqlite3.sqlite_version_info >= (3, 37, 0)


def parte_a(c, inf):
    inf.titulo("A. ESTRUCTURA")
    nombres = tablas(c)
    m = medir_estructura(c)
    inf.prueba(m["tablas"] == 29, "El esquema tiene 24 tablas base y 5 de la extension propuesta",
               f"{m['tablas']} tablas, {m['columnas']} columnas, {m['fk']} claves foraneas")
    inf.prueba(not m["con_null"], "R2 - Ninguna columna admite NULL",
               f"{len(m['con_null'])} columnas con NULL" + (": " + ", ".join(m["con_null"]) if m["con_null"] else ""))

    sin_pk, pk_null = [], []
    for t in nombres:
        cols = columnas(c, t)
        if not any(pk for *_, pk in cols):
            sin_pk.append(t)
        pk_null += [f"{t}.{col}" for col, _, notnull, pk in cols if pk and not notnull]
    inf.prueba(not sin_pk, "Toda tabla tiene clave primaria", ", ".join(sin_pk))
    inf.prueba(not pk_null, "R1 - Ninguna columna de clave primaria admite NULL", ", ".join(pk_null))

    fk_null, fk_destino, fk_sin_indice, total_fk = [], [], [], 0
    for t in nombres:
        notnull = {col: nn for col, _, nn, _ in columnas(c, t)}
        indices = [tuple(f[2] for f in c.execute(f"PRAGMA index_info({i[1]})"))
                   for i in c.execute(f"PRAGMA index_list({t})")]
        pk = tuple(col for col, _, _, orden in sorted(columnas(c, t), key=lambda f: f[3]) if orden)
        if pk:
            indices.append(pk)
        for padre, de, a in foraneas(c, t):
            total_fk += 1
            fk_null += [f"{t}.{col}" for col in de if not notnull[col]]
            if frozenset(a) not in claves_ddl(c, padre):
                fk_destino.append(f"{t}({', '.join(de)}) -> {padre}({', '.join(a)})")
            unica_dentro = any(k <= set(de) for k in claves_ddl(c, t))
            if not unica_dentro and not any(set(i[:len(de)]) == set(de) for i in indices):
                fk_sin_indice.append(f"{t}({', '.join(de)})")
    inf.prueba(not fk_null, "R1 - Ninguna columna de clave foranea admite NULL",
               f"{total_fk} claves foraneas revisadas" + (": " + ", ".join(fk_null) if fk_null else ""))
    inf.prueba(not fk_destino, "Toda clave foranea apunta a una clave primaria o alterna completa",
               ", ".join(fk_destino))
    inf.prueba(not fk_sin_indice, "Toda clave foranea tiene un indice que la cubre", ", ".join(fk_sin_indice))

    estrictas = {f[1] for f in c.execute("PRAGMA table_list") if f[5]}
    no_estrictas = [t for t in nombres if t not in estrictas]
    inf.prueba(not no_estrictas, "R5 - Todas las tablas son STRICT (la base rechaza tipos equivocados)",
               ", ".join(no_estrictas))
    tipos = {tipo for t in nombres for _, tipo, _, _ in columnas(c, t)}
    inf.prueba(tipos <= {"INTEGER", "TEXT", "REAL"},
               "1FN - Todas las columnas son de un tipo simple (un solo valor por celda)",
               "tipos usados: " + ", ".join(sorted(tipos)))

    # nombres
    mal_nombre = [t for t in nombres if not re.fullmatch(r"[a-z][a-z0-9_]*", t)]
    for t in nombres:
        mal_nombre += [f"{t}.{col}" for col, *_ in columnas(c, t) if not re.fullmatch(r"[a-z][a-z0-9_]*", col)]
    inf.prueba(not mal_nombre, "Nombres en minusculas con guion bajo, sin tildes ni espacios", ", ".join(mal_nombre))
    mal_fk = []
    for t in nombres:
        for padre, de, a in foraneas(c, t):
            for col_hija, col_padre in zip(de, a):
                if col_padre == "id" and not (col_hija == "id" or col_hija.endswith("_id")):
                    mal_fk.append(f"{t}.{col_hija}")
    inf.prueba(not mal_fk, "Una columna que apunta al id de otra tabla termina en _id", ", ".join(mal_fk))

    # fechas
    sql = {f[0]: f[1] for f in c.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}
    mal_fecha, n_fechas = [], 0
    for t in nombres:
        compacto = re.sub(r"\s+", " ", sql[t])
        for col, tipo, _, _ in columnas(c, t):
            if col.endswith("_en") or col == "dia":
                n_fechas += 1
                funcion = "date" if col == "dia" else "datetime"
                if tipo != "TEXT" or f"{col} IS {funcion}({col})" not in compacto:
                    mal_fecha.append(f"{t}.{col}")
    inf.prueba(not mal_fecha, "R6 - Toda fecha se valida con el formato AAAA-MM-DD [HH:MM:SS]",
               f"{n_fechas} columnas de fecha" + (": " + ", ".join(mal_fecha) if mal_fecha else ""))

    # minimizacion
    for t, permitidas in EVENTOS.items():
        cols = {col for col, *_ in columnas(c, t)}
        padres = {padre for padre, _, _ in foraneas(c, t)}
        inf.prueba(cols == permitidas and not (padres & set(PERSONALES)),
                   f"Minimizacion - {t} no guarda pregunta, persona ni hora",
                   "columnas: " + ", ".join(sorted(cols)))
    return m


# ---------------------------------------------------------------------
# B. normalizacion
# ---------------------------------------------------------------------
def parte_b(c, inf):
    inf.titulo("B. NORMALIZACION (dependencias funcionales declaradas)")
    nombres = tablas(c)
    falta = sorted(set(nombres) - set(DEPENDENCIAS))
    sobra = sorted(set(DEPENDENCIAS) - set(nombres))
    inf.prueba(not falta and not sobra, "Todas las tablas tienen sus dependencias declaradas",
               ", ".join(falta + sobra))
    resumen = {}
    for t in nombres:
        if t not in DEPENDENCIAS:
            continue
        atributos = frozenset(col for col, *_ in columnas(c, t))
        dfs = leer_df(DEPENDENCIAS[t])
        usados = frozenset().union(*[i | d for i, d in dfs]) if dfs else frozenset()
        forma, problemas, claves = forma_normal(atributos, dfs)
        del_ddl = claves_ddl(c, t)
        minimas = {k for k in del_ddl if not any(o < k for o in del_ddl)}
        ampliadas = del_ddl - minimas
        coincide = claves == minimas and usados <= atributos
        resumen[t] = forma
        claves_txt = " | ".join("(" + ", ".join(sorted(k)) + ")" for k in sorted(claves, key=sorted))
        detalle = f"{forma}; claves: {claves_txt}"
        if ampliadas:
            detalle += "; ademas UNIQUE(" + ", ".join(sorted(next(iter(ampliadas)))) + ") como destino de una clave foranea compuesta"
        if problemas:
            detalle += "; problema: " + "; ".join(problemas[:3])
        if not coincide:
            detalle += "; LAS CLAVES DECLARADAS NO COINCIDEN CON LAS DE LA BASE"
        inf.prueba(forma == "FNBC" and coincide, t, detalle)
    inf.nota(f"{sum(1 for f in resumen.values() if f == 'FNBC')} de {len(resumen)} tablas en forma normal de Boyce-Codd "
             "(que incluye 1FN, 2FN y 3FN).")

    inf.titulo("B.2 CASOS DE CONTROL (disenos incorrectos que deben detectarse)")
    for descripcion, atributos, reglas, maximo in CONTROLES:
        forma, problemas, _ = forma_normal(frozenset(atributos.split()), leer_df(reglas))
        inf.prueba(ORDEN[forma] < ORDEN[maximo], f"Detecta: {descripcion}",
                   f"no alcanza la {maximo} (se queda en {forma}): {problemas[0]}")


# ---------------------------------------------------------------------
# C. datos validos
# ---------------------------------------------------------------------
VALIDOS = [
    ("una facultad", "INSERT INTO facultades (id, nombre) VALUES (1, 'Ingenierías y Arquitectura')"),
    ("una carrera con su ambito",
     "INSERT INTO ambitos (id, tipo) VALUES (1, 'carrera'); "
     "INSERT INTO carreras (id, facultad_id, nombre) VALUES (1, 1, 'computacion')"),
    ("dos cursos con su ambito",
     "INSERT INTO ambitos (id, tipo) VALUES (2, 'curso'), (3, 'curso'); "
     "INSERT INTO cursos (id, carrera_id, nombre) VALUES (2, 1, 'Practicum 1'), (3, 1, 'Practicum 2')"),
    ("usuarios de los tres roles",
     "INSERT INTO usuarios (id, usuario, nombre, correo, password, rol_id) VALUES "
     "(1, 'est1', 'Estudiante Uno', 'est1@ejemplo.edu.ec', 'hash', 1), "
     "(2, 'doc1', 'Docente Uno', 'doc1@ejemplo.edu.ec', 'hash', 2), "
     "(3, 'coo1', 'Coordinacion Uno', 'coo1@ejemplo.edu.ec', 'hash', 3); "
     "INSERT INTO usuario_carrera (usuario_id, carrera_id) VALUES (1, 1), (2, 1), (3, 1)"),
    ("un actor por cada cuenta",
     "INSERT INTO actores (id, tipo) VALUES (11, 'usuario'), (12, 'usuario'), (13, 'usuario'); "
     "INSERT INTO actor_usuario (actor_id, usuario_id) VALUES (11, 1), (12, 2), (13, 3)"),
    ("el docente queda a cargo de su curso", "INSERT INTO curso_docente (curso_id, usuario_id) VALUES (2, 2)"),
    ("una sesion", "INSERT INTO sesiones (token, usuario_id, expira_en) VALUES ('tok-1', 1, datetime('now', 'localtime', '+8 hours'))"),
    ("un documento general (de la carrera) y uno del curso",
     "INSERT INTO documentos (id, ambito_id, nombre) VALUES (1, 1, 'Reglamento.pdf'), (2, 2, 'Guia.pdf')"),
    ("el mismo nombre de archivo en otro curso", "INSERT INTO documentos (id, ambito_id, nombre) VALUES (3, 3, 'Guia.pdf')"),
    ("una nota de vigencia solo donde hace falta",
     "INSERT INTO documento_vigencias (documento_id, descripcion) VALUES (1, 'Periodo abril-agosto 2024 (histórico)')"),
    ("tres versiones de un documento; la tercera restaura la primera",
     "INSERT INTO documento_versiones (id, documento_id, numero, ruta, fragmentos, actor_id) VALUES "
     "(1, 2, 1, 'computacion/cursos/p1/Guia_v1.pdf', 40, 12), (2, 2, 2, 'computacion/cursos/p1/Guia_v2.pdf', 42, 12), "
     "(3, 2, 3, 'computacion/cursos/p1/Guia_v3.pdf', 40, 12), (4, 1, 1, 'computacion/global/Reglamento_v1.pdf', 90, 13); "
     "INSERT INTO version_restauraciones (documento_id, numero, numero_origen) VALUES (2, 3, 1)"),
    ("una conversacion con pregunta y respuesta",
     "INSERT INTO conversaciones (id, usuario_id, titulo) VALUES (1, 1, 'Horas de practicas'); "
     "INSERT INTO mensajes (id, conversacion_id, rol, texto) VALUES (1, 1, 'user', 'pregunta'), (2, 1, 'bot', 'respuesta')"),
    ("la respuesta cita una version y una pagina",
     "INSERT INTO citas_mensaje (mensaje_id, documento_version_id, pagina, seccion) VALUES (2, 3, 5, '2 Horas'), (2, 4, 12, '')"),
    ("el resumen de la conversacion", "INSERT INTO conversacion_resumenes (conversacion_id, texto, hasta_mensaje_id) VALUES (1, 'resumen', 2)"),
    ("consultas registradas: general, de curso y mixta",
     "INSERT INTO consulta_eventos (ambito_id, modo, categoria_id, con_respaldo) VALUES (1, 'general', 1, 1), (2, 'curso', 2, 1), (2, 'ambos', 7, 0)"),
    ("bitacora con y sin detalle",
     "INSERT INTO logs (actor_id, accion, detalle) VALUES (12, 'subir_documento', 'Guia.pdf v3'); "
     "INSERT INTO logs (actor_id, accion) VALUES (2, 'login_fallido')"),
    ("un parametro numerico con rango y uno de texto sin rango",
     "INSERT INTO parametros (clave, valor, tipo, descripcion, actualizado_por_actor_id) VALUES "
     "('top_k', '8', 'entero', 'Fragmentos por pregunta', 1), ('modelo_llm', 'modelo', 'texto', 'Modelo que redacta', 1); "
     "INSERT INTO parametro_rangos (clave, minimo, maximo) VALUES ('top_k', 1, 20)"),
    ("cerrar un curso sin borrarlo", "UPDATE cursos SET activo = 0 WHERE id = 3"),
    ("renombrar un curso", "UPDATE cursos SET nombre = 'Practicum 2 (2026)' WHERE id = 3"),
    ("extension: bienvenida y preguntas sugeridas del curso",
     "INSERT INTO ambito_presentaciones (ambito_id, bienvenida, actualizado_por_actor_id) VALUES (2, 'Hola, soy el asistente de Practicum 1.', 12); "
     "INSERT INTO ambito_preguntas_sugeridas (ambito_id, orden, texto) VALUES (2, 1, '¿Cuántas horas debo cumplir?'), (2, 2, '¿Qué formato tiene el informe?')"),
    ("extension: la conversacion recuerda su curso", "INSERT INTO conversacion_ambito (conversacion_id, ambito_id, modo) VALUES (1, 2, 'ambos')"),
    ("extension: valorar una respuesta",
     "INSERT INTO mensaje_valoraciones (mensaje_id, util) VALUES (2, 1); "
     "INSERT INTO valoracion_eventos (ambito_id, categoria_id, util) VALUES (2, 1, 1)"),
]


def parte_c(c, inf):
    inf.titulo("C. DATOS VALIDOS (la base debe aceptarlos)")
    for descripcion, sql in VALIDOS:
        try:
            c.executescript("BEGIN; " + sql + "; COMMIT;")
            inf.prueba(True, descripcion)
        except sqlite3.Error as e:
            c.execute("ROLLBACK") if c.in_transaction else None
            inf.prueba(False, descripcion, str(e))


# ---------------------------------------------------------------------
# D. rechazos
# ---------------------------------------------------------------------
RECHAZOS = [
    # --- sin NULL ---
    ("NULL en una clave primaria de texto", "INSERT INTO sesiones (token, usuario_id, expira_en) VALUES (NULL, 1, datetime('now','localtime','+1 hour'))"),
    ("NULL en una parte de una clave primaria compuesta", "INSERT INTO usuario_carrera (usuario_id, carrera_id) VALUES (1, NULL)"),
    ("NULL en la clave de un parametro", "INSERT INTO parametros (clave, valor, tipo, descripcion, actualizado_por_actor_id) VALUES (NULL, '1', 'texto', 'd', 1)"),
    ("NULL en una clave foranea (documento sin ambito)", "INSERT INTO documentos (ambito_id, nombre) VALUES (NULL, 'Suelto.pdf')"),
    ("NULL en un dato obligatorio (usuario sin correo)", "INSERT INTO usuarios (usuario, nombre, correo, password, rol_id) VALUES ('x', 'X', NULL, 'h', 1)"),
    ("NULL en el detalle de la bitacora", "INSERT INTO logs (actor_id, accion, detalle) VALUES (1, 'x', NULL)"),
    # --- claves foraneas ---
    ("documento de un ambito que no existe", "INSERT INTO documentos (ambito_id, nombre) VALUES (999, 'X.pdf')"),
    ("consulta con una categoria que no existe", "INSERT INTO consulta_eventos (ambito_id, modo, categoria_id, con_respaldo) VALUES (1, 'general', 99, 1)"),
    ("cita a una version que no existe", "INSERT INTO citas_mensaje (mensaje_id, documento_version_id, pagina) VALUES (2, 999, 1)"),
    ("version restaurada desde una version de OTRO documento", "INSERT INTO version_restauraciones (documento_id, numero, numero_origen) VALUES (1, 1, 0)"),
    ("version restaurada desde una version posterior", "INSERT INTO version_restauraciones (documento_id, numero, numero_origen) VALUES (2, 2, 3)"),
    ("resumen que marca un mensaje de otra conversacion",
     "INSERT INTO conversaciones (id, usuario_id, titulo) VALUES (2, 1, 'Otra'); "
     "INSERT INTO conversacion_resumenes (conversacion_id, texto, hasta_mensaje_id) VALUES (2, 'resumen', 2)"),
    # --- unicidad ---
    ("dos documentos con el mismo nombre en el mismo curso", "INSERT INTO documentos (ambito_id, nombre) VALUES (2, 'Guia.pdf')"),
    ("dos cursos con el mismo nombre en la carrera",
     "INSERT INTO ambitos (id, tipo) VALUES (50, 'curso'); INSERT INTO cursos (id, carrera_id, nombre) VALUES (50, 1, 'Practicum 1')"),
    ("dos versiones con el mismo numero", "INSERT INTO documento_versiones (documento_id, numero, ruta, actor_id) VALUES (2, 3, 'otra.pdf', 12)"),
    ("dos cuentas con el mismo correo", "INSERT INTO usuarios (usuario, nombre, correo, password, rol_id) VALUES ('est2', 'Otro', 'est1@ejemplo.edu.ec', 'h', 1)"),
    ("un segundo actor 'sistema'", "INSERT INTO actores (tipo) VALUES ('sistema')"),
    # --- dominios ---
    ("tipo de ambito fuera del vocabulario", "INSERT INTO ambitos (id, tipo) VALUES (60, 'facultad')"),
    ("rol que no es de la linea base", "INSERT INTO roles (id, nombre) VALUES (9, 'soporte')"),
    ("fecha mal escrita", "INSERT INTO logs (actor_id, accion, creado_en) VALUES (1, 'x', '03/12/2026')"),
    ("dia de consulta que no existe", "INSERT INTO consulta_eventos (ambito_id, modo, categoria_id, con_respaldo, dia) VALUES (1, 'general', 1, 1, '2026-02-31')"),
    ("texto donde va un numero (tabla STRICT)", "INSERT INTO documento_versiones (documento_id, numero, ruta, fragmentos, actor_id) VALUES (1, 2, 'r.pdf', 'muchos', 13)"),
    ("valor distinto de 0 o 1 en un dato de si/no", "UPDATE cursos SET activo = 2 WHERE id = 2"),
    ("pagina 0 en una cita", "INSERT INTO citas_mensaje (mensaje_id, documento_version_id, pagina) VALUES (2, 1, 0)"),
    ("rango con minimo mayor que el maximo",
     "INSERT INTO parametros (clave, valor, tipo, descripcion, actualizado_por_actor_id) VALUES ('p', '1', 'entero', 'd', 1); "
     "INSERT INTO parametro_rangos (clave, minimo, maximo) VALUES ('p', 9, 1)"),
    ("sesion que vence antes de empezar", "INSERT INTO sesiones (token, usuario_id, creado_en, expira_en) VALUES ('t2', 1, '2026-12-03 10:00:00', '2026-12-03 09:00:00')"),
    # --- reglas de los disparadores ---
    ("curso sobre un ambito de tipo carrera", "INSERT INTO cursos (id, carrera_id, nombre) VALUES (1, 1, 'Falso')"),
    ("carrera sobre un ambito de tipo curso",
     "INSERT INTO ambitos (id, tipo) VALUES (70, 'curso'); INSERT INTO carreras (id, facultad_id, nombre) VALUES (70, 1, 'falsa')"),
    ("cambiar el tipo de un ambito", "UPDATE ambitos SET tipo = 'carrera' WHERE id = 2"),
    ("mover un curso a otra carrera",
     "INSERT INTO ambitos (id, tipo) VALUES (80, 'carrera'); INSERT INTO carreras (id, facultad_id, nombre) VALUES (80, 1, 'otra'); "
     "UPDATE cursos SET carrera_id = 80 WHERE id = 2"),
    ("asignar a un curso a quien no es docente", "INSERT INTO curso_docente (curso_id, usuario_id) VALUES (2, 1)"),
    ("consulta en modo curso sobre una carrera", "INSERT INTO consulta_eventos (ambito_id, modo, categoria_id, con_respaldo) VALUES (1, 'curso', 1, 1)"),
    ("consulta en modo general sobre un curso", "INSERT INTO consulta_eventos (ambito_id, modo, categoria_id, con_respaldo) VALUES (2, 'general', 1, 1)"),
    ("mover un documento a otro ambito", "UPDATE documentos SET ambito_id = 3 WHERE id = 2"),
    ("vincular una cuenta con el actor 'sistema'",
     "INSERT INTO usuarios (id, usuario, nombre, correo, password, rol_id) VALUES (40, 'n', 'N', 'n@ejemplo.edu.ec', 'h', 1); "
     "INSERT INTO actor_usuario (actor_id, usuario_id) VALUES (1, 40)"),
    ("rango para un parametro de texto", "INSERT INTO parametro_rangos (clave, minimo, maximo) VALUES ('modelo_llm', 1, 2)"),
    ("cambiar el origen de una version restaurada", "UPDATE version_restauraciones SET numero_origen = 2 WHERE documento_id = 2 AND numero = 3"),
    # --- proteccion de la informacion historica ---
    ("eliminar un curso que tiene documentos", "DELETE FROM cursos WHERE id = 2"),
    ("eliminar una carrera que tiene cursos", "DELETE FROM carreras WHERE id = 1"),
    ("eliminar una version citada por una respuesta", "DELETE FROM documento_versiones WHERE id = 3"),
    ("eliminar una categoria con consultas registradas", "DELETE FROM categorias WHERE id = 1"),
    ("eliminar un actor con acciones en la bitacora", "DELETE FROM actores WHERE id = 12"),
    # --- extension ---
    ("extension: septima pregunta sugerida", "INSERT INTO ambito_preguntas_sugeridas (ambito_id, orden, texto) VALUES (2, 7, 'otra')"),
    ("extension: valorar un mensaje del estudiante", "INSERT INTO mensaje_valoraciones (mensaje_id, util) VALUES (1, 1)"),
    ("extension: valorar dos veces la misma respuesta", "INSERT INTO mensaje_valoraciones (mensaje_id, util) VALUES (2, 0)"),
    ("extension: cambiar una valoracion registrada", "UPDATE mensaje_valoraciones SET util = 0 WHERE mensaje_id = 2"),
    ("extension: conversacion en modo curso sobre una carrera",
     "INSERT INTO conversaciones (id, usuario_id, titulo) VALUES (3, 1, 'T'); "
     "INSERT INTO conversacion_ambito (conversacion_id, ambito_id, modo) VALUES (3, 1, 'curso')"),
]

# operaciones de borrado que SI deben funcionar y arrastrar lo que corresponde
CASCADAS = [
    ("al eliminar una conversacion se van sus mensajes, citas, resumen y valoraciones",
     "DELETE FROM conversaciones WHERE id = 1",
     "SELECT (SELECT COUNT(*) FROM mensajes) + (SELECT COUNT(*) FROM citas_mensaje) + "
     "(SELECT COUNT(*) FROM conversacion_resumenes) + (SELECT COUNT(*) FROM mensaje_valoraciones) + "
     "(SELECT COUNT(*) FROM conversacion_ambito)", 0),
    ("las estadisticas NO se borran con la conversacion (no estan ligadas a ella)",
     "SELECT 1", "SELECT COUNT(*) FROM consulta_eventos", 3),
    ("al eliminar una cuenta, su actor queda (sin datos personales) y la bitacora se conserva",
     "DELETE FROM usuarios WHERE id = 2",
     "SELECT (SELECT COUNT(*) FROM actores WHERE id = 12) + (SELECT COUNT(*) FROM logs WHERE actor_id = 12) "
     "+ (SELECT COUNT(*) FROM actor_usuario WHERE actor_id = 12)", 2),
    ("al eliminar un curso sin documentos ni consultas, desaparece tambien su ambito",
     "DELETE FROM documentos WHERE id = 3; DELETE FROM cursos WHERE id = 3",
     "SELECT (SELECT COUNT(*) FROM cursos WHERE id = 3) + (SELECT COUNT(*) FROM ambitos WHERE id = 3)", 0),
]


def parte_d(c, inf):
    inf.titulo("D. RECHAZOS (la base debe impedirlos)")
    for descripcion, sql in RECHAZOS:
        sentencias = [s.strip() for s in sql.split(";") if s.strip()]
        c.execute("SAVEPOINT prueba")
        try:
            motivo, rechazado = "", False
            for i, s in enumerate(sentencias):
                try:
                    c.execute(s)
                except sqlite3.IntegrityError as e:
                    # solo cuenta si falla la ULTIMA sentencia (las anteriores preparan el caso)
                    rechazado, motivo = i == len(sentencias) - 1, str(e)
                    if not rechazado:
                        motivo = "fallo la preparacion: " + motivo
                    break
            inf.prueba(rechazado, descripcion, motivo if rechazado else (motivo or "LA BASE LO ACEPTO"))
        finally:
            c.execute("ROLLBACK TO prueba")
            c.execute("RELEASE prueba")

    inf.titulo("D.2 BORRADOS QUE SI DEBEN FUNCIONAR")
    for descripcion, sql, consulta, esperado in CASCADAS:
        try:
            for s in [s.strip() for s in sql.split(";") if s.strip()]:
                c.execute(s)
            c.commit()
            valor = c.execute(consulta).fetchone()[0]
            inf.prueba(valor == esperado, descripcion, f"quedan {valor} (esperado {esperado})")
        except sqlite3.Error as e:
            c.rollback()
            inf.prueba(False, descripcion, str(e))


# ---------------------------------------------------------------------
# E. integridad global
# ---------------------------------------------------------------------
COMPLETITUD = [
    ("Todo ambito es exactamente una carrera o un curso",
     """SELECT COUNT(*) FROM ambitos a WHERE
        (SELECT COUNT(*) FROM carreras WHERE id = a.id) + (SELECT COUNT(*) FROM cursos WHERE id = a.id) <> 1
        OR (a.tipo = 'carrera') <> EXISTS (SELECT 1 FROM carreras WHERE id = a.id)"""),
    ("Todo parametro numerico tiene su rango",
     """SELECT COUNT(*) FROM parametros p WHERE p.tipo IN ('entero', 'decimal')
        AND NOT EXISTS (SELECT 1 FROM parametro_rangos WHERE clave = p.clave)"""),
    ("Todo actor de tipo usuario creado para una cuenta vigente conserva su vinculo",
     """SELECT COUNT(*) FROM actor_usuario au WHERE NOT EXISTS (SELECT 1 FROM actores WHERE id = au.actor_id AND tipo = 'usuario')"""),
]


def parte_e(c, inf):
    inf.titulo("E. INTEGRIDAD GLOBAL (despues de todas las pruebas)")
    c.execute("INSERT INTO facultades (id, nombre) VALUES (NULL, 'Facultad de prueba')")
    nulos = c.execute("SELECT COUNT(*) FROM facultades WHERE id IS NULL").fetchone()[0]
    nuevo = c.execute("SELECT id FROM facultades WHERE nombre = 'Facultad de prueba'").fetchone()[0]
    c.execute("DELETE FROM facultades WHERE nombre = 'Facultad de prueba'")
    c.commit()
    inf.prueba(nulos == 0 and isinstance(nuevo, int),
               "En una clave primaria numerica, SQLite asigna el numero: nunca se guarda NULL",
               f"se pidio NULL y se guardo el id {nuevo}")
    huerfanas = c.execute("PRAGMA foreign_key_check").fetchall()
    inf.prueba(not huerfanas, "PRAGMA foreign_key_check: ninguna clave foranea apunta a una fila inexistente",
               f"{len(huerfanas)} filas huerfanas")
    estado = c.execute("PRAGMA integrity_check").fetchone()[0]
    inf.prueba(estado == "ok", "PRAGMA integrity_check", estado)
    inf.prueba(c.execute("PRAGMA foreign_keys").fetchone()[0] == 1, "Las claves foraneas estan activas en la conexion")
    inf.prueba(c.execute("PRAGMA user_version").fetchone()[0] == 8, "La base queda marcada como esquema 8")
    for descripcion, consulta in COMPLETITUD:
        n = c.execute(consulta).fetchone()[0]
        inf.prueba(n == 0, descripcion, f"{n} casos")
    inf.nota("Estas tres consultas cubren lo unico que la base no puede exigir sola (que una fila")
    inf.nota("madre TENGA su fila hija): lo garantiza el codigo en una transaccion y aqui se revisa.")


# ---------------------------------------------------------------------
# F. comparacion con el esquema v7 actual
# ---------------------------------------------------------------------
def parte_f(inf, m8):
    inf.titulo("F. COMPARACION CON EL ESQUEMA v7 ACTUAL")
    raiz = AQUI.parent.parent
    try:
        os.environ.setdefault("PRACTICUM_DATOS", tempfile.mkdtemp(prefix="v7_solo_lectura_"))
        sys.path.insert(0, str(raiz))
        from nucleo import bd                      # solo se usa _crear_tablas sobre una base en memoria
        c7 = sqlite3.connect(":memory:")
        c7.execute("PRAGMA foreign_keys = ON")
        bd._crear_tablas(c7)
        m7 = medir_estructura(c7)
        c7.close()
    except Exception as e:                          # la comparacion es informativa
        inf.nota(f"No se pudo construir el esquema v7 para comparar: {e}")
        return
    base = crear_base(con_extension=False)
    mb = medir_estructura(base)
    base.close()
    inf.nota(f"{'':<34}{'v7 actual':>12}{'v8 base':>12}{'v8 + extension':>18}")
    for etiqueta, clave in (("Tablas", "tablas"), ("Columnas", "columnas"), ("Claves foraneas", "fk"),
                            ("Tablas STRICT", "estrictas")):
        inf.nota(f"{etiqueta:<34}{m7[clave]:>12}{mb[clave]:>12}{m8[clave]:>18}")
    inf.nota(f"{'Columnas que admiten NULL':<34}{len(m7['con_null']):>12}{len(mb['con_null']):>12}{len(m8['con_null']):>18}")
    inf.nota("Columnas del v7 que admiten NULL: " + ", ".join(m7["con_null"]))
    inf.prueba(len(mb["con_null"]) == 0 and len(m7["con_null"]) > 0,
               "El v8 elimina todas las columnas con NULL que quedaban en el v7",
               f"de {len(m7['con_null'])} a 0")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", help="archivo donde guardar el informe")
    args = ap.parse_args()
    inf = Informe()
    inf.lineas += ["VERIFICACION DEL ESQUEMA v8 (PROPUESTA)",
                   "=======================================",
                   f"SQLite {sqlite3.sqlite_version} - base temporal en memoria; no se abre datos/sistema.db",
                   f"Archivos: {BASE.name} + {EXTENSION.name}"]
    c = crear_base()
    m8 = parte_a(c, inf)
    parte_b(c, inf)
    parte_c(c, inf)
    parte_d(c, inf)
    parte_e(c, inf)
    c.close()
    parte_f(inf, m8)
    inf.lineas += ["", "RESULTADO", "---------",
                   f"  {inf.ok} comprobaciones correctas, {inf.mal} con falla."]
    texto = "\n".join(inf.lineas) + "\n"
    salida = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    salida.write(texto)
    salida.flush()
    if args.salida:
        Path(args.salida).write_text(texto, encoding="utf-8")
    return 0 if inf.mal == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
