"""Retirar fotos repetidas con las comprobaciones de seguridad."""
import ctypes
import os
import shutil

from send2trash import send2trash

from analizador import CARPETA_APARTADAS, sha256


def tiene_papelera(ruta):
    """En unidades de red o extraíbles Windows puede borrar sin pasar por la papelera."""
    if os.name != "nt":
        return True
    unidad = os.path.splitdrive(os.path.realpath(ruta))[0]
    return ctypes.windll.kernel32.GetDriveTypeW(unidad + "\\") == 3  # disco fijo


def intacta(f):
    try:
        st = os.stat(f["ruta"])
        return st.st_size == f["peso"] and st.st_mtime_ns == f["mtime"] and sha256(f["ruta"]) == f["sha"]
    except OSError:
        return False


def raiz_de(ruta, raices):
    """La carpeta elegida que contiene la ruta (la más exterior), o None."""
    nombre = os.path.normcase(ruta)
    contienen = [r for r in raices if nombre.startswith(os.path.join(os.path.normcase(r), ""))]
    return min(contienen, key=len, default=None)


def apartar(f, raices):
    # Cada foto se aparta dentro de su propia carpeta elegida. Si ha llegado por un
    # enlace a otro sitio, dentro de la carpeta donde está.
    raiz = raiz_de(f["ruta"], raices) or os.path.dirname(f["ruta"])
    destino = os.path.join(raiz, CARPETA_APARTADAS, os.path.relpath(f["ruta"], raiz))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    base, ext = os.path.splitext(destino)
    n = 1
    while os.path.exists(destino):
        destino = f"{base} ({n}){ext}"
        n += 1
    shutil.move(f["ruta"], destino)


def quitar(grupos, marcadas, accion, raices):
    """marcadas: rutas elegidas. accion: 'papelera' o 'apartar'.
    Devuelve (rutas retiradas, lista de fallos)."""
    plan = []
    for grupo in grupos:
        elegidas = [f for f in grupo if f["ruta"] in marcadas]
        if not elegidas:
            continue
        # Se puede quitar el grupo entero. Pero si se quería conservar alguna foto,
        # se comprueba que sigue en el disco antes de quitar las demás.
        conservadas = [f for f in grupo if f["ruta"] not in marcadas]
        if conservadas and not any(intacta(f) for f in conservadas):
            raise ValueError("Una foto que ibas a conservar ha cambiado o ya no existe. "
                             "Vuelve a analizar la carpeta.")
        plan += elegidas
    if accion == "papelera" and not all(tiene_papelera(f["ruta"]) for f in plan):
        raise ValueError("Esta unidad no tiene papelera fiable. Usa «Mover a _repetidas».")
    hechas, fallos = set(), []
    for f in plan:
        if not intacta(f):
            fallos.append(f"{f['ruta']}: ha cambiado desde el análisis")
            continue
        try:
            if accion == "papelera":
                send2trash(os.path.normpath(f["ruta"]))
            else:
                apartar(f, raices)
            hechas.add(f["ruta"])
        except OSError as e:
            fallos.append(f"{f['ruta']}: {e}")
    return hechas, fallos
