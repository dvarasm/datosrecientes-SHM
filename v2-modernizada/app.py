"""Plataforma de Monitoreo de Salud Estructural (SHM) - Datos Recientes (v2 modernizada)."""

from __future__ import annotations

import logging
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, dcc, html, no_update

from analytics import SummaryKPIs, available_time_windows, format_hour
from charts import (
    build_accelerometer_boxplot,
    build_accelerometer_histogram,
    build_accelerometer_ohlc,
    build_weather_ohlc,
    build_wind_polar,
)
from config import load_config
from data_provider import DEFAULT_FREQ, create_data_provider
from reports import build_report_html, generate_report_file

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

CONFIG = load_config()
PROVIDER = create_data_provider(CONFIG)

app = Dash(
    __name__,
    meta_tags=[{"name": "viewport", "content": "width=device-width"}],
)
app.title = "Datos Recientes - Plataforma de Monitoreo Salud Estructural"
server = app.server


def _parse_start_datetime(
    fecha: str | None,
    hora: int | None,
    tipo_sensor: str,
    eje: str,
) -> datetime:
    """Combina la fecha seleccionada y la hora del slider en un objeto datetime."""
    if not fecha:
        start_bound, _ = PROVIDER.get_date_bounds(tipo_sensor, eje)
        return start_bound
    date_part = str(fecha).split("T", maxsplit=1)[0].split(" ", maxsplit=1)[0]
    return datetime.strptime(f"{date_part} {format_hour(hora)}", "%Y-%m-%d %H:%M:%S")


def _normalize_axes(ejes: list[str] | None) -> list[str]:
    return ejes if ejes else ["x"]


def _normalize_multi_sensors(sensor_multi: list[str] | str | None) -> list[str]:
    if isinstance(sensor_multi, list):
        return [s for s in sensor_multi if s]
    if isinstance(sensor_multi, str) and sensor_multi:
        return [sensor_multi]
    return []


def _build_hour_marks(hours: list[int]) -> dict[int, dict[str, object]]:
    marks: dict[int, dict[str, object]] = {}
    for h in hours:
        if h in {0, 6, 12, 18, 23}:
            marks[h] = {"label": format_hour(h)[:5], "style": {"color": "black"}}
        else:
            marks[h] = {"label": " "}
    return marks


