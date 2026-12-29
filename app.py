"""Fotos repetidas: aplicación de escritorio."""
import ctypes
import json
import os
import threading
import tkinter as tk
import unicodedata
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk

from acciones import quitar, raiz_de
from analizador import analizar
from estilo import COLOR, SOBRE_COLOR, aplicar, preparar_letras

MODOS = {
    "Solo copias exactas": -1,
    "Exactas y muy parecidas": 3,
    "Exactas y parecidas (revisar bien)": 7,
}
# Cada página se llena hasta este número de fotos (sin partir grupos).
FOTOS_POR_PAGINA = 80
ANCHO_FOTO, ALTO_FOTO = 260, 195
ZOOMS = (0.6, 0.8, 1.0, 1.25, 1.5, 1.8, 2.2)
# Teclas de Windows: valen para el teclado principal y el numérico, en cualquier idioma.
TECLAS_ACERCAR, TECLAS_ALEJAR, TECLAS_NORMAL = (187, 107), (189, 109), (48, 96)


def ruta_datos(nombre):
    carpeta = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "FotosRepetidas")
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, nombre)


def leer_modo_oscuro():
    try:
        with open(ruta_datos("ajustes.json"), encoding="utf-8") as f:
            return bool(json.load(f)["oscuro"])
    except (OSError, ValueError, KeyError, TypeError):
        return True


def guardar_modo_oscuro(oscuro):
    try:
        with open(ruta_datos("ajustes.json"), "w", encoding="utf-8") as f:
            json.dump({"oscuro": oscuro}, f)
    except OSError:
        pass  # sin permiso para guardar: el modo vale solo para esta vez


def tamano(b):
    return f"{b / 1048576:.1f} MB" if b >= 1048576 else f"{max(1, round(b / 1024))} KB"


def en_movil(ruta):
    """¿Está dentro de una carpeta con «movil» en el nombre? Con o sin tilde."""
    carpetas = unicodedata.normalize("NFD", os.path.dirname(ruta)).replace("\u0301", "")
    return "movil" in carpetas.lower()


