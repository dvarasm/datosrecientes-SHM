"""Capa de acceso a datos con soporte para PostgreSQL/TimescaleDB y fallback local en CSV."""

from __future__ import annotations

import logging
import unicodedata
from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

import numpy as np
import pandas as pd

from config import AppConfig, DatabaseConfig

logger = logging.getLogger(__name__)

# Mapeo centralizado de ventanas de tiempo soportadas
WINDOW_SPECS: dict[str, dict[str, object]] = {
    "12S": {
        "label": "1 Hora",
        "duration": timedelta(hours=1),
        "pg_bucket": "12 seconds",
        "pd_rule": "12s",
        "box_pg_bucket": "1 second",
        "box_pd_rule": "1s",
        "box_step": timedelta(minutes=5),
        "box_count": 12,
        "ohlc_title": "1 hora",
        "box_title": "5 min",
        "freq_title": "12 seg",
    },
    "288S": {
        "label": "1 Día",
        "duration": timedelta(days=1),
        "pg_bucket": "288 seconds",
        "pd_rule": "288s",
        "box_pg_bucket": "24 seconds",
        "box_pd_rule": "24s",
        "box_step": timedelta(hours=2),
        "box_count": 12,
        "ohlc_title": "1 día",
        "box_title": "2 horas",
        "freq_title": "4 min y 48 seg",
    },
    "2016S": {
        "label": "7 Días",
        "duration": timedelta(days=7),
        "pg_bucket": "2016 seconds",
        "pd_rule": "2016s",
        "box_pg_bucket": "144 seconds",
        "box_pd_rule": "144s",
        "box_step": timedelta(hours=12),
        "box_count": 14,
        "ohlc_title": "7 días",
        "box_title": "12 horas",
        "freq_title": "33 min y 36 seg",
    },
    "4032S": {
        "label": "14 Días",
        "duration": timedelta(days=14),
        "pg_bucket": "4032 seconds",
        "pd_rule": "4032s",
        "box_pg_bucket": "288 seconds",
        "box_pd_rule": "288s",
        "box_step": timedelta(days=1),
        "box_count": 14,
        "ohlc_title": "14 días",
        "box_title": "24 horas",
        "freq_title": "1 hr, 7 min y 12 seg",
    },
}

DEFAULT_FREQ = "12S"
OHLC_COLUMNS = ["fecha", "open", "close", "avg", "min", "max"]


def normalize_key(text: str) -> str:
    """Normaliza un texto quitando tildes y pasándolo a slug en minúsculas."""
    without_accents = "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )
    return without_accents.lower().replace(" ", "-")


def get_window_spec(freq: str) -> dict[str, object]:
    """Retorna la especificación validada para una frecuencia dada."""
    return WINDOW_SPECS.get(freq, WINDOW_SPECS[DEFAULT_FREQ])


class DataProvider(ABC):
    """Interfaz común para obtener datos de sensores desde BD o CSV local."""

    mode_name: str = "base"

    @abstractmethod
    def get_sensor_types(self) -> dict[str, str]:
        """Retorna {label_visible: valor_tipo_sensor}."""

    @abstractmethod
    def get_sensors(self, sensor_type: str) -> dict[str, str]:
        """Retorna {nombre_visible: sensor_id}."""

    @abstractmethod
    def get_sensor_display_name(self, sensor_id: str) -> str:
        """Traduce un sensor_id a su nombre legible."""

    @abstractmethod
    def get_date_bounds(self, sensor_type: str, axis: str = "x") -> tuple[datetime, datetime]:
        """Retorna (fecha_inicial, fecha_final) disponibles para un tipo de sensor."""

    @abstractmethod
    def get_available_hours(self, sensor_id: str, date: datetime) -> tuple[list[int], int, int]:
        """Retorna (horas_disponibles, hora_min, hora_max) para un día específico."""

    @abstractmethod
    def get_ohlc_data(
        self,
        start_date: datetime,
        freq: str,
        sensor_id: str,
        axis: str = "x",
    ) -> pd.DataFrame:
        """Retorna un DataFrame con columnas ['fecha', 'open', 'close', 'avg', 'min', 'max']."""

    @abstractmethod
    def get_boxplot_buckets(
        self,
        start_date: datetime,
        freq: str,
        sensor_id: str,
        axis: str = "x",
    ) -> list[tuple[str, pd.Series]]:
        """Retorna una lista de (etiqueta_fecha, serie_valores) para las cajas del boxplot."""

    def get_weather_series(
        self,
        start_date: datetime,
        freq: str,
        metric: str,
    ) -> pd.DataFrame:
        """Retorna datos OHLC para una métrica meteorológica (temperatura, humedad, vel_viento, dir_viento)."""
        return self.get_ohlc_data(start_date=start_date, freq=freq, sensor_id=metric, axis=metric)