def build_layout() -> html.Div:
    """Construye el layout inicial consultando cada metadato una sola vez."""
    sensor_types = PROVIDER.get_sensor_types()
    default_type = next(iter(sensor_types.values()), "acelerometro")

    sensors = PROVIDER.get_sensors(default_type)
    default_sensor = next(iter(sensors.values()), "")
    sensor_options = [{"label": label, "value": value} for label, value in sensors.items()]

    min_date, max_date = PROVIDER.get_date_bounds(default_type, "x")
    days_span = abs((max_date - min_date).days)
    time_windows = available_time_windows(days_span)
    default_window = next(iter(time_windows.values()), DEFAULT_FREQ)

    hours, min_hour, max_hour = (
        PROVIDER.get_available_hours(default_sensor, min_date.replace(hour=0, minute=0, second=0, microsecond=0))
        if default_sensor
        else ([], 0, 23)
    )
    default_hour = min_hour if hours else 0

    return html.Div(
        [
            # Encabezado principal
            html.Div(
                [
                    dcc.Download(id="descarga-reporte"),
                    html.Div(
                        [
                            html.Img(
                                src=app.get_asset_url("SHM-logo.bmp"),
                                id="SHM-imagen",
                                style={
                                    "height": "60px",
                                    "width": "auto",
                                    "margin-bottom": "25px",
                                },
                            )
                        ],
                        className="one-third column",
                    ),
                    html.Div(
                        [
                            html.H3(
                                "Datos Recientes",
                                style={"color": "Black", "font-weight": "bold", "margin-bottom": "0px"},
                            ),
                            html.H5(
                                "Plataforma Monitoreo Salud Estructural",
                                style={"margin-top": "0px"},
                            ),
                        ],
                        className="one-half column",
                        id="title",
                    ),
                    html.Div(
                        [
                            html.A(
                                dcc.Loading(
                                    id="carga-reportes",
                                    children=[
                                        html.Button(
                                            "Generar Reporte",
                                            id="boton-generar-reporte",
                                            n_clicks=0,
                                            style={
                                                "color": "Black",
                                                "backgroundColor": "lavender",
                                                "font-size": "17px",
                                            },
                                        ),
                                    ],
                                )
                            )
                        ],
                        className="one-third column",
                        id="button",
                    ),
                ],
                id="header",
                className="row flex-display",
                style={"margin-bottom": "25px"},
            ),
            # Fila superior: panel de controles + indicadores + gráfico principal
            html.Div(
                [
                    html.Div(
                        [
                            dcc.Tabs(
                                [
                                    dcc.Tab(
                                        label="Datos Sensores",
                                        children=[
                                            html.P(
                                                "Seleccione Tipo de Sensor",
                                                className="control_label",
                                                style={"textAlign": "center", "font-size": "20px"},
                                            ),
                                            html.Div(
                                                [
                                                    dcc.Loading(
                                                        id="carga-elegir-tipo-sen",
                                                        children=[
                                                            dcc.Dropdown(
                                                                id="elegir-tipo-sensor",
                                                                multi=False,
                                                                options=[
                                                                    {"label": label, "value": value}
                                                                    for label, value in sensor_types.items()
                                                                ],
                                                                value=default_type,
                                                                clearable=False,
                                                            ),
                                                        ],
                                                        type="default",
                                                    )
                                                ]
                                            ),
                                            html.Br(),
                                            html.P(
                                                "Seleccione Sensor",
                                                className="control_label",
                                                style={"textAlign": "center", "font-size": "20px"},
                                            ),
                                            html.Div(
                                                [
                                                    dcc.Loading(
                                                        id="carga-elegir-sen",
                                                        children=[
                                                            dcc.Dropdown(
                                                                id="elegir-sensor",
                                                                multi=False,
                                                                options=sensor_options,
                                                                value=default_sensor,
                                                                clearable=False,
                                                            ),
                                                        ],
                                                        type="default",
                                                    )
                                                ],
                                                id="sensor-uni",
                                            ),
                                            html.Div(
                                                [
                                                    dcc.Loading(
                                                        id="carga-elegir-sen-multi",
                                                        children=[
                                                            dcc.Dropdown(
                                                                id="elegir-sensor-multi",
                                                                multi=True,
                                                                options=sensor_options,
                                                                value=[default_sensor] if default_sensor else [],
                                                            ),
                                                        ],
                                                        type="default",
                                                    )
                                                ],
                                                style={"display": "none"},
                                                id="sensor-multi",
                                            ),
                                            html.P(
                                                "Seleccione Ejes",
                                                className="control_label",
                                                style={"textAlign": "center", "font-size": "20px"},
                                            ),
                                            html.Div(
                                                [
                                                    dcc.Loading(
                                                        id="carga-elegir-eje",
                                                        children=[
                                                            dcc.Checklist(
                                                                id="elegir-eje",
                                                                options=[
                                                                    {"label": "X", "value": "x"},
                                                                    {"label": "Y", "value": "y"},
                                                                    {"label": "Z", "value": "z"},
                                                                ],
                                                                value=["x"],
                                                                labelStyle={"display": "inline-block"},
                                                            ),
                                                        ],
                                                        type="default",
                                                    )
                                                ],
                                                style={"textAlign": "center", "display": "inline"},
                                                id="ejes",
                                            ),
                                            html.Div(
                                                [
                                                    dcc.Loading(
                                                        id="carga-elegir-eje-multi",
                                                        children=[
                                                            dcc.RadioItems(
                                                                id="elegir-eje-multi",
                                                                options=[
                                                                    {"label": "X", "value": "x"},
                                                                    {"label": "Y", "value": "y"},
                                                                    {"label": "Z", "value": "z"},
                                                                ],
                                                                value="x",
                                                                labelStyle={"display": "inline-block"},
                                                            ),
                                                        ],
                                                        type="default",
                                                    )
                                                ],
                                                style={"display": "none"},
                                                id="ejes-multi",
                                            ),
                                            html.Br(),
                                            html.P(
                                                "Seleccione Fecha Inicial: ",
                                                className="control_label",
                                                style={"textAlign": "center", "font-size": "20px"},
                                            ),
                                            html.Div(
                                                [
                                                    dcc.Loading(
                                                        id="carga-elegir-fecha",
                                                        children=[
                                                            dcc.DatePickerSingle(
                                                                id="elegir-fecha",
                                                                display_format="DD/MM/YYYY",
                                                                min_date_allowed=min_date.date(),
                                                                max_date_allowed=max_date.date(),
                                                                initial_visible_month=min_date.date(),
                                                                date=min_date.date(),
                                                            ),
                                                        ],
                                                        type="default",
                                                    )
                                                ],
                                                style={"textAlign": "center"},
                                            ),
                                            html.Br(),
                                            html.P(
                                                "Seleccione Ventana de Tiempo",
                                                className="control_label",
                                                style={"textAlign": "center", "font-size": "20px"},
                                            ),
                                            html.Div(
                                                [
                                                    dcc.Loading(
                                                        id="carga-ventana-tiempo",
                                                        children=[
                                                            dcc.RadioItems(
                                                                id="ventana-tiempo",
                                                                options=[
                                                                    {"label": label, "value": value}
                                                                    for label, value in time_windows.items()
                                                                ],
                                                                value=default_window,
                                                                labelStyle={"display": "inline-block"},
                                                                className="dcc_control",
                                                            ),
                                                        ],
                                                        type="default",
                                                    )
                                                ],
                                                style={"textAlign": "center"},
                                            ),
                                            html.Br(),
                                            html.Div(
                                                [
                                                    html.P(
                                                        "Deslice para Seleccionar Hora",
                                                        className="control_label",
                                                        style={"textAlign": "center", "font-size": "20px"},
                                                    ),
                                                    html.Div(
                                                        [
                                                            dcc.Loading(
                                                                id="carga-horas-disponibles",
                                                                children=[
                                                                    dcc.Slider(
                                                                        id="horas-disponibles",
                                                                        min=min_hour,
                                                                        max=max_hour if max_hour > min_hour else min_hour + 1,
                                                                        value=default_hour,
                                                                        marks=_build_hour_marks(hours) if hours else {0: "00:00"},
                                                                        step=None,
                                                                        dots=True,
                                                                        updatemode="drag",
                                                                        included=False,
                                                                    ),
                                                                ],
                                                                type="default",
                                                            )
                                                        ]
                                                    ),
                                                    html.P(
                                                        f"Hora Seleccionada: {format_hour(default_hour)[:5]}",
                                                        id="hora-disponible-seleccionada",
                                                        className="control_label",
                                                        style={"textAlign": "center", "font-size": "18px"},
                                                    ),
                                                ],
                                                id="contenedor-horas-disponibles",
                                            ),
                                            html.Br(),
                                            html.Div(
                                                [
                                                    html.Button(
                                                        "Actualizar Gráficos",
                                                        id="boton-aceptar",
                                                        n_clicks=0,
                                                        style={
                                                            "color": "Black",
                                                            "backgroundColor": "lavender",
                                                            "font-size": "17px",
                                                        },
                                                    ),
                                                ],
                                                style={"textAlign": "center"},
                                            ),
                                        ],
                                    ),
                                    dcc.Tab(
                                        label="Propiedades de los Gráficos",
                                        children=[
                                            html.Br(),
                                            html.Br(),
                                            html.P(
                                                "Cantidad de Sensores a Visualizar por Gráficas",
                                                className="control_label",
                                                style={"textAlign": "center", "font-size": "20px"},
                                            ),
                                            html.Br(),
                                            html.Div(
                                                [
                                                    dcc.RadioItems(
                                                        id="cantidad-sensores",
                                                        options=[
                                                            {"label": "1 Sensor", "value": "1-sensor"},
                                                            {"label": "Varios Sensores", "value": "varios-sensores"},
                                                        ],
                                                        value="1-sensor",
                                                        labelStyle={"display": "inline-block"},
                                                    ),
                                                ],
                                                style={"textAlign": "center"},
                                            ),
                                            html.Br(),
                                            html.Br(),
                                            html.P(
                                                "Línea de control Superior",
                                                className="control_label",
                                                style={"textAlign": "center", "font-size": "20px"},
                                            ),
                                            html.Br(),
                                            html.Div(
                                                [
                                                    dcc.Input(
                                                        id="linea-control-sup",
                                                        type="number",
                                                        placeholder="Solo valores positivos",
                                                        min=0,
                                                        max=1000,
                                                        step=0.001,
                                                        style={"width": "35%", "font-size": "15px"},
                                                    ),
                                                ],
                                                style={"textAlign": "center"},
                                            ),
                                            html.Br(),
                                            html.Div(
                                                [
                                                    html.Button(
                                                        "Agregar / Actualizar",
                                                        id="boton-linea-sup",
                                                        n_clicks=0,
                                                        style={
                                                            "color": "Black",
                                                            "backgroundColor": "lavender",
                                                            "font-size": "15px",
                                                        },
                                                    ),
                                                    html.Button(
                                                        "Quitar",
                                                        id="boton-quitar-linea-sup",
                                                        n_clicks=0,
                                                        style={
                                                            "color": "Black",
                                                            "backgroundColor": "tomato",
                                                            "font-size": "15px",
                                                        },
                                                    ),
                                                ],
                                                style={"textAlign": "center"},
                                            ),
                                            html.Br(),
                                            html.Br(),
                                            html.P(
                                                "Línea de control Inferior",
                                                className="control_label",
                                                style={"textAlign": "center", "font-size": "20px"},
                                            ),
                                            html.Br(),
                                            html.Div(
                                                [
                                                    dcc.Input(
                                                        id="linea-control-inf",
                                                        type="number",
                                                        placeholder="Solo valores negativos",
                                                        value=None,
                                                        min=-1000,
                                                        max=0,
                                                        step=0.001,
                                                        style={"width": "35%", "font-size": "15px"},
                                                    ),
                                                ],
                                                style={"textAlign": "center"},
                                            ),
                                            html.Br(),
                                            html.Div(
                                                [
                                                    html.Button(
                                                        "Agregar / Actualizar",
                                                        id="boton-linea-inf",
                                                        n_clicks=0,
                                                        style={
                                                            "color": "Black",
                                                            "backgroundColor": "lavender",
                                                            "font-size": "15px",
                                                        },
                                                    ),
                                                    html.Button(
                                                        "Quitar",
                                                        id="boton-quitar-linea-inf",
                                                        n_clicks=0,
                                                        style={
                                                            "color": "Black",
                                                            "backgroundColor": "tomato",
                                                            "font-size": "15px",
                                                        },
                                                    ),
                                                ],
                                                style={"textAlign": "center"},
                                            ),
                                        ],
                                    ),
                                ]
                            )
                        ],
                        className="pretty_container four columns",
                        id="cross-filter-options",
                    ),
                    # Columna derecha: 5 tarjetas de indicadores + gráfico principal
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            dcc.Loading(
                                                id="carga-promedio",
                                                children=[
                                                    html.Br(),
                                                    html.Br(),
                                                    html.P(
                                                        "Valor Promedio",
                                                        style={"color": "Black", "font-weight": "bold"},
                                                    ),
                                                    html.H4("---", id="valor-promedio"),
                                                    html.P(
                                                        "(Datos de los indicadores pertenecientes al último sensor seleccionado)",
                                                        id="indicador-multi",
                                                        style={"display": "none"},
                                                    ),
                                                ],
                                                type="default",
                                            )
                                        ],
                                        id="promedio",
                                        className="mini_container",
                                    ),
                                    html.Div(
                                        [
                                            dcc.Loading(
                                                id="carga-val-max",
                                                children=[
                                                    html.P(
                                                        "Valor Máximo",
                                                        style={"color": "Black", "font-weight": "bold"},
                                                    ),
                                                    html.H4("---", id="valor-max"),
                                                    html.P("N° Veces: ---", id="num-valor-max"),
                                                    html.P("Última Repetición:"),
                                                    html.P("---", id="fecha-valor-max"),
                                                ],
                                                type="default",
                                            ),
                                        ],
                                        id="max",
                                        className="mini_container",
                                    ),
                                    html.Div(
                                        [
                                            dcc.Loading(
                                                id="carga-val-min",
                                                children=[
                                                    html.P(
                                                        "Valor Mínimo",
                                                        style={"color": "Black", "font-weight": "bold"},
                                                    ),
                                                    html.H4("---", id="valor-min"),
                                                    html.P("N° Veces: ---", id="num-valor-min"),
                                                    html.P("Última Repetición:"),
                                                    html.P("---", id="fecha-valor-min"),
                                                ],
                                                type="default",
                                            ),
                                        ],
                                        id="min",
                                        className="mini_container",
                                    ),
                                    html.Div(
                                        [
                                            dcc.Loading(
                                                id="carga-aler-sup",
                                                children=[
                                                    html.P("N° Alertas", style={"color": "Black", "font-weight": "bold"}),
                                                    html.P(
                                                        "Línea de Control",
                                                        style={"color": "Black", "font-weight": "bold"},
                                                    ),
                                                    html.P("Superior", style={"color": "Black", "font-weight": "bold"}),
                                                    html.H4("---", id="alert-sup"),
                                                    html.P("Última Alerta:"),
                                                    html.P("---", id="fecha-alert-sup"),
                                                ],
                                                type="default",
                                            ),
                                        ],
                                        id="alertmax",
                                        className="mini_container",
                                    ),
                                    html.Div(
                                        [
                                            dcc.Loading(
                                                id="carga-aler-inf",
                                                children=[
                                                    html.P("N° Alertas", style={"color": "Black", "font-weight": "bold"}),
                                                    html.P(
                                                        "Línea de Control",
                                                        style={"color": "Black", "font-weight": "bold"},
                                                    ),
                                                    html.P("Inferior", style={"color": "Black", "font-weight": "bold"}),
                                                    html.H4("---", id="alert-inf"),
                                                    html.P("Última Alerta:"),
                                                    html.P("---", id="fecha-alert-inf"),
                                                ],
                                                type="default",
                                            ),
                                        ],
                                        id="alertmin",
                                        className="mini_container",
                                    ),
                                ],
                                id="info-container",
                                className="row container-display",
                            ),
                            html.Div(
                                [
                                    dcc.Loading(
                                        id="carga-grafico-principal",
                                        children=[dcc.Graph(id="grafico-principal")],
                                        type="default",
                                    ),
                                ],
                                id="cuadro-grafico-principal",
                                className="pretty_container",
                            ),
                        ],
                        id="right-column",
                        className="eight columns",
                    ),
                ],
                className="row flex-display",
            ),
            # Fila inferior: gráfico secundario 1 (boxplot / humedad) y gráfico secundario 2 (histograma / viento)
            html.Div(
                [
                    html.Div(
                        [
                            dcc.Loading(
                                id="carga-grafico-1",
                                children=[dcc.Graph(id="grafico-1")],
                                type="default",
                            ),
                        ],
                        id="cuadro-grafico-1",
                        className="pretty_container seven columns",
                    ),
                    html.Div(
                        [
                            dcc.Loading(
                                id="carga-grafico-2",
                                children=[dcc.Graph(id="grafico-2")],
                                type="default",
                            ),
                        ],
                        id="cuadro-grafico-2",
                        className="pretty_container five columns",
                    ),
                ],
                className="row flex-display",
            ),
        ],
        id="mainContainer",
        style={"display": "flex", "flex-direction": "column"},
    )


