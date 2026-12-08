"""
Diagramas del modelo de datos PROPUESTO (esquema v8), con el mismo estilo de
generar_modelo_bd.py:

  modelo_bd_v8_propuesto.png            24 tablas base, 29 claves foraneas
  modelo_bd_v8_extension_propuesta.png  5 tablas de la extension de experiencia

Fuente: documentacion/sql/V8_ESQUEMA_PROPUESTO.sql y
        documentacion/sql/V8_EXTENSION_EXPERIENCIA_PROPUESTA.sql

Uso:  python documentacion/generar_modelo_bd_v8.py
"""
from matplotlib.patches import FancyBboxPatch

from generar_modelo_bd import (ANCHO, AQUI, CABECERA, FILA, LINEA, TINTA, VERDE, Modelo, dibujar_relacion,
                               dibujar_tabla, leyenda_grupos, lienzo, t)

P = 7.7
F1, F2, F3, F4, F5 = 0.6, 5.9, 12.85, 18.7, 24.0     # borde superior de cada fila


def _c(col):
    """Borde izquierdo de una columna."""
    return col * P


def _m(col):
    """Centro de una columna."""
    return col * P + ANCHO / 2


def _y(fila, n):
    """Altura del centro del campo numero n (desde 0) de una tabla que empieza en `fila`."""
    return fila + CABECERA + n * FILA + FILA / 2


