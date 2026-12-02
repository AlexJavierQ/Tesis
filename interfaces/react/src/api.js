// Cliente HTTP de la API. Todo el frontend habla con el backend por aqui.
// Si cambia la API, solo se toca este archivo.

const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

// El token se guarda en localStorage para que la sesion sobreviva a un F5.
const TOKEN = "asistente_token";

export function getToken() {
  return localStorage.getItem(TOKEN);
}
export function setToken(t) {
  localStorage.setItem(TOKEN, t);
}
export function clearToken() {
  localStorage.removeItem(TOKEN);
}

// Envuelve fetch: agrega el header Authorization automaticamente si hay token,
// y convierte los errores HTTP en Excepciones con un mensaje legible.
async function pedir(ruta, opciones = {}) {
  const token = getToken();
  const headers = { ...(opciones.headers || {}) };
  if (token) headers["Authorization"] = "Bearer " + token;

  const r = await fetch(BASE + ruta, { ...opciones, headers });
  if (!r.ok) {
    let mensaje = "Error " + r.status;
    try {
      const cuerpo = await r.json();
      if (cuerpo.detail) mensaje = cuerpo.detail;
    } catch {
      /* respuesta sin JSON: nos quedamos con el codigo */
    }
    throw new Error(mensaje);
  }
  return r.json();
}

export const api = {
  // sesion
  login: (usuario, password) =>
    pedir("/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario, password }),
    }),
  me: () => pedir("/me"),
  logout: () => pedir("/logout", { method: "POST" }),

  // estructura
  salud: () => pedir("/salud"),
  facultades: () => pedir("/facultades"),
  carreras: () => pedir("/carreras"),
  cursos: (carrera) => pedir(`/carreras/${encodeURIComponent(carrera)}/cursos`),

  crearFacultad: (nombre) => {
    const fd = new FormData();
    fd.append("nombre", nombre);
    return pedir("/facultades", { method: "POST", body: fd });
  },
  crearCarrera: (nombre, facultad) => {
    const fd = new FormData();
    fd.append("nombre", nombre);
    fd.append("facultad", facultad);
    return pedir("/carreras", { method: "POST", body: fd });
  },
  crearCurso: (carrera, nombre) => {
    const fd = new FormData();
    fd.append("nombre", nombre);
    return pedir(`/carreras/${encodeURIComponent(carrera)}/cursos`, {
      method: "POST",
      body: fd,
    });
  },
  // docentes asignados a un curso (solo coord)
  docentesCurso: (carrera, curso) =>
    pedir(`/carreras/${encodeURIComponent(carrera)}/cursos/${encodeURIComponent(curso)}/docentes`),
  asignarDocentes: (carrera, curso, usuarios) =>
    pedir(`/carreras/${encodeURIComponent(carrera)}/cursos/${encodeURIComponent(curso)}/docentes`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuarios }),
    }),

  // consulta. modo: "general" | "curso" | "ambos" (desde donde se responde)
  preguntar: (pregunta, carrera, curso, modo, conversacionId) =>
    pedir("/preguntar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pregunta, carrera, curso: curso || null, modo,
        conversacion_id: conversacionId || null,
      }),
    }),

  // ---------- historial de chat ----------
  conversaciones: {
    listar: () => pedir("/conversaciones"),
    crear: (titulo) => {
      const fd = new FormData();
      fd.append("titulo", titulo || "");
      return pedir("/conversaciones", { method: "POST", body: fd });
    },
    ver: (id) => pedir(`/conversaciones/${id}`),
    borrar: (id) => pedir(`/conversaciones/${id}`, { method: "DELETE" }),
  },

  // documentos
  documentos: (carrera, curso) => {
    const q = new URLSearchParams({ carrera });
    if (curso) q.append("curso", curso);
    return pedir("/documentos?" + q);
  },
  subir: (carrera, curso, archivo) => {
    const fd = new FormData();
    fd.append("carrera", carrera);
    fd.append("archivo", archivo);
    if (curso) fd.append("curso", curso);
    return pedir("/documentos", { method: "POST", body: fd });
  },
  borrar: (id) => pedir(`/documentos/${id}`, { method: "DELETE" }),
  versiones: (id) => pedir(`/documentos/${id}/versiones`),
  restaurar: (id, numero) =>
    pedir(`/documentos/${id}/versiones/${numero}/restaurar`, { method: "POST" }),
  cambiarEstado: (id, activo) =>
    pedir(`/documentos/${id}/estado`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ activo }),
    }),
  cambiarVigencia: (id, vigencia) =>
    pedir(`/documentos/${id}/vigencia`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ vigencia }),
    }),

  // solo coordinacion: bitacora y configuracion del sistema
  logs: (limite = 200) => pedir("/logs?limite=" + limite),
  parametros: () => pedir("/parametros"),
  cambiarParametro: (clave, valor) =>
    pedir(`/parametros/${encodeURIComponent(clave)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ valor: String(valor) }),
    }),

  // metricas (coord: sin curso -> global de la carrera; docente: siempre con curso)
  // desde / hasta ("AAAA-MM-DD", opcionales) limitan el periodo
  metricas: (carrera, curso, desde, hasta) => {
    const q = new URLSearchParams();
    if (carrera) q.append("carrera", carrera);
    if (curso) q.append("curso", curso);
    if (desde) q.append("desde", desde);
    if (hasta) q.append("hasta", hasta);
    return pedir("/metricas?" + q);
  },

  // visor de citas: pagina de la VERSION exacta del documento que respaldo la
  // respuesta. La API exige Bearer; el token NUNCA viaja en la URL.
  paginaDocumento: async (documentoId, version, pagina) => {
    const token = getToken();
    if (!token) throw new Error("Debes iniciar sesion para abrir la fuente.");
    const ruta = `/documentos/${documentoId}/versiones/${version}/paginas/${pagina || 1}`;
    const res = await fetch(BASE + ruta, {
      headers: { Authorization: "Bearer " + token },
    });
    if (!res.ok) {
      let msg = "No se pudo abrir el documento (" + res.status + ").";
      try {
        const err = await res.json();
        if (err.detail) msg = err.detail;
      } catch { /* respuesta no JSON */ }
      throw new Error(msg);
    }
    return await res.blob();
  },

  // ---------- gestion de usuarios (solo coordinacion) ----------
  usuarios: {
    listar: () => pedir("/usuarios"),
    crear: (u) =>
      pedir("/usuarios", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(u),
      }),
    actualizar: (usuario, cambios) =>
      pedir(`/usuarios/${encodeURIComponent(usuario)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cambios),
      }),
    borrar: (usuario) =>
      pedir(`/usuarios/${encodeURIComponent(usuario)}`, { method: "DELETE" }),
  },
};