app.layout = build_layout


@app.callback(
    Output("indicador-multi", "style"),
    Input("boton-aceptar", "n_clicks"),
    State("cantidad-sensores", "value"),
)
def update_info(_clicks: int, cantidad_sensores: str) -> dict[str, str]:
    if cantidad_sensores == "1-sensor":
        return {"display": "none"}
    return {"display": "inline"}


@app.callback(
    Output("elegir-sensor", "value"),
    Output("elegir-sensor", "options"),
    Output("elegir-sensor-multi", "value"),
    Output("elegir-sensor-multi", "options"),
    Output("sensor-multi", "style"),
    Output("sensor-uni", "style"),
    Output("ejes-multi", "style"),
    Output("ejes", "style"),
    Input("cantidad-sensores", "value"),
    Input("elegir-tipo-sensor", "value"),
)
def lista_sensores(cantidad_sensores: str, tipo_sensor: str):
    sensors = PROVIDER.get_sensors(tipo_sensor)
    options = [{"label": label, "value": value} for label, value in sensors.items()]
    first_sensor = next(iter(sensors.values()), "")

    if cantidad_sensores == "1-sensor":
        return (
            first_sensor,
            options,
            [],
            [],
            {"display": "none"},
            {"display": "inline"},
            {"textAlign": "center", "display": "none"},
            {"textAlign": "center", "display": "inline"},
        )

    return (
        "",
        [],
        [first_sensor] if first_sensor else [],
        options,
        {"display": "inline"},
        {"display": "none"},
        {"textAlign": "center", "display": "inline"},
        {"textAlign": "center", "display": "none"},
    )


