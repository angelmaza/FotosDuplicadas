"""Busca fotos repetidas: copias exactas (SHA-256) y parecidas (huella visual)."""
import hashlib
import os
import sqlite3
from collections import defaultdict

from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIF = True
except ImportError:
    HEIF = False

EXTENSIONES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
if HEIF:
    EXTENSIONES |= {".heic", ".heif"}

CARPETA_APARTADAS = "_repetidas"
# Archivos de OneDrive y similares que solo están en la nube: leerlos los descargaría.
SOLO_EN_NUBE = 0x00400000 | 0x00001000


def recorrer(raices, estado):
    """Devuelve las fotos de las carpetas y sus hijas, sin visitar dos veces lo mismo.
    Una foto leída dos veces parecería repetida de sí misma y se podría borrar la única copia."""
    vistas = set()
    # Al revés, para recorrer primero la primera: de las copias idénticas se conserva la suya.
    pila = [os.path.realpath(r) for r in reversed(raices)]
    while pila:
        carpeta = pila.pop()
        try:
            st = os.stat(carpeta)
            # Por nombre y por identificador: la misma carpeta puede llegar por dos rutas.
            claves = {os.path.normcase(carpeta)}
            if st.st_ino:
                claves.add((st.st_dev, st.st_ino))
            if claves & vistas:
                continue
            vistas |= claves
            entradas = list(os.scandir(carpeta))
        except OSError:
            estado["errores"].append(carpeta)
            continue
        for e in entradas:
            try:
                if e.is_symlink():
                    continue
                if e.is_dir():
                    if e.name != CARPETA_APARTADAS:
                        pila.append(os.path.realpath(e.path))
                    continue
                if os.path.splitext(e.name)[1].lower() not in EXTENSIONES:
                    continue
                st = e.stat()
                if getattr(st, "st_file_attributes", 0) & SOLO_EN_NUBE:
                    estado["en_nube"] += 1
                    continue
                yield {"ruta": e.path, "peso": st.st_size, "mtime": st.st_mtime_ns}
            except OSError:
                estado["errores"].append(e.path)


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while bloque := f.read(1024 * 1024):
            h.update(bloque)
    return h.hexdigest()


def huella_visual(ruta):
    """dHash de 64 bits, color medio y dimensiones, respetando la orientación EXIF."""
    with Image.open(ruta) as img:
        ancho, alto = img.size
        if img.getexif().get(0x0112) in (5, 6, 7, 8):
            ancho, alto = alto, ancho
        img.draft("RGB", (256, 256))
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            fondo = Image.new("RGBA", img.size, "white")
            img = Image.alpha_composite(fondo, img)
        img = img.convert("RGB")
        gris = img.convert("L").resize((9, 8), Image.LANCZOS).tobytes()
        color = img.resize((1, 1), Image.BOX).getpixel((0, 0))
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | (gris[y * 9 + x] > gris[y * 9 + x + 1])
    return f"{bits:016x}", "%02x%02x%02x" % color, ancho, alto


class Cache:
    """Evita recalcular las huellas de archivos que no han cambiado."""

    def __init__(self, ruta_db):
        self.db = sqlite3.connect(ruta_db)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS fotos (ruta TEXT PRIMARY KEY, peso INT, mtime INT,"
            " sha TEXT, dhash TEXT, color TEXT, ancho INT, alto INT)"
        )

    def completar(self, foto):
        fila = self.db.execute(
            "SELECT sha, dhash, color, ancho, alto FROM fotos WHERE ruta=? AND peso=? AND mtime=?",
            (foto["ruta"], foto["peso"], foto["mtime"]),
        ).fetchone()
        if not fila:
            sha = sha256(foto["ruta"])
            try:
                visual = huella_visual(foto["ruta"])
            except Exception:  # imagen dañada: aún sirve para copias exactas
                visual = (None, None, 0, 0)
            fila = (sha, *visual)
            self.db.execute(
                "INSERT OR REPLACE INTO fotos VALUES (?,?,?,?,?,?,?,?)",
                (foto["ruta"], foto["peso"], foto["mtime"], *fila),
            )
        foto.update(zip(("sha", "dhash", "color", "ancho", "alto"), fila))

    def cerrar(self):
        self.db.commit()
        self.db.close()


def se_parecen(a, b, umbral):
    if bin(a["bits"] ^ b["bits"]).count("1") > umbral:
        return False
    if any(abs(x - y) > 20 for x, y in zip(a["rgb"], b["rgb"])):
        return False
    proporcion_a = a["ancho"] / a["alto"]
    proporcion_b = b["ancho"] / b["alto"]
    return abs(proporcion_a - proporcion_b) / proporcion_a < 0.03


def agrupar(fotos, umbral):
    """umbral < 0: solo copias exactas. Cada grupo se compara con su mejor foto,
    para que no se encadenen fotos que poco se parecen entre sí."""
    exactas = defaultdict(list)
    for f in fotos:
        exactas[f["sha"]].append(f)
    bloques = sorted(
        exactas.values(),
        key=lambda b: (-b[0]["ancho"] * b[0]["alto"], -b[0]["peso"], b[0]["ruta"]),
    )

    grupos = []
    indice = defaultdict(set)  # (posición, byte de la huella) -> grupos
    for bloque in bloques:
        f = bloque[0]
        comparable = umbral >= 0 and f["dhash"] is not None
        destino = None
        if comparable:
            f["bits"] = int(f["dhash"], 16)
            f["rgb"] = bytes.fromhex(f["color"])
            # Con umbral <= 7, dos huellas parecidas comparten al menos un byte.
            claves = [(i, (f["bits"] >> (i * 8)) & 0xFF) for i in range(8)]
            candidatos = sorted(set().union(*(indice.get(k, ()) for k in claves)))
            destino = next(
                (i for i in candidatos if se_parecen(grupos[i][0], f, umbral)), None
            )
        if destino is None:
            grupos.append(list(bloque))
            if comparable:
                for k in claves:
                    indice[k].add(len(grupos) - 1)
        else:
            grupos[destino].extend(bloque)
    return [g for g in grupos if len(g) > 1]


def analizar(raices, ruta_db, umbral, estado):
    estado.update(fase="Buscando fotos…", hechas=0, total=0, errores=[], en_nube=0)
    fotos = []
    for foto in recorrer(raices, estado):
        fotos.append(foto)
        estado["total"] = len(fotos)

    estado["fase"] = "Analizando fotos…"
    cache = Cache(ruta_db)
    validas = []
    try:
        for n, foto in enumerate(fotos, 1):
            try:
                cache.completar(foto)
                validas.append(foto)
            except OSError:
                estado["errores"].append(foto["ruta"])
            estado["hechas"] = n
            if n % 200 == 0:
                cache.db.commit()
    finally:
        cache.cerrar()

    estado["fase"] = "Agrupando…"
    return agrupar(validas, min(umbral, 7))
