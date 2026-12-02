# Diseño de base de datos (esquema v7)

El sistema usa **dos almacenes** y los PDF en disco:

| Almacén | Tecnología | Ubicación | Qué guarda |
|---|---|---|---|
| Relacional | SQLite | `datos/sistema.db` | Toda la información del sistema (**20 tablas**, 24 claves foráneas) |
| Vectores | ChromaDB | `datos/chroma_db/` | Fragmentos de los PDF y sus embeddings |
| Archivos | carpetas | `datos/docs/<carrera>/global/` y `datos/docs/<carrera>/cursos/<curso>/` | Los PDF; las versiones anteriores, en la subcarpeta `_versiones/` |

**Regla del esquema v7: ninguna clave primaria ni foránea admite `NULL`.** Una
relación opcional no se guarda como una clave foránea vacía: se guarda como una
fila que existe o no existe en una **tabla de vínculo** cuyas claves sí son
obligatorias. La prueba `test_ninguna_clave_admite_nulos` lo comprueba sobre la
definición real de cada tabla.

El diseño se presenta en dos pasos:

1. **Modelo conceptual**: las entidades que piden los requisitos.

   ![Modelo conceptual](modelo_conceptual.png)

2. **Modelo lógico normalizado**: lo que la base necesita para funcionar
   (claves, tablas de vínculo, auditoría y configuración).

   ![Modelo lógico](modelo_bd_sql.png)

Para comparar, este era el esquema anterior (v6), con las siete claves
foráneas que admitían `NULL` marcadas en rojo:

![Esquema anterior v6](modelo_bd_v6_anterior.png)

Los diagramas se generan con `python documentacion/generar_modelo_conceptual.py`
y `python documentacion/generar_modelo_bd.py` (este último dibuja el v6 y el v7).

**Qué cambió de la v6 a la v7:**

| En la v6 | En la v7 | Por qué |
|---|---|---|
| `documentos.curso_id` (nulo = normativa general) | `documentos.ambito` + tabla `documento_curso` | El curso es opcional: el vínculo existe solo si el documento es de un curso |
| `consulta_eventos.curso_id` (nulo = consulta general) | tabla `evento_curso` | Igual que el anterior |
| `documento_versiones.subido_por`, `logs.usuario_id`, `parametros.actualizado_por` (nulos) | `actor_id` → tablas `actores` y `actor_usuario` | Distinguir una persona, el sistema, alguien sin sesión y un origen histórico, sin usuarios ficticios |
| `sesiones.token` y `parametros.clave` sin `NOT NULL` | Toda clave primaria con `NOT NULL` explícito | En SQLite una clave primaria de texto admite `NULL` si no se declara |
| `mensajes.citas` (JSON) | Se retira | Era una copia de lo que ya está en `citas_mensaje` |
| Tabla `consultas` (legado v5) | Sale del esquema | Tenía dos claves nulas y la pregunta literal ligada al usuario |
| 5 disparadores | 13 disparadores | Las reglas entre una fila y su vínculo |

Lo que sale del esquema **no se borra**: se mueve a `datos/archivo_v6.db`
(ver la sección 4).

---

## 1. Las relaciones, una por una

