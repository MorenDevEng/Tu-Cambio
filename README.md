# Conversor VES ↔ USD / USDT (BCV & Binance P2P)

Este proyecto es una aplicación web desarrollada con Flask (Python) que permite consultar y convertir montos entre Bolívares (VES), Dólar BCV (USD) y USDT, utilizando datos reales y actualizados desde:

* **Banco Central de Venezuela (BCV)** → vía web scraping
* **Binance P2P** → mediante su endpoint público

La aplicación actualiza los precios de forma dinámica, sin recargar la página, usando JavaScript + Fetch API.

## Características principales

* Conversión en tiempo real entre VES, USD y USDT
* Consulta del dólar oficial BCV
* Consulta del precio USDT/VES desde Binance P2P
* Actualización automática de tasas cada cierto intervalo
* Caché con TTL y respaldo automático para entornos *serverless*
* Interfaz web simple y clara
* Backend asíncrono para mejorar el rendimiento
* Manejo de errores para evitar que la app se caiga si una API no responde

## Tecnologías utilizadas

**Backend**
* Python 3
* Flask
* `aiohttp` (peticiones asíncronas)
* BeautifulSoup (web scraping BCV)

**Frontend**
* HTML
* TailwindCSS
* JavaScript (Fetch API)

**Despliegue**
* Vercel

## Estructura del proyecto

```text
Tu-Cambio/
│
├── core/
│   ├── bcv.org.ve.crt        # Certificado SSL para BCV
│   ├── cache_store.py        # Abstracción de caché (memory, file, kv)
│   ├── dolar_ves.json        # Caché base / referencia local de precios
│   └── get_price.py          # Lógica de consulta (Binance + BCV)
│
├── env_calculadora_VES       # Entorno virtual
├── node_modules/             # Dependencias frontend
│
├── static/
│   ├── css/
│   │   ├── input.css
│   │   └── output.css
│   ├── img/
│   │   ├── binance.png
│   │   ├── cambio.png
│   │   ├── usa.png
│   │   └── VE_C.png
│   └── js/
│       ├── actualizacion.js  # Fetch + lógica de precios
│       └── alertas_web.js    # Mensajes
│
├── templates/
│   └── index.html            # HTML principal
│
├── .env                      # Variables de entorno
├── app.py                    # App de Flask
├── .gitignore
├── package.json              # Tailwind / frontend
├── package-lock.json
├── requirements.txt          # Python deps
├── tailwind.config.js
└── vercel.json               # Config Vercel

```

## Cómo ejecutar el proyecto localmente

1. Clonar el repositorio:

```bash
git clone [https://github.com/MorenDevEng/Tu-Cambio.git](https://github.com/MorenDevEng/Tu-Cambio.git)
cd Tu-Cambio

```

2. Crear entorno virtual (opcional pero recomendado):

```bash
python -m venv venv
source venv/bin/activate  # Linux / Mac
venv\Scripts\activate     # Windows

```

3. Instalar dependencias:

```bash
pip install -r requirements.txt

```

4. Ejecutar la aplicación:

```bash
python app.py

```

Luego abre tu navegador en:

```text
[http://127.0.0.1:5000](http://127.0.0.1:5000)

```

## Caché

La aplicación utiliza una abstracción de caché compatible con entornos *serverless* (`core/cache_store.py`) para evitar escrituras en disco en Vercel. Soporta tres *backends*:

* **`memory`** (por defecto en Vercel o sin `KV_REST_API_URL`): solo en memoria, sin persistencia.
* **`file`** (solo desarrollo local, fuera de Vercel y si existe `core/dolar_ves.json`): escribe en `core/cache.json` y nunca modifica el `core/dolar_ves.json` versionado. Usa expiración por TTL.
* **`kv`** (almacén clave-valor REST JSON externo): se configura con `KV_REST_API_URL` y `KV_REST_API_TOKEN`. Si falla, cae a memoria.

## Consideraciones importantes

* Binance P2P se consulta mediante un endpoint público.
* Se aplican *timeouts* y manejo de errores para reducir bloqueos.
* Si alguna fuente falla (BCV o Binance), la aplicación sigue operando con respaldo.
* Proyecto enfocado en uso educativo y personal.

## Despliegue en Vercel

El proyecto está preparado para ejecutarse en Vercel como función *serverless* en Python mediante `vercel.json`.
