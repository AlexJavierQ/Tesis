"""
Dos diagramas del modelo de datos, con el mismo estilo, para compararlos:

  modelo_bd_v6_anterior.png      el esquema anterior (v6): 7 claves foraneas
                                 admitian NULL (en rojo y con linea discontinua)
  modelo_bd_sql.png              el esquema v7: ninguna clave admite NULL

Fuentes: nucleo/bd.py (v6 en el commit e7b219e; v7 en la rama feat/esquema-v7)
y la matriz de requisitos (hojas "RF candidatos", "RNF candidatos" y "Trazabilidad").

Uso:  python documentacion/generar_modelo_bd.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

AQUI = Path(__file__).parent
ANCHO, CABECERA, FILA = 5.5, 0.85, 0.55
FRANJA = 0.5      # franja de requisitos bajo el titulo (solo en el modelo v7)

COLORES = {
    "academico": "#3d68d0",
    "acceso": "#2f7d9a",
    "documentos": "#2f9e78",
    "chat": "#7a5bc4",
    "analitica": "#b4532a",
    "legado": "#9ca3af",
    "bitacora": "#c8792b",
    "config": "#4b5563",
}
TINTA, TENUE, BORDE, LINEA = "#1f2937", "#6b7280", "#cbd2dc", "#475569"
ROJO, VERDE, VERDE_FONDO = "#c0392b", "#178a57", "#e4f5ec"


class Modelo:
    """Tablas, relaciones y geometria de un diagrama."""

    def __init__(self, tablas, paso, con_franja):
        self.tablas, self.paso = tablas, paso
        self.extra = FRANJA if con_franja else 0

    def caja(self, t):
        d = self.tablas[t]
        return d["col"] * self.paso, d["y"], ANCHO, CABECERA + self.extra + len(d["campos"]) * FILA

    def y_campo(self, t, campo):
        d = self.tablas[t]
        i = [c[0] for c in d["campos"]].index(campo)
        return d["y"] + CABECERA + self.extra + i * FILA + FILA / 2

    def clave(self, t, campo):
        return dict((c[0], c[2]) for c in self.tablas[t]["campos"])[campo]

    def borde(self, t, lado):
        x, y, w, h = self.caja(t)
        return {"izq": x, "der": x + w, "arr": y, "aba": y + h}[lado]

    def centro_x(self, t):
        x, _, w, _ = self.caja(t)
        return x + w / 2

    def puntos(self, hija, campo, padre, r):
        """
        Recorrido de una clave foranea, de la tabla hija a la tabla padre.
          {"v": 1}                         vertical entre los bordes de las dos tablas
          {"sale": lado, "en": y}          de la fila FK al borde opuesto del padre, a la altura y
          {... "carril": x}                igual, pero bajando o subiendo por un carril vertical en x
          {"camino": [(x, y), ...]}        recorrido libre
        """
        if "camino" in r:
            return r["camino"]
        if r.get("v"):
            x = self.centro_x(hija)
            arriba = self.caja(padre)[1] < self.caja(hija)[1]
            return [(x, self.borde(hija, "arr" if arriba else "aba")),
                    (x, self.borde(padre, "aba" if arriba else "arr"))]
        a = (self.borde(hija, r["sale"]), self.y_campo(hija, campo))
        llega = r.get("llega", "der" if r["sale"] == "izq" else "izq")
        b = (self.borde(padre, llega), r["en"] if r.get("en") is not None else a[1])
        if "carril" in r:
            return [a, (r["carril"], a[1]), (r["carril"], b[1]), b]
        return [a, b]


def dibujar_tabla(ax, m, nombre):
    x, y, w, h = m.caja(nombre)
    d = m.tablas[nombre]
    color = COLORES[d["grupo"]]
    nueva = d.get("nueva", False)
    ax.add_patch(FancyBboxPatch((x + 0.06, y + 0.08), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                fc="#e5e9f0", ec="none", zorder=1))
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                fc="white", ec=VERDE if nueva else BORDE, lw=2.2 if nueva else 1.2, zorder=2))
    ax.add_patch(FancyBboxPatch((x, y), w, CABECERA, boxstyle="round,pad=0,rounding_size=0.12",
                                fc=color, ec=color, zorder=3))
    ax.add_patch(plt.Rectangle((x, y + CABECERA - 0.15), w, 0.15, fc=color, ec="none", zorder=3))
    ax.text(x + w / 2, y + CABECERA / 2, nombre, ha="center", va="center",
            color="white", fontsize=12.5, fontweight="bold", zorder=4)
    if nueva:
        ax.text(x + w - 0.16, y + CABECERA / 2, "NUEVA", ha="right", va="center", color=VERDE,
                fontsize=7.4, fontweight="bold", zorder=5,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none"))
    if m.extra:      # de que requisitos nace la tabla
        ax.add_patch(plt.Rectangle((x + 0.02, y + CABECERA), w - 0.04, FRANJA, fc="#f1f5f9", ec="none", zorder=3))
        ax.text(x + 0.22, y + CABECERA + FRANJA / 2, d["rf"], ha="left", va="center", fontsize=8.9,
                fontweight="bold", color=color, zorder=4)
    for i, (campo, tipo, clave) in enumerate(d["campos"]):
        fy = y + CABECERA + m.extra + i * FILA
        ax.plot([x + 0.12, x + w - 0.12], [fy, fy], color="#e6e9ef", lw=0.8, zorder=3)
        nula = clave == "FK?"
        es_pk = "PK" in clave
        texto = f"{campo} : {tipo}" if tipo else campo
        ax.text(x + 0.22, fy + FILA / 2, texto, ha="left", va="center",
                fontsize=10.2 if len(texto) <= 27 else 8.7,
                color=ROJO if nula else (color if es_pk else (TENUE if clave else TINTA)),
                fontweight="bold" if clave else "normal", zorder=4)
        if clave:
            ax.text(x + w - 0.18, fy + FILA / 2, "FK · NULL" if nula else clave, ha="right", va="center",
                    fontsize=8.6, fontweight="bold",
                    color=ROJO if nula else (color if es_pk else TENUE), zorder=4)


def dibujar_relacion(ax, m, hija, campo, padre, r):
    pts = m.puntos(hija, campo, padre, r)
    nula = m.clave(hija, campo) == "FK?"
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=ROJO if nula else LINEA, lw=1.6,
            ls=(0, (5, 3)) if nula else "solid", zorder=1.5, solid_capstyle="round", solid_joinstyle="round")
    lado_hijo = r.get("card", "N")
    for origen, hacia, txt, tabla in ((pts[0], pts[1], lado_hijo, hija), (pts[-1], pts[-2], "1", padre)):
        dx, dy = hacia[0] - origen[0], hacia[1] - origen[1]
        n = max((dx * dx + dy * dy) ** 0.5, 1e-6)
        ux, uy = dx / n, dy / n
        sep, lado = (0.55, 0.34) if len(txt) > 1 else (0.38, 0.24)
        x, y, w, h = m.caja(tabla)
        candidatos = [(origen[0] + ux * sep - uy * lado * k, origen[1] + uy * sep + ux * lado * k) for k in (1, -1)]

        def fuera(c):                 # cuanto se aleja el punto de la caja de la tabla
            ex = max(x - c[0], 0, c[0] - (x + w))
            ey = max(y - c[1], 0, c[1] - (y + h))
            return round((ex * ex + ey * ey) ** 0.5, 3)
        px, py = max(candidatos, key=fuera)
        ax.text(px, py, txt, ha="center", va="center", fontsize=10, fontweight="bold",
                color=ROJO if nula else "#1d4ed8", zorder=5,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none"))


def lienzo(ancho, y_min, y_max):
    fig = plt.figure(figsize=((ancho + 1.2) * 0.62, (y_max - y_min) * 0.62), dpi=130)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-0.6, ancho + 0.6)
    ax.set_ylim(y_max, y_min)
    ax.axis("off")
    return fig, ax


def leyenda_grupos(ax, grupos, y, ancho):
    x = 0
    for g, txt in grupos:
        ax.add_patch(FancyBboxPatch((x, y - 0.22), 0.44, 0.44, boxstyle="round,pad=0,rounding_size=0.08",
                                    fc=COLORES[g], ec="none"))
        ax.text(x + 0.62, y, txt, va="center", fontsize=10.5, color=TINTA)
        x += ancho / len(grupos)


# =====================================================================
# A. ESQUEMA v6: el modelo anterior, con claves foraneas que admitian NULL
# =====================================================================
def t(col, y, grupo, campos, rf="", nueva=False):
    return {"col": col, "y": y, "grupo": grupo, "campos": campos, "rf": rf, "nueva": nueva}


P6 = 7.7
V6 = Modelo({
    "sesiones": t(0, 1.0, "acceso", [
        ("token", "TEXT", "PK"), ("usuario_id", "INTEGER", "FK"),
        ("creado_en", "DATETIME", ""), ("expira_en", "DATETIME", "")]),
    "logs": t(0, 5.0, "bitacora", [
        ("id", "INTEGER", "PK"), ("usuario_id", "INTEGER", "FK?"),
        ("accion", "TEXT", ""), ("detalle", "TEXT", ""), ("creado_en", "DATETIME", "")]),
    "parametros": t(0, 9.6, "config", [
        ("clave", "TEXT", "PK"), ("valor", "TEXT", ""), ("tipo", "TEXT", ""), ("minimo", "REAL", ""),
        ("maximo", "REAL", ""), ("descripcion", "TEXT", ""),
        ("actualizado_por", "INTEGER", "FK?"), ("actualizado_en", "DATETIME", "")]),
    "roles": t(1, 0.4, "acceso", [("id", "INTEGER", "PK"), ("nombre", "TEXT UNIQUE", "")]),
    "usuarios": t(1, 3.0, "acceso", [
        ("id", "INTEGER", "PK"), ("usuario", "TEXT UNIQUE", ""), ("nombre", "TEXT", ""),
        ("correo", "TEXT UNIQUE", ""), ("password", "TEXT (hash)", ""), ("rol_id", "INTEGER", "FK"),
        ("activo", "INTEGER (0/1)", ""), ("creado_en", "DATETIME", "")]),
    "conversaciones": t(1, 9.6, "chat", [
        ("id", "INTEGER", "PK"), ("usuario_id", "INTEGER", "FK"), ("titulo", "TEXT", ""),
        ("iniciada_en", "DATETIME", ""), ("resumen", "TEXT", ""), ("resumen_hasta", "INTEGER", "")]),
    "mensajes": t(1, 15.0, "chat", [
        ("id", "INTEGER", "PK"), ("conversacion_id", "INTEGER", "FK"), ("rol", "user | bot", ""),
        ("texto", "TEXT", ""), ("citas", "TEXT (JSON)", ""), ("creado_en", "DATETIME", "")]),
    "citas_mensaje": t(2, 15.0, "chat", [
        ("id", "INTEGER", "PK"), ("mensaje_id", "INTEGER", "FK"), ("documento_version_id", "", "FK"),
        ("pagina", "INTEGER", ""), ("seccion", "TEXT", "")]),
    "usuario_carrera": t(2, 2.2, "academico", [
        ("usuario_id", "INTEGER", "PK FK"), ("carrera_id", "INTEGER", "PK FK")]),
    "consultas": t(2, 5.2, "legado", [
        ("id", "INTEGER", "PK"), ("carrera_id", "INTEGER", "FK"), ("curso_id", "INTEGER", "FK?"),
        ("usuario_id", "INTEGER", "FK?"), ("modo", "TEXT", ""), ("pregunta", "TEXT", ""),
        ("respondida", "INTEGER (0/1)", ""), ("creado_en", "DATETIME", "")]),
    "curso_docente": t(2, 11.4, "academico", [
        ("curso_id", "INTEGER", "PK FK"), ("usuario_id", "INTEGER", "PK FK")]),
    "facultades": t(3, 0.4, "academico", [("id", "INTEGER", "PK"), ("nombre", "TEXT UNIQUE", "")]),
    "carreras": t(3, 3.4, "academico", [
        ("id", "INTEGER", "PK"), ("facultad_id", "INTEGER", "FK"), ("nombre", "TEXT UNIQUE", "")]),
    "cursos": t(3, 7.4, "academico", [
        ("id", "INTEGER", "PK"), ("carrera_id", "INTEGER", "FK"), ("nombre", "TEXT", "")]),
    "documentos": t(4, 4.4, "documentos", [
        ("id", "INTEGER", "PK"), ("carrera_id", "INTEGER", "FK"), ("curso_id", "INTEGER", "FK?"),
        ("nombre", "TEXT", ""), ("activo", "INTEGER (0/1)", ""), ("vigencia", "TEXT", ""),
        ("creado_en", "DATETIME", "")]),
    "documento_versiones": t(4, 10.4, "documentos", [
        ("id", "INTEGER", "PK"), ("documento_id", "INTEGER", "FK"), ("numero", "INTEGER", ""),
        ("ruta", "TEXT UNIQUE", ""), ("fragmentos", "INTEGER", ""), ("subido_por", "INTEGER", "FK?"),
        ("subido_en", "DATETIME", ""), ("restaurada_de", "INTEGER", "")]),
    "consulta_eventos": t(4, 16.6, "analitica", [
        ("id", "INTEGER", "PK"), ("carrera_id", "INTEGER", "FK"), ("curso_id", "INTEGER", "FK?"),
        ("modo", "TEXT", ""), ("categoria", "TEXT", ""), ("con_respaldo", "INTEGER (0/1)", ""),
        ("origen", "TEXT", ""), ("dia", "DATE", "")]),
}, P6, con_franja=False)

REL_V6 = [
    ("usuarios", "rol_id", "roles", {"v": 1}),
    ("sesiones", "usuario_id", "usuarios", {"sale": "der", "en": 4.125}),
    ("logs", "usuario_id", "usuarios", {"sale": "der", "en": 5.6}),
    ("parametros", "actualizado_por", "usuarios", {"sale": "der", "en": 7.1}),
    ("conversaciones", "usuario_id", "usuarios", {"v": 1}),
    ("mensajes", "conversacion_id", "conversaciones", {"v": 1}),
    ("usuario_carrera", "usuario_id", "usuarios", {"sale": "izq", "en": 4.125}),
    ("consultas", "usuario_id", "usuarios", {"sale": "izq", "en": 5.3}),
    ("curso_docente", "usuario_id", "usuarios", {"sale": "izq", "en": 6.4}),
    ("documento_versiones", "subido_por", "usuarios", {"sale": "izq", "en": 7.75, "carril": P6 + ANCHO + 0.3}),
    ("usuario_carrera", "carrera_id", "carreras", {"sale": "der", "en": 4.3}),
    ("consultas", "carrera_id", "carreras", {"sale": "der", "en": 5.3}),
    ("consultas", "curso_id", "cursos", {"sale": "der", "en": 8.3}),
    ("curso_docente", "curso_id", "cursos", {"sale": "der", "en": 9.3}),
    ("carreras", "facultad_id", "facultades", {"v": 1}),
    ("cursos", "carrera_id", "carreras", {"v": 1}),
    ("documentos", "carrera_id", "carreras", {"sale": "izq", "en": 4.9}),
    ("documentos", "curso_id", "cursos", {"sale": "izq", "en": 8.3}),
    ("documento_versiones", "documento_id", "documentos", {"v": 1}),
    ("citas_mensaje", "mensaje_id", "mensajes", {"sale": "izq", "en": 16.675}),
    ("citas_mensaje", "documento_version_id", "documento_versiones",
     {"sale": "der", "en": 15.2, "carril": 4 * P6 - 1.7}),
    ("consulta_eventos", "carrera_id", "carreras", {"sale": "izq", "en": 5.5, "carril": 4 * P6 - 0.75}),
    ("consulta_eventos", "curso_id", "cursos", {"sale": "izq", "en": 9.3, "carril": 4 * P6 - 1.2}),
]


def dibujar_v6():
    ancho = 4 * P6 + ANCHO
    fig, ax = lienzo(ancho, -2.4, 25.6)
    ax.text(ancho / 2, -1.2, "Modelo de datos anterior · esquema v6", ha="center", va="center",
            fontsize=18, fontweight="bold", color=TINTA)
    for hija, campo, padre, r in REL_V6:
        dibujar_relacion(ax, V6, hija, campo, padre, r)
    for nombre in V6.tablas:
        dibujar_tabla(ax, V6, nombre)

    ly = 23.2
    leyenda_grupos(ax, [("academico", "estructura académica"), ("acceso", "usuarios y acceso"),
                        ("documentos", "documentos y versiones"), ("chat", "chat y citas"),
                        ("analitica", "analítica minimizada"), ("legado", "legado v5 (sin uso)"),
                        ("bitacora", "bitácora"), ("config", "configuración")], ly, ancho)
    ax.plot([0, 1.4], [ly + 1.0, ly + 1.0], color=LINEA, lw=1.6)
    ax.text(1.6, ly + 1.0, "clave foránea obligatoria", va="center", fontsize=10.5, color=TINTA)
    ax.plot([7.0, 8.4], [ly + 1.0, ly + 1.0], color=ROJO, lw=1.6, ls=(0, (5, 3)))
    ax.text(8.6, ly + 1.0, "clave foránea que admite NULL", va="center", fontsize=10.5,
            color=ROJO, fontweight="bold")
    salida = AQUI / "modelo_bd_v6_anterior.png"
    fig.savefig(salida, facecolor="white")
    print("guardado", salida)


# =====================================================================
# B. ESQUEMA v7: normalizado, sin claves que admitan NULL
# =====================================================================
# Cuadricula de 5 columnas x 4 filas: cada fila empieza a la misma altura y las
# lineas van rectas o en angulo recto por los pasillos entre tablas.
P7 = 7.7
F1, F2, F3, F4 = 0.6, 5.9, 12.85, 18.7          # borde superior de cada fila
V7 = Modelo({
    # --- fila 1 ---
    "roles": t(0, F1, "acceso", [("id", "INTEGER", "PK"), ("nombre", "TEXT UNIQUE", "")]),
    "actor_usuario": t(1, F1, "acceso", [
        ("actor_id", "INTEGER", "PK FK"), ("usuario_id", "INTEGER UNIQUE", "FK")]),
    "facultades": t(2, F1, "academico", [("id", "INTEGER", "PK"), ("nombre", "TEXT UNIQUE", "")]),
    "logs": t(3, F1, "bitacora", [
        ("id", "INTEGER", "PK"), ("actor_id", "INTEGER", "FK"), ("accion", "TEXT", ""),
        ("detalle", "TEXT", ""), ("creado_en", "DATETIME", "")]),
    "actores": t(4, F1, "acceso", [("id", "INTEGER", "PK"), ("tipo", "TEXT", "")]),
    # --- fila 2 ---
    "usuarios": t(0, F2, "acceso", [
        ("id", "INTEGER", "PK"), ("usuario", "TEXT UNIQUE", ""), ("nombre", "TEXT", ""),
        ("correo", "TEXT UNIQUE", ""), ("password", "TEXT (hash)", ""), ("rol_id", "INTEGER", "FK"),
        ("activo", "INTEGER (0/1)", ""), ("creado_en", "DATETIME", "")]),
    "usuario_carrera": t(1, F2, "academico", [
        ("usuario_id", "INTEGER", "PK FK"), ("carrera_id", "INTEGER", "PK FK")]),
    "carreras": t(2, F2, "academico", [
        ("id", "INTEGER", "PK"), ("facultad_id", "INTEGER", "FK"), ("nombre", "TEXT UNIQUE", "")]),
    "documentos": t(3, F2, "documentos", [
        ("id", "INTEGER", "PK"), ("carrera_id", "INTEGER", "FK"), ("nombre", "TEXT", ""),
        ("ambito", "general | curso", ""), ("activo", "INTEGER (0/1)", ""), ("vigencia", "TEXT", ""),
        ("creado_en", "DATETIME", "")]),
    "documento_versiones": t(4, F2, "documentos", [
        ("id", "INTEGER", "PK"), ("documento_id", "INTEGER", "FK"), ("numero", "INTEGER", ""),
        ("ruta", "TEXT UNIQUE", ""), ("fragmentos", "INTEGER", ""), ("actor_id", "INTEGER", "FK"),
        ("subido_en", "DATETIME", ""), ("restaurada_de", "INTEGER", "")]),
    # --- fila 3 ---
    "conversaciones": t(0, F3, "chat", [
        ("id", "INTEGER", "PK"), ("usuario_id", "INTEGER", "FK"), ("titulo", "TEXT", ""),
        ("iniciada_en", "DATETIME", ""), ("resumen", "TEXT", ""), ("resumen_hasta", "INTEGER", "")]),
    "curso_docente": t(1, F3, "academico", [
        ("curso_id", "INTEGER", "PK FK"), ("usuario_id", "INTEGER", "PK FK")]),
    "cursos": t(2, F3, "academico", [
        ("id", "INTEGER", "PK"), ("carrera_id", "INTEGER", "FK"), ("nombre", "TEXT", "")]),
    "documento_curso": t(3, F3, "documentos", [
        ("documento_id", "INTEGER", "PK FK"), ("curso_id", "INTEGER", "FK")]),
    "citas_mensaje": t(4, F3, "documentos", [
        ("id", "INTEGER", "PK"), ("mensaje_id", "INTEGER", "FK"), ("documento_version_id", "INTEGER", "FK"),
        ("pagina", "INTEGER", ""), ("seccion", "TEXT", "")]),
    # --- fila 4 ---
    "mensajes": t(0, F4, "chat", [
        ("id", "INTEGER", "PK"), ("conversacion_id", "INTEGER", "FK"), ("rol", "user | bot", ""),
        ("texto", "TEXT", ""), ("creado_en", "DATETIME", "")]),
    "sesiones": t(1, F4, "acceso", [
        ("token", "TEXT", "PK"), ("usuario_id", "INTEGER", "FK"),
        ("creado_en", "DATETIME", ""), ("expira_en", "DATETIME", "")]),
    "evento_curso": t(2, F4, "analitica", [
        ("evento_id", "INTEGER", "PK FK"), ("curso_id", "INTEGER", "FK")]),
    "consulta_eventos": t(3, F4, "analitica", [
        ("id", "INTEGER", "PK"), ("carrera_id", "INTEGER", "FK"), ("modo", "general | curso | ambos", ""),
        ("categoria", "TEXT", ""), ("con_respaldo", "INTEGER (0/1)", ""),
        ("origen", "TEXT", ""), ("dia", "DATE", "")]),
    "parametros": t(4, F4, "config", [
        ("clave", "TEXT", "PK"), ("valor", "TEXT", ""), ("tipo", "TEXT", ""), ("minimo", "REAL", ""),
        ("maximo", "REAL", ""), ("descripcion", "TEXT", ""),
        ("actualizado_por_actor_id", "INTEGER", "FK"), ("actualizado_en", "DATETIME", "")]),
}, P7, con_franja=False)


def _c(col):
    """Borde izquierdo de una columna."""
    return col * P7


def _m(col):
    """Centro de una columna."""
    return col * P7 + ANCHO / 2


REL_V7 = [
    # columna de identidad: roles - usuarios - conversaciones - mensajes
    ("usuarios", "rol_id", "roles", {"v": 1}),
    ("conversaciones", "usuario_id", "usuarios", {"v": 1}),
    ("mensajes", "conversacion_id", "conversaciones", {"v": 1}),
    # lo que apunta a usuarios desde la segunda columna
    ("actor_usuario", "usuario_id", "usuarios",
     {"sale": "izq", "llega": "der", "en": 6.45, "carril": 6.6, "card": "0..1"}),
    ("usuario_carrera", "usuario_id", "usuarios", {"sale": "izq", "en": None}),
    ("curso_docente", "usuario_id", "usuarios", {"sale": "izq", "llega": "der", "en": 9.2, "carril": 7.0}),
    ("sesiones", "usuario_id", "usuarios", {"sale": "izq", "llega": "der", "en": 10.3, "carril": 6.2}),
    # columna academica: facultades - carreras - cursos
    ("carreras", "facultad_id", "facultades", {"v": 1}),
    ("cursos", "carrera_id", "carreras", {"v": 1}),
    ("usuario_carrera", "carrera_id", "carreras", {"sale": "der", "en": None}),
    ("curso_docente", "curso_id", "cursos", {"sale": "der", "en": None}),
    # documentos
    ("documentos", "carrera_id", "carreras", {"sale": "izq", "en": None}),
    ("documento_curso", "documento_id", "documentos", {"v": 1, "card": "0..1"}),
    ("documento_curso", "curso_id", "cursos", {"sale": "izq", "en": None}),
    ("documento_versiones", "documento_id", "documentos", {"sale": "izq", "en": None}),
    ("citas_mensaje", "documento_version_id", "documento_versiones", {"v": 1}),
    # la cita vuelve hasta su mensaje por el pasillo inferior
    ("citas_mensaje", "mensaje_id", "mensajes",
     {"camino": [(_c(4), F3 + 1.675), (_c(4) - 1.1, F3 + 1.675), (_c(4) - 1.1, 24.9),
                 (_m(0), 24.9), (_m(0), F4 + 3.6)]}),
    # analitica
    ("evento_curso", "curso_id", "cursos", {"v": 1}),
    ("evento_curso", "evento_id", "consulta_eventos", {"sale": "der", "en": None, "card": "0..1"}),
    ("consulta_eventos", "carrera_id", "carreras",
     {"camino": [(_c(3) + 0.6, F4), (_c(3) + 0.6, 17.9), (_c(3) - 1.1, 17.9),
                 (_c(3) - 1.1, 8.0), (_c(2) + ANCHO, 8.0)]}),
    # actores: quien hizo cada accion
    ("actor_usuario", "actor_id", "actores",
     {"camino": [(_m(1), F1), (_m(1), -0.4), (_m(4), -0.4), (_m(4), F1)], "card": "0..1"}),
    ("logs", "actor_id", "actores", {"sale": "der", "en": None}),
    ("documento_versiones", "actor_id", "actores", {"v": 1}),
    ("parametros", "actualizado_por_actor_id", "actores",
     {"sale": "der", "llega": "der", "en": 1.6, "carril": _c(4) + ANCHO + 0.8}),
]


def dibujar_v7():
    assert len(V7.tablas) == 20 and len(REL_V7) == 24
    ancho = 4 * P7 + ANCHO + 1.0
    fig, ax = lienzo(ancho, -2.5, 27.5)
    ax.text(ancho / 2, -1.6, "Modelo de datos normalizado · esquema v7", ha="center", va="center",
            fontsize=18, fontweight="bold", color=TINTA)
    for hija, campo, padre, r in REL_V7:
        dibujar_relacion(ax, V7, hija, campo, padre, r)
    for nombre in V7.tablas:
        dibujar_tabla(ax, V7, nombre)
    leyenda_grupos(ax, [("academico", "estructura académica"), ("acceso", "identidad y actores"),
                        ("documentos", "documentos, versiones y citas"), ("chat", "conversaciones"),
                        ("analitica", "analítica"), ("bitacora", "bitácora"),
                        ("config", "configuración")], 26.4, ancho)
    salida = AQUI / "modelo_bd_sql.png"
    fig.savefig(salida, facecolor="white")
    print("guardado", salida)


if __name__ == "__main__":
    dibujar_v6()
    dibujar_v7()