| # | Relación (hija → padre) | Cardinalidad | Al borrar el padre | Qué significa |
|---|---|---|---|---|
| 1 | `carreras.facultad_id` → `facultades` | N:1 | RESTRICT | Una carrera pertenece a una facultad; no se borra una facultad con carreras |
| 2 | `cursos.carrera_id` → `carreras` | N:1 | CASCADE | Un curso existe dentro de una carrera |
| 3 | `usuarios.rol_id` → `roles` | N:1 | RESTRICT | Cada usuario tiene exactamente un rol |
| 4-5 | `usuario_carrera` → `usuarios`, `carreras` | N:M | CASCADE | A qué carreras pertenece cada usuario (define su ámbito de acceso) |
| 6-7 | `curso_docente` → `cursos`, `usuarios` | N:M | CASCADE | Qué docentes dictan cada curso (define qué gestiona cada docente) |
| 8 | `sesiones.usuario_id` → `usuarios` | N:1 | CASCADE | Sesiones abiertas de un usuario; se revocan al desactivarlo |
| 9 | `actor_usuario.actor_id` → `actores` | 0..1 : 1 | RESTRICT | El actor que representa a una cuenta |
| 10 | `actor_usuario.usuario_id` → `usuarios` | 0..1 : 1 | CASCADE | Al eliminar la cuenta cae el vínculo; el actor queda como «usuario eliminado» |
| 11 | `documentos.carrera_id` → `carreras` | N:1 | CASCADE | Todo documento es de una carrera |
| 12 | `documento_curso.documento_id` → `documentos` | 0..1 : 1 | CASCADE | El vínculo se va con su documento |
| 13 | `documento_curso.curso_id` → `cursos` | N:1 | **RESTRICT** | No se elimina un curso que tiene documentos |
| 14 | `documento_versiones.documento_id` → `documentos` | N:1 | CASCADE | Cada subida del PDF es una versión; un documento tiene al menos una |
| 15 | `documento_versiones.actor_id` → `actores` | N:1 | RESTRICT | Quién publicó la versión |
| 16 | `conversaciones.usuario_id` → `usuarios` | N:1 | CASCADE | El historial es de su dueño |
| 17 | `mensajes.conversacion_id` → `conversaciones` | N:1 | CASCADE | Mensajes de una conversación |
| 18 | `citas_mensaje.mensaje_id` → `mensajes` | N:1 | CASCADE | Citas de una respuesta; se van con ella |
| 19 | `citas_mensaje.documento_version_id` → `documento_versiones` | N:1 | **RESTRICT** | La versión citada no se puede borrar mientras una respuesta la cite |
| 20 | `consulta_eventos.carrera_id` → `carreras` | N:1 | RESTRICT | Ámbito del evento analítico |
| 21 | `evento_curso.evento_id` → `consulta_eventos` | 0..1 : 1 | CASCADE | El vínculo se va con su evento |
| 22 | `evento_curso.curso_id` → `cursos` | N:1 | **RESTRICT** | No se elimina un curso que tiene consultas registradas |
| 23 | `logs.actor_id` → `actores` | N:1 | RESTRICT | Bitácora: quién hizo qué |
| 24 | `parametros.actualizado_por_actor_id` → `actores` | N:1 | RESTRICT | Quién cambió un parámetro |

Las 24 son obligatorias. `consulta_eventos` **no tiene relación con `usuarios`,
`conversaciones` ni `mensajes`**: es deliberado, para que la analítica no pueda
vincularse a una persona.

**Por qué `RESTRICT` en los vínculos con `cursos`.** Si el vínculo cayera en
cascada al eliminar un curso, el documento sobreviviría sin él y pasaría a
tratarse como normativa general: el material de un curso aparecería en las
respuestas generales. Con `RESTRICT`, primero hay que eliminar o conservar esos
documentos de forma explícita.

---

## 2. Diccionario de datos

Definido en `nucleo/bd.py`, que es la **fuente de verdad** del esquema.

### Estructura académica

| Tabla | Columnas | Reglas |
|---|---|---|
| `facultades` | id, nombre | nombre único y no vacío |
| `carreras` | id, facultad_id, nombre | nombre único y no vacío |
| `cursos` | id, carrera_id, nombre | único por (carrera, nombre) |
| `curso_docente` | curso_id, usuario_id | PK compuesta. **Disparador:** solo acepta un usuario con rol docente que pertenezca a la carrera del curso |

### Identidad y actores

| Tabla | Columnas | Reglas |
|---|---|---|
| `roles` | id, nombre | estudiante, docente, coordinacion |
| `usuarios` | id, usuario, nombre, correo, password, rol_id, activo, creado_en | usuario y correo únicos; correo con formato validado; password = hash PBKDF2-HMAC-SHA256 con sal (nunca en claro) |
| `usuario_carrera` | usuario_id, carrera_id | PK compuesta |
| `sesiones` | token, usuario_id, creado_en, expira_en | el token viaja solo en el encabezado `Authorization`; caduca según el parámetro `horas_sesion` |
| `actores` | id, tipo | tipo ∈ {usuario, sistema, anonimo, historico}; de los tres últimos solo hay uno (índice único parcial) |
| `actor_usuario` | actor_id, usuario_id | PK = actor_id; usuario_id único. **Disparador:** solo para actores de tipo `usuario` |