@app.callback(
    Output("elegir-fecha", "min_date_allowed"),
    Output("elegir-fecha", "max_date_allowed"),
    Output("elegir-fecha", "initial_visible_month"),
    Output("elegir-fecha", "date"),
    Input("elegir-tipo-sensor", "value"),
)
def update_fecha(tipo_sensor: str):
    ini, fin = PROVIDER.get_date_bounds(tipo_sensor, "x")
    return ini.date(), fin.date(), ini.date(), ini.date()


@app.callback(
    Output("contenedor-horas-disponibles", "style"),
    Input("ventana-tiempo", "value"),
)
def update_seleccion_horas(ventana_tiempo: str) -> dict[str, str]:
    return {"display": "inline"} if ventana_tiempo == "12S" else {"display": "none"}


@app.callback(
    Output("horas-disponibles", "value"),
    Output("horas-disponibles", "min"),
    Output("horas-disponibles", "max"),
    Output("horas-disponibles", "marks"),
    Input("elegir-sensor", "value"),
    Input("elegir-sensor-multi", "value"),
    Input("elegir-fecha", "date"),
    Input("cantidad-sensores", "value"),
)
def horas_disponibles_sensor(sensor, sensor_multi, fecha_ini, cantidad_sensores):
    if not fecha_ini:
        fecha = datetime(2008, 1, 1)
    else:
        date_str = str(fecha_ini).split("T", maxsplit=1)[0].split(" ", maxsplit=1)[0]
        fecha = datetime.strptime(date_str, "%Y-%m-%d")

    target_sensor = sensor if cantidad_sensores == "1-sensor" else (
        _normalize_multi_sensors(sensor_multi)[0] if _normalize_multi_sensors(sensor_multi) else ""
    )

    if not target_sensor:
        hours, min_h, max_h = [0, 1], 0, 1
    else:
        hours, min_h, max_h = PROVIDER.get_available_hours(target_sensor, fecha)
        if not hours:
            hours, min_h, max_h = [0, 1], 0, 1
        elif min_h == max_h:
            max_h = min(min_h + 1, 23)

    return min_h, min_h, max_h, _build_hour_marks(hours)


