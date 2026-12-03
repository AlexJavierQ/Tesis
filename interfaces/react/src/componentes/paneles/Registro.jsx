import { useEffect, useState } from "react";
import { RotateCcw, Search, History, Download } from "lucide-react";
import { api } from "../../api";
import { Encabezado, Tarjeta, Insignia, Segmentado, Vacio } from "../ui";
import { fecha, diaISO } from "../../formato";

// cada accion de la bitacora: texto legible, categoria y color de la insignia
const ACCIONES = {
  login: ["Inicio de sesión", "sesiones", "exito"],
  login_fallido: ["Intento fallido de acceso", "sesiones", "peligro"],
  login_bloqueado: ["Acceso bloqueado por intentos", "sesiones", "peligro"],
  logout: ["Cierre de sesión", "sesiones"],
  crear_usuario: ["Usuario creado", "usuarios", "primario"],
  editar_usuario: ["Usuario modificado", "usuarios"],
  borrar_usuario: ["Usuario eliminado", "usuarios", "peligro"],
  subir_documento: ["Documento subido", "documentos", "primario"],
  restaurar_documento: ["Versión restaurada", "documentos", "aviso"],
  activar_documento: ["Documento activado", "documentos", "exito"],
  desactivar_documento: ["Documento desactivado", "documentos", "aviso"],
  borrar_documento: ["Documento eliminado", "documentos", "peligro"],
  crear_facultad: ["Facultad creada", "estructura", "primario"],
  crear_carrera: ["Carrera creada", "estructura", "primario"],
  crear_curso: ["Curso creado", "estructura", "primario"],
  asignar_docentes: ["Docentes asignados", "estructura"],
  cambiar_parametro: ["Configuración cambiada", "configuracion", "aviso"],
};

const FILTROS = [
  { valor: "todas", texto: "Todas" },
  { valor: "sesiones", texto: "Sesiones" },
  { valor: "usuarios", texto: "Usuarios" },
  { valor: "documentos", texto: "Documentos" },
  { valor: "estructura", texto: "Estructura" },
  { valor: "configuracion", texto: "Configuración" },
];

// cuantos registros se piden para exportar (el maximo que entrega la API)
const MAXIMO_EXPORTAR = 1000;

/**
 * Arma el texto de un CSV que Excel abre bien:
 *  - separador segun la configuracion regional (donde el decimal es coma, Excel espera ";")
 *  - comillas en cada celda y las internas duplicadas
 *  - una celda que empieza con = + - @ se guarda como texto (no como formula)
 */
function aCSV(filas) {
  const separador = (1.1).toLocaleString().includes(",") ? ";" : ",";
  const celda = (v) => {
    let t = String(v ?? "");
    if (/^[=+\-@\t\r]/.test(t)) t = "'" + t;
    return '"' + t.replace(/"/g, '""') + '"';
  };
  return filas.map((f) => f.map(celda).join(separador)).join("\r\n");
}

/** Bitacora del sistema (solo coordinacion): quien hizo que y cuando. */
export default function Registro({ avisar, fallar }) {
  const [logs, setLogs] = useState([]);
  const [categoria, setCategoria] = useState("todas");
  const [busqueda, setBusqueda] = useState("");
  const [exportando, setExportando] = useState(false);

  useEffect(() => { cargar(); }, []);

  async function cargar() {
    try { setLogs(await api.logs()); }
    catch (e) { fallar(e.message); }
  }

  const texto = busqueda.trim().toLowerCase();
  const coincide = (l) => {
    const cat = ACCIONES[l.accion]?.[1];
    return (categoria === "todas" || cat === categoria)
      && (!texto || `${l.usuario} ${l.detalle}`.toLowerCase().includes(texto));
  };
  const visibles = logs.filter(coincide);

  // descarga la actividad (con la busqueda y el filtro que esten puestos) como archivo CSV
  async function exportar() {
    setExportando(true);
    try {
      const filas = (await api.logs(MAXIMO_EXPORTAR)).filter(coincide);
      if (filas.length === 0) { fallar("No hay actividad que exportar con ese filtro."); return; }
      const csv = aCSV([
        ["Fecha", "Usuario", "Acción", "Categoría", "Detalle"],
        ...filas.map((l) => {
          const [accion, cat] = ACCIONES[l.accion] || [l.accion, ""];
          return [l.fecha, l.usuario, accion, FILTROS.find((f) => f.valor === cat)?.texto || "", l.detalle];
        }),
      ]);
      // el BOM (\uFEFF) hace que Excel lea bien las tildes
      const url = URL.createObjectURL(new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" }));
      const enlace = document.createElement("a");
      enlace.href = url;
      enlace.download = `actividad_${diaISO(new Date())}.csv`;
      document.body.appendChild(enlace);
      enlace.click();
      enlace.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      avisar(`Se exportaron ${filas.length} ${filas.length === 1 ? "registro" : "registros"} a ${enlace.download}.`);
    } catch (e) { fallar(e.message); }
    finally { setExportando(false); }
  }

  return (
    <>
      <Encabezado titulo="Actividad"
                  descripcion="Quién hizo qué y cuándo: accesos, cambios de usuarios, de estructura, de documentos y de configuración.">
        <button className="btn btn-secundario" onClick={cargar}><RotateCcw size={16} />Actualizar</button>
        <button className="btn btn-primario" onClick={exportar} disabled={exportando}
                title="Descarga la actividad, con la búsqueda y el filtro actuales, en un archivo CSV">
          <Download size={16} />{exportando ? "Exportando…" : "Exportar CSV"}
        </button>
      </Encabezado>

      <Tarjeta>
        <div className="herramientas">
          <div className="buscador">
            <Search size={17} />
            <input value={busqueda} onChange={(e) => setBusqueda(e.target.value)}
                   placeholder="Buscar por usuario o detalle" aria-label="Buscar en el registro" />
          </div>
          <Segmentado opciones={FILTROS} valor={categoria} onChange={setCategoria} etiqueta="Filtrar por categoría" />
        </div>

        {visibles.length === 0
          ? <Vacio icono={History} titulo="No hay actividad que coincida" />
          : <div className="tabla-envoltura">
              <table className="tabla">
                <thead>
                  <tr><th>Fecha</th><th>Usuario</th><th>Acción</th><th>Detalle</th></tr>
                </thead>
                <tbody>
                  {visibles.map((l, i) => {
                    const [nombre, , tipo] = ACCIONES[l.accion] || [l.accion];
                    return (
                      <tr key={i}>
                        <td className="secundario numero" style={{ whiteSpace: "nowrap" }}>{fecha(l.fecha)}</td>
                        <td><strong>{l.usuario}</strong></td>
                        <td><Insignia tipo={tipo}>{nombre}</Insignia></td>
                        <td className="secundario">{l.detalle || "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>}
      </Tarjeta>
    </>
  );
}
