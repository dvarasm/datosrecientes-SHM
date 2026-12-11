# Datos Recientes - Plataforma de Monitoreo de Salud Estructural (SHM)

Subsistema de visualización de **Datos Recientes** para monitoreo de salud estructural (SHM), modernizado a **Python 3.10+** y **Dash 2.x**, conservando exactamente el diseño visual y las funcionalidades originales.

> **Versión histórica:** El código original de la memoria de título (Python 3.6 / Dash 1.x) se conserva íntegro en la carpeta [`v1-original/`](./v1-original/) y en el tag [`v1.0-original`](../../releases/tag/v1.0-original). La documentación académica (informe y presentación) permanece en [`MT/`](./MT/).

## Mejoras de la versión actualizada (v2)

- **Sin credenciales hardcodeadas:** configuración mediante variables de entorno (`.env`).
- **Consultas SQL parametrizadas y Connection Pool:** elimina riesgos de SQL Injection y fallos por conexión única en PostgreSQL/TimescaleDB.
- **Modo local automático con CSV:** si no hay una base de datos PostgreSQL configurada en `.env`, carga automáticamente los datos reales incluidos en `data/` (acelerómetros y estación meteorológica).
- **Eliminación de consultas duplicadas y patrón N+1:**
  - El gráfico principal (OHLC) y el histograma reutilizan los mismos datos sin consultar dos veces.
  - El boxplot obtiene toda la ventana en una sola consulta en lugar de 12–14 consultas secuenciales.
- **Corrección de bugs:**
  - Cálculo dinámico de la fecha final según la ventana de tiempo seleccionada (`1 hora`, `1 día`, `7 días`, `14 días`).
  - Soporte completo para `weather-station` (Temperatura, Humedad y Rosa de Vientos).
  - Manejo seguro de líneas de control y fechas vacías sin errores de ejecución.
- **Descarga de reportes desde el navegador:** reemplaza `webbrowser.open_new_tab('reporte.pdf')` por `dcc.Download` (genera PDF si `wkhtmltopdf` está instalado, o HTML autocontenido como respaldo).

## Estructura del repositorio

```text
datosrecientes-SHM/
├── app.py              # Aplicación Dash 2.x (layout y callbacks)
├── config.py           # Carga de variables de entorno (.env)
├── data_provider.py    # Proveedores PostgreSQL/TimescaleDB y CSV local
├── analytics.py        # KPIs resumen, líneas de control/peaks y rosa de vientos
├── charts.py           # Constructores de gráficos Plotly
├── reports.py          # Generación de reportes PDF/HTML
├── assets/             # CSS y logos originales
├── data/               # CSVs de ejemplo para ejecución local inmediata
├── .env.example        # Plantilla de configuración
├── requirements.txt    # Dependencias Python 3.10+
├── MT/                 # Informe y presentación de Memoria de Título
└── v1-original/        # Respaldo intacto de la versión original universitaria
```

## Instalación y ejecución

### 1. Crear entorno virtual e instalar dependencias

```bash
python -m venv .venv
# En Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Ejecutar en modo local (con los CSV incluidos)

No necesitas configurar base de datos:

```bash
python app.py
```

Luego abre `http://127.0.0.1:8050` en tu navegador.

### 3. Ejecutar conectado a PostgreSQL / TimescaleDB (ThingsBoard)

Copia `.env.example` a `.env` y completa tus credenciales:

```bash
copy .env.example .env
```

Edita `.env` con `DATA_SOURCE=postgres` (o `auto`) y tus datos de `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` y `DB_PASSWORD`, y luego ejecuta:

```bash
python app.py
```

> **Nota sobre reportes PDF:** `pdfkit` requiere tener instalado `wkhtmltopdf` en el sistema. Si no está instalado, el botón **Generar Reporte** descargará automáticamente el mismo reporte en formato `.html` autocontenido.