# =====================================================================
# A. ESQUEMA v8 BASE
# =====================================================================
V8 = Modelo({
    # --- fila 1 ---
    "roles": t(0, F1, "acceso", [("id", "INTEGER", "PK"), ("nombre", "TEXT UNIQUE", "")]),
    "actor_usuario": t(1, F1, "acceso", [
        ("actor_id", "INTEGER", "PK FK"), ("usuario_id", "INTEGER UNIQUE", "FK")]),
    "facultades": t(2, F1, "academico", [("id", "INTEGER", "PK"), ("nombre", "TEXT UNIQUE", "")]),
    "ambitos": t(3, F1, "academico", [("id", "INTEGER", "PK"), ("tipo", "carrera | curso", "")], nueva=True),
    "documentos": t(4, F1, "documentos", [
        ("id", "INTEGER", "PK"), ("ambito_id", "INTEGER", "FK"), ("nombre", "TEXT", ""),
        ("activo", "INTEGER (0/1)", ""), ("creado_en", "TEXT (fecha)", "")]),
    "actores": t(5, F1, "acceso", [("id", "INTEGER", "PK"), ("tipo", "TEXT", "")]),
    # --- fila 2 ---
    "usuarios": t(0, F2, "acceso", [
        ("id", "INTEGER", "PK"), ("usuario", "TEXT UNIQUE", ""), ("nombre", "TEXT", ""),
        ("correo", "TEXT UNIQUE", ""), ("password", "TEXT (hash)", ""), ("rol_id", "INTEGER", "FK"),
        ("activo", "INTEGER (0/1)", ""), ("creado_en", "TEXT (fecha)", "")]),
    "usuario_carrera": t(1, F2, "academico", [
        ("usuario_id", "INTEGER", "PK FK"), ("carrera_id", "INTEGER", "PK FK")]),
    "carreras": t(2, F2, "academico", [
        ("id", "INTEGER", "PK FK"), ("facultad_id", "INTEGER", "FK"), ("nombre", "TEXT UNIQUE", "")]),
    "consulta_eventos": t(3, F2, "analitica", [
        ("id", "INTEGER", "PK"), ("ambito_id", "INTEGER", "FK"), ("modo", "general | curso | ambos", ""),
        ("categoria_id", "INTEGER", "FK"), ("con_respaldo", "INTEGER (0/1)", ""),
        ("origen", "TEXT", ""), ("dia", "TEXT (fecha)", "")]),
    "documento_versiones": t(4, F2, "documentos", [
        ("id", "INTEGER", "PK"), ("documento_id", "INTEGER", "FK"), ("numero", "INTEGER", ""),
        ("ruta", "TEXT UNIQUE", ""), ("fragmentos", "INTEGER", ""), ("actor_id", "INTEGER", "FK"),
        ("subido_en", "TEXT (fecha)", "")]),
    "logs": t(5, F2, "bitacora", [
        ("id", "INTEGER", "PK"), ("actor_id", "INTEGER", "FK"), ("accion", "TEXT", ""),
        ("detalle", "TEXT", ""), ("creado_en", "TEXT (fecha)", "")]),
    # --- fila 3 ---
    "sesiones": t(0, F3, "acceso", [
        ("token", "TEXT", "PK"), ("usuario_id", "INTEGER", "FK"),
        ("creado_en", "TEXT (fecha)", ""), ("expira_en", "TEXT (fecha)", "")]),
    "curso_docente": t(1, F3, "academico", [
        ("curso_id", "INTEGER", "PK FK"), ("usuario_id", "INTEGER", "PK FK")]),
    "cursos": t(2, F3, "academico", [
        ("id", "INTEGER", "PK FK"), ("carrera_id", "INTEGER", "FK"), ("nombre", "TEXT", ""),
        ("activo", "INTEGER (0/1)", "")]),
    "categorias": t(3, F3, "analitica", [
        ("id", "INTEGER", "PK"), ("clave", "TEXT UNIQUE", ""), ("nombre", "TEXT UNIQUE", "")], nueva=True),
    "version_restauraciones": t(4, F3, "documentos", [
        ("documento_id", "INTEGER", "PK FK"), ("numero", "INTEGER", "PK FK"),
        ("numero_origen", "INTEGER", "FK")], nueva=True),
    "parametros": t(5, F3, "config", [
        ("clave", "TEXT", "PK"), ("valor", "TEXT", ""), ("tipo", "TEXT", ""), ("descripcion", "TEXT", ""),
        ("actualizado_por_actor_id", "INTEGER", "FK"), ("actualizado_en", "TEXT (fecha)", "")]),
    # --- fila 4 ---
    "conversaciones": t(0, F4, "chat", [
        ("id", "INTEGER", "PK"), ("usuario_id", "INTEGER", "FK"), ("titulo", "TEXT", ""),
        ("iniciada_en", "TEXT (fecha)", "")]),
    "mensajes": t(1, F4, "chat", [
        ("id", "INTEGER", "PK"), ("conversacion_id", "INTEGER", "FK"), ("rol", "user | bot", ""),
        ("texto", "TEXT", ""), ("creado_en", "TEXT (fecha)", "")]),
    "citas_mensaje": t(3, F4, "documentos", [
        ("id", "INTEGER", "PK"), ("mensaje_id", "INTEGER", "FK"), ("documento_version_id", "INTEGER", "FK"),
        ("pagina", "INTEGER", ""), ("seccion", "TEXT", "")]),
    "documento_vigencias": t(4, F4, "documentos", [
        ("documento_id", "INTEGER", "PK FK"), ("descripcion", "TEXT", "")], nueva=True),
    "parametro_rangos": t(5, F4, "config", [
        ("clave", "TEXT", "PK FK"), ("minimo", "REAL", ""), ("maximo", "REAL", "")], nueva=True),
    # --- fila 5 ---
    "conversacion_resumenes": t(1, F5, "chat", [
        ("conversacion_id", "INTEGER", "PK FK"), ("texto", "TEXT", ""),
        ("hasta_mensaje_id", "INTEGER", "FK")], nueva=True),
}, P, con_franja=False)

