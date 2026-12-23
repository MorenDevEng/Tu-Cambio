import os
from pathlib import Path
from bs4 import BeautifulSoup
import json 
import asyncio
import aiohttp
import ssl
from dotenv import load_dotenv

# Cargar el archivo .env
load_dotenv()

from core.cache_store import cache_read_write, DEFAULT_CACHE_KEY, get_cache, DEFAULT_TTL_SECONDS

URL_BCV = os.getenv('URL_BCV')
URL_BINANCE = os.getenv('URL_BINANCE')

CURRENT_DIR = Path(__file__).resolve().parent

CERT_PATH = os.path.join(CURRENT_DIR, 'bcv.org.ve.crt')

if os.environ.get('VERCEL'):
    # En la web Vercel para poder escribir
    BASE_DIR = Path("/tmp/")
else:
    # Entorno local
    BASE_DIR = Path(__file__).resolve().parent

ubicacion_json = str(BASE_DIR / "dolar_ves.json")

headers = {
    "Content-Type": "application/json",
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.3'
}

# Funcion para consultar endpoint de Binance
async def obtener_valor_usdt():
    """Busca el dato directamente en el endpoint de Binance"""

    URL_BINANCE = os.getenv('URL_BINANCE')

    payload = {
        "fiat":"VES",
        "tradeType":"BUY",
        "asset":"USDT",
        "payTypes":["PagoMovil"],
        "publisherType":"merchant",
        "page":1,
        "rows":1
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(URL_BINANCE, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                data = await resp.json()

        if resp.status != 200:
            return 0, "No se pudo extraer informacion de la URL de Binance"

        prices = [float(item["adv"]["price"]) for item in data['data']]
        price = {
            'Minimo':round(prices[0], 2),
            'Promedio':round(sum(prices) / len(prices), 2),
            'Maximo':round(prices[-1], 2)
        }

        price = round(prices[0], 2)

        return price,''

    except asyncio.TimeoutError:
        return 0, "Timeout consultando Binance"
    except aiohttp.ClientError:
        return 0, "Error de conexión con Binance"
    except (KeyError, ValueError):
        return 0, "Error procesando datos de Binance"

def crear_ssl():
    """Funciona para crear el contexto del certificado"""

    if os.environ.get('VERCEL'):
        # En la web Vercel para poder consultar a BCV
        contexto = False # Forzamos modo sin verificación
    else:
        # Entorno local: confiar en las CA del sistema y además cargar el
        # certificado del proyecto como ancla de confianza adicional.
        # Nota: si core/bcv.org.ve.crt es un certificado hoja (no CA), OpenSSL
        # no lo carga como autoridad; en ese caso la verificación se apoya en
        # las CA del sistema (Sectigo Public Server Authentication CA OV R36).
        ca_bundle = os.getenv('BCV_CA_BUNDLE')
        if ca_bundle:
            contexto = ssl.create_default_context(cafile=ca_bundle)
        else:
            contexto = ssl.create_default_context()
        if os.path.exists(CERT_PATH):
            contexto.load_verify_locations(cafile=CERT_PATH)

    return contexto

# Funciona para hacer la consulta a la web del BCV
async def obtener_valores_bcv():
    """Busca el dato con WebScrapping"""

    URL_BCV = os.getenv('URL_BCV')

    ssl_contenido = crear_ssl()
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(URL_BCV, headers=headers, timeout=10, ssl=ssl_contenido) as resp:
                respuesta = await resp.text()

        if resp.status != 200:
            return (0, "BCV no disponible"), (0, "BCV no disponible")

        soup = BeautifulSoup(respuesta, 'html.parser')

        valor_dolar = soup.find('div', id='dolar').find('strong').string
        valor_euro = soup.find('div', id='euro').find('strong').string

        # OJO: BCV usa formato europeo: '.' como miles y ',' como decimal
        def parse_euro_number(value):
            cleaned = value.strip().replace(' ', '')
            if ',' in cleaned:
                cleaned = cleaned.replace('.', '').replace(',', '.')
            return round(float(cleaned), 2)

        dolar_bcv = parse_euro_number(valor_dolar), ''
        euro_bcv = parse_euro_number(valor_euro), ''

        return dolar_bcv, euro_bcv

    except ssl.SSLError as e:
        return (0, f"Error SSL con BCV {e}"), (0, f"Error SSL con BCV {e}")
    except asyncio.TimeoutError:
        return (0, "Timeout consultando BCV"), (0, "Timeout consultando BCV")
    except aiohttp.ClientError:
        return (0, "Error de conexión con BCV"), (0, "Error de conexión con BCV")
    except (AttributeError, ValueError):
        return (0, "Error procesando datos del BCV"), (0, "Error procesando datos del BCV")
    
# Cache abstraction integration
async def actualizacion_json():
    """Thin wrapper using cache abstraction for backwards compatibility."""
    data = await cache_read_write(
        key=DEFAULT_CACHE_KEY,
        fetcher=_fetch_fresh_data,
        ttl_seconds=DEFAULT_TTL_SECONDS
    )
    return data


async def _fetch_fresh_data():
    """Fetch fresh USDT + BCV data for cache miss case."""
    price_usdt = await obtener_valor_usdt()
    respuesta_bcv = await obtener_valores_bcv()
    return {
        "price_usdt": price_usdt,
        "price_dolar_bcv": respuesta_bcv[0],
        "price_euro_bcv": respuesta_bcv[1]
    }


# Obtiene el valor y lo retorna
async def valor_obtenido():
    """Obtiene el valor del JSON / cache."""
    await actualizacion_json()
    store = get_cache()
    try:
        return store.get(DEFAULT_CACHE_KEY) or {}
    except Exception:
        return {}
