"""Consultas públicas por HTTPS, restritas ao domínio de cada coletor."""
from urllib.parse import urljoin, urlsplit

import requests

from common import HEADERS

PUBLIC_HOSTS = {
    "help.openai.com",
    "community.openai.com",
    "codexreset.org",
    "codexreset.postharness.com",
    "willcodexresets.com",
    "status.claude.com",
    "claude.com",
    "support.claude.com",
}
MAX_REDIRECTS = 3


def get_public(
    source: str, path: str = "", *, timeout: int, params: dict[str, str] | None = None
) -> requests.Response:
    """Valida a URL inicial e cada destino antes de enviar o próximo pedido.

    A origem vem da configuração do coletor. Um link extraído da página deve
    entrar em path, para que ele não possa escolher o domínio autorizado.
    """
    host = urlsplit(source).netloc.lower()
    url = urljoin(source, path)
    for hop in range(MAX_REDIRECTS + 1):
        parts = urlsplit(url)
        if host not in PUBLIC_HOSTS or parts.scheme != "https" or parts.netloc.lower() != host:
            raise requests.exceptions.InvalidURL("Destino de coleta não autorizado")
        response = requests.get(
            url, params=params, headers=HEADERS, timeout=timeout, allow_redirects=False
        )
        response.raise_for_status()
        if not 300 <= response.status_code < 400:
            return response

        location = response.headers.get("Location")
        if response.status_code not in {301, 302, 303, 307, 308} or not location:
            raise requests.exceptions.InvalidURL("Redirecionamento inválido")
        if hop == MAX_REDIRECTS:
            break
        url = urljoin(response.url, location)
        params = None
    raise requests.TooManyRedirects("Excesso de redirecionamentos")


def source_error(error: Exception) -> str:
    """Retorna apenas categorias públicas sem URL, corpo HTTP ou texto da exceção."""
    if isinstance(error, requests.exceptions.InvalidURL):
        return "destino inválido ou não autorizado"
    if isinstance(error, requests.TooManyRedirects):
        return "excesso de redirecionamentos"
    if isinstance(error, requests.Timeout):
        return "tempo de espera esgotado"
    if isinstance(error, requests.HTTPError) and error.response is not None:
        return f"HTTP {error.response.status_code}"
    if isinstance(error, requests.RequestException):
        return "falha de comunicação"
    if isinstance(error, (ValueError, KeyError, TypeError)):
        return "resposta inesperada"
    return "falha na coleta"
