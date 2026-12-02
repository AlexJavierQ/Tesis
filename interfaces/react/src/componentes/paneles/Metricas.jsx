import { useEffect, useState } from "react";
import { RotateCcw, ChartColumn, CircleCheck, CalendarX } from "lucide-react";
import { api } from "../../api";
import { dia, diaISO, nombre } from "../../formato";
import { cursosGestionables } from "./cursosGestionables";
import { Encabezado, Tarjeta, Segmentado, Vacio } from "../ui";

// periodos rapidos: cuantos dias hacia atras (contando hoy); "" = todo el historial
const PERIODOS = [
  { valor: "", texto: "Todo" },
  { valor: "7", texto: "7 días" },
  { valor: "30", texto: "30 días" },
  { valor: "90", texto: "90 días" },
];
const haceDias = (n) => diaISO(new Date(Date.now() - (n - 1) * 86400000));

/**
 * Analisis de consultas con datos minimizados.
 * El servidor solo guarda la CATEGORIA de cada consulta (vocabulario cerrado):
 * aqui no hay preguntas literales ni usuarios, solo agregados.
 *  - Coordinacion: toda la carrera activa, o uno de sus cursos.
 *  - Docente: uno de sus cursos asignados.
 * Se puede limitar el periodo con un rango de fechas (o un periodo rapido).
 */