@app.callback(
    Output("hora-disponible-seleccionada", "children"),
    Input("horas-disponibles", "value"),
)
def update_hora_seleccionada(hora: int | None) -> str:
    return f"Hora Seleccionada: {format_hour(hora)[:5]}"


@app.callback(
    Output("cantidad-sensores", "options"),
    Output("cantidad-sensores", "value"),
    Input("elegir-tipo-sensor", "value"),
)
def change_cantidad_sensores(tipo_sensor: str):
    sensors = PROVIDER.get_sensors(tipo_sensor)
    if len(sensors) > 1:
        options = [
            {"label": "1 Sensor", "value": "1-sensor"},
            {"label": "Varios Sensores", "value": "varios-sensores"},
        ]
        return options, no_update
    return [{"label": "1 Sensor", "value": "1-sensor"}], "1-sensor"


@app.callback(
    Output("ventana-tiempo", "options"),
    Output("ventana-tiempo", "value"),
    Input("elegir-fecha", "date"),
    Input("elegir-tipo-sensor", "value"),
)
def change_ventana_tiempo(fecha_ini: str | None, tipo_sensor: str):
    min_bound, max_bound = PROVIDER.get_date_bounds(tipo_sensor, "x")
    if not fecha_ini:
        ref_date = min_bound
    else:
        date_str = str(fecha_ini).split("T", maxsplit=1)[0].split(" ", maxsplit=1)[0]
        ref_date = datetime.strptime(date_str, "%Y-%m-%d")

    days_span = abs((max_bound - ref_date).days)
    windows = available_time_windows(days_span)
    options = [{"label": label, "value": value} for label, value in windows.items()]
    default_val = next(iter(windows.values()), DEFAULT_FREQ)
    return options, default_val