class PostgresDataProvider(DataProvider):
    """Proveedor PostgreSQL / TimescaleDB (ThingsBoard) con pool y queries parametrizadas."""

    mode_name = "postgres"

    def __init__(self, db_config: DatabaseConfig) -> None:
        import psycopg2.pool

        self._config = db_config
        self._pool = psycopg2.pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=10,
            user=db_config.user,
            password=db_config.password,
            host=db_config.host,
            port=db_config.port,
            database=db_config.name,
            connect_timeout=5,
        )
        self._name_cache: dict[str, str] = {}

    @contextmanager
    def _connection(self) -> Iterator[object]:
        conn = self._pool.getconn()
        try:
            yield conn
        finally:
            self._pool.putconn(conn)

    def _query_df(self, query: str, params: tuple | list | None = None) -> pd.DataFrame:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                columns = [desc[0] for desc in cur.description] if cur.description else []
        return pd.DataFrame(rows, columns=columns)

    def get_sensor_types(self) -> dict[str, str]:
        df = self._query_df("SELECT DISTINCT type AS tipo_sensor FROM public.device ORDER BY type ASC;")
        if df.empty:
            return {"acelerometro": "acelerometro"}
        return {normalize_key(str(t)): str(t) for t in df["tipo_sensor"].tolist() if t}

    def get_sensors(self, sensor_type: str) -> dict[str, str]:
        if sensor_type == "acelerometro":
            query = (
                "SELECT DISTINCT name AS nombre_sensor, id "
                "FROM public.device "
                "WHERE type = %s AND name LIKE %s "
                "ORDER BY name ASC;"
            )
            df = self._query_df(query, (sensor_type, "%AC%"))
        else:
            query = (
                "SELECT DISTINCT name AS nombre_sensor, id "
                "FROM public.device "
                "WHERE type = %s "
                "ORDER BY name ASC;"
            )
            df = self._query_df(query, (sensor_type,))

        sensors: dict[str, str] = {}
        for _, row in df.iterrows():
            name = str(row["nombre_sensor"])
            sensor_id = str(row["id"])
            sensors[name] = sensor_id
            self._name_cache[sensor_id] = name
        return sensors

    def get_sensor_display_name(self, sensor_id: str) -> str:
        if sensor_id in self._name_cache:
            return self._name_cache[sensor_id]
        df = self._query_df("SELECT name FROM public.device WHERE id = %s LIMIT 1;", (str(sensor_id),))
        name = str(df["name"].iloc[0]) if not df.empty else str(sensor_id)
        self._name_cache[str(sensor_id)] = name
        return name

    def get_date_bounds(self, sensor_type: str, axis: str = "x") -> tuple[datetime, datetime]:
        query = (
            "SELECT "
            "  MIN(to_timestamp(t.ts / 1000.0) AT TIME ZONE %s) AS min_ts, "
            "  MAX(to_timestamp(t.ts / 1000.0) AT TIME ZONE %s) AS max_ts "
            "FROM public.ts_kv AS t "
            "JOIN public.device AS d ON d.id = t.entity_id "
            "JOIN public.ts_kv_dictionary AS dic ON t.key = dic.key_id "
            "WHERE t.dbl_v IS NOT NULL AND dic.key = %s AND d.type = %s;"
        )
        df = self._query_df(query, (self._config.timezone, self._config.timezone, axis, sensor_type))
        if df.empty or pd.isna(df["min_ts"].iloc[0]) or pd.isna(df["max_ts"].iloc[0]):
            now = datetime.now().replace(minute=0, second=0, microsecond=0)
            return now - timedelta(hours=1), now
        return pd.Timestamp(df["min_ts"].iloc[0]).to_pydatetime(), pd.Timestamp(df["max_ts"].iloc[0]).to_pydatetime()

    def get_available_hours(self, sensor_id: str, date: datetime) -> tuple[list[int], int, int]:
        start_ms = int(date.timestamp() * 1000)
        end_ms = int((date + timedelta(days=1)).timestamp() * 1000)
        query = (
            "SELECT DISTINCT EXTRACT(HOUR FROM (to_timestamp(t.ts / 1000.0) AT TIME ZONE %s))::int AS horas "
            "FROM public.ts_kv AS t "
            "JOIN public.ts_kv_dictionary AS dic ON t.key = dic.key_id "
            "WHERE t.entity_id = %s AND dic.key = %s AND t.ts BETWEEN %s AND %s "
            "ORDER BY horas;"
        )
        df = self._query_df(query, (self._config.timezone, str(sensor_id), "x", start_ms, end_ms))
        hours = sorted(int(h) for h in df["horas"].tolist()) if not df.empty else []
        if not hours:
            return [], 0, 0
        return hours, hours[0], hours[-1]

    def get_ohlc_data(
        self,
        start_date: datetime,
        freq: str,
        sensor_id: str,
        axis: str = "x",
    ) -> pd.DataFrame:
        spec = get_window_spec(freq)
        end_date = start_date + spec["duration"]  # type: ignore[operator]
        start_ms = int(start_date.timestamp() * 1000)
        end_ms = int(end_date.timestamp() * 1000)

        query = (
            "SELECT "
            "  time_bucket(%s::interval, to_timestamp(t.ts / 1000.0) AT TIME ZONE %s) AS fecha, "
            "  first(t.dbl_v, t.ts) AS open, "
            "  last(t.dbl_v, t.ts) AS close, "
            "  avg(t.dbl_v) AS avg, "
            "  min(t.dbl_v) AS min, "
            "  max(t.dbl_v) AS max "
            "FROM public.ts_kv AS t "
            "JOIN public.device AS d ON d.id = t.entity_id "
            "JOIN public.ts_kv_dictionary AS dic ON t.key = dic.key_id "
            "WHERE t.dbl_v IS NOT NULL "
            "  AND dic.key = %s "
            "  AND d.id = %s "
            "  AND t.ts BETWEEN %s AND %s "
            "GROUP BY fecha "
            "ORDER BY fecha ASC "
            "LIMIT 300;"
        )
        df = self._query_df(
            query,
            (spec["pg_bucket"], self._config.timezone, axis, str(sensor_id), start_ms, end_ms),
        )
        if df.empty:
            return pd.DataFrame(columns=OHLC_COLUMNS)
        df["fecha"] = pd.to_datetime(df["fecha"])
        return df[OHLC_COLUMNS]

    def get_boxplot_buckets(
        self,
        start_date: datetime,
        freq: str,
        sensor_id: str,
        axis: str = "x",
    ) -> list[tuple[str, pd.Series]]:
        """Obtiene todas las cajas del boxplot en UNA sola consulta SQL (elimina el patrón N+1)."""
        spec = get_window_spec(freq)
        box_count: int = spec["box_count"]  # type: ignore[assignment]
        box_step: timedelta = spec["box_step"]  # type: ignore[assignment]
        total_end = start_date + (box_step * box_count)

        query = (
            "SELECT "
            "  time_bucket(%s::interval, to_timestamp(t.ts / 1000.0) AT TIME ZONE %s) AS fecha, "
            "  avg(t.dbl_v) AS valor "
            "FROM public.ts_kv AS t "
            "JOIN public.device AS d ON d.id = t.entity_id "
            "JOIN public.ts_kv_dictionary AS dic ON t.key = dic.key_id "
            "WHERE t.dbl_v IS NOT NULL "
            "  AND dic.key = %s "
            "  AND d.id = %s "
            "  AND t.ts BETWEEN %s AND %s "
            "GROUP BY fecha "
            "ORDER BY fecha ASC;"
        )
        df = self._query_df(
            query,
            (
                spec["box_pg_bucket"],
                self._config.timezone,
                axis,
                str(sensor_id),
                int(start_date.timestamp() * 1000),
                int(total_end.timestamp() * 1000),
            ),
        )
        if not df.empty:
            df["fecha"] = pd.to_datetime(df["fecha"])

        return _slice_boxplot_buckets(df, start_date, box_step, box_count)

    def get_weather_series(
        self,
        start_date: datetime,
        freq: str,
        metric: str,
    ) -> pd.DataFrame:
        """Consulta métricas meteorológicas por tipo de dispositivo y clave de telemetría."""
        spec = get_window_spec(freq)
        end_date = start_date + spec["duration"]  # type: ignore[operator]
        start_ms = int(start_date.timestamp() * 1000)
        end_ms = int(end_date.timestamp() * 1000)

        query = (
            "SELECT "
            "  time_bucket(%s::interval, to_timestamp(t.ts / 1000.0) AT TIME ZONE %s) AS fecha, "
            "  first(t.dbl_v, t.ts) AS open, "
            "  last(t.dbl_v, t.ts) AS close, "
            "  avg(t.dbl_v) AS avg, "
            "  min(t.dbl_v) AS min, "
            "  max(t.dbl_v) AS max "
            "FROM public.ts_kv AS t "
            "JOIN public.device AS d ON d.id = t.entity_id "
            "JOIN public.ts_kv_dictionary AS dic ON t.key = dic.key_id "
            "WHERE t.dbl_v IS NOT NULL "
            "  AND d.type = %s "
            "  AND dic.key = %s "
            "  AND t.ts BETWEEN %s AND %s "
            "GROUP BY fecha "
            "ORDER BY fecha ASC "
            "LIMIT 300;"
        )
        df = self._query_df(
            query,
            (spec["pg_bucket"], self._config.timezone, "weather-station", metric, start_ms, end_ms),
        )
        if df.empty:
            return pd.DataFrame(columns=OHLC_COLUMNS)
        df["fecha"] = pd.to_datetime(df["fecha"])
        return df[OHLC_COLUMNS]