export default function Metricas({ usuario, carrera, fallar }) {
  const esCoord = usuario.rol === "coordinacion";
  const [cursos, setCursos] = useState([]);
  const [curso, setCurso] = useState("");       // "" = toda la carrera (solo coordinacion)
  const [desde, setDesde] = useState("");       // "AAAA-MM-DD" o "" (sin limite)
  const [hasta, setHasta] = useState("");
  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(false);

  useEffect(() => {
    cursosGestionables(usuario, carrera).then((cs) => {
      setCursos(cs);
      const inicial = esCoord ? "" : cs[0] || "";
      setCurso(inicial);
      if (esCoord || inicial) cargar(inicial, desde, hasta);
    }).catch((e) => fallar(e.message));
  }, [carrera]);

  async function cargar(c, d, h) {
    if (d && h && d > h) return;                // rango al reves: se avisa junto a las fechas
    setCargando(true);
    try { setDatos(await api.metricas(carrera, c || null, d, h)); }
    catch (e) { setDatos(null); fallar(e.message); }
    finally { setCargando(false); }
  }

  // cada filtro se aplica al cambiarlo
  function filtrar(c, d, h) {
    setCurso(c); setDesde(d); setHasta(h);
    cargar(c, d, h);
  }

  const hoy = diaISO(new Date());
  const periodo = !desde && !hasta ? ""
    : PERIODOS.find((p) => p.valor && hasta === hoy && desde === haceDias(Number(p.valor)))?.valor ?? null;
  const rangoInvalido = Boolean(desde && hasta && desde > hasta);
  const conFiltroFecha = Boolean(desde || hasta);
  const hayAmbito = esCoord || cursos.length > 0;
  const maximo = datos?.categorias[0]?.total || 1;

  return (
    <>
      <Encabezado titulo="Estadísticas"
                  descripcion={esCoord
                    ? `Qué temas consultan los estudiantes de ${nombre(carrera)} y dónde falta respaldo documental.`
                    : "Qué temas consultan los estudiantes en tus cursos."}>
        <button className="btn btn-secundario" disabled={cargando || rangoInvalido || (!esCoord && !curso)}
                onClick={() => cargar(curso, desde, hasta)}>
          <RotateCcw size={16} />{cargando ? "Actualizando…" : "Actualizar"}
        </button>
      </Encabezado>

      {hayAmbito && (
        <div className="filtros" role="group" aria-label="Filtros de las estadísticas">
          <label className="campo">
            <span>Ámbito</span>
            <select value={curso} onChange={(e) => filtrar(e.target.value, desde, hasta)}>
              {esCoord && <option value="">Toda la carrera</option>}
              {cursos.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <div className="campo">
            <span>Periodo</span>
            <Segmentado opciones={PERIODOS} valor={periodo} etiqueta="Periodo"
                        onChange={(v) => (v ? filtrar(curso, haceDias(Number(v)), hoy) : filtrar(curso, "", ""))} />
          </div>
          {/* las dos fechas van juntas: si no caben, bajan las dos a la vez */}
          <div className="filtros-fechas">
            <label className="campo">
              <span>Desde</span>
              <input type="date" value={desde} max={hasta || hoy}
                     onChange={(e) => filtrar(curso, e.target.value, hasta)} />
            </label>
            <label className="campo">
              <span>Hasta</span>
              <input type="date" value={hasta} min={desde || undefined} max={hoy}
                     onChange={(e) => filtrar(curso, desde, e.target.value)} />
            </label>
          </div>
          {rangoInvalido && (
            <p className="filtros-error" role="alert">La fecha inicial no puede ser posterior a la final.</p>
          )}
        </div>
      )}

      {!esCoord && cursos.length === 0 && (
        <Tarjeta><Vacio icono={ChartColumn} titulo="No tienes cursos asignados">
          Cuando la coordinación te asigne un curso, aquí verás qué temas consultan sus estudiantes.
        </Vacio></Tarjeta>
      )}

      {datos && datos.total === 0 && (conFiltroFecha
        ? <Tarjeta><Vacio icono={CalendarX} titulo="No hay consultas en ese periodo">
            Prueba con otras fechas o vuelve a ver todo el historial.
            <button className="btn btn-secundario btn-chico" style={{ display: "flex", margin: "12px auto 0" }}
                    onClick={() => filtrar(curso, "", "")}>Ver todo</button>
          </Vacio></Tarjeta>
        : <Tarjeta><Vacio icono={ChartColumn} titulo="Aún no hay consultas registradas">
            Cuando los estudiantes usen el chat, aquí verás las categorías más consultadas.
          </Vacio></Tarjeta>
      )}

      {datos && datos.total > 0 && (
        <>
          <dl className="resumen">
            <div>
              <dt>Consultas</dt>
              <dd>{datos.total}</dd>
            </div>
            <div>
              <dt>Con respaldo en los documentos</dt>
              <dd className={datos.pct_respaldo >= 80 ? "bien" : "atencion"}>{datos.pct_respaldo} %</dd>
            </div>
            <div>
              <dt>Sin respaldo documental</dt>
              <dd className={datos.sin_respaldo ? "atencion" : "bien"}>
                {datos.sin_respaldo}<small>{datos.sin_respaldo === 1 ? "consulta" : "consultas"}</small>
              </dd>
            </div>
          </dl>

          <div className="dos-columnas">
            <Tarjeta titulo="Categorías más consultadas"
                     descripcion={datos.desde === datos.hasta
                       ? dia(datos.desde)
                       : `Del ${dia(datos.desde)} al ${dia(datos.hasta)}`}>
              {datos.categorias.map((c) => (
                <div key={c.clave} className="tema">
                  <div className="tema-cabecera">
                    <span className="tema-texto">{c.etiqueta}</span>
                    <span className="tema-n">{c.total}</span>
                  </div>
                  <div className="barra-progreso" aria-hidden="true">
                    <span style={{ width: `${(100 * c.total) / maximo}%` }} />
                  </div>
                </div>
              ))}
            </Tarjeta>

            <Tarjeta titulo="Brechas documentales"
                     descripcion="Categorías con consultas que el asistente no pudo responder con los documentos.">
              {datos.brechas.length === 0
                ? <Vacio icono={CircleCheck} titulo="Sin brechas por ahora">Todas las consultas tuvieron respaldo.</Vacio>
                : datos.brechas.map((b) => (
                    <div key={b.clave} className="tema">
                      <div className="tema-cabecera">
                        <span className="tema-texto">{b.etiqueta}</span>
                        <span className="tema-n atencion">{b.sin_respaldo} de {b.total}</span>
                      </div>
                      <div className="tema-meta">{b.pct_sin_respaldo} % de sus consultas quedó sin respaldo</div>
                      <div className="barra-progreso aviso" aria-hidden="true">
                        <span style={{ width: `${b.pct_sin_respaldo}%` }} />
                      </div>
                    </div>
                  ))}
            </Tarjeta>
          </div>

          {datos.ambitos.length > 0 && (
            <Tarjeta titulo="Consultas por ámbito" className="tarjeta-ambitos"
                     descripcion="Normativa general de la carrera y cada uno de sus cursos.">
              <div className="tabla-envoltura">
                <table className="tabla">
                  <thead>
                    <tr><th scope="col">Ámbito</th><th scope="col">Consultas</th><th scope="col">Sin respaldo</th></tr>
                  </thead>
                  <tbody>
                    {datos.ambitos.map((a) => (
                      <tr key={a.curso || "general"}>
                        <td>{a.curso || "Normativa general"}</td>
                        <td>{a.total}</td>
                        <td className={a.sin_respaldo ? "atencion" : ""}>{a.sin_respaldo}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Tarjeta>
          )}
        </>
      )}
    </>
  );
}
