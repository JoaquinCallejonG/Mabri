import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import get_settings
from app.core.fechas import hoy

MAX_MEGAS = 15
MAX_BYTES = MAX_MEGAS * 1024 * 1024
MAX_FOTOS = 10
MAX_PIXELES = 60_000_000
# Lado mayor de la foto guardada: una hoja se lee bien y pesa poco.
LADO = 2000
CALIDAD = 70


class ArchivoService:
    """
    Guarda el respaldo de una factura siempre como un PDF. Las fotos y
    escaneos se achican y se juntan, una por página. El archivo vive en una
    carpeta privada (ARCHIVOS_DIR), no en la base ni en /static.
    """

    @staticmethod
    def preparar(archivos: list[bytes]) -> bytes | None:
        """Valida y comprime. Devuelve el PDF, o None si no se subió nada."""
        archivos = [contenido for contenido in archivos if contenido]
        if not archivos:
            return None
        if any(len(contenido) > MAX_BYTES for contenido in archivos):
            raise ValueError(f"Cada archivo puede pesar hasta {MAX_MEGAS} MB.")
        if any(contenido.startswith(b"%PDF-") for contenido in archivos):
            if len(archivos) > 1:
                raise ValueError("Sube un solo PDF, o varias fotos, pero no mezclados.")
            return archivos[0]
        if len(archivos) > MAX_FOTOS:
            raise ValueError(f"Sube hasta {MAX_FOTOS} fotos por factura.")

        paginas = [ArchivoService._achicar(contenido) for contenido in archivos]
        salida = io.BytesIO()
        paginas[0].save(
            salida, "PDF", save_all=True, append_images=paginas[1:],
            quality=CALIDAD, resolution=170,
        )
        return salida.getvalue()

    @staticmethod
    def _achicar(contenido: bytes) -> Image.Image:
        try:
            imagen = Image.open(io.BytesIO(contenido), formats=["JPEG", "PNG", "WEBP"])
            if imagen.width * imagen.height > MAX_PIXELES:
                raise ValueError("La foto es demasiado grande.")
            imagen = ImageOps.exif_transpose(imagen)  # derecha, como se tomó
            imagen.thumbnail((LADO, LADO))
            if imagen.mode.startswith("I"):  # escaneo gris de 16 bits
                imagen = imagen.convert("I").point(lambda gris: gris * (1 / 256)).convert("L")
            if imagen.mode in ("RGBA", "LA", "P"):
                imagen = imagen.convert("RGBA")
                fondo = Image.new("RGB", imagen.size, "white")
                fondo.paste(imagen, mask=imagen.getchannel("A"))
                return fondo
            return imagen.convert("RGB")
        except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
            raise ValueError("El archivo debe ser un PDF o una foto JPG, PNG o WEBP.")

    @staticmethod
    def _carpeta() -> Path:
        return Path(get_settings().archivos_dir).resolve()

    @staticmethod
    def guardar(contenido: bytes) -> str:
        """Escribe el PDF y devuelve su ruta relativa, para la base."""
        relativa = f"facturas/{hoy():%Y/%m}/{uuid.uuid4().hex}.pdf"
        destino = ArchivoService._carpeta() / relativa
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(contenido)
        return relativa

    @staticmethod
    def descartar(relativa: str | None) -> None:
        """Quita un archivo recién escrito cuya factura no se pudo guardar."""
        if relativa and (ruta := ArchivoService.ubicar(relativa)):
            ruta.unlink()

    @staticmethod
    def ubicar(relativa: str | None) -> Path | None:
        """Ruta real, o None si no existe o apunta fuera de la carpeta."""
        if not relativa:
            return None
        carpeta = ArchivoService._carpeta()
        ruta = (carpeta / relativa).resolve()
        return ruta if ruta.is_relative_to(carpeta) and ruta.is_file() else None
