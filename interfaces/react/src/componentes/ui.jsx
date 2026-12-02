import { Fragment, createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CircleCheck, CircleX, X } from "lucide-react";

/**
 * Piezas visuales que se repiten en todas las pantallas. Asi cada panel
 * solo describe SU contenido y el aspecto queda igual en toda la app.
 */

/** Titulo de la pagina, con descripcion y botones a la derecha. Queda fijo arriba al desplazar. */
export function Encabezado({ titulo, descripcion, children }) {
  return (
    <header className="encabezado">
      <div>
        <h1>{titulo}</h1>
        {descripcion && <p>{descripcion}</p>}
      </div>
      {children && <div className="fila-acciones">{children}</div>}
    </header>
  );
}

/** Caja blanca con titulo opcional. */
export function Tarjeta({ titulo, descripcion, acciones, children, className = "" }) {
  return (
    <section className={"tarjeta " + className}>
      {(titulo || acciones) && (
        <div className="tarjeta-cabecera">
          <div>
            {titulo && <h2>{titulo}</h2>}
            {descripcion && <p>{descripcion}</p>}
          </div>
          {acciones && <div className="fila-acciones">{acciones}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

/**
 * Formulario que se despliega dentro de la pagina (en vez de una ventana
 * emergente): da espacio a los campos y no tapa el contexto.
 */
export function PanelFormulario({ titulo, descripcion, onCancelar, onEnviar, textoEnviar, valido, children }) {
  return (
    <form className="panel-formulario"
          onSubmit={(e) => { e.preventDefault(); if (valido) onEnviar(); }}
          onKeyDown={(e) => e.key === "Escape" && onCancelar()}>
      <h2>{titulo}</h2>
      {descripcion && <p>{descripcion}</p>}
      {children}
      <div className="pie">
        <button type="button" className="btn btn-secundario" onClick={onCancelar}>Cancelar</button>
        <button type="submit" className="btn btn-primario" disabled={!valido}>{textoEnviar}</button>
      </div>
    </form>
  );
}

/** Etiqueta de color. tipo: primario | exito | peligro | aviso | (neutro). */
export function Insignia({ tipo, children }) {
  return <span className={"insignia" + (tipo ? " insignia-" + tipo : "")}>{children}</span>;
}

/**
 * Dato corto con su titulo, dentro de un recuadro de color suave: el titulo va
 * resaltado a la izquierda y el valor (o varios, cada uno en su casilla) a la
 * derecha. Sirve para leer de un vistazo "que es" y "cuanto vale".
 *   <Dato titulo="Versión">3</Dato>
 *   <Dato titulo="Coordina" tipo="violeta" valores={["Ana", "Luis"]} />
 * tipo: azul | verde | naranja | violeta | (gris)
 */
export function Dato({ titulo, tipo, valores, children }) {
  const lista = valores ?? [children];
  return (
    <span className={"dato" + (tipo ? " dato-" + tipo : "")}>
      <b>{titulo}</b>
      {/* el espacio no se ve (las casillas van pegadas), pero separa las palabras al copiar o leer el texto */}
      {lista.map((v, i) => <Fragment key={i}>{" "}<span>{v}</span></Fragment>)}
    </span>
  );
}

/** Mensaje para cuando una lista esta vacia: dice que pasa y que hacer. */
export function Vacio({ icono: Icono, titulo, children }) {
  return (
    <div className="vacio">
      {Icono && <Icono size={34} strokeWidth={1.5} />}
      {titulo && <strong>{titulo}</strong>}
      {children && <span>{children}</span>}
    </div>
  );
}

/** Elegir una opcion entre pocas (filtros): [{valor, texto}]. */
export function Segmentado({ opciones, valor, onChange, etiqueta, deshabilitado }) {
  return (
    <div className="segmentado" role="radiogroup" aria-label={etiqueta}>
      {opciones.map(({ valor: v, texto }) => (
        <button key={v} type="button" role="radio" aria-checked={v === valor} disabled={deshabilitado}
                className={v === valor ? "activo" : ""} onClick={() => onChange(v)}>
          {texto}
        </button>
      ))}
    </div>
  );
}

/** Avisos flotantes (exito / error) que aparecen arriba a la derecha y salen por donde entraron. */
export function Notificaciones({ lista, onCerrar }) {
  return (
    <div className="notificaciones" aria-live="polite">
      {lista.map((n) => (
        <div key={n.id} className={"notificacion " + n.tipo + (n.saliendo ? " saliendo" : "")}
             role={n.tipo === "error" ? "alert" : "status"}>
          {n.tipo === "error" ? <CircleX size={18} /> : <CircleCheck size={18} />}
          <p>{n.texto}</p>
          <button onClick={() => onCerrar(n.id)} aria-label="Cerrar aviso"><X size={16} /></button>
        </div>
      ))}
    </div>
  );
}

// tiempo de la animacion de salida de una hoja (igual que en estilos.css)
const SALIDA_MS = 180;

/**
 * Ventana modal ("hoja"): oscurece el fondo para concentrar la atencion en una
 * sola tarea. Se cierra con Escape, con un clic fuera o con su boton, y sale
 * por el mismo camino por el que entro. Al cerrarse devuelve el foco a donde estaba.
 * `children` puede ser una funcion: recibe `cerrar` para cerrarla con animacion.
 */
export function Hoja({ titulo, subtitulo, onCerrar, ancho = 480, textoCerrar, children }) {
  const [saliendo, setSaliendo] = useState(false);
  const caja = useRef(null);

  const cerrar = useCallback(() => {
    setSaliendo((ya) => {
      if (!ya) setTimeout(onCerrar, SALIDA_MS);
      return true;
    });
  }, [onCerrar]);

  useEffect(() => {
    const anterior = document.activeElement;
    const raiz = document.documentElement;
    raiz.classList.add("con-hoja");
    (caja.current.querySelector("[autofocus], input, textarea, select") || caja.current).focus();
    const tecla = (e) => { if (e.key === "Escape") { e.stopPropagation(); cerrar(); } };
    document.addEventListener("keydown", tecla, true);
    return () => {
      document.removeEventListener("keydown", tecla, true);
      raiz.classList.remove("con-hoja");
      if (anterior instanceof HTMLElement) anterior.focus();
    };
  }, [cerrar]);

  // se dibuja fuera de la app: asi el fondo puede retroceder sin arrastrar a la hoja
  return createPortal(
    <div className={"hoja-fondo" + (saliendo ? " saliendo" : "")}
         onPointerDown={(e) => { if (e.target === e.currentTarget) cerrar(); }}>
      <div className="hoja" role="dialog" aria-modal="true" aria-label={titulo} tabIndex={-1}
           ref={caja} style={{ "--ancho": ancho + "px" }}>
        {(titulo || textoCerrar) && (
          <header className="hoja-cabecera">
            <div>
              {titulo && <h2>{titulo}</h2>}
              {subtitulo && <p>{subtitulo}</p>}
            </div>
            {textoCerrar && (
              <button type="button" className="btn btn-secundario btn-chico" onClick={cerrar}>{textoCerrar}</button>
            )}
          </header>
        )}
        {typeof children === "function" ? children(cerrar) : children}
      </div>
    </div>,
    document.body,
  );
}

/**
 * Dialogos de la app (reemplazan a confirm() y prompt() del navegador).
 *   const dialogo = useDialogo();
 *   if (await dialogo.confirmar({ titulo, mensaje, accion: "Eliminar", peligro: true })) ...
 *   const texto = await dialogo.pedirTexto({ titulo, etiqueta, valor })   // null si se cancela
 * La confirmacion se reserva para lo que no se puede deshacer.
 */
const ContextoDialogo = createContext(null);
export const useDialogo = () => useContext(ContextoDialogo);

export function ProveedorDialogo({ children }) {
  const [actual, setActual] = useState(null);     // {tipo, opciones, resolver}
  const dialogo = useMemo(() => {
    const abrir = (tipo) => (opciones) => new Promise((resolver) => setActual({ tipo, opciones, resolver }));
    return { confirmar: abrir("confirmar"), pedirTexto: abrir("texto") };
  }, []);

  return (
    <ContextoDialogo.Provider value={dialogo}>
      {children}
      {actual && (
        <Dialogo {...actual} onCerrar={(valor) => { actual.resolver(valor); setActual(null); }} />
      )}
    </ContextoDialogo.Provider>
  );
}

function Dialogo({ tipo, opciones: o, onCerrar }) {
  const esTexto = tipo === "texto";
  const [valor, setValor] = useState(o.valor ?? "");
  const resultado = useRef(esTexto ? null : false);    // lo que se devuelve si se cancela
  const valido = !esTexto || valor.trim().length >= (o.minimo ?? 0);

  return (
    <Hoja titulo={o.titulo} ancho={440} onCerrar={() => onCerrar(resultado.current)}>
      {(cerrar) => (
        <form className="dialogo" onSubmit={(e) => {
          e.preventDefault();
          if (!valido) return;
          resultado.current = esTexto ? valor : true;
          cerrar();
        }}>
          {o.mensaje && <p className="dialogo-mensaje">{o.mensaje}</p>}
          {esTexto && (
            <label className="campo">
              <span>{o.etiqueta}</span>
              <input type={o.tipo || "text"} value={valor} autoFocus placeholder={o.ejemplo}
                     autoComplete={o.tipo === "password" ? "new-password" : "off"}
                     onChange={(e) => setValor(e.target.value)} />
              {o.ayuda && <small>{o.ayuda}</small>}
            </label>
          )}
          <div className="dialogo-pie">
            <button type="button" className="btn btn-secundario" onClick={cerrar}>Cancelar</button>
            <button type="submit" autoFocus={!esTexto} disabled={!valido}
                    className={"btn " + (o.peligro ? "btn-destructivo" : "btn-primario")}>
              {o.accion || "Aceptar"}
            </button>
          </div>
        </form>
      )}
    </Hoja>
  );
}