Un **actor** es quien hizo una acción que se audita:

| Tipo | Quién es | Cuándo se usa |
|---|---|---|
| `usuario` | Una cuenta | Subir un documento, cambiar un parámetro, cualquier acción con sesión |
| `sistema` | Una tarea automática | La carga inicial de la carpeta de documentos y los valores por defecto de los parámetros |
| `anonimo` | Alguien sin sesión | Un intento de ingreso fallido |
| `historico` | Origen no registrado | Las filas que en la v6 no tenían autor; no se le atribuyen a nadie |

El actor de una cuenta se crea junto con ella, en la misma transacción. Al
**eliminar una cuenta**, su vínculo cae y el actor se conserva si dejó rastro
(versiones, bitácora o parámetros): ese rastro se muestra como «usuario
eliminado». Si no dejó rastro, el actor se elimina con la cuenta.

Un usuario **desactivado** (`activo = 0`) no puede iniciar sesión y sus
sesiones abiertas se cierran. Si a un docente se le retira una carrera o deja
de ser docente, pierde los cursos asignados de esa carrera (`nucleo/auth.py`).

**Qué puede hacer cada rol** (la API lo valida en cada ruta; la interfaz solo
oculta lo que cada rol no usa):

| Rol | Puede | No puede |
|---|---|---|
| estudiante | Chat sobre las carreras a las que pertenece, su propio historial, abrir las páginas citadas de documentos de su carrera | Ver documentos, métricas o usuarios; leer conversaciones ajenas; consultar otra carrera |
| docente | Documentos y análisis de consultas de **sus cursos asignados** | Tocar cursos ajenos o la normativa general; asignar docentes; usar el chat |
| coordinacion | En **sus carreras**: normativa general, cursos, asignación de docentes y panel de estadísticas. En todo el sistema: carreras, usuarios, parámetros y bitácora | Ver documentos o estadísticas de una carrera que no tiene a su cargo; cambiar su propio rol, desactivarse o eliminarse |

### Documentos del RAG

| Tabla | Columnas | Reglas |
|---|---|---|
| `documentos` | id, carrera_id, nombre, ambito, activo, vigencia, creado_en | ambito ∈ {general, curso}. Entre los generales, el nombre es único por carrera (índice único parcial). **Disparador:** carrera, nombre y ámbito no cambian |
| `documento_curso` | documento_id, curso_id | PK = documento_id. **Disparadores:** solo para un documento de ámbito `curso`, con un curso de su misma carrera y sin repetir el nombre dentro del curso; el vínculo no se modifica ni se quita suelto |
| `documento_versiones` | id, documento_id, numero, ruta, fragmentos, actor_id, subido_en, restaurada_de | número ≥ 1 y único por documento; ruta única |

- `ambito` es un **discriminador**: dice de qué clase es el documento y no
  cambia. Permite que la unicidad del nombre de la normativa general sea
  declarativa y que el disparador rechace un vínculo que la contradiga.
- `restaurada_de` es un dato informativo (el número de la versión copiada), no
  una clave foránea.
- Subir un PDF con un nombre que ya existe en ese ámbito crea la **versión
  siguiente**. La anterior se mueve a `_versiones/` y su `ruta` se actualiza.
- **Restaurar** funciona como `git revert`: restaurar la v1 cuando la vigente
  es la v3 crea una **v4** con el contenido de la v1 (`restaurada_de = 1`).
- Solo la versión vigente (la de número más alto) está indexada en ChromaDB.
- **Desactivar** un documento quita sus fragmentos de ChromaDB (el chat deja
  de usarlo) sin borrar nada. **Activarlo** lo vuelve a indexar.
- **Eliminar** un documento se rechaza (HTTP 409) si alguna respuesta del chat
  lo cita: en ese caso se desactiva. Así una cita histórica nunca queda rota.

### Chat y citas

| Tabla | Columnas | Reglas |
|---|---|---|
| `conversaciones` | id, usuario_id, titulo, iniciada_en, resumen, resumen_hasta | solo su dueño la lee, la usa o la borra |
| `mensajes` | id, conversacion_id, rol, texto, creado_en | rol ∈ {user, bot} |
| `citas_mensaje` | id, mensaje_id, documento_version_id, pagina, seccion | página ≥ 1; única por (mensaje, versión, página, sección) |

