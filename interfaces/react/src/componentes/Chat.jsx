import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Sparkles, SquarePen, Trash2, ArrowUp, FileText, TriangleAlert, GraduationCap, MessagesSquare,
} from "lucide-react";
import { api } from "../api";
import { fecha } from "../formato";
import { Hoja, Insignia, Segmentado, useDialogo } from "./ui";

// preguntas de ejemplo para la pantalla de bienvenida
const SUGERENCIAS = [
  "¿Cuántas horas de prácticas tiene una carrera de ingeniería?",
  "¿Qué evidencias se presentan en las prácticas de entorno laboral?",
  "¿Cómo se pondera la evaluación del prácticum?",
  "¿En qué se diferencia un practicante de un pasante?",
];

// desde donde se busca la respuesta, de lo mas general a lo mas especifico
// (valor = modo que entiende el backend: rag.modo_efectivo)
const ALCANCES = [
  { valor: "general", texto: "Reglamento general", ayuda: "Busca solo en los reglamentos de tu carrera." },
  { valor: "ambos", texto: "General y curso", ayuda: "Busca en ambos; la respuesta separa lo general de lo del curso." },
  { valor: "curso", texto: "Solo el curso", ayuda: "Busca solo en el material del curso elegido." },
];

/** El modelo a veces marca negritas con **asteriscos**: se muestran como negrita (nada mas se interpreta). */
function Texto({ children }) {
  return String(children).split(/\*\*(.+?)\*\*/g)
    .map((parte, i) => (i % 2 ? <strong key={i}>{parte}</strong> : parte));
}

/**
 * Chat con HISTORIAL persistente.
 *  - "Conversaciones" + boton de nueva: van en la barra lateral de la app
 *    (prop `lateral`: el elemento donde dibujarlas) para que haya una sola
 *    barra; sin esa prop, quedan en una columna propia a la izquierda.
 *  - los mensajes y, flotando abajo, la caja para preguntar con el alcance
 *    de la busqueda.
 * Cada pregunta se guarda en la conversacion activa (en la BD).
 */