REL_V8 = [
    # identidad: roles - usuarios - sesiones; conversaciones sube por el pasillo izquierdo
    ("usuarios", "rol_id", "roles", {"v": 1}),
    ("sesiones", "usuario_id", "usuarios", {"v": 1}),
    ("conversaciones", "usuario_id", "usuarios",
     {"sale": "izq", "llega": "izq", "en": F2 + 4.4, "carril": -1.0}),
    ("actor_usuario", "usuario_id", "usuarios",
     {"sale": "izq", "llega": "der", "en": F2 + 0.45, "carril": ANCHO + 0.7, "card": "0..1"}),
    ("usuario_carrera", "usuario_id", "usuarios", {"sale": "izq", "en": None}),
    ("curso_docente", "usuario_id", "usuarios",
     {"sale": "izq", "llega": "der", "en": F2 + 3.6, "carril": ANCHO + 1.4}),
    # estructura academica: facultades - carreras - cursos, y su entidad generica (ambitos)
    ("carreras", "facultad_id", "facultades", {"v": 1}),
    ("cursos", "carrera_id", "carreras", {"v": 1}),
    ("usuario_carrera", "carrera_id", "carreras", {"sale": "der", "en": None}),
    ("curso_docente", "curso_id", "cursos", {"sale": "der", "en": None}),
    ("carreras", "id", "ambitos",
     {"sale": "der", "en": F1 + 1.05, "carril": _c(2) + ANCHO + 0.7, "card": "0..1"}),
    ("cursos", "id", "ambitos",
     {"sale": "der", "en": F1 + 1.6, "carril": _c(2) + ANCHO + 1.4, "card": "0..1"}),
    # lo que pertenece a un ambito
    ("documentos", "ambito_id", "ambitos", {"sale": "izq", "en": None}),
    ("consulta_eventos", "ambito_id", "ambitos", {"v": 1}),
    ("consulta_eventos", "categoria_id", "categorias", {"v": 1}),
    # documentos, versiones y citas
    ("documento_versiones", "documento_id", "documentos", {"v": 1}),
    ("documento_vigencias", "documento_id", "documentos",
     {"sale": "der", "llega": "der", "en": F1 + 2.6, "carril": _c(4) + ANCHO + 1.4, "card": "0..1"}),
    ("version_restauraciones", "documento_id", "documento_versiones", {"v": 1, "card": "0..1"}),
    ("version_restauraciones", "numero_origen", "documento_versiones",
     {"sale": "izq", "llega": "izq", "en": F2 + 4.42, "carril": _c(4) - 0.5}),
    ("citas_mensaje", "documento_version_id", "documento_versiones",
     {"sale": "der", "en": F2 + 3.6, "carril": _c(3) + ANCHO + 0.7}),
    ("citas_mensaje", "mensaje_id", "mensajes", {"sale": "izq", "en": None}),
    # conversaciones
    ("mensajes", "conversacion_id", "conversaciones", {"sale": "izq", "en": None}),
    ("conversacion_resumenes", "hasta_mensaje_id", "mensajes", {"v": 1, "card": "0..1"}),
    ("conversacion_resumenes", "conversacion_id", "conversaciones",
     {"camino": [(_c(1), _y(F5, 0)), (_m(0), _y(F5, 0)), (_m(0), F4 + CABECERA + 4 * FILA)], "card": "0..1"}),
    # actores: quien hizo cada accion
    ("actor_usuario", "actor_id", "actores",
     {"camino": [(_m(1), F1), (_m(1), -0.4), (_m(5), -0.4), (_m(5), F1)], "card": "0..1"}),
    ("documento_versiones", "actor_id", "actores",
     {"sale": "der", "en": F1 + 1.4, "carril": _c(4) + ANCHO + 0.7}),
    ("logs", "actor_id", "actores", {"v": 1}),
    ("parametros", "actualizado_por_actor_id", "actores",
     {"sale": "der", "llega": "der", "en": F1 + 1.0, "carril": _c(5) + ANCHO + 0.8}),
    ("parametro_rangos", "clave", "parametros", {"v": 1, "card": "0..1"}),
]