**Cómo se abre una cita.** La respuesta del chat trae, por cada cita,
`documento_id`, `version` y `pagina` (nunca una ruta de archivo). El visor pide
`GET /documentos/{id}/versiones/{numero}/paginas/{pagina}` y el servidor busca
en el catálogo el archivo **de esa versión**. Por eso, si después se publica la
v2, una respuesta antigua sigue mostrando la página de la v1 que la respaldó.

La **memoria conversacional** (`nucleo/memoria.py`) usa `conversaciones.resumen`
y `resumen_hasta`; solo sirve para entender la pregunta: la respuesta sale
únicamente de los documentos. `resumen_hasta` es una marca de avance (los
mensajes con id menor o igual ya están resumidos; 0 = ninguno), no una
referencia a un mensaje.

### Analítica

| Tabla | Columnas | Reglas |
|---|---|---|
| `consulta_eventos` | id, carrera_id, modo, categoria, con_respaldo, origen, dia | categoría ∈ vocabulario cerrado; modo ∈ {general, curso, ambos}; origen ∈ {chat, migracion, sintetico}; `dia` es una fecha sin hora. **Disparador:** carrera y modo no cambian |
| `evento_curso` | evento_id, curso_id | PK = evento_id. **Disparadores:** solo para una consulta que no es de modo `general`, con un curso de su misma carrera; el vínculo no se modifica ni se quita suelto |

**Categorías** (`nucleo/categorias.py`): `horas`, `plazos`, `formatos`,
`evaluacion`, `requisitos`, `tramites`, `otros`. La pregunta se clasifica en
memoria por palabras clave (determinístico, sin llamar al modelo) y se descarta;
solo se guarda la categoría. Es una heurística sencilla cuya precisión **no está
evaluada**; el vocabulario debe validarse con la coordinación.

El panel (`GET /metricas`) devuelve únicamente agregados: totales, categorías
más consultadas, **brechas documentales** (categorías con consultas sin
respaldo) y, para la coordinación, el reparto por ámbito (normativa general y
cada curso). Acepta un rango de fechas opcional (`desde`, `hasta`, en formato
AAAA-MM-DD; ambos días cuentan). Los saludos y agradecimientos no se cuentan
como consultas.

### Auditoría y configuración

| Tabla | Columnas | Nota |
|---|---|---|
| `logs` | id, actor_id, accion, detalle, creado_en | bitácora: login, login fallido, altas, bajas, cambios de documentos y de parámetros |
| `parametros` | clave, valor, tipo, minimo, maximo, descripcion, actualizado_por_actor_id, actualizado_en | valores que antes estaban fijos en el código |

La coordinación cambia los parámetros desde **Configuración** (umbral de
similitud, top-k, máximo de citas, modelo, temperatura, horas de sesión, tamaño
máximo de PDF y los mensajes fijos del asistente). Cada valor se valida por
tipo y rango, y cada cambio queda en `logs`. La **API key** del modelo no es un
parámetro: es un secreto y se queda en `secretos.toml` o en variables de entorno.

---

## 3. Reglas de integridad

- **Ninguna clave admite `NULL`**: toda clave primaria y toda clave foránea
  están declaradas `NOT NULL`. `bd.claves_que_admiten_nulo()` lo revisa sobre
  `PRAGMA table_info` y `PRAGMA foreign_key_list`.
- **Claves foráneas** activadas en cada conexión (`PRAGMA foreign_keys = ON`)
  y con `ON DELETE` definido (ver la tabla de relaciones).
- **CHECK** en los valores cerrados: `activo IN (0,1)`, `rol IN ('user','bot')`,
  `ambito`, `modo`, `tipo`, `categoria`, `origen`, formato de correo, nombres no
  vacíos, página ≥ 1.
- **Índices únicos parciales**: un solo actor `sistema`, `anonimo` e
  `historico`; nombre único entre los documentos generales de una carrera.
