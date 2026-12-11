"""Generación de reportes HTML/PDF descargables desde el navegador."""

from __future__ import annotations

import base64
import html
import logging
from datetime import datetime
from pathlib import Path

import plotly.graph_objects as go

from analytics import format_hour
from data_provider import get_window_spec

logger = logging.getLogger(__name__)

MESES_ES = [
    "",
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
]


def _format_spanish_date(value: str | None, include_time: bool = False) -> str:
    """Formatea una fecha ISO/timestamp en español de forma segura."""
    if not value or value in {"---", "N/A"}:
        return str(value or "---")

    raw = str(value).replace("T", " ").strip()
    date_part = raw.split(" ")[0]
    time_part = raw.split(" ")[1] if " " in raw else ""

    parts = date_part.split("-")
    if len(parts) != 3:
        return html.escape(raw)

    try:
        year, month, day = parts[0], int(parts[1]), parts[2]
        month_name = MESES_ES[month] if 1 <= month <= 12 else str(month)
    except ValueError:
        return html.escape(raw)

    if include_time and time_part:
        return f"{day}-{month_name}-{year} {time_part}"
    return f"{day} de {month_name} de {year}"


def _extract_repetitions(text: str | None) -> str:
    if not text:
        return "---"
    return str(text).replace("N° Veces:", "").strip()


def _figure_to_base64_png(fig_dict: dict | None) -> str | None:
    if not fig_dict:
        return None
    try:
        fig = go.Figure(fig_dict)
        png_bytes = fig.to_image(format="png", engine="kaleido")
        return base64.b64encode(png_bytes).decode("utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo renderizar gráfico con kaleido: %s", exc)
        return None


def _load_logo_base64(assets_dir: Path) -> str:
    for filename in ("SHM-logo2.bmp", "SHM-logo.bmp"):
        path = assets_dir / filename
        if path.exists():
            return base64.b64encode(path.read_bytes()).decode("utf-8")
    return ""


