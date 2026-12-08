# -*- coding: utf-8 -*-
"""
ENSAYO de migracion del esquema v7 al esquema v8 (propuesta).

Comprueba que los datos que hoy existen CABEN en el modelo nuevo sin perder
nada. NO migra nada de verdad:

  1. abre datos/sistema.db en modo SOLO LECTURA y la copia a memoria;
  2. crea el esquema v8 en otra base en memoria;
  3. pasa los datos de una a otra y compara cuantas filas hay en cada lado.

Al terminar no queda ningun archivo: la base real no se toca.

Uso:
    python documentacion/sql/ensayar_migracion_v8.py [--origen ruta/sistema.db] [--salida informe.txt]
"""
import argparse
import io
import sqlite3
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
BASE = AQUI / "V8_ESQUEMA_PROPUESTO.sql"


def copia_en_memoria(ruta):
    origen = sqlite3.connect("file:" + str(ruta).replace("\\", "/") + "?mode=ro", uri=True)
    copia = sqlite3.connect(":memory:")
    origen.backup(copia)
    origen.close()
    return copia


def uno(c, sql, *p):
    return c.execute(sql, p).fetchone()[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origen", default=str(RAIZ / "datos" / "sistema.db"))
    ap.add_argument("--salida")
    args = ap.parse_args()
    lineas, fallas = [], 0

    def di(texto=""):
        lineas.append(texto)

    def prueba(paso, texto, detalle=""):
        nonlocal fallas
        fallas += 0 if paso else 1
        di(f"  [{'OK' if paso else 'FALLA'}] {texto}" + (f"  ->  {detalle}" if detalle else ""))

    v7 = copia_en_memoria(args.origen)
    version = uno(v7, "PRAGMA user_version")
    di("ENSAYO DE MIGRACION v7 -> v8 (PROPUESTA)")
    di("========================================")
    di(f"Origen: copia en memoria de {Path(args.origen).name} (abierta en solo lectura), esquema {version}")
    di("Destino: base temporal en memoria con V8_ESQUEMA_PROPUESTO.sql")
    if version != 7:
        di(f"La base de origen no es del esquema 7 (es {version}); el ensayo no aplica.")
        print("\n".join(lineas))
        return 1

    v8 = sqlite3.connect(":memory:")
    v8.execute("PRAGMA foreign_keys = ON")
    v8.executescript(BASE.read_text(encoding="utf-8"))
    # los datos de referencia vienen de la base real
    v8.executescript("DELETE FROM roles; DELETE FROM actores;")

    # --- estructura academica: las carreras conservan su id; los cursos reciben uno nuevo ---
    for f in v7.execute("SELECT id, nombre FROM facultades"):
        v8.execute("INSERT INTO facultades (id, nombre) VALUES (?, ?)", f)
    for cid, fid, nombre in v7.execute("SELECT id, facultad_id, nombre FROM carreras ORDER BY id"):
        v8.execute("INSERT INTO ambitos (id, tipo) VALUES (?, 'carrera')", (cid,))
        v8.execute("INSERT INTO carreras (id, facultad_id, nombre) VALUES (?, ?, ?)", (cid, fid, nombre))
    siguiente = uno(v7, "SELECT COALESCE(MAX(id), 0) FROM carreras") + 1
    curso_nuevo = {}
    for cid, carrera, nombre in v7.execute("SELECT id, carrera_id, nombre FROM cursos ORDER BY id"):
        curso_nuevo[cid] = siguiente
        v8.execute("INSERT INTO ambitos (id, tipo) VALUES (?, 'curso')", (siguiente,))
        v8.execute("INSERT INTO cursos (id, carrera_id, nombre) VALUES (?, ?, ?)", (siguiente, carrera, nombre))
        siguiente += 1

    # --- identidad y actores ---
    for f in v7.execute("SELECT id, nombre FROM roles"):
        v8.execute("INSERT INTO roles (id, nombre) VALUES (?, ?)", f)
    for f in v7.execute("SELECT id, usuario, nombre, correo, password, rol_id, activo, creado_en FROM usuarios"):
        v8.execute("INSERT INTO usuarios VALUES (?, ?, ?, ?, ?, ?, ?, ?)", f)
    for f in v7.execute("SELECT usuario_id, carrera_id FROM usuario_carrera"):
        v8.execute("INSERT INTO usuario_carrera VALUES (?, ?)", f)
    for curso, usuario in v7.execute("SELECT curso_id, usuario_id FROM curso_docente"):
        v8.execute("INSERT INTO curso_docente VALUES (?, ?)", (curso_nuevo[curso], usuario))
    for f in v7.execute("SELECT token, usuario_id, creado_en, expira_en FROM sesiones"):
        v8.execute("INSERT INTO sesiones VALUES (?, ?, ?, ?)", f)
    for f in v7.execute("SELECT id, tipo FROM actores"):
        v8.execute("INSERT INTO actores (id, tipo) VALUES (?, ?)", f)
    for f in v7.execute("SELECT actor_id, usuario_id FROM actor_usuario"):
        v8.execute("INSERT INTO actor_usuario VALUES (?, ?)", f)

    # --- documentos ---
    curso_de = dict(v7.execute("SELECT documento_id, curso_id FROM documento_curso"))
    con_vigencia = 0
    for did, carrera, nombre, activo, vigencia, creado in v7.execute(
            "SELECT id, carrera_id, nombre, activo, vigencia, creado_en FROM documentos"):
        ambito = curso_nuevo[curso_de[did]] if did in curso_de else carrera
        v8.execute("INSERT INTO documentos (id, ambito_id, nombre, activo, creado_en) VALUES (?, ?, ?, ?, ?)",
                   (did, ambito, nombre, activo, creado))
        if vigencia is not None and vigencia.strip():
            v8.execute("INSERT INTO documento_vigencias VALUES (?, ?)", (did, vigencia))
            con_vigencia += 1
    restauradas, restauradas_no = 0, []
    for vid, doc, numero, ruta, frag, actor, subido, de in v7.execute(
            "SELECT id, documento_id, numero, ruta, fragmentos, actor_id, subido_en, restaurada_de "
            "FROM documento_versiones ORDER BY documento_id, numero"):
        v8.execute("INSERT INTO documento_versiones VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (vid, doc, numero, ruta, frag, actor, subido))
        if de is not None:
            try:
                v8.execute("INSERT INTO version_restauraciones VALUES (?, ?, ?)", (doc, numero, de))
                restauradas += 1
            except sqlite3.IntegrityError as e:
                restauradas_no.append(f"documento {doc} v{numero} <- v{de}: {e}")

    # --- conversaciones ---
    con_resumen, resumen_no = 0, []
    conversaciones = v7.execute("SELECT id, usuario_id, titulo, iniciada_en, resumen, resumen_hasta FROM conversaciones").fetchall()
    for cid, usuario, titulo, iniciada, _resumen, _hasta in conversaciones:
        v8.execute("INSERT INTO conversaciones VALUES (?, ?, ?, ?)", (cid, usuario, titulo, iniciada))
    for f in v7.execute("SELECT id, conversacion_id, rol, texto, creado_en FROM mensajes"):
        v8.execute("INSERT INTO mensajes VALUES (?, ?, ?, ?, ?)", f)
    for cid, _u, _t, _i, resumen, hasta in conversaciones:
        if resumen is not None and resumen.strip():
            # la marca apunta al ultimo mensaje ya resumido de esa conversacion
            ultimo = uno(v8, "SELECT MAX(id) FROM mensajes WHERE conversacion_id = ? AND id <= ?", cid, hasta)
            if ultimo is None:
                resumen_no.append(f"conversacion {cid}: marca {hasta} sin mensaje")
            else:
                v8.execute("INSERT INTO conversacion_resumenes VALUES (?, ?, ?)", (cid, resumen, ultimo))
                con_resumen += 1
    for f in v7.execute("SELECT id, mensaje_id, documento_version_id, pagina, seccion FROM citas_mensaje"):
        v8.execute("INSERT INTO citas_mensaje VALUES (?, ?, ?, ?, ?)", f)

    # --- analitica ---
    categoria = dict(v8.execute("SELECT clave, id FROM categorias"))
    evento_curso = dict(v7.execute("SELECT evento_id, curso_id FROM evento_curso"))
    for eid, carrera, modo, clave, respaldo, origen, dia in v7.execute(
            "SELECT id, carrera_id, modo, categoria, con_respaldo, origen, dia FROM consulta_eventos"):
        ambito = curso_nuevo[evento_curso[eid]] if eid in evento_curso else carrera
        v8.execute("INSERT INTO consulta_eventos VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (eid, ambito, modo, categoria[clave], respaldo, origen, dia))

    # --- bitacora y configuracion ---
    sin_detalle = 0
    for lid, actor, accion, detalle, creado in v7.execute("SELECT id, actor_id, accion, detalle, creado_en FROM logs"):
        sin_detalle += detalle is None
        v8.execute("INSERT INTO logs VALUES (?, ?, ?, ?, ?)", (lid, actor, accion, detalle or "", creado))
    con_rango = 0
    for clave, valor, tipo, minimo, maximo, descripcion, actor, actualizado in v7.execute(
            "SELECT clave, valor, tipo, minimo, maximo, descripcion, actualizado_por_actor_id, actualizado_en FROM parametros"):
        v8.execute("INSERT INTO parametros VALUES (?, ?, ?, ?, ?, ?)", (clave, valor, tipo, descripcion, actor, actualizado))
        if minimo is not None and maximo is not None:
            v8.execute("INSERT INTO parametro_rangos VALUES (?, ?, ?)", (clave, minimo, maximo))
            con_rango += 1
    v8.commit()

    # --- comparacion ---
    di()
    di("1. Filas por tabla (antes y despues)")
    di("------------------------------------")
    iguales = ("facultades", "carreras", "cursos", "roles", "usuarios", "usuario_carrera", "curso_docente",
               "sesiones", "actores", "actor_usuario", "documentos", "documento_versiones", "conversaciones",
               "mensajes", "citas_mensaje", "consulta_eventos", "logs", "parametros")
    for t in iguales:
        a, b = uno(v7, f"SELECT COUNT(*) FROM {t}"), uno(v8, f"SELECT COUNT(*) FROM {t}")
        prueba(a == b, f"{t:<22}", f"{a} filas en v7, {b} en v8")

    di()
    di("2. Datos que cambian de lugar")
    di("-----------------------------")
    a = uno(v7, "SELECT COUNT(*) FROM carreras") + uno(v7, "SELECT COUNT(*) FROM cursos")
    prueba(a == uno(v8, "SELECT COUNT(*) FROM ambitos"), "ambitos = carreras + cursos", f"{a}")
    a = uno(v7, "SELECT COUNT(*) FROM documento_curso")
    b = uno(v8, "SELECT COUNT(*) FROM documentos d JOIN ambitos a ON a.id = d.ambito_id WHERE a.tipo = 'curso'")
    prueba(a == b, "documentos de curso (antes en documento_curso)", f"{a} en v7, {b} en v8")
    a = uno(v7, "SELECT COUNT(*) FROM evento_curso")
    b = uno(v8, "SELECT COUNT(*) FROM consulta_eventos e JOIN ambitos a ON a.id = e.ambito_id WHERE a.tipo = 'curso'")
    prueba(a == b, "consultas con curso (antes en evento_curso)", f"{a} en v7, {b} en v8")
    a = uno(v7, "SELECT COUNT(*) FROM documentos WHERE vigencia IS NOT NULL AND trim(vigencia) <> ''")
    prueba(a == con_vigencia, "notas de vigencia -> documento_vigencias", f"{a} en v7, {con_vigencia} en v8")
    a = uno(v7, "SELECT COUNT(*) FROM documento_versiones WHERE restaurada_de IS NOT NULL")
    prueba(a == restauradas and not restauradas_no, "versiones restauradas -> version_restauraciones",
           f"{a} en v7, {restauradas} en v8" + ("; " + "; ".join(restauradas_no) if restauradas_no else ""))
    a = uno(v7, "SELECT COUNT(*) FROM conversaciones WHERE resumen IS NOT NULL AND trim(resumen) <> ''")
    prueba(a == con_resumen and not resumen_no, "resumenes de conversacion -> conversacion_resumenes",
           f"{a} en v7, {con_resumen} en v8" + ("; " + "; ".join(resumen_no) if resumen_no else ""))
    a = uno(v7, "SELECT COUNT(*) FROM parametros WHERE minimo IS NOT NULL OR maximo IS NOT NULL")
    prueba(a == con_rango, "rangos de parametros -> parametro_rangos", f"{a} en v7, {con_rango} en v8")
    a = uno(v7, "SELECT COUNT(DISTINCT categoria) FROM consulta_eventos")
    b = uno(v8, "SELECT COUNT(DISTINCT categoria_id) FROM consulta_eventos")
    prueba(a == b, "categorias usadas por las consultas", f"{a} en v7, {b} en v8")
    di(f"        Registros de bitacora sin detalle: {sin_detalle} (pasan a detalle = '').")

    di()
    di("3. Lo que se deduce debe dar lo mismo")
    di("------------------------------------")
    antes = v7.execute("SELECT c.nombre, COUNT(*) FROM consulta_eventos e JOIN carreras c ON c.id = e.carrera_id "
                       "GROUP BY c.nombre ORDER BY c.nombre").fetchall()
    despues = v8.execute("""SELECT c.nombre, COUNT(*) FROM consulta_eventos e
                            JOIN ambitos a ON a.id = e.ambito_id
                            LEFT JOIN cursos cu ON cu.id = a.id
                            JOIN carreras c ON c.id = COALESCE(cu.carrera_id, a.id)
                            GROUP BY c.nombre ORDER BY c.nombre""").fetchall()
    prueba(antes == despues, "consultas por carrera (en v8 la carrera se deduce del ambito)", f"{despues}")
    antes = v7.execute("SELECT c.nombre, d.nombre FROM documentos d JOIN carreras c ON c.id = d.carrera_id "
                       "ORDER BY 1, 2").fetchall()
    despues = v8.execute("""SELECT c.nombre, d.nombre FROM documentos d
                            JOIN ambitos a ON a.id = d.ambito_id
                            LEFT JOIN cursos cu ON cu.id = a.id
                            JOIN carreras c ON c.id = COALESCE(cu.carrera_id, a.id)
                            ORDER BY 1, 2""").fetchall()
    prueba(antes == despues, "carrera de cada documento (en v8 se deduce del ambito)", f"{len(despues)} documentos")
    antes = v7.execute("SELECT cu.nombre, COUNT(*) FROM evento_curso ec JOIN cursos cu ON cu.id = ec.curso_id "
                       "GROUP BY cu.nombre ORDER BY cu.nombre").fetchall()
    despues = v8.execute("SELECT cu.nombre, COUNT(*) FROM consulta_eventos e JOIN cursos cu ON cu.id = e.ambito_id "
                         "GROUP BY cu.nombre ORDER BY cu.nombre").fetchall()
    prueba(antes == despues, "consultas por curso", f"{len(despues)} cursos con consultas")

    di()
    di("4. Integridad del resultado")
    di("---------------------------")
    prueba(not v8.execute("PRAGMA foreign_key_check").fetchall(), "PRAGMA foreign_key_check sin filas huerfanas")
    prueba(uno(v8, "PRAGMA integrity_check") == "ok", "PRAGMA integrity_check")
    nulos = 0
    for (t,) in v8.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        for col in [f[1] for f in v8.execute(f"PRAGMA table_info({t})")]:
            nulos += uno(v8, f"SELECT COUNT(*) FROM {t} WHERE {col} IS NULL")
    prueba(nulos == 0, "ningun valor NULL en toda la base migrada", f"{nulos} valores NULL")
    prueba(uno(v8, """SELECT COUNT(*) FROM parametros p WHERE p.tipo IN ('entero', 'decimal')
                      AND NOT EXISTS (SELECT 1 FROM parametro_rangos WHERE clave = p.clave)""") == 0,
           "todo parametro numerico tiene su rango")

    di()
    di("RESULTADO")
    di("---------")
    di("  Todos los datos actuales caben en el esquema v8 sin perdida." if not fallas
       else f"  {fallas} comprobaciones con falla: revisar antes de migrar.")
    di("  Fue un ensayo en memoria: la base real no se modifico.")
    texto = "\n".join(lineas) + "\n"
    salida = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    salida.write(texto)
    salida.flush()
    if args.salida:
        Path(args.salida).write_text(texto, encoding="utf-8")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