GRUPOS = [("academico", "estructura académica"), ("acceso", "identidad y actores"),
          ("documentos", "documentos, versiones y citas"), ("chat", "conversaciones"),
          ("analitica", "analítica"), ("bitacora", "bitácora"), ("config", "configuración")]


def tabla(ax, m, nombre):
    """Como dibujar_tabla, pero la marca NUEVA va sobre la caja (no tapa el nombre)."""
    d = m.tablas[nombre]
    nueva, d["nueva"] = d["nueva"], False
    dibujar_tabla(ax, m, nombre)
    d["nueva"] = nueva
    if nueva:
        x, y, w, h = m.caja(nombre)
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                    fc="none", ec=VERDE, lw=2.4, zorder=6))
        ax.text(x + w - 0.1, y - 0.3, "NUEVA", ha="right", va="center", color=VERDE,
                fontsize=8.6, fontweight="bold", zorder=6)


def nota_nuevas(ax, x, y, texto):
    ax.plot([x, x + 1.4], [y, y], color=VERDE, lw=2.2)
    ax.text(x + 1.6, y, texto, va="center", fontsize=10.5, color=TINTA)


def dibujar_v8():
    assert len(V8.tablas) == 24 and len(REL_V8) == 29
    ancho = 5 * P + ANCHO + 1.0
    fig, ax = lienzo(ancho, -2.6, 30.4)
    ax.set_xlim(-1.7, ancho + 0.6)                  # pasillo izquierdo para conversaciones -> usuarios
    ax.text(ancho / 2, -1.7, "Modelo de datos propuesto · esquema v8 (24 tablas, sin valores nulos)",
            ha="center", va="center", fontsize=18, fontweight="bold", color=TINTA)
    for hija, campo, padre, r in REL_V8:
        dibujar_relacion(ax, V8, hija, campo, padre, r)
    for nombre in V8.tablas:
        tabla(ax, V8, nombre)
    leyenda_grupos(ax, GRUPOS, 28.3, ancho)
    nota_nuevas(ax, 0, 29.4, "borde verde: tabla que no existía en el esquema v7")
    ax.plot([16.0, 17.4], [29.4, 29.4], color=LINEA, lw=1.6)
    ax.text(17.6, 29.4, "clave foránea obligatoria (ninguna admite NULL) · 1, N y 0..1: cuántas filas se relacionan",
            va="center", fontsize=10.5, color=TINTA)
    salida = AQUI / "modelo_bd_v8_propuesto.png"
    fig.savefig(salida, facecolor="white")
    print("guardado", salida)


# =====================================================================
# B. EXTENSION PROPUESTA (mejoras de experiencia)
# =====================================================================
G1, G2 = 0.6, 6.4
EXT = Modelo({
    # --- fila 1: tablas del esquema base a las que se conectan ---
    "actores": t(0, G1, "acceso", [("id", "INTEGER", "PK"), ("tipo", "TEXT", "")]),
    "ambitos": t(1, G1, "academico", [("id", "INTEGER", "PK"), ("tipo", "carrera | curso", "")]),
    "conversaciones": t(2, G1, "chat", [
        ("id", "INTEGER", "PK"), ("usuario_id", "INTEGER", "FK"), ("titulo", "TEXT", ""),
        ("iniciada_en", "TEXT (fecha)", "")]),
    "categorias": t(3, G1, "analitica", [
        ("id", "INTEGER", "PK"), ("clave", "TEXT UNIQUE", ""), ("nombre", "TEXT UNIQUE", "")]),
    "mensajes": t(4, G1, "chat", [
        ("id", "INTEGER", "PK"), ("conversacion_id", "INTEGER", "FK"), ("rol", "user | bot", ""),
        ("texto", "TEXT", ""), ("creado_en", "TEXT (fecha)", "")]),
    # --- fila 2: las cinco tablas de la extension ---
    "ambito_presentaciones": t(0, G2, "academico", [
        ("ambito_id", "INTEGER", "PK FK"), ("bienvenida", "TEXT", ""),
        ("actualizado_por_actor_id", "INTEGER", "FK"), ("actualizado_en", "TEXT (fecha)", "")], nueva=True),
    "ambito_preguntas_sugeridas": t(1, G2, "academico", [
        ("ambito_id", "INTEGER", "PK FK"), ("orden", "INTEGER (1 a 6)", "PK"), ("texto", "TEXT", "")], nueva=True),
    "conversacion_ambito": t(2, G2, "chat", [
        ("conversacion_id", "INTEGER", "PK FK"), ("ambito_id", "INTEGER", "FK"),
        ("modo", "general | curso | ambos", "")], nueva=True),
    "valoracion_eventos": t(3, G2, "analitica", [
        ("id", "INTEGER", "PK"), ("ambito_id", "INTEGER", "FK"), ("categoria_id", "INTEGER", "FK"),
        ("util", "INTEGER (0/1)", ""), ("dia", "TEXT (fecha)", "")], nueva=True),
    "mensaje_valoraciones": t(4, G2, "chat", [
        ("mensaje_id", "INTEGER", "PK FK"), ("util", "INTEGER (0/1)", ""),
        ("creado_en", "TEXT (fecha)", "")], nueva=True),
}, P, con_franja=False)