class CsvDataProvider(DataProvider):
    """Proveedor local basado en los CSV reales del proyecto (modo offline/demo)."""

    mode_name = "csv"

    _ACCELEROMETER_FILES = {
        "acelerometro_1": ("Acelerómetro 1", "acelerometro_1_1.csv"),
        "acelerometro_2": ("Acelerómetro 2", "acelerometro_2_1.csv"),
    }

    _WEATHER_FILES = {
        "temperatura": ("Temperatura", "temperatura_0.csv"),
        "humedad": ("Humedad", "humedad_0.csv"),
        "vel_viento": ("Velocidad del viento", "vel_viento_0.csv"),
        "dir_viento": ("Dirección del viento", "dir_viento_0.csv"),
    }

    # Factores deterministas para ejes Y/Z cuando el CSV original contiene un solo canal
    _AXIS_TRANSFORM = {
        "x": (1.0, 0.0, 0),
        "y": (0.85, 0.015, 3),
        "z": (-0.75, -0.01, 7),
    }

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._cache: dict[str, pd.DataFrame] = {}

    def _load_csv(self, key: str, filename: str) -> pd.DataFrame:
        if key not in self._cache:
            path = self._data_dir / filename
            if not path.exists():
                logger.warning("Archivo CSV no encontrado: %s", path)
                self._cache[key] = pd.DataFrame(columns=["fecha", "lectura"])
            else:
                df = pd.read_csv(path)
                df["fecha"] = pd.to_datetime(df["fecha"])
                df["lectura"] = pd.to_numeric(df["lectura"], errors="coerce")
                df = df.dropna(subset=["fecha", "lectura"]).sort_values("fecha")
                self._cache[key] = df[["fecha", "lectura"]].reset_index(drop=True)
        return self._cache[key]

    def _get_series(self, sensor_id: str, axis: str = "x") -> pd.DataFrame:
        if sensor_id in self._ACCELEROMETER_FILES:
            _, filename = self._ACCELEROMETER_FILES[sensor_id]
            df = self._load_csv(sensor_id, filename).copy()
            scale, offset, shift = self._AXIS_TRANSFORM.get(axis, (1.0, 0.0, 0))
            if shift != 0 and not df.empty:
                df["lectura"] = np.roll(df["lectura"].to_numpy(), shift) * scale + offset
            return df

        if sensor_id in self._WEATHER_FILES:
            _, filename = self._WEATHER_FILES[sensor_id]
            return self._load_csv(sensor_id, filename).copy()

        return pd.DataFrame(columns=["fecha", "lectura"])

    def get_sensor_types(self) -> dict[str, str]:
        types: dict[str, str] = {}
        if any((self._data_dir / f).exists() for _, f in self._ACCELEROMETER_FILES.values()):
            types["acelerometro"] = "acelerometro"
        if any((self._data_dir / f).exists() for _, f in self._WEATHER_FILES.values()):
            types["weather-station"] = "weather-station"
        return types or {"acelerometro": "acelerometro"}

    def get_sensors(self, sensor_type: str) -> dict[str, str]:
        if sensor_type == "acelerometro":
            return {
                label: sensor_id
                for sensor_id, (label, filename) in self._ACCELEROMETER_FILES.items()
                if (self._data_dir / filename).exists()
            }
        if sensor_type == "weather-station":
            return {"Estación Meteorológica 1": "weather-station_1"}
        return {}

    def get_sensor_display_name(self, sensor_id: str) -> str:
        if sensor_id in self._ACCELEROMETER_FILES:
            return self._ACCELEROMETER_FILES[sensor_id][0]
        if sensor_id in self._WEATHER_FILES:
            return self._WEATHER_FILES[sensor_id][0]
        if sensor_id == "weather-station_1":
            return "Estación Meteorológica 1"
        return str(sensor_id)

    def get_date_bounds(self, sensor_type: str, axis: str = "x") -> tuple[datetime, datetime]:
        ref_key = "acelerometro_1" if sensor_type == "acelerometro" else "temperatura"
        df = self._get_series(ref_key, axis="x")
        if df.empty:
            now = datetime.now().replace(minute=0, second=0, microsecond=0)
            return now - timedelta(hours=1), now
        return df["fecha"].min().to_pydatetime(), df["fecha"].max().to_pydatetime()

    def get_available_hours(self, sensor_id: str, date: datetime) -> tuple[list[int], int, int]:
        ref_key = "temperatura" if sensor_id == "weather-station_1" else sensor_id
        df = self._get_series(ref_key, axis="x")
        if df.empty:
            return [], 0, 0
        day_df = df[(df["fecha"] >= date) & (df["fecha"] < date + timedelta(days=1))]
        hours = sorted(day_df["fecha"].dt.hour.unique().tolist())
        if not hours:
            return [], 0, 0
        return hours, hours[0], hours[-1]

    def get_ohlc_data(
        self,
        start_date: datetime,
        freq: str,
        sensor_id: str,
        axis: str = "x",
    ) -> pd.DataFrame:
        spec = get_window_spec(freq)
        end_date = start_date + spec["duration"]  # type: ignore[operator]
        df = self._get_series(sensor_id, axis=axis)
        if df.empty:
            return pd.DataFrame(columns=OHLC_COLUMNS)

        window = df[(df["fecha"] >= start_date) & (df["fecha"] <= end_date)]
        if window.empty:
            return pd.DataFrame(columns=OHLC_COLUMNS)

        grouped = (
            window.set_index("fecha")["lectura"]
            .resample(str(spec["pd_rule"]))
            .agg(["first", "last", "mean", "min", "max"])
            .dropna()
            .head(300)
            .reset_index()
        )
        grouped.columns = OHLC_COLUMNS
        return grouped

    def get_boxplot_buckets(
        self,
        start_date: datetime,
        freq: str,
        sensor_id: str,
        axis: str = "x",
    ) -> list[tuple[str, pd.Series]]:
        spec = get_window_spec(freq)
        box_count: int = spec["box_count"]  # type: ignore[assignment]
        box_step: timedelta = spec["box_step"]  # type: ignore[assignment]
        total_end = start_date + (box_step * box_count)

        df = self._get_series(sensor_id, axis=axis)
        if df.empty:
            return _slice_boxplot_buckets(pd.DataFrame(columns=["fecha", "valor"]), start_date, box_step, box_count)

        window = df[(df["fecha"] >= start_date) & (df["fecha"] <= total_end)]
        if window.empty:
            return _slice_boxplot_buckets(pd.DataFrame(columns=["fecha", "valor"]), start_date, box_step, box_count)

        resampled = (
            window.set_index("fecha")["lectura"]
            .resample(str(spec["box_pd_rule"]))
            .mean()
            .dropna()
            .reset_index()
            .rename(columns={"lectura": "valor"})
        )
        return _slice_boxplot_buckets(resampled, start_date, box_step, box_count)