@app.callback(
    Output("boton-linea-inf", "n_clicks"),
    Output("linea-control-inf", "value"),
    Input("boton-quitar-linea-inf", "n_clicks"),
    prevent_initial_call=True,
)
def reset_linea_inf(_clicks: int):
    return 0, None


@app.callback(
    Output("boton-linea-sup", "n_clicks"),
    Output("linea-control-sup", "value"),
    Input("boton-quitar-linea-sup", "n_clicks"),
    prevent_initial_call=True,
)
def reset_linea_sup(_clicks: int):
    return 0, None


@app.callback(
    Output("elegir-tipo-sensor", "disabled"),
    Output("elegir-sensor", "disabled"),
    Output("elegir-sensor-multi", "disabled"),
    Input("cantidad-sensores", "value"),
    Input("boton-linea-sup", "n_clicks"),
    Input("boton-linea-inf", "n_clicks"),
)
def disable_tipo_sensores(cantidad_sensores: str, click_sup: int, click_inf: int):
    has_control_line = (click_sup or 0) > 0 or (click_inf or 0) > 0
    if cantidad_sensores == "1-sensor":
        return has_control_line, has_control_line, has_control_line
    return True, has_control_line, False


@app.callback(
    Output("valor-promedio", "children"),
    Output("valor-max", "children"),
    Output("valor-min", "children"),
    Output("fecha-valor-max", "children"),
    Output("fecha-valor-min", "children"),
    Output("num-valor-max", "children"),
    Output("num-valor-min", "children"),
    Output("alert-sup", "children"),
    Output("alert-inf", "children"),
    Output("fecha-alert-sup", "children"),
    Output("fecha-alert-inf", "children"),
    Output("grafico-principal", "figure"),
    Output("grafico-2", "figure"),
    Input("boton-aceptar", "n_clicks"),
    Input("boton-linea-sup", "n_clicks"),
    Input("boton-linea-inf", "n_clicks"),
    State("cantidad-sensores", "value"),
    State("horas-disponibles", "value"),
    State("elegir-tipo-sensor", "value"),
    State("elegir-sensor", "value"),
    State("elegir-sensor-multi", "value"),
    State("elegir-fecha", "date"),
    State("ventana-tiempo", "value"),
    State("linea-control-sup", "value"),
    State("linea-control-inf", "value"),
    State("elegir-eje", "value"),
    State("elegir-eje-multi", "value"),
)
def update_principal_y_secundario_2(
    _n_clicks,
    click_linea_sup,
    click_linea_inf,
    cantidad_sensores,
    hora,
    tipo_sensor,
    sensor,
    sensor_multi,
    fecha,
    ventana_tiempo,
    linea_control_sup,
    linea_control_inf,
    ejes,
    eje_multi,
):
    """Actualiza indicadores, gráfico principal (OHLC) y gráfico 2 (Histograma o Viento) sin duplicar queries."""
    ejes_list = _normalize_axes(ejes)
    eje_ref = eje_multi or "x"
    start_dt = _parse_start_datetime(fecha, hora, tipo_sensor, eje_ref)

    active_sup = linea_control_sup if (click_linea_sup or 0) > 0 and linea_control_sup is not None else None
    active_inf = linea_control_inf if (click_linea_inf or 0) > 0 and linea_control_inf is not None else None

    kpis = SummaryKPIs.empty()
    alert_sup, alert_inf, fecha_sup, fecha_inf = "---", "---", "---", "---"
    fig_principal = go.Figure()
    fig_2 = go.Figure()

    if tipo_sensor == "acelerometro":
        series_list: list[tuple[str, pd.DataFrame]] = []

        if cantidad_sensores == "1-sensor":
            sensor_name = PROVIDER.get_sensor_display_name(sensor) if sensor else ""
            for axis in ejes_list:
                df = PROVIDER.get_ohlc_data(start_dt, ventana_tiempo, sensor, axis) if sensor else pd.DataFrame()
                series_list.append((f"{sensor_name} eje: {axis}", df))

            fig_principal, kpis, alert_sup, alert_inf, fecha_sup, fecha_inf = build_accelerometer_ohlc(
                series_list=series_list,
                start_date=start_dt,
                freq=ventana_tiempo,
                single_sensor_name=sensor_name,
                control_sup=active_sup,
                control_inf=active_inf,
            )
            fig_2 = build_accelerometer_histogram(
                series_list=series_list,
                start_date=start_dt,
                freq=ventana_tiempo,
                single_sensor_name=sensor_name,
            )
        else:
            for sen in _normalize_multi_sensors(sensor_multi):
                df = PROVIDER.get_ohlc_data(start_dt, ventana_tiempo, sen, eje_ref)
                series_list.append((PROVIDER.get_sensor_display_name(sen), df))

            fig_principal, kpis, alert_sup, alert_inf, fecha_sup, fecha_inf = build_accelerometer_ohlc(
                series_list=series_list,
                start_date=start_dt,
                freq=ventana_tiempo,
                single_sensor_name=None,
                control_sup=active_sup,
                control_inf=active_inf,
            )
            fig_2 = build_accelerometer_histogram(
                series_list=series_list,
                start_date=start_dt,
                freq=ventana_tiempo,
                single_sensor_name=None,
            )

    elif tipo_sensor == "weather-station":
        temp_df = PROVIDER.get_weather_series(start_dt, ventana_tiempo, "temperatura")
        fig_principal, kpis, alert_sup, alert_inf, fecha_sup, fecha_inf = build_weather_ohlc(
            df=temp_df,
            start_date=start_dt,
            freq=ventana_tiempo,
            metric_label="Temperatura",
            y_axis_title="Temperatura (°C)",
            increasing_color="green",
            control_sup=active_sup,
            control_inf=active_inf,
        )

        dir_df = PROVIDER.get_weather_series(start_dt, ventana_tiempo, "dir_viento")
        vel_df = PROVIDER.get_weather_series(start_dt, ventana_tiempo, "vel_viento")
        fig_2 = build_wind_polar(dir_df=dir_df, vel_df=vel_df, freq=ventana_tiempo)

    return (
        kpis.promedio,
        kpis.maximo,
        kpis.minimo,
        kpis.fecha_ultimo_max,
        kpis.fecha_ultimo_min,
        kpis.count_max,
        kpis.count_min,
        alert_sup,
        alert_inf,
        fecha_sup,
        fecha_inf,
        fig_principal,
        fig_2,
    )


