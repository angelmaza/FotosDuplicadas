"""Colores y estilo de la interfaz, en modo claro y oscuro."""
import ctypes
import os
from tkinter import font, ttk
from types import SimpleNamespace

SOBRE_COLOR = "#ffffff"  # texto sobre los botones azules y rojos

CLARO = dict(
    FONDO="#f3f4f6", PANEL="#ffffff", TARJETA="#f9fafb", ENCIMA="#f3f4f6",
    TEXTO="#111827", SUAVE="#6b7280", APAGADO="#9ca3af",
    LINEA="#e5e7eb", BORDE="#d1d5db", BORDE_GRUPO="#1f2937",
    AZUL="#2563eb", AZUL_OSCURO="#1d4ed8", AZUL_SUAVE="#dbeafe", AZUL_TEXTO="#1d4ed8",
    ROJO="#dc2626", ROJO_OSCURO="#b91c1c", ROJO_SUAVE="#fee2e2",
    VERDE="#166534", VERDE_SUAVE="#dcfce7", AMBAR="#92400e", AMBAR_SUAVE="#fef3c7",
)
# En oscuro el borde de los grupos es claro, para que se siga viendo bien.
OSCURO = dict(
    FONDO="#15171c", PANEL="#1f2229", TARJETA="#272b34", ENCIMA="#333845",
    TEXTO="#e5e7eb", SUAVE="#9ca3af", APAGADO="#636b7a",
    LINEA="#373d4a", BORDE="#4b5363", BORDE_GRUPO="#8b94a7",
    AZUL="#3b82f6", AZUL_OSCURO="#2563eb", AZUL_SUAVE="#1e3a5f", AZUL_TEXTO="#bfdbfe",
    ROJO="#dc2626", ROJO_OSCURO="#b91c1c", ROJO_SUAVE="#4a1d24",
    VERDE="#86efac", VERDE_SUAVE="#163a27", AMBAR="#fcd34d", AMBAR_SUAVE="#43340f",
)
# Colores del modo actual.
COLOR = SimpleNamespace(**CLARO)


def preparar_letras(ventana):
    """Devuelve las letras de la app, que cambian de tamaño con el zoom."""
    letras = [font.nametofont("TkDefaultFont"), font.nametofont("TkTextFont")]
    for letra in letras:
        letra.configure(family="Segoe UI", size=10)
    letras.append(font.Font(ventana, name="LetraNegrita", family="Segoe UI", size=10, weight="bold"))
    return letras


def barra_de_titulo(ventana, oscuro):
    """Pone la barra de título de Windows a juego con el modo."""
    if os.name != "nt":
        return
    ventana.update_idletasks()
    marco = ctypes.windll.user32.GetParent(ventana.winfo_id())
    valor = ctypes.c_int(1 if oscuro else 0)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(marco, 20, ctypes.byref(valor), ctypes.sizeof(valor))


def aplicar(ventana, px, oscuro):
    """Configura los controles. Se puede volver a llamar para cambiar de modo."""
    COLOR.__dict__.update(OSCURO if oscuro else CLARO)
    c = COLOR

    ventana.configure(bg=c.FONDO)
    ventana.option_add("*TCombobox*Listbox.font", "TkDefaultFont")

    e = ttk.Style(ventana)
    e.theme_use("clam")
    e.configure(".", background=c.FONDO, foreground=c.TEXTO, font="TkDefaultFont", focuscolor=c.AZUL)
    e.map(".", background=[("disabled", c.FONDO), ("active", c.ENCIMA)],
          foreground=[("disabled", c.APAGADO)])
    e.configure("Barra.TFrame", background=c.PANEL)
    e.configure("Barra.TLabel", background=c.PANEL)
    e.configure("Suave.Barra.TLabel", foreground=c.SUAVE)
    e.configure("Suave.TLabel", foreground=c.SUAVE)

    def boton(nombre, fondo, encima, texto, borde):
        e.configure(nombre, background=fondo, foreground=texto, bordercolor=borde,
                    lightcolor=fondo, darkcolor=fondo, padding=(px(14), px(5)), relief="raised")
        estados = [("disabled", c.FONDO), ("pressed", encima), ("active", encima)]
        e.map(nombre, background=estados, lightcolor=estados, darkcolor=estados,
              foreground=[("disabled", c.APAGADO)], bordercolor=[("disabled", c.LINEA)],
              relief=[("pressed", "raised")])

    boton("TButton", c.PANEL, c.ENCIMA, c.TEXTO, c.BORDE)
    boton("Principal.TButton", c.AZUL, c.AZUL_OSCURO, SOBRE_COLOR, c.AZUL)
    boton("Peligro.TButton", c.ROJO, c.ROJO_OSCURO, SOBRE_COLOR, c.ROJO)

    # Interruptor: un botón que se queda resaltado mientras está activado.
    e.configure("Filtro.Toolbutton", background=c.PANEL, foreground=c.TEXTO, bordercolor=c.BORDE,
                lightcolor=c.PANEL, darkcolor=c.PANEL, padding=(px(14), px(5)), relief="raised")
    estados = [("selected", c.AZUL_SUAVE), ("active", c.ENCIMA)]
    e.map("Filtro.Toolbutton", background=estados, lightcolor=estados, darkcolor=estados,
          foreground=[("disabled", c.APAGADO), ("selected", c.AZUL_TEXTO)],
          bordercolor=[("selected", c.AZUL)], relief=[("selected", "raised")])

    campo = dict(fieldbackground=c.PANEL, foreground=c.TEXTO, bordercolor=c.BORDE,
                 lightcolor=c.PANEL, darkcolor=c.PANEL, padding=(px(8), px(5)))
    e.configure("TEntry", insertcolor=c.TEXTO, **campo)
    e.map("TEntry", bordercolor=[("focus", c.AZUL)], lightcolor=[("focus", c.AZUL)])
    e.configure("TCombobox", background=c.PANEL, arrowcolor=c.SUAVE, arrowsize=px(14), **campo)
    e.map("TCombobox", fieldbackground=[("readonly", c.PANEL)], foreground=[("readonly", c.TEXTO)],
          background=[("active", c.ENCIMA), ("pressed", c.ENCIMA)], bordercolor=[("focus", c.AZUL)],
          selectbackground=[("readonly", c.PANEL)], selectforeground=[("readonly", c.TEXTO)])

    e.configure("TProgressbar", background=c.AZUL, troughcolor=c.LINEA, bordercolor=c.LINEA,
                lightcolor=c.AZUL, darkcolor=c.AZUL, thickness=px(5))

    # Barra de desplazamiento fina y sin flechas.
    e.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    e.configure("Vertical.TScrollbar", background=c.BORDE, troughcolor=c.FONDO, bordercolor=c.FONDO,
                lightcolor=c.BORDE, darkcolor=c.BORDE, gripcount=0, arrowsize=px(12))
    # Desactivada (no hay nada que desplazar), se confunde con el fondo.
    oculta = [("disabled", c.FONDO), ("active", c.APAGADO)]
    e.map("Vertical.TScrollbar", background=oculta, lightcolor=oculta[:1], darkcolor=oculta[:1])

    barra_de_titulo(ventana, oscuro)