def _slice_boxplot_buckets(
    df: pd.DataFrame,
    start_date: datetime,
    box_step: timedelta,
    box_count: int,
) -> list[tuple[str, pd.Series]]:
    """Divide una serie temporal ya agregada en las N sub-ventanas del boxplot."""
    buckets: list[tuple[str, pd.Series]] = []
    for i in range(box_count):
        win_start = start_date + (box_step * i)
        win_end = win_start + box_step
        if not df.empty:
            chunk = df[(df["fecha"] >= win_start) & (df["fecha"] < win_end)]
        else:
            chunk = pd.DataFrame(columns=["fecha", "valor"])

        if not chunk.empty:
            label = chunk["fecha"].iloc[-1].strftime("%Y-%m-%d %H:%M:%S")
            values = chunk["valor"].reset_index(drop=True)
        else:
            label = win_end.strftime("%Y-%m-%d %H:%M:%S")
            values = pd.Series([0.0])

        buckets.append((label, values))
    return buckets


def create_data_provider(config: AppConfig) -> DataProvider:
    """Instancia el proveedor de datos según configuración, con fallback seguro a CSV."""
    if config.data_source == "csv":
        logger.info("Usando proveedor de datos local (CSV) en %s", config.data_dir)
        return CsvDataProvider(config.data_dir)

    if config.data_source == "postgres":
        logger.info("Conectando a PostgreSQL/TimescaleDB en %s:%s", config.db.host, config.db.port)
        return PostgresDataProvider(config.db)

    # Modo "auto": intenta PostgreSQL si está configurado, si no usa CSV local
    if config.db.is_configured:
        try:
            provider = PostgresDataProvider(config.db)
            logger.info("Conectado a PostgreSQL/TimescaleDB en %s:%s", config.db.host, config.db.port)
            return provider
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "No se pudo conectar a PostgreSQL (%s). Usando modo local con CSV.",
                exc,
            )

    logger.info("Usando proveedor de datos local (CSV) en %s", config.data_dir)
    return CsvDataProvider(config.data_dir)