- **Fechas**: columnas `DATETIME` (o `DATE` en `consulta_eventos.dia`) que se
  llenan solas y tienen un `CHECK` que rechaza texto que no sea una fecha válida.
- **Disparadores** (lo que una clave foránea no puede expresar):

  | Disparadores | Regla |
  |---|---|
  | `trg_documento_curso_ins` | El vínculo exige un documento de ámbito `curso`, un curso de su carrera y un nombre que no se repita en el curso |
  | `trg_evento_curso_ins` | El vínculo exige una consulta que no sea de modo `general` y un curso de su carrera |
  | `trg_actor_usuario_ins` | Solo un actor de tipo `usuario` se vincula con una cuenta |
  | `trg_*_upd` (3) | Un vínculo no se modifica |
  | `trg_*_del` (3) | Un vínculo no se quita suelto: solo desaparece junto con la fila a la que pertenece |
  | `trg_documentos_fijo`, `trg_consulta_eventos_fijo`, `trg_actores_fijo` | Los discriminadores (`ambito`, `modo`, `tipo`), la carrera y el nombre de un documento no cambian |
  | `trg_curso_docente_ins` | Solo se asigna a un curso a un docente de su carrera |

- **Lo que la base no puede exigir sola.** Que una fila de ámbito `curso`
  *tenga* su vínculo: la fila madre se inserta primero y los disparadores de
  SQLite no se pueden diferir al final de la transacción. Lo garantiza el
  código, que inserta ambas filas en una misma transacción
  (`bd.registrar_version`, `bd._insertar_evento`, `auth.crear_usuario`), y lo
  comprueba `bd.revisar_integridad()`, que `verificar.py` ejecuta en cada
  arranque de verificación.
- **Transacciones**: cada operación corre dentro de `bd.transaccion()`; si algo
  falla se hace `ROLLBACK`.
- **Índices** sobre las claves foráneas más consultadas.
- **Archivos, SQLite y ChromaDB** no comparten transacción: la ingesta deshace
  sus pasos si algo falla y `ingest.reconciliar()` corrige diferencias al arrancar.

Todas estas reglas tienen prueba automática en `pruebas/test_v1_seguridad.py`
(clase `PruebasIntegridad`).

---

## 4. Privacidad y retención de datos

| Dato | Dónde vive | Quién lo ve | Retención |
|---|---|---|---|
| Preguntas y respuestas | `mensajes` (historial del estudiante) | Solo su dueño | Hasta que el estudiante borra la conversación o se elimina su cuenta (CASCADE) |
| Analítica | `consulta_eventos` y `evento_curso` | Coordinación (su carrera) y docente (su curso), solo como agregados | Indefinida: no contiene pregunta, usuario ni hora |
| Bitácora | `logs` | Coordinación | Pendiente de definir con la institución |
| Consultas literales v5 y JSON de citas | `datos/archivo_v6.db` (fuera del esquema) | Nadie: ninguna ruta lo lee | **Pendiente de decisión.** No se borra automáticamente |

- Borrar una conversación elimina sus mensajes y sus citas; los agregados no
  cambian porque no están vinculados a ella.
- Riesgo residual documentado: en un ámbito con muy pocos estudiantes, un
  agregado pequeño (por ejemplo "1 consulta de plazos hoy en el curso X") podría
  atribuirse a alguien. Mitigación pendiente de validar: umbral mínimo de
  frecuencia antes de mostrar una categoría.
- **Archivo de legado** (`datos/archivo_v6.db`, no viaja en git): al migrar a la
  v7, la tabla `consultas` de la v5 (pregunta literal y usuario) y el JSON de
  citas de `mensajes` salen de `sistema.db` y se guardan ahí, en dos tablas sin
  relaciones (`consultas_v5` y `mensajes_citas_json`). Sus datos ya están
  representados en el esquema: los eventos en `consulta_eventos` (sin texto ni
  usuario) y las citas en `citas_mensaje`. El archivo se puede eliminar cuando
  la institución apruebe la política de retención.

---

## 5. Versiones del esquema y migraciones

La versión se guarda en `PRAGMA user_version` (= 7). Al arrancar,
`bd.inicializar()` lleva una base antigua a la versión actual:

