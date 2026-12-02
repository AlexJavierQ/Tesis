# -*- coding: utf-8 -*-
r"""
RECORRIDO DE PUNTA A PUNTA del prototipo, desde la interfaz, con los tres roles.

Abre un Chrome sin ventana (protocolo DevTools) y hace lo mismo que haria una
persona: entra como estudiante, docente y coordinacion y comprueba los 13
requisitos funcionales (55 comprobaciones). De paso guarda capturas de pantalla.

SE EJECUTA SOBRE UNA COPIA DE LOS DATOS, nunca sobre datos/ : crea y borra
cuentas, cursos, carreras y documentos de prueba. En PowerShell, desde la raiz:

    # terminal 1: la API sobre una copia de los datos
    Copy-Item datos $env:TEMP\practicum_demo -Recurse
    $env:PRACTICUM_DATOS = "$env:TEMP\practicum_demo"; $env:CORS_ORIGINS = "http://localhost:5183"
    python -m pruebas.datos_demo                       # cuentas de prueba locales
    python -m uvicorn interfaces.api:app --port 8010

    # terminal 2: la interfaz apuntando a esa API
    cd interfaces\react; $env:VITE_API_URL = "http://localhost:8010"; npm run dev -- --port 5183

    # terminal 3: el recorrido
    python pruebas\recorrido_e2e.py capturas

Requiere Google Chrome y el paquete `websockets`. Hace tres preguntas al modelo
de lenguaje, asi que necesita la clave configurada.
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

import fitz
import websockets

WEB = "http://localhost:5183"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PUERTO = 9333
SALIDA = sys.argv[1]
CLAVE = "demo2026"          # cuentas de prueba locales (python -m nucleo.auth --prueba)
os.makedirs(SALIDA, exist_ok=True)
DESCARGAS = tempfile.mkdtemp(prefix="descargas_e2e_")   # a donde baja el CSV de la actividad

resultados, errores_consola = [], []


def ok(nombre, condicion, detalle=""):
    resultados.append((nombre, bool(condicion), detalle))
    print(("  OK    " if condicion else "  FALLO ") + nombre + (f"   [{detalle}]" if detalle and not condicion else ""), flush=True)


def pdf(titulo, cuerpo):
    d = fitz.open()
    for n in (1, 2):
        p = d.new_page()
        p.insert_text((72, 90), f"{n} {titulo}", fontsize=16)
        p.insert_textbox(fitz.Rect(72, 120, 520, 700), cuerpo * 6, fontsize=11)
    ruta = os.path.join(tempfile.gettempdir(), "Guia_Informe_Final.pdf")
    d.save(ruta)
    return ruta


class Pagina:
    def __init__(self, ws):
        self.ws, self.n, self.pendientes = ws, 0, {}

    async def escuchar(self):
        async for crudo in self.ws:
            m = json.loads(crudo)
            if "id" in m and m["id"] in self.pendientes:
                self.pendientes.pop(m["id"]).set_result(m)
            elif m.get("method") == "Runtime.exceptionThrown":
                errores_consola.append(m["params"]["exceptionDetails"].get("text", "") + " "
                                       + str(m["params"]["exceptionDetails"].get("exception", {}).get("description", ""))[:200])
            elif m.get("method") == "Log.entryAdded" and m["params"]["entry"]["level"] == "error":
                errores_consola.append(m["params"]["entry"]["text"][:200] + " " + m["params"]["entry"].get("url", ""))

    async def cmd(self, metodo, **params):
        self.n += 1
        fut = asyncio.get_event_loop().create_future()
        self.pendientes[self.n] = fut
        await self.ws.send(json.dumps({"id": self.n, "method": metodo, "params": params}))
        r = await asyncio.wait_for(fut, 60)
        if "error" in r:
            raise RuntimeError(f"{metodo}: {r['error']}")
        return r.get("result", {})

    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError("JS: " + r["exceptionDetails"].get("exception", {}).get("description", str(r))[:300])
        return r["result"].get("value")

    async def esperar(self, cond, seg=20, que=""):
        fin = time.time() + seg
        while time.time() < fin:
            if await self.js(f"Boolean({cond})"):
                return True
            await asyncio.sleep(.25)
        print(f"     (tiempo agotado esperando: {que or cond})")
        return False

    async def captura(self, nombre, pausa=.9, con_avisos=False):
        await asyncio.sleep(pausa)       # deja terminar las animaciones
        if not con_avisos:               # los avisos flotantes no deben tapar la pantalla en la captura
            await self.js("document.querySelectorAll('.notificaciones').forEach(e => e.style.visibility = 'hidden')")
        r = await self.cmd("Page.captureScreenshot", format="png")
        await self.js("document.querySelectorAll('.notificaciones').forEach(e => e.style.visibility = '')")
        with open(os.path.join(SALIDA, nombre + ".png"), "wb") as f:
            f.write(base64.b64decode(r["data"]))

    async def clic(self, selector, texto=None, indice=0):
        """Clic en el elemento que cumple el selector (y contiene `texto`, si se indica)."""
        filtro = f".filter(e => e.textContent.includes({json.dumps(texto)}))" if texto else ""
        hecho = await self.js(f"""(() => {{
            const e = [...document.querySelectorAll({json.dumps(selector)})]{filtro}[{indice}];
            if (!e) return false; e.scrollIntoView({{block: 'center'}}); e.click(); return true; }})()""")
        if not hecho:
            raise RuntimeError(f"no encontre {selector!r} {texto or ''}")
        await asyncio.sleep(.35)

    async def escribir(self, selector, texto):
        await self.js(f"""(() => {{ const e = document.querySelector({json.dumps(selector)});
            e.focus(); e.select && e.select(); }})()""")
        await self.cmd("Input.insertText", text=texto)
        await asyncio.sleep(.1)

    async def poner(self, selector, valor, indice=0):
        """Fija el valor de un <input> controlado por React (p. ej. una fecha) y avisa del cambio."""
        await self.js(f"""(() => {{ const e = document.querySelectorAll({json.dumps(selector)})[{indice}];
            const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
            set.call(e, {json.dumps(valor)}); e.dispatchEvent(new Event('input', {{bubbles: true}})); }})()""")
        await asyncio.sleep(.3)

    async def elegir(self, selector, valor):
        await self.js(f"""(() => {{ const e = document.querySelector({json.dumps(selector)});
            const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
            set.call(e, {json.dumps(valor)}); e.dispatchEvent(new Event('change', {{bubbles: true}})); }})()""")
        await asyncio.sleep(.3)

    async def tecla(self, tecla, codigo):
        for tipo in ("keyDown", "keyUp"):
            await self.cmd("Input.dispatchKeyEvent", type=tipo, key=tecla, code=tecla,
                           windowsVirtualKeyCode=codigo, nativeVirtualKeyCode=codigo)
        await asyncio.sleep(.5)

    async def textos(self, selector):
        return await self.js(f"[...document.querySelectorAll({json.dumps(selector)})].map(e => e.textContent.trim())")

    async def avisos(self):
        return await self.textos(".notificacion p")

    async def entrar(self, usuario):
        await self.cmd("Page.navigate", url=WEB)
        await self.esperar("document.querySelector('.caja-login')", que="login")
        await self.escribir("input[autocomplete=username]", usuario)
        await self.escribir("input[type=password]", CLAVE)
        await self.clic("button[type=submit]")
        return await self.esperar("document.querySelector('.app')", que="entrar")

    async def salir(self):
        await self.clic(".btn-salir")
        await self.esperar("document.querySelector('.caja-login')")

    async def ir(self, seccion):
        await self.clic(".nav-item", seccion)
        await asyncio.sleep(1.2)

    async def preguntar(self, texto, seg=75):
        antes = len(await self.textos(".mensaje-bot .texto"))
        await self.escribir(".compositor-linea input", texto)
        await self.clic(".btn-enviar")
        await self.esperar(f"document.querySelectorAll('.mensaje-bot .texto').length > {antes} "
                           "&& !document.querySelector('.escribiendo')", seg, "respuesta del asistente")
        return (await self.textos(".mensaje-bot .texto"))[-1] if len(await self.textos(".mensaje-bot .texto")) > antes else ""

    async def confirmar(self):
        await self.esperar("document.querySelector('.dialogo')", 5, "dialogo")
        await self.clic(".dialogo button[type=submit]")
        await self.esperar("!document.querySelector('.hoja-fondo')", 5, "cierre del dialogo")


async def recorrido(p):
    # ============================ ESTUDIANTE ============================
    print("\nESTUDIANTE")
    await p.cmd("Page.navigate", url=WEB)
    await p.esperar("document.querySelector('.caja-login')")
    await p.captura("01_login", 1.4)
    await p.escribir("input[autocomplete=username]", "estudiante")
    await p.escribir("input[type=password]", "clave-incorrecta")
    await p.clic("button[type=submit]")
    ok("RF-01 rechaza credenciales incorrectas", await p.esperar("document.querySelector('.error-formulario')", 8))
    ok("RF-01 el estudiante inicia sesion", await p.entrar("estudiante"))
    ok("RF-01 el estudiante tiene una sola barra, con sus conversaciones (sin menu)",
       await p.textos(".nav-item") == [] and await p.esperar("document.querySelectorAll('.lateral .conversaciones').length === 1"
                                                              " && document.querySelectorAll('.conversaciones').length === 1", 5),
       await p.textos(".nav-item"))
    await p.captura("02_chat_inicio")

    r = await p.preguntar("¿Cuántas horas de prácticas tiene una carrera de ingeniería?")
    primera = r
    citas = await p.textos(".mensaje-bot:last-of-type .cita, .mensaje-bot .cita")
    ok("RF-02 responde con los documentos oficiales", "480" in r or "384" in r, r[:120])
    ok("RF-03 la respuesta muestra documento y pagina", bool(citas) and "pág." in citas[0], citas[:2])
    await p.captura("03_respuesta_citada")

    await p.clic(".cita")
    abierto = await p.esperar("document.querySelector('.visor-fuente-imagen') && document.querySelector('.visor-fuente-imagen').naturalWidth > 0", 20, "pagina del PDF")
    ok("RF-06 abre la pagina exacta del PDF citado", abierto, await p.textos(".hoja-cabecera"))
    await p.captura("04_visor_fuente", 1.2)
    await p.tecla("Escape", 27)
    ok("RF-06 el visor se cierra con Escape", await p.esperar("!document.querySelector('.hoja-fondo')", 5))

    r = await p.preguntar("¿Dónde queda la cafetería del campus?")
    sin = await p.js("Boolean(document.querySelector('.mensaje-bot.sin-respaldo'))")
    ok("RF-04 avisa cuando no hay informacion y no inventa", sin and "No encontr" in r, r[:120])
    ok("Sin derivacion a soporte humano", "coordinaci" not in r.lower() and "docente" not in r.lower(), r[:160])
    await p.captura("05_sin_respaldo")

    # alcance: solo el curso
    await p.clic(".segmentado button", "Solo el curso")
    ok("El alcance 'Solo el curso' muestra el selector de curso",
       await p.js("Boolean(document.querySelector('.compositor-pie select'))"))
    r = await p.preguntar("¿Qué evidencias se presentan en las prácticas de entorno laboral?")
    citas = await p.textos(".mensaje:last-of-type .cita, .mensaje-bot .cita")
    ok("RF-02 responde desde el material del curso", any("Practicum2" in c for c in citas), citas[-3:])
    ok("Las respuestas no remiten al docente ni a la coordinacion",
       not any(x in (primera + r).lower() for x in ("con el docente", "con la coordinaci", "la coordinación de")), (primera + " | " + r)[:400])
    ok("Las respuestas no muestran asteriscos de Markdown", "**" not in " ".join(await p.textos(".mensaje-bot .texto")))

    # historial
    n = len(await p.textos(".conversacion"))
    ok("RF-05 la conversacion queda en el historial", n >= 1, n)
    await p.clic(".conversaciones-cabecera button")          # nueva conversacion
    ok("RF-05 'Nueva conversacion' limpia el hilo", await p.esperar("document.querySelector('.bienvenida')", 5))
    await p.clic(".conversacion-abrir")
    ok("RF-05 reabre una conversacion con sus citas",
       await p.esperar("document.querySelectorAll('.mensaje').length >= 2 && document.querySelector('.cita')", 10))
    await p.captura("06_historial")
    await p.clic(".conversacion .btn-icono", indice=n - 1)   # borrar la mas antigua
    await p.esperar("document.querySelector('.dialogo')", 5)
    await p.captura("07_dialogo_borrar")
    await p.confirmar()
    ok("RF-05 borra una conversacion tras confirmarlo",
       await p.esperar(f"document.querySelectorAll('.conversacion').length === {n - 1}", 8))
    await p.salir()

    # ============================ DOCENTE ============================
    print("\nDOCENTE")
    ok("RF-01 el docente inicia sesion", await p.entrar("docente"))
    ok("RF-01 el docente ve Documentos y Estadisticas", await p.textos(".nav-item") == ["Documentos", "Estadísticas"],
       await p.textos(".nav-item"))
    await asyncio.sleep(1.2)
    await p.captura("08_docente_documentos")
    ok("RF-07 el docente ve los documentos de su curso", "Practicum2_Entorno_Laboral_2024.pdf" in " ".join(await p.textos(".fila-titulo")))
    ok("RF-07 el docente no ve la normativa general",
       "Reglamentos generales" not in " ".join(await p.textos(".ambito-cabecera h2, .indice-item")))

    async def subir(ruta):
        doc = await p.cmd("DOM.getDocument")
        nodo = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="input[type=file]")
        await p.cmd("DOM.setFileInputFiles", nodeId=nodo["nodeId"], files=[ruta])
        await asyncio.sleep(.5)

    def fila(extra=""):
        return ("[...document.querySelectorAll('.filas > li')].find(li => li.textContent.includes('Guia_Informe_Final.pdf')"
                + extra + ")")

    await subir(pdf("Guia del informe final", "El informe final del practicum se entrega en la semana quince. "))
    ok("RF-07 sube un PDF y queda indexado", await p.esperar(fila(" && li.textContent.includes('Versión 1')"), 60), await p.avisos())
    await subir(pdf("Guia del informe final (actualizada)", "El informe final se entrega en la semana dieciseis con anexos. "))
    ok("RF-07 subir el mismo nombre crea la version 2", await p.esperar(fila(" && li.textContent.includes('Versión 2')"), 60), await p.avisos())
    await p.js(fila() + ".querySelector('button[aria-expanded]').click()")
    await p.esperar(fila() + ".querySelector('.subpanel')", 8)
    await p.captura("09_docente_versiones")
    await p.js("[...document.querySelectorAll('.subpanel button')].find(b => b.textContent.includes('Restaurar')).click()")
    await p.confirmar()
    ok("RF-07 restaurar crea una version nueva (no borra ninguna)", await p.esperar(fila(" && li.textContent.includes('Versión 3')"), 60))
    await p.js("[..." + fila() + ".querySelectorAll('button')].find(b => b.textContent.includes('Desactivar')).click()")
    ok("RF-07 desactiva el documento", await p.esperar(fila(" && li.textContent.includes('Desactivado')"), 30))
    await p.js("[..." + fila() + ".querySelectorAll('button')].find(b => b.textContent.includes('Activar')).click()")
    ok("RF-07 vuelve a activarlo", await p.esperar(fila(" && li.querySelector('.insignia-exito')"), 30))
    await p.js(fila() + ".querySelector('button[aria-label^=Eliminar]').click()")
    await p.confirmar()
    ok("RF-07 elimina el documento tras confirmarlo", await p.esperar("!" + fila(), 30))

    await p.ir("Estadísticas")
    ok("RF-08 el docente ve las metricas de su curso", await p.esperar("document.querySelector('.resumen dd')", 10),
       await p.textos(".resumen dd"))
    ok("RF-08 solo puede elegir sus cursos", await p.textos(".filtros select option") == ["Practicum 2"],
       await p.textos(".filtros select option"))
    await p.captura("10_docente_estadisticas")
    await p.salir()

    # ============================ COORDINACION ============================
    print("\nCOORDINACION")
    ok("RF-01 la coordinacion inicia sesion", await p.entrar("coord"))
    menu = await p.textos(".nav-item")
    ok("La coordinacion administra el sistema (menu completo)",
       menu == ["Estadísticas", "Documentos", "Cursos y docentes", "Usuarios", "Carreras", "Configuración", "Actividad"], menu)
    ok("RF-10 panel de estadisticas de la carrera", await p.esperar("document.querySelector('.resumen dd')", 10),
       await p.textos(".resumen dd"))
    ok("RF-10 el panel muestra categorias y brechas", len(await p.textos(".tema")) >= 2)
    ok("RNF-03 el panel no muestra preguntas ni personas",
       "¿" not in " ".join(await p.textos(".tema, .tabla td")), "")
    ok("El panel ya no muestra los avisos superiores", not await p.js("Boolean(document.querySelector('.nota'))"))
    await p.captura("11_coord_panel")

    # filtro por fechas: periodo rapido, rango sin datos y vuelta a todo el historial
    total = int((await p.textos(".resumen dd"))[0])
    await p.clic(".filtros .segmentado button", "30 días")
    await p.esperar("document.querySelector('.resumen dd') || document.querySelector('.vacio')", 10)
    fechas = await p.js("[...document.querySelectorAll('.filtros input[type=date]')].map(e => e.value)")
    en_30 = int((await p.textos(".resumen dd") or ["0"])[0])
    ok("RF-10 el periodo rapido fija las fechas y acota las consultas",
       all(fechas) and fechas[0] < fechas[1] and 0 < en_30 < total, f"{fechas} {en_30} de {total}")
    await p.captura("11b_coord_panel_filtro")
    await p.poner(".filtros input[type=date]", "2020-01-01", 0)
    await p.poner(".filtros input[type=date]", "2020-01-31", 1)
    ok("RF-10 un rango sin consultas lo dice con claridad",
       await p.esperar("[...document.querySelectorAll('.vacio strong')].some(e => e.textContent.includes('No hay consultas en ese periodo'))", 10))
    await p.clic(".vacio button", "Ver todo")
    ok("RF-10 'Ver todo' vuelve al historial completo",
       await p.esperar(f"document.querySelector('.resumen dd') && document.querySelector('.resumen dd').textContent === '{total}'", 10),
       await p.textos(".resumen dd"))

    await p.ir("Documentos")
    await p.esperar("document.querySelector('.indice-item')", 10)
    ok("RF-09 la coordinacion gestiona la normativa general",
       "Reglamentos generales" in " ".join(await p.textos(".indice-item"))
       and "Modelo_de_Practicas" in " ".join(await p.textos(".fila-titulo")), await p.textos(".indice-item"))
    await p.captura("12_coord_documentos")

    await p.ir("Cursos y docentes")
    await p.esperar("document.querySelector('.fila-titulo')", 10)
    await p.clic(".encabezado .btn-primario")
    await p.escribir(".panel-formulario input", "Practicum 1")
    await p.clic(".panel-formulario .casilla", "Docente Demo 2")
    await p.clic(".panel-formulario button[type=submit]")
    ok("RF-12 crea un curso y le asigna docente",
       await p.esperar("[...document.querySelectorAll('.filas > li')].some(li => li.textContent.includes('Practicum 1') && li.textContent.includes('Docente Demo 2'))", 15),
       await p.avisos())
    await p.captura("13_cursos")

    await p.ir("Usuarios")
    await p.esperar("document.querySelector('.tabla tbody tr')", 10)
    await p.clic(".encabezado .btn-primario")
    campos = {"Nombre completo": "María Estudiante Prueba", "Correo": "maria.prueba@utpl.edu.ec",
              "Usuario": "mprueba", "Contraseña inicial": CLAVE}
    for etiqueta, valor in campos.items():
        await p.js(f"""(() => {{ const l = [...document.querySelectorAll('.panel-formulario label.campo')]
            .find(l => l.querySelector('span').textContent === {json.dumps(etiqueta)}); l.querySelector('input').focus(); }})()""")
        await p.cmd("Input.insertText", text=valor)
    await p.captura("14_usuario_nuevo")
    await p.clic(".panel-formulario button[type=submit]")
    fila_u = "[...document.querySelectorAll('.tabla tbody tr')].find(tr => tr.textContent.includes('mprueba'))"
    ok("RF-11 crea una cuenta con rol y carrera", await p.esperar(fila_u, 15), await p.avisos())
    await p.salir()
    ok("RF-11 la cuenta nueva puede iniciar sesion", await p.entrar("mprueba"))
    await p.salir()
    await p.entrar("coord")
    await p.ir("Usuarios")
    await p.esperar(fila_u, 10)
    await p.captura("15_usuarios")
    await p.js(fila_u + ".querySelector('td:nth-child(4) button').click()")
    ok("RF-11 desactiva la cuenta", await p.esperar(fila_u + ".textContent.includes('Inactivo')", 10))
    await p.salir()
    await p.cmd("Page.navigate", url=WEB)
    await p.esperar("document.querySelector('.caja-login')")
    await p.escribir("input[autocomplete=username]", "mprueba")
    await p.escribir("input[type=password]", CLAVE)
    await p.clic("button[type=submit]")
    ok("RF-11 una cuenta desactivada ya no entra", await p.esperar("document.querySelector('.error-formulario')", 8))
    await p.entrar("coord")
    await p.ir("Usuarios")
    await p.esperar(fila_u, 10)
    await p.js(fila_u + ".querySelector('button[aria-label^=\"Eliminar\"]').click()")
    await p.confirmar()
    ok("RF-11 elimina la cuenta tras confirmarlo", await p.esperar("!" + fila_u, 10))
    yo = "[...document.querySelectorAll('.tabla tbody tr')].find(tr => tr.textContent.includes('Usuario coord') && tr.textContent.includes('Tú'))"
    ok("Nadie se quita a si mismo (rol, estado y eliminar bloqueados)",
       await p.js(f"{yo}.querySelector('select').disabled && {yo}.querySelector('td:nth-child(4) button').disabled "
                  f"&& {yo}.querySelector('button[aria-label^=\"Eliminar\"]').disabled"))

    await p.ir("Carreras")
    await p.esperar("document.querySelector('.fila-titulo')", 10)
    await p.clic(".encabezado .btn-primario")
    await p.escribir(".panel-formulario input", "telecomunicaciones")
    await p.clic(".panel-formulario button[type=submit]")
    ok("RF-12 crea una carrera y queda a su cargo",
       await p.esperar("[...document.querySelectorAll('.filas > li')].some(li => li.textContent.includes('Telecomunicaciones') && li.textContent.includes('A tu cargo'))", 15),
       await p.avisos())
    ok("RF-12 cada carrera muestra quien la coordina en un recuadro con su titulo",
       await p.js("[...document.querySelectorAll('.fila > .dato')].some(d => d.querySelector('b').textContent === 'Coordina'"
                  " && d.querySelectorAll('span').length >= 1)"))
    ok("RF-12 la carrera nueva aparece en el selector de carrera activa",
       await p.esperar("[...document.querySelectorAll('.lateral-pie select option')].some(o => o.value === 'telecomunicaciones')", 8))
    await p.captura("16_carreras")

    await p.ir("Configuración")
    await p.esperar("document.querySelector('.parametro')", 10)
    param = "[...document.querySelectorAll('.parametro')].find(d => d.querySelector('h3').textContent === 'Citas por respuesta')"
    await p.js(param + ".querySelector('input').focus(); " + param + ".querySelector('input').select()")
    await p.cmd("Input.insertText", text="4")
    await p.js("[..." + param + ".querySelectorAll('button')].find(b => b.textContent.includes('Guardar')).click()")
    ok("RF-13 guarda un ajuste valido desde la interfaz",
       await p.esperar("[...document.querySelectorAll('.notificacion.exito p')].some(e => e.textContent.includes('Citas por respuesta'))", 10),
       await p.avisos())
    await p.js(param + ".querySelector('input').focus(); " + param + ".querySelector('input').select()")
    await p.cmd("Input.insertText", text="99")
    await p.js("[..." + param + ".querySelectorAll('button')].find(b => b.textContent.includes('Guardar')).click()")
    ok("RF-13 rechaza un valor fuera de rango",
       await p.esperar("document.querySelector('.notificacion.error')", 10), await p.avisos())
    await p.captura("17_configuracion", con_avisos=True)
    await p.js("[..." + param + ".querySelectorAll('button')].find(b => b.textContent.includes('Por defecto')).click()")
    await asyncio.sleep(1.5)

    await p.ir("Actividad")
    ok("El registro de actividad muestra las acciones del recorrido",
       await p.esperar("[...document.querySelectorAll('.tabla tbody tr')].some(tr => tr.textContent.includes('Carrera creada'))", 10),
       (await p.textos(".tabla tbody tr"))[:2])
    await p.captura("18_actividad")

    # exportar la actividad a CSV: se revisa el archivo que genera la pagina y que se descarga
    await p.js("""(() => { window.__csv = null; const crear = URL.createObjectURL.bind(URL);
        URL.createObjectURL = (b) => { b.text().then(t => { window.__csv = t; }); return crear(b); }; })()""")
    await p.clic(".encabezado button", "Exportar CSV")
    await p.esperar("window.__csv", 15, "CSV")
    csv = await p.js("window.__csv") or ""
    lineas = csv.lstrip(chr(0xFEFF)).split(chr(13) + chr(10))
    ok("Exporta la actividad a CSV (cabecera y una fila por registro)",
       lineas[0].replace(";", ",") == '"Fecha","Usuario","Acción","Categoría","Detalle"'
       and len(lineas) > 10 and any("Carrera creada" in x for x in lineas), lineas[:2])
    descargado = False
    for _ in range(20):
        descargado = any(f.startswith("actividad_") and f.endswith(".csv") for f in os.listdir(DESCARGAS))
        if descargado:
            break
        await asyncio.sleep(.25)
    ok("El CSV se descarga como archivo", descargado, os.listdir(DESCARGAS))
    await p.clic(".segmentado button", "Documentos")
    await p.js("window.__csv = null")
    await p.clic(".encabezado button", "Exportar CSV")
    await p.esperar("window.__csv", 15, "CSV filtrado")
    filtrado = (await p.js("window.__csv") or "").split(chr(13) + chr(10))[1:]
    ok("El CSV respeta el filtro puesto en pantalla",
       len(filtrado) >= 1 and all('"Documentos"' in x for x in filtrado), filtrado[:2])
    await p.salir()


async def main():
    perfil = tempfile.mkdtemp(prefix="chrome_e2e_")
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PUERTO}", f"--user-data-dir={perfil}",
                               "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
                               "--window-size=1240,775", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        destino = None
        for _ in range(40):
            try:
                paginas = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PUERTO}/json"))
                destino = next(x for x in paginas if x["type"] == "page")
                break
            except Exception:
                time.sleep(.3)
        async with websockets.connect(destino["webSocketDebuggerUrl"], max_size=80_000_000) as ws:
            p = Pagina(ws)
            oyente = asyncio.create_task(p.escuchar())
            for dominio in ("Page", "Runtime", "Log", "DOM"):
                await p.cmd(dominio + ".enable")
            await p.cmd("Emulation.setDeviceMetricsOverride", width=1240, height=775, deviceScaleFactor=2, mobile=False)
            await p.cmd("Page.setDownloadBehavior", behavior="allow", downloadPath=DESCARGAS)
            try:
                await recorrido(p)
            except Exception as e:
                ok("EL RECORRIDO SE INTERRUMPIO", False, repr(e)[:300])
                await p.captura("ZZ_interrupcion")
            oyente.cancel()
    finally:
        chrome.terminate()
    fallos = [r for r in resultados if not r[1]]
    print(f"\nRESULTADO: {len(resultados) - len(fallos)} de {len(resultados)} comprobaciones correctas.")
    print("Errores en la consola del navegador:", errores_consola or "ninguno")
    sys.exit(1 if fallos else 0)


asyncio.run(main())