def build_report_html(
    assets_dir: Path,
    fig_principal: dict | None,
    fig_sec1: dict | None,
    fig_sec2: dict | None,
    valor_promedio: str,
    valor_max: str,
    valor_min: str,
    fecha_valor_max: str,
    fecha_valor_min: str,
    num_valor_max: str,
    num_valor_min: str,
    alert_sup: str,
    alert_inf: str,
    fecha_alert_sup: str,
    fecha_alert_inf: str,
    sensor_name: str,
    sensor_multi_names: list[str],
    fecha: str | None,
    ventana_tiempo: str,
    valor_linea_control_sup: float | None,
    valor_linea_control_inf: float | None,
    hora: int | None,
    cantidad_sensores: str,
    ejes: list[str],
    eje_multi: str,
) -> str:
    """Construye el documento HTML autocontenido del reporte."""
    logo_b64 = _load_logo_base64(assets_dir)
    spec = get_window_spec(ventana_tiempo)
    fecha_texto = _format_spanish_date(fecha, include_time=False)
    hora_ini = format_hour(hora or 0)
    hora_fin = format_hour((hora or 0) + 1)

    is_multi = cantidad_sensores != "1-sensor"
    if is_multi:
        sensores_str = html.escape(", ".join(sensor_multi_names))
        descripcion = (
            f'Datos obtenidos de los sensores <strong>"{sensores_str}"</strong> '
            f'en el eje <strong>"{html.escape(str(eje_multi))}"</strong>, '
            f'la ventana de tiempo seleccionada para las visualizaciones es de '
            f'<strong>"{html.escape(str(spec["ohlc_title"]))}"</strong>, '
            f"el día {fecha_texto} desde las {hora_ini} a las {hora_fin}."
        )
        nota_resumen = "<p>(Datos del último sensor seleccionado)</p>"
        nota_lineas = "<p>(Datos de todos los sensores seleccionados)</p>"
    else:
        ejes_str = html.escape(", ".join(ejes))
        descripcion = (
            f'Datos obtenidos del sensor <strong>"{html.escape(sensor_name)}"</strong> '
            f'en los eje(s) <strong>"{ejes_str}"</strong>, '
            f'la ventana de tiempo seleccionada para las visualizaciones es de '
            f'<strong>"{html.escape(str(spec["ohlc_title"]))}"</strong>, '
            f"el día {fecha_texto} desde las {hora_ini} a las {hora_fin}."
        )
        nota_resumen = ""
        nota_lineas = ""

    secciones_control = ""
    if valor_linea_control_sup is not None or valor_linea_control_inf is not None:
        secciones_control += f"<p><strong>Líneas de control</strong></p>{nota_lineas}"
        if valor_linea_control_sup is not None:
            secciones_control += (
                f"<p>Valor de línea de control superior: <strong>{html.escape(str(valor_linea_control_sup))}</strong></p>"
                f"<p>Peaks superiores: <strong>{html.escape(str(alert_sup))}</strong></p>"
                f"<p>Fecha último peak superior detectado: <strong>{_format_spanish_date(fecha_alert_sup, include_time=True)}</strong></p>"
            )
        if valor_linea_control_inf is not None:
            secciones_control += (
                f"<p>Valor de línea de control inferior: <strong>{html.escape(str(valor_linea_control_inf))}</strong></p>"
                f"<p>Peaks inferiores: <strong>{html.escape(str(alert_inf))}</strong></p>"
                f"<p>Fecha último peak inferior detectado: <strong>{_format_spanish_date(fecha_alert_inf, include_time=True)}</strong></p>"
            )

    imagenes_html = ""
    for idx, fig_data in enumerate((fig_principal, fig_sec1, fig_sec2), start=1):
        img_b64 = _figure_to_base64_png(fig_data)
        if img_b64:
            width = 600 if idx == 3 else 850
            imagenes_html += (
                f'<p><img style="display:block;margin:16px auto;" '
                f'src="data:image/png;base64,{img_b64}" '
                f'alt="Gráfico {idx}" width="{width}" height="400" /></p>'
            )

    ahora = datetime.now()
    logo_tag = (
        f'<img style="float:left;margin-right:16px;" '
        f'src="data:image/bmp;base64,{logo_b64}" alt="Logo SHM" width="102" height="73" />'
        if logo_b64
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="utf-8" />
    <title>Reporte Datos Recientes - SHM</title>
    <style>
        body {{
            margin: 40px 60px;
            background: whitesmoke;
            font-family: Arial, Helvetica, sans-serif;
            color: #222;
        }}
        .header {{
            overflow: hidden;
            margin-bottom: 24px;
        }}
        h1, h2 {{
            margin: 0;
        }}
        p {{
            text-align: justify;
            line-height: 1.5;
        }}
    </style>
</head>
<body>
    <div class="header">
        {logo_tag}
        <h1><strong>Datos Recientes</strong></h1>
        <h2>Plataforma Monitoreo Salud Estructural</h2>
    </div>
    <p>{descripcion}</p>
    <p><strong>Resumen de Indicadores</strong></p>
    {nota_resumen}
    <p>Valor promedio: <strong>{html.escape(str(valor_promedio))}</strong></p>
    <p>
        Valor máximo: <strong>{html.escape(str(valor_max))}</strong>,
        Repeticiones: <strong>{html.escape(_extract_repetitions(num_valor_max))}</strong>,
        Fecha de última repetición: <strong>{_format_spanish_date(fecha_valor_max, include_time=True)}</strong>
    </p>
    <p>
        Valor mínimo: <strong>{html.escape(str(valor_min))}</strong>,
        Repeticiones: <strong>{html.escape(_extract_repetitions(num_valor_min))}</strong>,
        Fecha de última repetición: <strong>{_format_spanish_date(fecha_valor_min, include_time=True)}</strong>
    </p>
    {secciones_control}
    {imagenes_html}
    <p style="margin-top:24px;">
        Reporte obtenido el {ahora.strftime("%d/%m/%y")} a las {ahora.strftime("%H:%M:%S")}
    </p>
</body>
</html>
"""


def generate_report_file(report_html: str) -> tuple[bytes, str]:
    """Convierte el HTML a PDF en memoria con pdfkit; si wkhtmltopdf no existe, entrega HTML."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        import pdfkit

        pdf_bytes = pdfkit.from_string(report_html, False)
        if isinstance(pdf_bytes, (bytes, bytearray)):
            return bytes(pdf_bytes), f"reporte_shm_{timestamp}.pdf"
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "wkhtmltopdf/pdfkit no disponible (%s). Se entregará el reporte en formato HTML.",
            exc,
        )

    return report_html.encode("utf-8"), f"reporte_shm_{timestamp}.html"