| De → a | Qué hace |
|---|---|
| v1 | Se recrea (era otro modelo, solo datos de demostración) |
| v2 → v5 | Cambios aditivos en sitio: columnas `restaurada_de`, resumen de la memoria y `vigencia` |
| v5 → v6 | Tablas `citas_mensaje` y `consulta_eventos` (ya no es un paso propio: se resuelve dentro de la migración a v7) |
| **v5 o v6 → v7** | Reconstruye el esquema con la regla de claves sin nulos (ver abajo) |

**Cómo migra a v7.** La base nueva se arma en **otro archivo**
(`sistema.db.v7`), se llenan sus tablas desde la anterior y solo si supera las
comprobaciones reemplaza a `sistema.db`. Si algo falla, la base original queda
exactamente como estaba.

| Dato en la base anterior | En la v7 |
|---|---|
| `documentos.curso_id` nulo / con valor | `ambito = 'general'` / `ambito = 'curso'` y una fila en `documento_curso` |
| `consulta_eventos.curso_id` | Una fila en `evento_curso`. Un evento sin curso es de modo `general` |
| `subido_por`, `usuario_id`, `actualizado_por` con valor | El actor de esa cuenta |
| Esos mismos campos en nulo | El actor `historico` (no se le atribuyen a nadie) |
| `mensajes.citas` (JSON) | Ya está en `citas_mensaje`; el JSON va al archivo de legado |
| Tabla `consultas` | Va al archivo de legado. Si la base era v5, de ella se derivan los eventos |

Garantías, comprobadas en `PruebasMigracionV7` (desde una base v5 y desde una
v6) y en el ensayo sobre una copia de la base real:

1. **Respaldo automático** previo en `datos/respaldos/sistema_v<n>_<fecha>.db`
   (API de backup de SQLite).
2. **Conserva los `id`**: ChromaDB guarda `documento_id` y `version` en cada
   fragmento, así que el índice vectorial no se reconstruye.
3. **No pierde filas**: las tablas que no cambian de forma quedan idénticas y
   las demás conservan su número de filas.
4. **Íntegra:** `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check` vacío,
   ninguna clave admite nulo y `bd.revisar_integridad()` no reporta problemas.
5. **Repetible:** volver a arrancar no migra de nuevo ni crea otro respaldo.

Para volver atrás basta restaurar el respaldo sobre `datos/sistema.db` con el
código anterior.

---

## 6. Base vectorial (ChromaDB)

No es relacional. Cada fragmento se guarda con su texto (título de la sección +
trozo de ~500 caracteres), su embedding (384 números, MiniLM) y estos metadatos:

```json
{
  "fuente": "Modelo_de_Practicas_Preprofesionales_RR_2023.pdf",
  "pagina": 25,
  "seccion": "14 Evidencias de las prácticas preprofesionales › 14.2 Prácticas de inserción…",
  "scope": "computacion|global",
  "path": "computacion/global/Modelo_de_Practicas_Preprofesionales_RR_2023.pdf",
  "documento_id": 1,
  "version": 1,
  "contexto": "texto completo de la sección (hasta 1.800 caracteres)"
}
```

- `scope` = `<carrera>|global` o `<carrera>|curso:<curso>`; la búsqueda filtra
  por él según el ámbito elegido en el chat.
- id = `d<documento_id>v<version>-<n>`.
- `contexto` es lo que lee el modelo de lenguaje; el texto corto es lo que se
  convierte en vector (ver DISENO_ARQUITECTURA.md, "Fragmentación por secciones").

El vínculo entre las dos bases es el **id de documento y su versión**:
ChromaDB solo contiene fragmentos de la versión vigente de documentos activos.
`ingest.reconciliar()` lo comprueba y corrige al arrancar.

---

## 7. Si cambias de computadora

`sistema.db` y `chroma_db/` no viajan en git. `python arrancar.py` crea la base,
registra los PDF de `datos/docs/` con la vigencia de `datos/docs/vigencias.json`
y reconcilia ChromaDB. Si copias una `sistema.db` de una versión anterior, se
actualiza sola al arrancar (con respaldo previo).

La variable de entorno `PRACTICUM_DATOS` cambia la carpeta de datos: la usan las
pruebas automáticas para trabajar sobre una copia temporal sin tocar `datos/`.
