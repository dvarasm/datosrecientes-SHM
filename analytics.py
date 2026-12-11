"""Funciones de cálculo de indicadores, detección de peaks, ventanas de tiempo y viento."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from data_provider import get_window_spec


@dataclass(frozen=True)
class SummaryKPIs:
    promedio: str
    maximo: str
    minimo: str
    count_max: str
    count_min: str
    fecha_ultimo_max: str
    fecha_ultimo_min: str

    @classmethod
    def empty(cls) -> "SummaryKPIs":
        return cls("---", "---", "---", "N° Veces: ---", "N° Veces: ---", "---", "---")


def format_hour(hour: int | None) -> str:
    """Formatea una hora entera (0..24) como 'HH:00:00'."""
    if hour is None:
        return "00:00:00"
    normalized = int(hour) % 24
    return f"{normalized:02d}:00:00"


def available_time_windows(days_span: int) -> dict[str, str]:
    """Retorna las opciones de ventana de tiempo disponibles según los días en la BD."""
    options = {"1 Hora": "12S"}
    if days_span >= 1:
        options["1 Día"] = "288S"
    if days_span >= 7:
        options["7 Días"] = "2016S"
    if days_span >= 14:
        options["14 Días"] = "4032S"
    return options


def window_date_range(start_date: datetime, freq: str) -> tuple[str, str]:
    """Retorna (fecha_inicio_str, fecha_fin_str) para los títulos de las gráficas."""
    spec = get_window_spec(freq)
    end_date = start_date + spec["duration"]  # type: ignore[operator]
    return start_date.strftime("%Y-%m-%d %H:%M:%S"), end_date.strftime("%Y-%m-%d %H:%M:%S")


def compute_summary_kpis(df: pd.DataFrame) -> SummaryKPIs:
    """Calcula promedio, máximo, mínimo, repeticiones y fecha de última ocurrencia."""
    if df.empty or "avg" not in df.columns:
        return SummaryKPIs.empty()

    max_val = float(df["max"].max())
    min_val = float(df["min"].min())
    avg_val = float(df["avg"].mean())

    max_rows = df.loc[df["max"] == max_val, "fecha"]
    min_rows = df.loc[df["min"] == min_val, "fecha"]

    last_max_date = str(max_rows.max()) if not max_rows.empty else "---"
    last_min_date = str(min_rows.max()) if not min_rows.empty else "---"

    return SummaryKPIs(
        promedio=f"{avg_val:.3f}",
        maximo=f"{max_val:.3f}",
        minimo=f"{min_val:.3f}",
        count_max=f"N° Veces: {len(max_rows)}",
        count_min=f"N° Veces: {len(min_rows)}",
        fecha_ultimo_max=last_max_date,
        fecha_ultimo_min=last_min_date,
    )


def compute_control_line(
    kind: str,
    df: pd.DataFrame,
    threshold: float,
) -> tuple[list[go.BaseTraceType], str, str]:
    """Genera la línea de control (superior o inferior) y detecta los peaks que la superan."""
    if df.empty:
        return [], "0 peaks", "N/A"

    threshold_f = float(threshold)
    is_lower = kind == "inf"
    line_name = "Línea Inferior" if is_lower else "Línea Superior"

    traces: list[go.BaseTraceType] = [
        go.Scattergl(
            x=df["fecha"],
            y=[threshold_f] * len(df),
            mode="lines",
            line={"color": "purple"},
            name=line_name,
            showlegend=False,
        )
    ]

    # Mantiene la regla original: línea inferior detecta peaks si < 0; superior si > 0
    should_detect = (threshold_f < 0) if is_lower else (threshold_f > 0)
    if not should_detect:
        return traces, "0 peaks", "N/A"

    ohlc_cols = ["min", "max", "open", "close"]
    total_peaks = 0
    peak_dates: list[pd.Timestamp] = []

    for col in ohlc_cols:
        mask = (df[col] <= threshold_f) if is_lower else (df[col] >= threshold_f)
        matched = df.loc[mask]
        if matched.empty:
            continue

        total_peaks += len(matched)
        peak_dates.extend(matched["fecha"].tolist())

        traces.append(
            go.Scatter(
                x=matched["fecha"],
                y=matched[col],
                mode="markers",
                name="Peak",
                marker={"size": 8, "color": "red", "symbol": "cross"},
                showlegend=False,
            )
        )

    last_alert = str(max(peak_dates)) if peak_dates else "N/A"
    return traces, f"{total_peaks} peaks", last_alert


def compute_wind_rose(dir_values: pd.Series, vel_values: pd.Series) -> pd.DataFrame:
    """Agrupa dirección y velocidad del viento en 7 sectores para el histograma circular."""
    if dir_values.empty or vel_values.empty:
        return pd.DataFrame({"Dirección": [], "Velocidad (m/s)": []})

    df = pd.DataFrame({"dir_viento": dir_values.to_numpy(), "vel_viento": vel_values.to_numpy()}).dropna()
    if df.empty:
        return pd.DataFrame({"Dirección": [], "Velocidad (m/s)": []})

    min_dir = float(df["dir_viento"].min())
    max_dir = float(df["dir_viento"].max())

    if min_dir == max_dir:
        return pd.DataFrame({"Dirección": [min_dir], "Velocidad (m/s)": [float(df["vel_viento"].mean())]})

    edges = np.linspace(min_dir, max_dir, 8)
    angles: list[float] = []
    speeds: list[float] = []

    for i in range(7):
        low, high = edges[i], edges[i + 1]
        if i == 6:
            sector = df[(df["dir_viento"] >= low) & (df["dir_viento"] <= high)]
        else:
            sector = df[(df["dir_viento"] >= low) & (df["dir_viento"] < high)]
        angles.append(float((low + high) / 2.0))
        speeds.append(float(sector["vel_viento"].mean()) if not sector.empty else 0.0)

    return pd.DataFrame({"Dirección": angles, "Velocidad (m/s)": speeds})
