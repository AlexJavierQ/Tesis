import {
  MessageSquare, FileText, BookOpen, ChartColumn, Users, SlidersHorizontal, History, Landmark,
} from "lucide-react";

/**
 * Menu lateral de cada rol, agrupado por area. Hay tres roles: estudiante,
 * docente y coordinacion (que tambien administra el sistema).
 * Cada seccion: { clave, texto, icono }. La clave decide que pantalla se ve.
 * (La API valida los mismos permisos: esto solo ordena lo que cada uno ve.)
 */
const CHAT = { clave: "chat", texto: "Asistente", icono: MessageSquare };
const DOCUMENTOS = { clave: "documentos", texto: "Documentos", icono: FileText };
const CURSOS = { clave: "cursos", texto: "Cursos y docentes", icono: BookOpen };
const METRICAS = { clave: "metricas", texto: "Estadísticas", icono: ChartColumn };
const USUARIOS = { clave: "usuarios", texto: "Usuarios", icono: Users };
const INSTITUCION = { clave: "institucion", texto: "Carreras", icono: Landmark };
const CONFIGURACION = { clave: "configuracion", texto: "Configuración", icono: SlidersHorizontal };
const REGISTRO = { clave: "registro", texto: "Actividad", icono: History };

// El chat es solo del estudiante (la API rechaza /preguntar a los demas
// roles), asi que docente y coordinacion no lo tienen en su menu.
export const MENU = {
  estudiante: [
    { titulo: "Prácticum", secciones: [CHAT] },
  ],
  docente: [
    { titulo: "Mis cursos", secciones: [DOCUMENTOS, METRICAS] },
  ],
  coordinacion: [
    { titulo: "Mis carreras", secciones: [METRICAS, DOCUMENTOS, CURSOS] },
    { titulo: "Administración", secciones: [USUARIOS, INSTITUCION, CONFIGURACION, REGISTRO] },
  ],
};

export const NOMBRE_ROL = {
  estudiante: "Estudiante",
  docente: "Docente",
  coordinacion: "Coordinación",
};
