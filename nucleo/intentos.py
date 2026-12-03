"""
Limite de intentos fallidos de acceso (OWASP ASVS 5.0, requisito 6.3.1).

Frena dos ataques contra el inicio de sesion:
  - fuerza bruta: probar muchas contrasenas contra una misma cuenta;
  - relleno de credenciales: probar muchas cuentas desde un mismo origen.

Los fallos se cuentan en memoria durante una VENTANA de tiempo. El servidor
corre en un solo proceso; si se reinicia, la cuenta empieza de cero. Un intento
rechazado por el limite no suma fallos, asi que el bloqueo no se alarga solo.
"""
import math
import threading
import time

VENTANA = 15 * 60        # segundos durante los que cuenta un fallo
MAX_POR_CUENTA = 5       # fallos permitidos para un mismo usuario o correo
MAX_POR_ORIGEN = 30      # fallos permitidos desde una misma direccion (varias cuentas).
                         # Si la API se publica detras de un proxy, todos los usuarios
                         # comparten direccion: ahi hay que leer la del cliente real.

reloj = time.monotonic   # las pruebas lo sustituyen para no esperar de verdad
_fallos = {}             # clave -> instantes de los fallos que aun cuentan
_candado = threading.Lock()


def _claves(identificador, origen):
    claves = [(("cuenta", (identificador or "").strip().lower()[:120]), MAX_POR_CUENTA)]
    if origen:
        claves.append((("origen", origen), MAX_POR_ORIGEN))
    return claves


def _vigentes(clave, ahora):
    vivos = [t for t in _fallos.get(clave, ()) if ahora - t < VENTANA]
    if vivos:
        _fallos[clave] = vivos
    else:
        _fallos.pop(clave, None)
    return vivos


def espera(identificador, origen=None):
    """Segundos que faltan para poder intentar de nuevo (0 si no hay bloqueo)."""
    ahora = reloj()
    falta = 0
    with _candado:
        for clave, maximo in _claves(identificador, origen):
            vivos = _vigentes(clave, ahora)
            if len(vivos) >= maximo:
                falta = max(falta, vivos[-maximo] + VENTANA - ahora)
    return math.ceil(falta)


def registrar_fallo(identificador, origen=None):
    """Anota un intento fallido. Devuelve True si con el se alcanza el limite."""
    ahora = reloj()
    alcanzado = False
    with _candado:
        if len(_fallos) > 5000:                 # no crecer sin limite ante un ataque
            for clave in list(_fallos):
                _vigentes(clave, ahora)
        for clave, maximo in _claves(identificador, origen):
            vivos = _vigentes(clave, ahora) + [ahora]
            _fallos[clave] = vivos
            alcanzado = alcanzado or len(vivos) == maximo
    return alcanzado


def registrar_exito(identificador):
    """Un acceso correcto borra los fallos de esa cuenta (no los del origen)."""
    with _candado:
        _fallos.pop(_claves(identificador, None)[0][0], None)


def reiniciar():
    """Olvida todos los fallos (para las pruebas)."""
    with _candado:
        _fallos.clear()