@app.callback(
    Output("grafico-1", "figure"),
    Input("boton-aceptar", "n_clicks"),
    State("cantidad-sensores", "value"),
    State("horas-disponibles", "value"),
    State("elegir-tipo-sensor", "value"),
    State("elegir-sensor", "value"),
    State("elegir-sensor-multi", "value"),
    State("elegir-fecha", "date"),
    State("ventana-tiempo", "value"),
    State("elegir-eje", "value"),
    State("elegir-eje-multi", "value"),
)
def update_grafico_1(
    _n_clicks,
    cantidad_sensores,
    hora,
    tipo_sensor,
    sensor,
    sensor_multi,
    fecha,
    ventana_tiempo,
    ejes,
    eje_multi,
):
    """Actualiza el gráfico secundario 1 (Boxplot para acelerómetro o Humedad para estación meteorológica)."""
    ejes_list = _normalize_axes(ejes)
    eje_ref = eje_multi or "x"
    start_dt = _parse_start_datetime(fecha, hora, tipo_sensor, eje_ref)

    if tipo_sensor == "acelerometro":
        if cantidad_sensores == "1-sensor":
            sensor_name = PROVIDER.get_sensor_display_name(sensor) if sensor else ""
            box_groups = [
                (f"eje: {axis}", PROVIDER.get_boxplot_buckets(start_dt, ventana_tiempo, sensor, axis))
                for axis in ejes_list
                if sensor
            ]
            return build_accelerometer_boxplot(
                box_groups=box_groups,
                start_date=start_dt,
                freq=ventana_tiempo,
                single_sensor_name=sensor_name,
            )

        box_groups = [
            (None, PROVIDER.get_boxplot_buckets(start_dt, ventana_tiempo, sen, eje_ref))
            for sen in _normalize_multi_sensors(sensor_multi)
        ]
        return build_accelerometer_boxplot(
            box_groups=box_groups,
            start_date=start_dt,
            freq=ventana_tiempo,
            single_sensor_name=None,
        )

    if tipo_sensor == "weather-station":
        hum_df = PROVIDER.get_weather_series(start_dt, ventana_tiempo, "humedad")
        fig_1, *_ = build_weather_ohlc(
            df=hum_df,
            start_date=start_dt,
            freq=ventana_tiempo,
            metric_label="Humedad",
            y_axis_title="Humedad",
            increasing_color="blue",
        )
        return fig_1

    return go.Figure()


