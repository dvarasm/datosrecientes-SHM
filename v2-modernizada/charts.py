"""Constructores de gráficos Plotly (OHLC, Boxplot, Histograma y Rosa de Vientos)."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from analytics import SummaryKPIs, compute_control_line, compute_summary_kpis, compute_wind_rose, window_date_range
from data_provider import get_window_spec

PALETTE = [
    "#e6194b", "#3cb44b", "#ffe119", "#4363d8",
    "#f58231", "#911eb4", "#46f0f0", "#f032e6",
    "#bcf60c", "#fabebe", "#008080", "#e6beff",
    "#9a6324", "#fffac8", "#800000", "#aaffc3",
    "#808000", "#ffd8b1", "#000075", "#808080",
    "#ffffff", "#000000",
]


def _color_at(index: int) -> str:
    return PALETTE[index % len(PALETTE)]


def build_accelerometer_ohlc(
    series_list: list[tuple[str, pd.DataFrame]],
    start_date: datetime,
    freq: str,
    single_sensor_name: str | None,
    control_sup: float | None,
    control_inf: float | None,
) -> tuple[go.Figure, SummaryKPIs, str, str, str, str]:
    """Construye el gráfico OHLC de aceleración, KPIs resumen y alertas de líneas de control."""
    traces: list[go.BaseTraceType] = []
    non_empty_dfs: list[pd.DataFrame] = []
    last_df = pd.DataFrame()

    for idx, (trace_name, df) in enumerate(series_list):
        traces.append(
            go.Ohlc(
                x=df["fecha"],
                open=df["open"],
                high=df["max"],
                low=df["min"],
                close=df["close"],
                increasing_line_color=_color_at(idx * 2 + 1),
                decreasing_line_color=_color_at(idx * 2),
                name=trace_name,
                showlegend=True,
            )
        )
        last_df = df
        if not df.empty:
            non_empty_dfs.append(df)

    kpis = compute_summary_kpis(last_df)
    combined_df = pd.concat(non_empty_dfs, axis=0, ignore_index=True) if non_empty_dfs else pd.DataFrame()

    alert_sup, alert_inf, fecha_sup, fecha_inf = "---", "---", "---", "---"

    if control_inf is not None:
        inf_traces, alert_inf, fecha_inf = compute_control_line("inf", combined_df, control_inf)
        traces.extend(inf_traces)

    if control_sup is not None:
        sup_traces, alert_sup, fecha_sup = compute_control_line("sup", combined_df, control_sup)
        traces.extend(sup_traces)

    spec = get_window_spec(freq)
    fecha_ini_str, fecha_fin_str = window_date_range(start_date, freq)

    if single_sensor_name:
        title_text = (
            f"Datos cada {spec['freq_title']} del {single_sensor_name} "
            f"durante {spec['ohlc_title']}<br>({fecha_ini_str} - {fecha_fin_str})"
        )
    else:
        title_text = (
            f"Datos cada {spec['freq_title']}, durante {spec['ohlc_title']}"
            f"<br>({fecha_ini_str} - {fecha_fin_str})"
        )

    fig = go.Figure(data=traces)
    fig.update(layout_xaxis_rangeslider_visible=False)
    fig.update_layout(
        title={"text": title_text},
        yaxis={"title": "Aceleración (cm/s²)"},
    )
    return fig, kpis, alert_sup, alert_inf, fecha_sup, fecha_inf


def build_accelerometer_boxplot(
    box_groups: list[tuple[str | None, list[tuple[str, pd.Series]]]],
    start_date: datetime,
    freq: str,
    single_sensor_name: str | None,
) -> go.Figure:
    """Construye el gráfico Boxplot por sub-ventanas para 1 sensor (multi-eje) o varios sensores."""
    traces: list[go.BaseTraceType] = []

    for idx, (suffix_label, buckets) in enumerate(box_groups):
        marker_color = None if single_sensor_name else _color_at(idx)
        for bucket_label, values in buckets:
            name = f"{bucket_label} {suffix_label}" if suffix_label else bucket_label
            box_kwargs: dict[str, object] = {
                "y": values,
                "name": name,
                "boxpoints": "suspectedoutliers",
                "showlegend": False,
            }
            if marker_color is not None:
                box_kwargs["marker_color"] = marker_color
            traces.append(go.Box(**box_kwargs))

    spec = get_window_spec(freq)
    fecha_ini_str, fecha_fin_str = window_date_range(start_date, freq)

    if single_sensor_name:
        title_text = (
            f"Promedio de datos cada {spec['box_title']} del {single_sensor_name} "
            f"durante {spec['ohlc_title']}<br>({fecha_ini_str} - {fecha_fin_str})"
        )
    else:
        title_text = (
            f"Promedio de datos cada {spec['box_title']}, durante {spec['ohlc_title']}"
            f"<br>({fecha_ini_str} - {fecha_fin_str})"
        )

    fig = go.Figure(data=traces)
    fig.update_layout(
        title=title_text,
        yaxis={"title": "Aceleración (cm/s²)"},
    )
    return fig


def build_accelerometer_histogram(
    series_list: list[tuple[str, pd.DataFrame]],
    start_date: datetime,
    freq: str,
    single_sensor_name: str | None,
) -> go.Figure:
    """Construye el histograma de frecuencias de aceleración."""
    traces: list[go.BaseTraceType] = []
    for idx, (trace_name, df) in enumerate(series_list):
        traces.append(
            go.Histogram(
                x=df["avg"] if not df.empty else [],
                showlegend=True,
                marker_color=_color_at(idx),
                name=trace_name,
            )
        )

    spec = get_window_spec(freq)
    fecha_ini_str, fecha_fin_str = window_date_range(start_date, freq)

    if single_sensor_name:
        title_text = (
            f"Frecuencia de datos cada {spec['freq_title']} del {single_sensor_name}"
            f"<br>durante {spec['ohlc_title']}<br>({fecha_ini_str} - {fecha_fin_str})"
        )
    else:
        title_text = (
            f"Frecuencia de datos cada {spec['freq_title']}"
            f"<br>durante {spec['ohlc_title']}<br>({fecha_ini_str} - {fecha_fin_str})"
        )

    fig = go.Figure(data=traces)
    fig.update_layout(
        title=title_text,
        yaxis={"title": "Frecuencia (N° de Datos)"},
        xaxis={"title": "Aceleración (cm/s²)"},
        bargap=0.1,
    )
    return fig


def build_weather_ohlc(
    df: pd.DataFrame,
    start_date: datetime,
    freq: str,
    metric_label: str,
    y_axis_title: str,
    increasing_color: str,
    control_sup: float | None = None,
    control_inf: float | None = None,
) -> tuple[go.Figure, SummaryKPIs, str, str, str, str]:
    """Construye un gráfico OHLC para variables meteorológicas (Temperatura o Humedad)."""
    traces: list[go.BaseTraceType] = [
        go.Ohlc(
            x=df["fecha"] if not df.empty else [],
            open=df["open"] if not df.empty else [],
            high=df["max"] if not df.empty else [],
            low=df["min"] if not df.empty else [],
            close=df["close"] if not df.empty else [],
            increasing_line_color=increasing_color,
            decreasing_line_color="red",
            showlegend=True,
            name=metric_label,
        )
    ]

    alert_sup, alert_inf, fecha_sup, fecha_inf = "---", "---", "---", "---"
    if control_inf is not None:
        inf_traces, alert_inf, fecha_inf = compute_control_line("inf", df, control_inf)
        traces.extend(inf_traces)
    if control_sup is not None:
        sup_traces, alert_sup, fecha_sup = compute_control_line("sup", df, control_sup)
        traces.extend(sup_traces)

    spec = get_window_spec(freq)
    fecha_ini_str, fecha_fin_str = window_date_range(start_date, freq)

    fig = go.Figure(data=traces)
    fig.update(layout_xaxis_rangeslider_visible=False)
    fig.update_layout(
        title={
            "text": (
                f"Datos cada {spec['freq_title']} de la {metric_label} "
                f"durante {spec['ohlc_title']}<br>({fecha_ini_str} - {fecha_fin_str})"
            )
        },
        yaxis={"title": y_axis_title},
    )
    kpis = compute_summary_kpis(df)
    return fig, kpis, alert_sup, alert_inf, fecha_sup, fecha_inf


def build_wind_polar(dir_df: pd.DataFrame, vel_df: pd.DataFrame, freq: str) -> go.Figure:
    """Construye el gráfico polar de dirección y velocidad del viento."""
    dir_series = dir_df["avg"] if not dir_df.empty else pd.Series(dtype=float)
    vel_series = vel_df["avg"] if not vel_df.empty else pd.Series(dtype=float)

    wind_df = compute_wind_rose(dir_series, vel_series)
    spec = get_window_spec(freq)

    if wind_df.empty:
        fig = go.Figure()
    else:
        fig = px.bar_polar(
            wind_df,
            r="Velocidad (m/s)",
            theta="Dirección",
            color_discrete_sequence=px.colors.sequential.Plasma_r,
        )

    fig.update_layout(
        title={"text": f"Dirección y Velocidad (m/s) del viento durante {spec['ohlc_title']} "}
    )
    return fig