export default function Chat({ carrera, fallar, lateral }) {
  const dialogo = useDialogo();
  const [cursos, setCursos] = useState([]);
  const [modo, setModo] = useState("general");      // alcance de la busqueda (ALCANCES)
  const [curso, setCurso] = useState("");
  const [pregunta, setPregunta] = useState("");
  const [mensajes, setMensajes] = useState([]);     // mensajes visibles
  const [esperando, setEsperando] = useState(false);
  const [conversaciones, setConversaciones] = useState([]);
  const [convActual, setConvActual] = useState(null);  // id de la conversacion abierta
  const finHilo = useRef(null);
  const [fuenteAbierta, setFuenteAbierta] = useState(null);
  const urlFuente = useRef(null);
  const solicitudFuente = useRef(0);

  // Liberar URLs locales al cerrar o salir de la pantalla.
  useEffect(() => () => {
    solicitudFuente.current += 1;
    if (urlFuente.current) URL.revokeObjectURL(urlFuente.current);
  }, []);

  function cerrarFuente() {
    solicitudFuente.current += 1;
    if (urlFuente.current) URL.revokeObjectURL(urlFuente.current);
    urlFuente.current = null;
    setFuenteAbierta(null);
  }

  // una cita se puede abrir si trae el documento y la version que la respaldan
  const abrible = (cita) => Boolean(cita.documento_id && cita.version);

  async function abrirFuente(cita) {
    if (!abrible(cita)) return;
    cerrarFuente();
    const solicitud = ++solicitudFuente.current;
    setFuenteAbierta({ cita, cargando: true, url: null, error: null });
    try {
      const blob = await api.paginaDocumento(cita.documento_id, cita.version, cita.pagina);
      const url = URL.createObjectURL(blob);
      if (solicitudFuente.current !== solicitud) {
        URL.revokeObjectURL(url);
        return;
      }
      urlFuente.current = url;
      setFuenteAbierta({ cita, cargando: false, url, error: null });
    } catch (error) {
      if (solicitudFuente.current === solicitud)
        setFuenteAbierta({ cita, cargando: false, url: null, error: error.message });
    }
  }

  useEffect(() => {
    if (carrera) api.cursos(carrera).then((cs) => {
      setCursos(cs);
      setCurso(cs[0] || "");
    }).catch(() => setCursos([]));
  }, [carrera]);

  useEffect(() => { recargarConversaciones(); }, []);

  // baja automaticamente al ultimo mensaje (sin animacion si el sistema pide reducir movimiento)
  useEffect(() => {
    const suave = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    finHilo.current?.scrollIntoView({ behavior: suave ? "smooth" : "auto", block: "end" });
  }, [mensajes, esperando]);

  async function recargarConversaciones() {
    try { setConversaciones(await api.conversaciones.listar()); }
    catch { /* sin sesion o error: lista vacia */ }
  }

  function nuevaConversacion() {
    // no se crea en la BD hasta la primera pregunta (evita conversaciones vacias)
    setConvActual(null);
    setMensajes([]);
  }

  async function abrirConversacion(id) {
    try {
      const msgs = await api.conversaciones.ver(id);
      setConvActual(id);
      setMensajes(msgs.map((m) => ({ rol: m.rol, texto: m.texto, citas: m.citas })));
    } catch (e) { fallar("No se pudo abrir la conversación: " + e.message); }
  }

  async function borrarConversacion(co) {
    const ok = await dialogo.confirmar({
      titulo: "¿Borrar esta conversación?",
      mensaje: `Se borrará «${co.titulo}» con todos sus mensajes. No se puede deshacer.`,
      accion: "Borrar", peligro: true,
    });
    if (!ok) return;
    try {
      await api.conversaciones.borrar(co.id);
      if (co.id === convActual) nuevaConversacion();
      recargarConversaciones();
    } catch (err) { fallar(err.message); }
  }

  async function enviar(texto) {
    const q = texto.trim();
    if (!q || esperando) return;
    setPregunta("");

    // asegurar que hay una conversacion activa (crearla con la 1a pregunta)
    let convId = convActual;
    if (!convId) {
      try {
        convId = (await api.conversaciones.crear(q)).id;
        setConvActual(convId);
      } catch { /* sin sesion: se sigue sin guardar */ }
    }

    setMensajes((m) => [...m, { rol: "user", texto: q }]);
    setEsperando(true);
    try {
      const usaCurso = modo !== "general";
      const r = await api.preguntar(q, carrera, usaCurso ? curso : null, modo, convId);
      setMensajes((m) => [...m, {
        rol: "bot", texto: r.respuesta, citas: r.citas,
        conRespaldo: r.con_respaldo, degradado: r.degradado,
        // si la memoria reescribio la pregunta, se muestra como se entendio
        interpretada: r.pregunta_interpretada !== q ? r.pregunta_interpretada : null,
      }]);
      recargarConversaciones();
    } catch (err) {
      setMensajes((m) => [...m, { rol: "bot", error: true, texto: "No se pudo obtener la respuesta: " + err.message }]);
    } finally {
      setEsperando(false);
    }
  }

  const sinCursos = cursos.length === 0;
  const alcance = ALCANCES.find((a) => a.valor === (sinCursos ? "general" : modo));

  const enLateral = lateral !== undefined;      // null = la barra aun no esta lista

  const columna = (
      <aside className="conversaciones" aria-label="Conversaciones">
        <div className="conversaciones-cabecera">
          <h2>Conversaciones</h2>
          <button className="btn btn-secundario btn-icono" onClick={nuevaConversacion}
                  title="Nueva conversación" aria-label="Nueva conversación">
            <SquarePen size={17} />
          </button>
        </div>
        {conversaciones.length === 0
          ? <div className="vacio">
              <MessagesSquare size={30} strokeWidth={1.5} />
              <span>Tus conversaciones se guardan aquí para que puedas retomarlas.</span>
            </div>
          : <ul className="lista-conversaciones">
              {conversaciones.map((co) => (
                <li key={co.id} className={"conversacion" + (co.id === convActual ? " activa" : "")}>
                  <button className="conversacion-abrir" onClick={() => abrirConversacion(co.id)}
                          aria-current={co.id === convActual ? "true" : undefined}>
                    <span className="conversacion-titulo">{co.titulo}</span>
                    <span className="conversacion-meta">{fecha(co.iniciada_en)}</span>
                  </button>
                  <button className="btn btn-fantasma btn-icono" title="Borrar conversación"
                          aria-label={`Borrar la conversación «${co.titulo}»`}
                          onClick={() => borrarConversacion(co)}>
                    <Trash2 size={15} />
                  </button>
                </li>
              ))}
            </ul>}
      </aside>
  );

  return (
    <div className={"chat-layout" + (enLateral ? " sin-columna" : "")}>
      {/* ---- conversaciones: en la barra lateral de la app o en su propia columna ---- */}
      {enLateral ? lateral && createPortal(columna, lateral) : columna}

      {/* ---- chat ---- */}
      <section className="chat">
        <div className="hilo">
          <div className="hilo-interior">
            {mensajes.length === 0 && (
              <div className="bienvenida">
                <div className="marca-logo"><GraduationCap size={28} /></div>
                <h1>¿En qué te ayudo con tus prácticas?</h1>
                <p>Respondo solo con los reglamentos y documentos oficiales, y te muestro de qué
                  archivo y página sale cada dato.</p>
                <div className="sugerencias">
                  {SUGERENCIAS.map((s) => (
                    <button key={s} className="sugerencia" onClick={() => enviar(s)}>{s}</button>
                  ))}
                </div>
              </div>
            )}

            {mensajes.map((m, i) => m.rol === "user"
              ? (
                <div key={i} className="mensaje mensaje-usuario">
                  <div className="burbuja">{m.texto}</div>
                </div>
              ) : (
                <div key={i} className={"mensaje mensaje-bot"
                  + (m.error ? " error" : m.conRespaldo === false ? " sin-respaldo" : "")}>
                  <div className="avatar-bot" aria-hidden="true"><Sparkles size={16} /></div>
                  <div className="burbuja">
                    {m.interpretada && (
                      <div className="interpretada">
                        <Sparkles size={14} />Entendí tu pregunta como: “{m.interpretada}”
                      </div>
                    )}
                    {m.conRespaldo === false && (
                      <div className="estado-respuesta">
                        <Insignia tipo="aviso"><TriangleAlert size={13} />Sin respaldo en los documentos</Insignia>
                      </div>
                    )}
                    {m.degradado && (
                      <div className="estado-respuesta">
                        <Insignia tipo="aviso"><TriangleAlert size={13} />
                          El modelo no respondió: se muestran los fragmentos encontrados, sin redactar
                        </Insignia>
                      </div>
                    )}
                    <div className="texto"><Texto>{m.texto}</Texto></div>
                    {m.citas?.length > 0 && (
                      <div className="citas">
                        <div className="citas-titulo">Fuentes</div>
                        <div className="citas-lista">
                          {m.citas.map((c, j) => (
                            <button key={j} type="button" className="cita"
                                    title={abrible(c) ? "Abrir la página que respalda la respuesta" : "Esta fuente ya no está disponible"}
                                    onClick={() => abrirFuente(c)} disabled={!abrible(c)}>
                              <FileText size={14} />
                              <span>{c.fuente}</span>
                              <small>pág. {c.pagina}{c.version ? ` · v${c.version}` : ""}</small>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ))}

            {esperando && (
              <div className="mensaje mensaje-bot">
                <div className="avatar-bot" aria-hidden="true"><Sparkles size={16} /></div>
                <div className="burbuja cargando" role="status" aria-label="Buscando en los documentos">
                  <span className="escribiendo"><i /><i /><i /></span>
                </div>
              </div>
            )}
            <div ref={finHilo} className="fin-hilo" />
          </div>
        </div>

        {/* la caja flota sobre el hilo: los mensajes pasan por debajo */}
        <div className="entrada">
          <form className="compositor" onSubmit={(e) => { e.preventDefault(); enviar(pregunta); }}>
            <div className="compositor-linea">
              <input value={pregunta} onChange={(e) => setPregunta(e.target.value)}
                     placeholder="Pregunta sobre tus prácticas" disabled={esperando}
                     aria-label="Pregunta" autoComplete="off" />
              <button type="submit" className="btn-enviar" disabled={esperando || !pregunta.trim()}
                      aria-label="Enviar pregunta">
                <ArrowUp size={18} strokeWidth={2.4} />
              </button>
            </div>
            <div className="compositor-pie">
              <Segmentado opciones={ALCANCES} valor={alcance.valor} onChange={setModo}
                          etiqueta="Dónde buscar la respuesta" deshabilitado={sinCursos} />
              {alcance.valor !== "general" && (
                <select value={curso} onChange={(e) => setCurso(e.target.value)} aria-label="Curso">
                  {cursos.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              )}
              <span className="alcance-ayuda">
                {sinCursos ? "Tu carrera aún no tiene cursos: se busca en los reglamentos generales." : alcance.ayuda}
              </span>
            </div>
          </form>
        </div>
      </section>

      {fuenteAbierta && (
        <Hoja titulo={fuenteAbierta.cita.fuente} ancho={880} textoCerrar="Listo" onCerrar={cerrarFuente}
              subtitulo={"Página " + fuenteAbierta.cita.pagina
                + (fuenteAbierta.cita.version ? " · versión " + fuenteAbierta.cita.version : "")}>
          <div className="visor-fuente">
            {fuenteAbierta.cargando && <p className="visor-fuente-estado">Abriendo la página…</p>}
            {fuenteAbierta.error && <p className="visor-fuente-estado" role="alert">{fuenteAbierta.error}</p>}
            {fuenteAbierta.url && (
              <img src={fuenteAbierta.url} className="visor-fuente-imagen"
                   alt={`Página ${fuenteAbierta.cita.pagina} de ${fuenteAbierta.cita.fuente}`} />
            )}
          </div>
        </Hoja>
      )}
    </div>
  );
}