@app.callback(
    Output("descarga-reporte", "data"),
    Input("boton-generar-reporte", "n_clicks"),
    State("grafico-principal", "figure"),
    State("grafico-1", "figure"),
    State("grafico-2", "figure"),
    State("valor-promedio", "children"),
    State("valor-max", "children"),
    State("valor-min", "children"),
    State("fecha-valor-max", "children"),
    State("fecha-valor-min", "children"),
    State("num-valor-max", "children"),
    State("num-valor-min", "children"),
    State("alert-sup", "children"),
    State("alert-inf", "children"),
    State("fecha-alert-sup", "children"),
    State("fecha-alert-inf", "children"),
    State("elegir-sensor", "value"),
    State("elegir-sensor-multi", "value"),
    State("elegir-fecha", "date"),
    State("ventana-tiempo", "value"),
    State("linea-control-sup", "value"),
    State("linea-control-inf", "value"),
    State("horas-disponibles", "value"),
    State("cantidad-sensores", "value"),
    State("elegir-eje", "value"),
    State("elegir-eje-multi", "value"),
    prevent_initial_call=True,
)
def crear_reporte(
    clicks,
    fig_principal,
    fig_sec1,
    fig_sec2,
    valor_promedio,
    valor_max,
    valor_min,
    fecha_valor_max,
    fecha_valor_min,
    num_valor_max,
    num_valor_min,
    alert_sup,
    alert_inf,
    fecha_alert_sup,
    fecha_alert_inf,
    sensor,
    sensor_multi,
    fecha,
    ventana_tiempo,
    valor_linea_control_sup,
    valor_linea_control_inf,
    hora,
    cantidad_sensores,
    ejes,
    eje_multi,
):
    if not clicks:
        return no_update

    ejes_list = _normalize_axes(ejes)
    sensor_name = PROVIDER.get_sensor_display_name(sensor) if sensor else ""
    sensor_multi_names = [PROVIDER.get_sensor_display_name(s) for s in _normalize_multi_sensors(sensor_multi)]

    report_html = build_report_html(
        assets_dir=CONFIG.assets_dir,
        fig_principal=fig_principal,
        fig_sec1=fig_sec1,
        fig_sec2=fig_sec2,
        valor_promedio=valor_promedio,
        valor_max=valor_max,
        valor_min=valor_min,
        fecha_valor_max=fecha_valor_max,
        fecha_valor_min=fecha_valor_min,
        num_valor_max=num_valor_max,
        num_valor_min=num_valor_min,
        alert_sup=alert_sup,
        alert_inf=alert_inf,
        fecha_alert_sup=fecha_alert_sup,
        fecha_alert_inf=fecha_alert_inf,
        sensor_name=sensor_name,
        sensor_multi_names=sensor_multi_names,
        fecha=fecha,
        ventana_tiempo=ventana_tiempo,
        valor_linea_control_sup=valor_linea_control_sup,
        valor_linea_control_inf=valor_linea_control_inf,
        hora=hora,
        cantidad_sensores=cantidad_sensores,
        ejes=ejes_list,
        eje_multi=eje_multi or "x",
    )

    content_bytes, filename = generate_report_file(report_html)
    return dcc.send_bytes(lambda buf: buf.write(content_bytes), filename)


if __name__ == "__main__":
    app.run(host=CONFIG.host, port=CONFIG.port, debug=CONFIG.debug)
