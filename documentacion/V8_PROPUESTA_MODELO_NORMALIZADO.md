# Propuesta de esquema v8: modelo normalizado sin valores NULL

**Estado: propuesta.** No está aplicada en `nucleo/bd.py` ni en `datos/sistema.db`.
El prototipo sigue con el esquema v7 (ver `DISENO_BD.md`).

## Archivos

| Archivo | Qué es |
|---|---|
| `sql/V8_ESQUEMA_PROPUESTO.sql` | Definición completa: 24 tablas, 29 claves foráneas, 19 disparadores y datos de referencia |
| `sql/V8_EXTENSION_EXPERIENCIA_PROPUESTA.sql` | 5 tablas opcionales para las mejoras de experiencia (personalización, valoraciones, ámbito de la conversación) |
| `sql/verificar_esquema_v8.py` | Crea el esquema en memoria y ejecuta 129 comprobaciones |
| `sql/ensayar_migracion_v8.py` | Lee `datos/sistema.db` en solo lectura y comprueba, en memoria, que sus datos caben en el v8 |
| `generar_modelo_bd_v8.py` | Dibuja `modelo_bd_v8_propuesto.png` y `modelo_bd_v8_extension_propuesta.png` |

## Reglas

1. Ninguna clave (primaria, foránea o alterna) admite NULL.
2. Ninguna columna admite NULL: un dato opcional vive en su propia tabla.
3. Todas las tablas están en forma normal de Boyce-Codd.
4. Las reglas se declaran en la base (PK, FK, UNIQUE, CHECK y disparadores).
5. Todas las tablas son `STRICT`.
6. Las fechas son texto `AAAA-MM-DD HH:MM:SS` validado con `CHECK`.

## Cambios frente al v7

| | v7 | v8 |
|---|---|---|
| Tablas | 20 | 24 |
| Claves foráneas | 24 | 29 |
| Columnas que admiten NULL | 6 | 0 |
| Tablas `STRICT` | 0 | 24 |

- `ambitos` (nueva): entidad genérica de `carreras` y `cursos`, que comparten su clave primaria
  con ella (IDEF1X, 3.6.3 d). `documentos` y `consulta_eventos` apuntan a `ambito_id`; desaparecen
  `documento_curso`, `evento_curso` y el `carrera_id` que se podía deducir del curso.
- `documento_vigencias`, `version_restauraciones`, `conversacion_resumenes` y `parametro_rangos`
  (nuevas): reemplazan a las columnas `vigencia`, `restaurada_de`, `resumen`/`resumen_hasta` y
  `minimo`/`maximo`.
- `categorias` (nueva): catálogo que reemplaza la lista fija del `CHECK` de `consulta_eventos`.
- `cursos.activo`: permite cerrar un curso sin borrarlo.
- `logs.detalle` pasa a `NOT NULL DEFAULT ''`.
- Los borrados de carreras y cursos pasan a `RESTRICT` cuando hay documentos o consultas registradas.

## Verificación

```
python documentacion/sql/verificar_esquema_v8.py     # 129 comprobaciones
python documentacion/sql/ensayar_migracion_v8.py     # 33 comprobaciones, sin tocar la base real
```

Lo que la base no puede exigir sola (que una fila madre tenga su fila hija) lo revisan tres
consultas del verificador: todo ámbito es exactamente una carrera o un curso, todo parámetro
numérico tiene su rango y todo vínculo actor-cuenta corresponde a un actor de tipo usuario.

## Para aplicarla

Requiere una migración v7 → v8 en `nucleo/bd.py` (con respaldo previo, como las anteriores), y
ajustar las consultas que hoy leen `documento_curso`, `evento_curso`, `vigencia`, `resumen` y los
rangos de `parametros`. Al migrar, los cursos reciben un `id` nuevo (el de su ámbito); ChromaDB no
se ve afectado porque usa el nombre de la carrera y del curso y el `id` del documento.