REL_EXT = [
    ("ambito_presentaciones", "actualizado_por_actor_id", "actores", {"v": 1}),
    ("ambito_presentaciones", "ambito_id", "ambitos",
     {"sale": "der", "en": G1 + 1.2, "carril": ANCHO + 1.1, "card": "0..1"}),
    ("ambito_preguntas_sugeridas", "ambito_id", "ambitos", {"v": 1}),
    ("conversacion_ambito", "conversacion_id", "conversaciones", {"v": 1, "card": "0..1"}),
    ("conversacion_ambito", "ambito_id", "ambitos",
     {"sale": "izq", "llega": "der", "en": G1 + 1.6, "carril": _c(2) - 1.4}),
    ("valoracion_eventos", "categoria_id", "categorias", {"v": 1}),
    ("valoracion_eventos", "ambito_id", "ambitos",
     {"camino": [(_c(3), _y(G2, 1)), (_c(3) - 0.8, _y(G2, 1)), (_c(3) - 0.8, G2 - 1.1),
                 (_c(2) - 0.7, G2 - 1.1), (_c(2) - 0.7, G1 + 1.1), (_c(1) + ANCHO, G1 + 1.1)]}),
    ("mensaje_valoraciones", "mensaje_id", "mensajes", {"v": 1, "card": "0..1"}),
]


def dibujar_extension():
    assert len(EXT.tablas) == 10 and len(REL_EXT) == 8
    ancho = 4 * P + ANCHO + 0.4
    fig, ax = lienzo(ancho, -2.6, 13.4)
    ax.text(ancho / 2, -1.7, "Extensión propuesta del esquema v8 · mejoras de experiencia (5 tablas)",
            ha="center", va="center", fontsize=18, fontweight="bold", color=TINTA)
    ax.text(ancho / 2, -0.75, "Fila superior: tablas del esquema base.  Fila inferior (borde verde): tablas "
            "que solo se crearían si se aprueba cada mejora.", ha="center", va="center", fontsize=11, color=TINTA)
    for hija, campo, padre, r in REL_EXT:
        dibujar_relacion(ax, EXT, hija, campo, padre, r)
    for nombre in EXT.tablas:
        tabla(ax, EXT, nombre)
    leyenda_grupos(ax, [("academico", "personalización del curso"), ("chat", "conversaciones"),
                        ("analitica", "analítica"), ("acceso", "actores")], 12.4, ancho)
    salida = AQUI / "modelo_bd_v8_extension_propuesta.png"
    fig.savefig(salida, facecolor="white")
    print("guardado", salida)


if __name__ == "__main__":
    dibujar_v8()
    dibujar_extension()
