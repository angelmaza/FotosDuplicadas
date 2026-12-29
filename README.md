# Fotos repetidas

Aplicación de escritorio para Windows que busca fotos repetidas en una o varias carpetas (y sus subcarpetas), las enseña agrupadas y ayuda a quitar las que sobran.

## Descargar

[**Descargar FotosRepetidas.exe**](https://github.com/angelmaza/FotosDuplicadas/releases/latest/download/FotosRepetidas.exe)

No necesita instalación. El ejecutable no está firmado, así que Windows puede mostrar un aviso de SmartScreen la primera vez.

## Qué hace

- Detecta **copias exactas** (SHA-256) y **fotos parecidas** (huella visual, color y proporción).
- Permite analizar **varias carpetas** a la vez y encontrar repetidas entre ellas.
- Marca por defecto las copias exactas. Un botón marca, en cada grupo de la página, todas menos la de más resolución y tamaño.
- Entre copias iguales, marca antes las que están en carpetas con «movil» en el nombre.
- Modo claro y oscuro, y zoom con `Ctrl` `+` / `−`.

Formatos: JPG, PNG, GIF, BMP, WebP, TIFF y HEIC. No analiza vídeos ni archivos RAW.

## Al quitar fotos

- Pide confirmación y avisa si de algún grupo se van a quitar **todas** las fotos.
- Las envía a la papelera o las mueve a una carpeta `_repetidas`.
- Antes de quitar cada foto comprueba que no ha cambiado desde el análisis.
- En unidades de red o extraíbles solo permite moverlas, porque Windows podría borrarlas sin pasar por la papelera.

Las fotos no salen de tu ordenador: todo el análisis es local.

## Desde el código

Necesitas Python (probado con la versión 3.11).

```bash
pip install -r requirements.txt
python app.py
```

Para generar el ejecutable, ejecuta `crear_exe.bat`.