def preferencia(f):
    """Cuanto mayor, más merece conservarse: más resolución; después, más tamaño.
    Si en eso se ven iguales, se prefiere borrar la que está en una carpeta «movil»."""
    unidad = 1048576 / 10 if f["peso"] >= 1048576 else 1024  # con la precisión que se enseña
    return f["ancho"] * f["alto"], round(f["peso"] / unidad) * unidad, not en_movil(f["ruta"]), f["peso"]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Fotos repetidas")
        self.escala = self.winfo_fpixels("1i") / 96
        self.geometry(f"{self.px(1150)}x{self.px(750)}")
        self.minsize(self.px(820), self.px(480))

        self.grupos, self.marcadas, self.miniaturas = [], set(), {}
        self.pendientes, self.tarjetas = [], {}
        self.vista, self.ancho, self.redibujo = [], 0, None
        # carpetas: las que hay elegidas ahora. raices: las del último análisis.
        self.carpetas, self.raices = [], []
        self.pagina, self.estado, self.hilo = 0, {}, None
        self.zoom, self.analizado = 1.0, False
        self.letras = [(letra, letra.cget("size")) for letra in preparar_letras(self)]
        self.oscuro = leer_modo_oscuro()
        aplicar(self, self.px, self.oscuro)

        def panel(padre, **opciones):
            return ttk.Frame(padre, style="Barra.TFrame", **opciones)

        # Cabecera: carpetas y análisis arriba, herramientas de revisión debajo.
        cabecera = panel(self, padding=(self.px(16), self.px(12)))
        cabecera.pack(fill="x")
        fila = panel(cabecera)
        fila.pack(fill="x")
        self.boton = ttk.Button(fila, text="Analizar", style="Principal.TButton", command=self.empezar)
        self.boton.pack(side="right", anchor="n")
        self.modo = ttk.Combobox(fila, values=list(MODOS), state="readonly", width=30, font="TkDefaultFont")
        self.modo.current(1)
        self.modo.pack(side="right", anchor="n", padx=self.px(8), ipady=self.px(1))
        self.modo.bind("<<ComboboxSelected>>", lambda e: self.modo.selection_clear())
        ttk.Button(fila, text="Añadir carpeta…", command=self.elegir).pack(side="right", anchor="n")
        self.chips = tk.Frame(fila, width=1, height=1)
        self.chips.pack(side="left", fill="x", expand=True, padx=(0, self.px(8)))
        self.chips.bind("<Configure>", lambda e: self.colocar_carpetas())

        fila = panel(cabecera)
        fila.pack(fill="x", pady=(self.px(10), 0))
        self.solo_marcadas = tk.BooleanVar()
        self.ver = ttk.Checkbutton(
            fila, text="Ver solo las marcadas (y sus originales)", style="Filtro.Toolbutton",
            variable=self.solo_marcadas, command=self.cambiar_vista)
        self.ver.pack(side="left")
        self.menores = ttk.Button(
            fila, text="Marcar todas menos la mejor (esta página)", command=self.marcar_menores)
        self.menores.pack(side="left", padx=self.px(8))
        self.boton_modo = ttk.Button(fila, command=lambda: self.poner_modo(not self.oscuro))
        self.boton_modo.pack(side="right")
        ttk.Label(fila, padding=(0, 0, self.px(12), 0), text="Clic: marcar  ·  Clic derecho: abrir  ·  Ctrl + / −: zoom",
                  style="Suave.Barra.TLabel").pack(side="right")

        linea = tk.Frame(self, height=1, bg=COLOR.LINEA)
        linea.pack(fill="x")
        self.barra = ttk.Progressbar(self, mode="determinate")
        self.linea = linea

        self.mensaje = tk.StringVar()
        ttk.Label(self, textvariable=self.mensaje, style="Suave.TLabel",
                  padding=(self.px(16), self.px(8), self.px(16), 0)).pack(fill="x")

        abajo = panel(self, padding=(self.px(16), self.px(10)))
        abajo.pack(side="bottom", fill="x")
        self.linea_pie = tk.Frame(self, height=1, bg=COLOR.LINEA)
        self.linea_pie.pack(side="bottom", fill="x")
        self.anterior = ttk.Button(abajo, text="‹ Anterior", command=lambda: self.ir(-1))
        self.anterior.pack(side="left")
        self.indicador = ttk.Label(abajo, style="Barra.TLabel", padding=(self.px(10), 0))
        self.indicador.pack(side="left")
        self.siguiente = ttk.Button(abajo, text="Siguiente ›", command=lambda: self.ir(1))
        self.siguiente.pack(side="left")
        self.papelera = ttk.Button(abajo, text="Enviar a la papelera", style="Peligro.TButton",
                                   command=lambda: self.retirar("papelera"))
        self.papelera.pack(side="right")
        self.apartar = ttk.Button(abajo, text="Mover a _repetidas", command=lambda: self.retirar("apartar"))
        self.apartar.pack(side="right", padx=self.px(8))
        self.cuenta = ttk.Label(abajo, style="Barra.TLabel", font="LetraNegrita", padding=(self.px(8), 0))
        self.cuenta.pack(side="right")

        centro = ttk.Frame(self)
        centro.pack(fill="both", expand=True)
        self.lienzo = tk.Canvas(centro, highlightthickness=0, bg=COLOR.FONDO)
        barra_v = ttk.Scrollbar(centro, orient="vertical", command=self.lienzo.yview)

        def desplazado(inicio, fin):
            cabe_todo = float(inicio) <= 0 and float(fin) >= 1
            barra_v.state(["disabled" if cabe_todo else "!disabled"])
            barra_v.set(inicio, fin)

        self.lienzo.configure(yscrollcommand=desplazado)
        barra_v.pack(side="right", fill="y")
        self.lienzo.pack(side="left", fill="both", expand=True)
        self.lista = ttk.Frame(self.lienzo, padding=self.px(12))
        ventana = self.lienzo.create_window(0, 0, window=self.lista, anchor="nw")
        self.lista.bind("<Configure>", lambda e: self.lienzo.configure(scrollregion=self.lienzo.bbox("all")))
        self.lienzo.bind("<Configure>", lambda e: (self.lienzo.itemconfigure(ventana, width=e.width), self.ajustar(e.width)))
        self.bind_all("<MouseWheel>", self.rueda)
        self.bind_all("<Control-KeyPress>", self.tecla_zoom)
        self.pintar_controles()
        self.pintar_carpetas()
        self.actualizar_pie()

    def px(self, n):
        return int(n * self.escala)

    def poner_modo(self, oscuro):
        self.oscuro = oscuro
        guardar_modo_oscuro(oscuro)
        aplicar(self, self.px, oscuro)
        self.pintar_controles()
        self.repintar_en_sitio()

    def pintar_controles(self):
        """Colorea lo que no sigue solo el estilo: líneas, fondo y lista desplegable."""
        self.boton_modo.configure(text="☀  Modo claro" if self.oscuro else "☾  Modo oscuro")
        for linea in (self.linea, self.linea_pie):
            linea.configure(bg=COLOR.LINEA)
        self.lienzo.configure(bg=COLOR.FONDO)
        lista = self.tk.call("ttk::combobox::PopdownWindow", self.modo)
        self.tk.call(f"{lista}.f.l", "configure", "-background", COLOR.PANEL, "-foreground", COLOR.TEXTO,
                     "-selectbackground", COLOR.AZUL, "-selectforeground", SOBRE_COLOR)

    def rueda(self, e):
        if isinstance(e.widget, tk.Widget) and self.lista.winfo_height() > self.lienzo.winfo_height():
            self.lienzo.yview_scroll(int(-e.delta / 120) * 3, "units")

    def tecla_zoom(self, e):
        i = ZOOMS.index(self.zoom)
        if e.keycode in TECLAS_ACERCAR:
            self.poner_zoom(ZOOMS[min(i + 1, len(ZOOMS) - 1)])
        elif e.keycode in TECLAS_ALEJAR:
            self.poner_zoom(ZOOMS[max(i - 1, 0)])
        elif e.keycode in TECLAS_NORMAL:
            self.poner_zoom(1.0)

    def poner_zoom(self, zoom):
        if zoom == self.zoom:
            return
        self.zoom = zoom
        # La letra crece menos que las fotos, para que los botones sigan cabiendo.
        escala_letra = min(max(zoom, 0.85), 1.5)
        for letra, original in self.letras:
            letra.configure(size=round(original * escala_letra))
        self.miniaturas.clear()
        self.programar_pintado()

    def medida_foto(self):
        return self.px(ANCHO_FOTO * self.zoom), self.px(ALTO_FOTO * self.zoom)

    def ajustar(self, ancho):
        if ancho == self.ancho:
            return
        self.ancho = ancho
        self.programar_pintado()

    def programar_pintado(self):
        # Espera a que se termine de cambiar el tamaño o el zoom antes de recolocar.
        if self.redibujo:
            self.after_cancel(self.redibujo)
        self.redibujo = self.after(150, self.repintar_en_sitio)

    def repintar_en_sitio(self):
        self.pintar_carpetas()
        posicion = self.lienzo.yview()[0]
        self.pintar()
        self.update_idletasks()
        self.lienzo.yview_moveto(posicion)

    # --- Carpetas elegidas ---

    def elegir(self):
        # El selector de Windows deja coger una cada vez: se van acumulando.
        carpeta = filedialog.askdirectory(
            parent=self, title="Añadir una carpeta con fotos",
            initialdir=os.path.dirname(self.carpetas[-1]) if self.carpetas else None)
        if carpeta:
            self.anadir_carpeta(carpeta)

    def anadir_carpeta(self, carpeta):
        carpeta = os.path.normpath(carpeta)
        if os.path.normcase(carpeta) not in map(os.path.normcase, self.carpetas):
            self.carpetas.append(carpeta)
            self.pintar_carpetas()

    def quitar_carpeta(self, carpeta):
        self.carpetas.remove(carpeta)
        self.pintar_carpetas()

    def pintar_carpetas(self):
        """Una etiqueta por carpeta, con su ✕ para quitarla de la lista."""
        self.chips.configure(bg=COLOR.PANEL)
        for hijo in self.chips.winfo_children():
            hijo.destroy()
        for carpeta in self.carpetas:
            chip = tk.Frame(self.chips, bg=COLOR.TARJETA, highlightthickness=1,
                            highlightbackground=COLOR.BORDE, highlightcolor=COLOR.BORDE)
            texto = carpeta if len(carpeta) <= 40 else "…" + carpeta[-39:]
            tk.Label(chip, text=texto, bg=COLOR.TARJETA, fg=COLOR.TEXTO,
                     padx=self.px(8), pady=self.px(3)).pack(side="left")
            cerrar = tk.Label(chip, text="✕", bg=COLOR.TARJETA, fg=COLOR.SUAVE,
                              padx=self.px(8), cursor="hand2")
            cerrar.pack(side="left", fill="y")
            cerrar.bind("<Button-1>", lambda e, c=carpeta: self.quitar_carpeta(c))
        if not self.carpetas:
            tk.Label(self.chips, text="Ninguna carpeta elegida", bg=COLOR.PANEL, fg=COLOR.SUAVE,
                     pady=self.px(3))
        self.update_idletasks()
        self.colocar_carpetas()

    def colocar_carpetas(self):
        """Pone las etiquetas en fila y salta de línea cuando no caben."""
        ancho, x, y, alto = self.chips.winfo_width(), 0, 0, 1
        for chip in self.chips.winfo_children():
            w, h = chip.winfo_reqwidth(), chip.winfo_reqheight()
            if x and x + w > ancho:
                x, y = 0, y + alto + self.px(6)
            chip.place(x=x, y=y)
            x, alto = x + w + self.px(6), h
        self.chips.configure(height=y + alto)

    # --- Análisis en segundo plano, para que la ventana no se congele ---

    def empezar(self):
        if not self.carpetas:
            messagebox.showwarning("Fotos repetidas", "Añade al menos una carpeta.", parent=self)
            return
        faltan = [c for c in self.carpetas if not os.path.isdir(c)]
        if faltan:
            messagebox.showwarning(
                "Fotos repetidas", "No se encuentran estas carpetas:\n\n" + "\n".join(faltan), parent=self)
            return
        self.raices = [os.path.realpath(c) for c in self.carpetas]
        self.grupos, self.vista, self.pagina = [], [], 0
        self.solo_marcadas.set(False)
        self.marcadas.clear()
        self.miniaturas.clear()
        self.analizado = False
        self.boton.state(["disabled"])
        self.barra.pack(fill="x", after=self.linea)
        self.estado = {"fase": "Empezando…", "hechas": 0, "total": 0, "errores": [], "en_nube": 0}
        self.resultado = None
        umbral = MODOS[self.modo.get()]
        self.hilo = threading.Thread(target=self.trabajar, args=(self.raices, umbral), daemon=True)
        self.hilo.start()
        self.pintar()
        self.seguir()

    def trabajar(self, raices, umbral):
        try:
            self.resultado = analizar(raices, ruta_datos("cache.sqlite"), umbral, self.estado)
        except Exception as e:
            self.resultado = e

    def seguir(self):
        e = self.estado
        if self.hilo.is_alive():
            self.mensaje.set(f"{e['fase']} {e['hechas']} de {e['total']}")
            self.barra.configure(maximum=max(e["total"], 1), value=e["hechas"])
            self.after(200, self.seguir)
            return
        self.boton.state(["!disabled"])
        self.barra.pack_forget()
        if isinstance(self.resultado, Exception):
            self.mensaje.set(f"Error: {self.resultado}")
            self.pintar()
            return
        self.grupos, self.analizado = self.resultado, True
        # Solo se preseleccionan las copias idénticas a otra foto que se conserva.
        for grupo in self.grupos:
            copias = {}
            for f in grupo:
                copias.setdefault(f["sha"], []).append(f)
            for iguales in copias.values():
                conservada = max(iguales, key=preferencia)
                self.marcadas.update(f["ruta"] for f in iguales if f is not conservada)
        texto = f"{e['total']} fotos analizadas. "
        texto += f"Grupos de repetidas: {len(self.grupos)}." if self.grupos else "No hay repetidas."
        if e["en_nube"]:
            texto += f" {e['en_nube']} están solo en la nube y no se han leído."
        if e["errores"]:
            texto += f" {len(e['errores'])} no se pudieron leer."
        self.mensaje.set(texto)
        self.vista = list(self.grupos)
        self.pintar()

    # --- Resultados ---

    def lista_paginas(self):
        paginas, actual, fotos = [], [], 0
        for grupo in self.vista:
            if actual and fotos + len(grupo) > FOTOS_POR_PAGINA:
                paginas.append(actual)
                actual, fotos = [], 0
            actual.append(grupo)
            fotos += len(grupo)
        return paginas + [actual] if actual else paginas

    def paginas(self):
        return max(1, len(self.lista_paginas()))

    def en_pagina(self):
        paginas = self.lista_paginas()
        return paginas[self.pagina] if paginas else []

    def ir(self, paso):
        self.pagina = min(max(self.pagina + paso, 0), self.paginas() - 1)
        self.miniaturas.clear()
        self.pintar()
        self.lienzo.yview_moveto(0)

    def cambiar_vista(self):
        # La lista se fija aquí: desmarcar una foto no hace desaparecer su grupo al momento.
        self.vista = [g for g in self.grupos
                      if not self.solo_marcadas.get() or any(f["ruta"] in self.marcadas for f in g)]
        self.pagina = 0
        self.pintar()
        self.lienzo.yview_moveto(0)

    def pintar(self):
        """Coloca los grupos uno al lado de otro, llenando todo el ancho."""
        self.redibujo = None
        for hijo in self.lista.winfo_children():
            hijo.destroy()
        self.pendientes, self.tarjetas = [], {}
        self.pagina = min(self.pagina, self.paginas() - 1)
        disponible = max(self.lienzo.winfo_width() - self.px(24), self.px(250))
        celda, borde = self.medida_foto()[0] + self.px(24), self.px(30)
        maximo = max(1, (disponible - borde) // celda)
        numeros = {id(g): n for n, g in enumerate(self.grupos, 1)}
        fila, usado = None, 0
        for grupo in self.en_pagina():
            columnas = min(len(grupo), maximo)
            ancho = columnas * celda + borde
            if fila is None or usado + ancho > disponible:
                fila, usado = ttk.Frame(self.lista), 0
                fila.pack(fill="x", anchor="w")
            usado += ancho
            caja = tk.Frame(fila, bg=COLOR.PANEL, padx=self.px(6), pady=self.px(6),
                            highlightthickness=self.px(2), highlightbackground=COLOR.BORDE_GRUPO,
                            highlightcolor=COLOR.BORDE_GRUPO)
            caja.pack(side="left", anchor="n", padx=(0, self.px(12)), pady=(0, self.px(12)))
            self.titulo_grupo(caja, grupo, numeros[id(grupo)], columnas)
            for i, foto in enumerate(grupo):
                self.tarjeta(caja, foto).grid(row=1 + i // columnas, column=i % columnas,
                                              sticky="nsew", padx=self.px(4), pady=self.px(4))
        if not self.en_pagina():
            self.pantalla_vacia()
        self.actualizar_pie()
        self.cargar_miniaturas(self.pendientes)

    def titulo_grupo(self, caja, grupo, numero, columnas):
        cabeza = tk.Frame(caja, bg=COLOR.PANEL)
        cabeza.grid(row=0, column=0, columnspan=columnas, sticky="w", padx=self.px(4), pady=(0, self.px(2)))
        tk.Label(cabeza, text=f"Grupo {numero}", font="LetraNegrita", bg=COLOR.PANEL, fg=COLOR.TEXTO).pack(side="left")
        if len({f["sha"] for f in grupo}) == 1:
            texto, color, fondo = "Idénticas", COLOR.VERDE, COLOR.VERDE_SUAVE
        else:
            texto = "Parecidas · revisar" if columnas > 1 else "Parecidas"
            color, fondo = COLOR.AMBAR, COLOR.AMBAR_SUAVE
        tk.Label(cabeza, text=texto, bg=fondo, fg=color, padx=self.px(8)).pack(side="left", padx=self.px(8))

    def pantalla_vacia(self):
        if self.hilo and self.hilo.is_alive():
            titulo, ayuda = "Analizando tus fotos…", "La primera vez puede tardar unos minutos."
        elif self.analizado and not self.grupos:
            titulo, ayuda = "No hay fotos repetidas", "Prueba con otra carpeta o con «Exactas y parecidas»."
        elif self.solo_marcadas.get():
            titulo, ayuda = "No hay ninguna foto marcada", "Desactiva el filtro para ver todos los grupos."
        else:
            titulo = "Añade una o más carpetas y pulsa Analizar"
            ayuda = "Se buscarán fotos repetidas entre todas ellas y sus subcarpetas."
        ttk.Label(self.lista, text=titulo, font="LetraNegrita").pack(pady=(self.px(90), self.px(6)))
        ttk.Label(self.lista, text=ayuda, style="Suave.TLabel").pack()

    def tarjeta(self, padre, foto):
        ruta = foto["ruta"]
        tarjeta = tk.Frame(padre, highlightthickness=self.px(2), padx=self.px(6), pady=self.px(6),
                           cursor="hand2")
        ancho_foto, alto_foto = self.medida_foto()
        hueco = tk.Frame(tarjeta, width=ancho_foto, height=alto_foto)
        hueco.pack()
        hueco.pack_propagate(False)
        imagen = tk.Label(hueco, text="Cargando…", fg=COLOR.SUAVE, bd=0)
        imagen.pack(fill="both", expand=True)
        self.pendientes.append((imagen, ruta))

        estado = tk.Label(tarjeta, font="LetraNegrita", pady=self.px(2))
        estado.pack(fill="x", pady=self.px(6))
        carpeta, nombre = os.path.split(self.ruta_corta(ruta))
        lineas = [(nombre, COLOR.TEXTO), (carpeta, COLOR.SUAVE),
                  (f"{foto['ancho']}×{foto['alto']}  ·  {tamano(foto['peso'])}", COLOR.SUAVE)]
        textos = [tk.Label(tarjeta, text=texto, fg=color, justify="left",
                           wraplength=ancho_foto - self.px(8))
                  for texto, color in lineas if texto]
        for etiqueta in textos:
            etiqueta.pack(anchor="w")

        zonas = [tarjeta, hueco, imagen, estado, *textos]
        for zona in zonas:
            zona.bind("<Button-1>", lambda e: self.alternar(ruta))
            zona.bind("<Button-3>", lambda e: self.abrir(ruta))
        self.tarjetas[ruta] = zonas
        self.colorear(ruta)
        return tarjeta

    def ruta_corta(self, ruta):
        """La ruta desde la carpeta elegida. Con varias, empezando por el nombre de la suya."""
        raiz = raiz_de(ruta, self.raices)
        if not raiz:
            return ruta
        corta = os.path.relpath(ruta, raiz)
        if len(self.raices) == 1:
            return corta
        nombres = [os.path.basename(r).lower() for r in self.raices]
        nombre = os.path.basename(raiz)
        # Si dos carpetas se llaman igual, o es una unidad entera, se enseña completa.
        if not nombre or nombres.count(nombre.lower()) > 1:
            return ruta
        return os.path.join(nombre, corta)

    def colorear(self, ruta):
        zonas = self.tarjetas[ruta]
        marcada = ruta in self.marcadas
        for zona in zonas:
            zona.configure(bg=COLOR.ROJO_SUAVE if marcada else COLOR.TARJETA)
        borde = COLOR.ROJO if marcada else COLOR.LINEA
        zonas[0].configure(highlightbackground=borde, highlightcolor=borde)
        zonas[3].configure(text="✕  Quitar" if marcada else "Conservar",
                           bg=COLOR.ROJO if marcada else COLOR.LINEA, fg=SOBRE_COLOR if marcada else COLOR.TEXTO)

    def alternar(self, ruta):
        self.marcadas.symmetric_difference_update({ruta})
        self.colorear(ruta)
        self.actualizar_pie()

    def marcar_menores(self):
        """En cada grupo de la página deja sin marcar solo la mejor foto."""
        total = 0
        for grupo in self.en_pagina():
            mejor = max(grupo, key=preferencia)
            for f in grupo:
                if f is mejor:
                    self.marcadas.discard(f["ruta"])
                else:
                    self.marcadas.add(f["ruta"])
                    total += 1
                self.colorear(f["ruta"])
        self.actualizar_pie()
        self.mensaje.set(f"{total} fotos marcadas en esta página: en cada grupo se conserva la mejor.")

    def cargar_miniaturas(self, cola, i=0):
        """Una miniatura por vuelta, para que la ventana siga respondiendo."""
        if cola is not self.pendientes or i >= len(cola):
            return
        etiqueta, ruta = cola[i]
        if ruta not in self.miniaturas:
            try:
                with Image.open(ruta) as img:
                    lado = self.medida_foto()
                    img.draft("RGB", (lado[0] * 2, lado[1] * 2))
                    img = ImageOps.exif_transpose(img)
                    img.thumbnail(lado)
                    self.miniaturas[ruta] = ImageTk.PhotoImage(img)
            except Exception:
                self.miniaturas[ruta] = None
        foto = self.miniaturas[ruta]
        etiqueta.configure(image=foto or "", text="" if foto else "Sin vista previa")
        self.after(1, self.cargar_miniaturas, cola, i + 1)

    def abrir(self, ruta):
        try:
            os.startfile(ruta)
        except OSError as e:
            messagebox.showerror("Fotos repetidas", str(e), parent=self)

    def actualizar_pie(self):
        peso = sum(f["peso"] for g in self.grupos for f in g if f["ruta"] in self.marcadas)
        self.cuenta.configure(text=f"{len(self.marcadas)} marcadas ({tamano(peso) if peso else '0 KB'})")
        estado = "!disabled" if self.marcadas else "disabled"
        self.papelera.state([estado])
        self.apartar.state([estado])
        self.menores.state(["!disabled" if self.vista else "disabled"])
        self.ver.state(["!disabled" if self.grupos else "disabled"])
        self.indicador.configure(text=f"Página {self.pagina + 1} de {self.paginas()}")
        self.anterior.state(["!disabled" if self.pagina > 0 else "disabled"])
        self.siguiente.state(["!disabled" if self.pagina < self.paginas() - 1 else "disabled"])

    def retirar(self, accion):
        destino = "enviar a la papelera" if accion == "papelera" else "mover a _repetidas"
        pregunta = f"¿Seguro que quieres {destino} {len(self.marcadas)} fotos?"
        if self.paginas() > 1:
            pregunta += "\n\nIncluye las marcadas en todas las páginas."
        enteros = sum(all(f["ruta"] in self.marcadas for f in g) for g in self.grupos)
        if enteros:
            pregunta += f"\n\nATENCIÓN: en {enteros} grupo(s) se quitan TODAS las fotos."
        if not messagebox.askyesno("Fotos repetidas", pregunta, default="no", icon="warning", parent=self):
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            hechas, fallos = quitar(self.grupos, self.marcadas, accion, self.raices)
        except ValueError as e:
            messagebox.showwarning("Fotos repetidas", str(e), parent=self)
            return
        finally:
            self.configure(cursor="")
        self.grupos = [[f for f in g if f["ruta"] not in hechas] for g in self.grupos]
        self.grupos = [g for g in self.grupos if len(g) > 1]
        self.marcadas &= {f["ruta"] for g in self.grupos for f in g}
        self.solo_marcadas.set(False)
        self.vista = list(self.grupos)
        self.pintar()
        self.mensaje.set(f"{len(hechas)} fotos retiradas.")
        if fallos:
            messagebox.showwarning("No se pudieron retirar", "\n".join(fallos[:15]), parent=self)


if __name__ == "__main__":
    if os.name == "nt":
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texto nítido en pantallas escaladas
    App().mainloop()
