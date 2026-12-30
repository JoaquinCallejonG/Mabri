from pathlib import Path

from fastapi.templating import Jinja2Templates
from jinja2 import pass_context

ESTATICOS = Path("app/static")

templates = Jinja2Templates(
    directory="app/templates",
)


@pass_context
def url_for(context: dict, name: str, /, **params):
    """
    Igual que el de Starlette, pero cada archivo estático lleva su versión.

    Sin ella el navegador puede seguir usando estilos viejos con páginas nuevas:
    así apareció una lupa gigante en Facturas. Al cambiar el archivo cambia la
    dirección, y se descarga de nuevo sin tener que apretar Ctrl + F5.
    """
    url = context["request"].url_for(name, **params)
    if name == "static":
        archivo = ESTATICOS / params["path"].lstrip("/")
        if archivo.is_file():
            url = url.include_query_params(v=archivo.stat().st_mtime_ns)
    return url


templates.env.globals["url_for"] = url_for
