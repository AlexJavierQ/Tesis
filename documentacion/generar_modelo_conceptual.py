"""
Modelo CONCEPTUAL del dominio: las entidades que piden los requisitos y como se
relacionan. No es el esquema de la base: no hay claves, tablas puente ni tablas
tecnicas. Cada entidad indica los requisitos funcionales (RF) de los que nace.

Fuente de los RF: matriz de requisitos (hoja "RF candidatos", alcance V1).

Uso:  python documentacion/generar_modelo_conceptual.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

SALIDA = Path(__file__).with_name("modelo_conceptual.png")

W, H, CAB = 5.2, 2.3, 0.82
COL = {"academico": "#3b62a3", "identidad": "#1f7799", "corpus": "#23806d",
       "chat": "#73579f", "analitica": "#ad6c3c"}
TINTA, TENUE, BORDE, LINEA = "#18263a", "#66727f", "#c9d1db", "#44546a"

# nombre: (x, y, grupo, atributos, requisitos, fuera_de_v1)
ENTIDADES = {
    "Facultad":     (6.6, 0.4, "academico", "nombre", "RF-23 · fuera de V1", True),
    "Carrera":      (14.4, 0.4, "academico", "nombre", "RF-02", False),
    "Rol":          (0.0, 5.8, "identidad", "cuatro roles fijos", "RF-22", False),
    "Usuario":      (6.6, 5.8, "identidad", "nombre, correo, activo", "RF-01 · RF-22", False),
    "Registro de consulta": (21.8, 5.8, "analitica", "categoría, con respaldo, día", "RF-21 · RF-17", False),
    "Documento":    (28.2, 5.8, "corpus", "nombre, vigencia, activo", "RF-14 · RF-16 · RF-20", False),
    "Versión":      (34.6, 5.8, "corpus", "número, archivo, fecha", "RF-15", False),
    "Curso":        (14.4, 11.2, "academico", "nombre", "RF-04 · RF-18", False),
    "Conversación": (4.0, 10.8, "chat", "título, fecha", "RF-03 · RF-09 (condicionado)", False),
    "Mensaje":      (4.0, 15.4, "chat", "pregunta o respuesta", "RF-03 · RF-07", False),
    "Cita":         (34.6, 15.4, "corpus", "página, sección", "RF-06 · RF-12", False),
}

# (punto A, punto B, cardinalidad en A, cardinalidad en B, verbo, posicion del verbo 0..1, punteada)
# el verbo de las lineas muy cortas se dibuja por encima de la linea
RELACIONES = [
    ((11.8, 1.55), (14.4, 1.55), "1", "N", "agrupa", 0.5, True),
    ((5.2, 6.95), (6.6, 6.95), "1", "N", "tiene", 0.5, False),
    ((11.0, 5.8), (14.4, 2.2), "N", "M", "pertenece a", 0.5, False),
    ((11.0, 8.1), (14.4, 11.8), "N", "M", "docente asignado a", 0.5, False),
    ((17.0, 2.7), (17.0, 11.2), "1", "N", "ofrece", 0.5, False),
    ((19.6, 2.3), (23.4, 5.8), "1", "N", "recibe", 0.52, False),
    ((19.6, 11.6), (23.4, 8.1), "0..1", "N", "recibe", 0.5, False),
    ((19.6, 1.3), (29.8, 5.8), "1", "N", "normativa general", 0.62, False),
    ((19.6, 12.6), (29.8, 8.1), "0..1", "N", "material del curso", 0.62, False),
    ((33.4, 6.95), (34.6, 6.95), "1", "N", "", 0.5, False),
    ((8.0, 8.1), (7.0, 10.8), "1", "N", "mantiene", 0.5, False),
    ((6.6, 13.1), (6.6, 15.4), "1", "N", "contiene", 0.5, False),
    ((9.2, 16.55), (34.6, 16.55), "1", "N", "se respalda con", 0.5, False),
    ((37.2, 8.1), (37.2, 15.4), "1", "N", "es citada en", 0.5, False),
]


def entidad(ax, nombre):
    x, y, grupo, attrs, rfs, fuera = ENTIDADES[nombre]
    color = COL[grupo]
    ax.add_patch(FancyBboxPatch((x + 0.08, y + 0.1), W, H, boxstyle="round,pad=0,rounding_size=0.16",
                                fc="#dfe5ec", ec="none", zorder=2))
    ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0,rounding_size=0.16",
                                fc="white", ec=color if fuera else BORDE, lw=1.6 if fuera else 1.2,
                                ls=(0, (5, 3)) if fuera else "solid", zorder=3))
    if not fuera:
        ax.add_patch(FancyBboxPatch((x, y), W, CAB, boxstyle="round,pad=0,rounding_size=0.16",
                                    fc=color, ec=color, zorder=4))
        ax.add_patch(plt.Rectangle((x, y + CAB - 0.18), W, 0.18, fc=color, ec="none", zorder=4))
    ax.text(x + W / 2, y + CAB / 2, nombre, ha="center", va="center", fontsize=14.5,
            fontweight="bold", color=color if fuera else "white", zorder=5)
    ax.text(x + W / 2, y + CAB + 0.42, attrs, ha="center", va="center", fontsize=10.4,
            color=TENUE, style="italic", zorder=5)
    ax.text(x + W / 2, y + CAB + 1.02, rfs, ha="center", va="center", fontsize=10.2,
            fontweight="bold", color=TENUE if fuera else color, zorder=5,
            bbox=dict(boxstyle="round,pad=0.3", fc="#f1f5f9", ec="none"))


def relacion(ax, a, b, ca, cb, verbo, pos, punteada):
    ax.plot([a[0], b[0]], [a[1], b[1]], color=LINEA, lw=1.9, zorder=1,
            ls=(0, (5, 3)) if punteada else "solid", solid_capstyle="round")
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = (dx * dx + dy * dy) ** 0.5
    ux, uy = dx / n, dy / n
    for p, txt, s in ((a, ca, 1), (b, cb, -1)):
        corta = n < 2.0
        sep = 0.32 if corta else (0.95 if len(txt) > 1 else 0.72)
        lado = 0.42 if corta else 0.36
        if verbo == "normativa general" and s == -1:   # esta etiqueta va del otro lado para no pisar la caja
            lado = -lado
        ax.text(p[0] + s * ux * sep - uy * lado, p[1] + s * uy * sep + ux * lado, txt, ha="center", va="center",
                fontsize=11, fontweight="bold", color="#1d4ed8", zorder=6,
                bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.92))
    if verbo:
        sube = 0.55 if n < 2.0 else 0
        ax.text(a[0] + dx * pos, a[1] + dy * pos - sube, verbo, ha="center", va="center", fontsize=10.6,
                color=TINTA, zorder=6, bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="#e1e6ec", lw=0.8))


def nota(ax, x, y, w, h, titulo, lineas):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.14",
                                fc="#f1f5f9", ec=BORDE, lw=1, zorder=2))
    ax.text(x + 0.35, y + 0.5, titulo, ha="left", va="center", fontsize=11, fontweight="bold",
            color="#1b3a57", zorder=3)
    for i, t in enumerate(lineas):
        ax.text(x + 0.35, y + 1.1 + i * 0.52, t, ha="left", va="center", fontsize=10, color=TINTA, zorder=3)


def main():
    x_min, y_min, ancho = -0.45, -2.25, 40.7
    alto = ancho * 9 / 16
    fig = plt.figure(figsize=(3840 / 200, 2160 / 200), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x_min, x_min + ancho)
    ax.set_ylim(y_min + alto, y_min)
    ax.axis("off")

    ax.text(0, -1.35, "Modelo conceptual · nace de los requisitos", ha="left", va="center",
            fontsize=21, fontweight="bold", color="#1b3a57")
    ax.text(0, -0.5, "10 entidades del dominio y 13 relaciones. Todavía no hay claves, tablas puente ni tablas técnicas.",
            ha="left", va="center", fontsize=11.5, color=TENUE)

    for r in RELACIONES:
        relacion(ax, *r)
    for e in ENTIDADES:
        entidad(ax, e)

    nota(ax, 30.6, 0.2, 9.2, 3.9, "Cómo leerlo", [
        "Cada caja indica los requisitos (RF) que la originan.",
        "1 — N: uno se relaciona con muchos.",
        "N — M: muchos con muchos.",
        "0..1: la relación es opcional.",
        "Línea punteada: previsto, fuera de la versión 1.",
    ])
    nota(ax, 24.8, 10.9, 9.0, 4.4, "Lo que agrega el modelo lógico", [
        "Tablas puente para N — M y para lo opcional.",
        "Sesiones de acceso (RF-01).",
        "Actores y bitácora de auditoría (RNF-03).",
        "Parámetros de configuración.",
        "Claves primarias, foráneas y restricciones.",
        "El registro de consulta no guarda texto ni usuario.",
    ])

    x = 0
    for g, txt in (("academico", "Estructura académica"), ("identidad", "Identidad"),
                   ("corpus", "Documentos y citas"), ("chat", "Conversaciones"),
                   ("analitica", "Análisis de consultas")):
        ax.add_patch(FancyBboxPatch((x, 19.55), 0.44, 0.42, boxstyle="round,pad=0,rounding_size=0.08",
                                    fc=COL[g], ec="none"))
        ax.text(x + 0.62, 19.76, txt, va="center", fontsize=10.6, color=TINTA)
        x += 0.62 + 0.175 * len(txt) + 1.2

    fig.savefig(SALIDA, facecolor="white")
    print("guardado", SALIDA)


if __name__ == "__main__":
    main()
