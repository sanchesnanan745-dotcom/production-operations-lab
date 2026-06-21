from pathlib import Path
from typing import Any

import numpy as np

from src.db import get_connection
from src.services.state_service import complete_module, get_module_state
from src.utils.json_utils import dumps_json, loads_json


PredictionResult = dict[str, Any]


METHOD_LABELS = {
    "simple_moving_average": "简单移动平均",
    "weighted_moving_average": "加权移动平均",
    "simple_exponential_smoothing": "一次指数平滑",
    "linear_trend": "线性趋势",
}


def simple_moving_average(values: list[float], window: int) -> PredictionResult:
    _validate_values(values)
    if window < 2 or window > 5:
        raise ValueError("移动平均窗口必须在2到5之间")
    if len(values) < window:
        raise ValueError("历史数据期数不能小于移动平均窗口")

    predictions: list[float | None] = []
    for index in range(len(values)):
        if index < window:
            predictions.append(None)
        else:
            predictions.append(float(np.mean(values[index - window : index])))
    next_forecast = float(np.mean(values[-window:]))
    return _build_prediction_result(values, predictions, next_forecast)


def weighted_moving_average(values: list[float], weights: list[float]) -> PredictionResult:
    _validate_values(values)
    if len(weights) < 2 or len(weights) > 5:
        raise ValueError("加权移动平均权重数量必须在2到5之间")
    if len(values) < len(weights):
        raise ValueError("历史数据期数不能小于权重数量")
    if abs(sum(weights) - 1) > 1e-6:
        raise ValueError("权重之和必须等于1")

    predictions: list[float | None] = []
    window = len(weights)
    for index in range(len(values)):
        if index < window:
            predictions.append(None)
        else:
            predicted = sum(values[index - 1 - offset] * weights[offset] for offset in range(window))
            predictions.append(float(predicted))
    next_forecast = float(
        sum(values[-1 - offset] * weights[offset] for offset in range(window))
    )
    return _build_prediction_result(values, predictions, next_forecast)


def simple_exponential_smoothing(values: list[float], alpha: float) -> PredictionResult:
    _validate_values(values)
    if alpha <= 0 or alpha >= 1:
        raise ValueError("指数平滑系数alpha必须满足0<alpha<1")

    predictions: list[float | None] = [float(values[0])]
    for index in range(1, len(values)):
        previous_prediction = predictions[index - 1]
        assert previous_prediction is not None
        predictions.append(
            float(alpha * values[index - 1] + (1 - alpha) * previous_prediction)
        )
    last_prediction = predictions[-1]
    assert last_prediction is not None
    next_forecast = float(alpha * values[-1] + (1 - alpha) * last_prediction)
    return _build_prediction_result(values, predictions, next_forecast)


def linear_trend_forecast(values: list[float]) -> PredictionResult:
    _validate_values(values)
    if len(values) < 2:
        raise ValueError("线性趋势预测至少需要2期历史数据")

    x = np.arange(1, len(values) + 1, dtype=float)
    y = np.array(values, dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    predictions = [float(intercept + slope * period) for period in x]
    next_forecast = float(intercept + slope * (len(values) + 1))
    return _build_prediction_result(values, predictions, next_forecast)


def calculate_error_metrics(
    actual_values: list[float | None], predicted_values: list[float | None]
) -> dict[str, float]:
    if len(actual_values) != len(predicted_values):
        raise ValueError("实际值和预测值长度必须一致")

    errors = []
    absolute_errors = []
    squared_errors = []
    percentage_errors = []
    for actual, predicted in zip(actual_values, predicted_values):
        if actual is None or predicted is None:
            continue
        error = float(actual) - float(predicted)
        errors.append(error)
        absolute_errors.append(abs(error))
        squared_errors.append(error * error)
        if float(actual) != 0:
            percentage_errors.append(abs(error / float(actual)) * 100)

    return {
        "mad": float(np.mean(absolute_errors)) if absolute_errors else 0.0,
        "mse": float(np.mean(squared_errors)) if squared_errors else 0.0,
        "mape": float(np.mean(percentage_errors)) if percentage_errors else 0.0,
    }


def _build_prediction_result(
    values: list[float], predictions: list[float | None], next_forecast: float
) -> PredictionResult:
    metrics = calculate_error_metrics(values, predictions)
    details = []
    for index, (actual, predicted) in enumerate(zip(values, predictions), start=1):
        if predicted is None:
            error = None
            absolute_error = None
            squared_error = None
            percentage_error = None
        else:
            error = float(actual) - float(predicted)
            absolute_error = abs(error)
            squared_error = error * error
            percentage_error = (
                abs(error / float(actual)) * 100 if float(actual) != 0 else None
            )
        details.append(
            {
                "period_index": index,
                "actual_value": float(actual),
                "predicted_value": predicted,
                "error": error,
                "absolute_error": absolute_error,
                "squared_error": squared_error,
                "percentage_error": percentage_error,
            }
        )
    return {
        "details": details,
        "next_forecast": float(next_forecast),
        **metrics,
    }


def _validate_values(values: list[float]) -> None:
    if not values:
        raise ValueError("历史需求不能为空")
    if any(value is None for value in values):
        raise ValueError("历史需求不能包含空值")


class ForecastService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None

    def get_demand_history(self, scenario_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT period, period_index, actual_demand
                FROM demand_history
                WHERE scenario_id = ?
                ORDER BY period_index
                """,
                (scenario_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def run_method(
        self,
        scenario_id: int,
        method: str,
        parameters: dict[str, Any],
    ) -> dict[str, Any]:
        history = self.get_demand_history(scenario_id)
        values = [float(row["actual_demand"]) for row in history]
        if method == "simple_moving_average":
            result = simple_moving_average(values, int(parameters["window"]))
        elif method == "weighted_moving_average":
            result = weighted_moving_average(
                values,
                [float(weight) for weight in parameters["weights"]],
            )
        elif method == "simple_exponential_smoothing":
            result = simple_exponential_smoothing(values, float(parameters["alpha"]))
        elif method == "linear_trend":
            result = linear_trend_forecast(values)
        else:
            raise ValueError("未知预测方法")

        current_state = get_module_state(scenario_id, "forecast", self.db_path)
        with get_connection(self.db_path) as connection:
            cursor = connection.execute(
                """
                INSERT INTO forecast_runs
                    (
                        scenario_id, method, parameters_json, forecast_value,
                        mad, mse, mape, is_selected, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    scenario_id,
                    method,
                    dumps_json(parameters),
                    result["next_forecast"],
                    result["mad"],
                    result["mse"],
                    result["mape"],
                    current_state["version"],
                ),
            )
            run_id = int(cursor.lastrowid)
            connection.executemany(
                """
                INSERT INTO forecast_details
                    (
                        forecast_run_id, period, period_index, actual_value,
                        predicted_value, error, absolute_error, squared_error,
                        percentage_error
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        run_id,
                        history[index]["period"],
                        detail["period_index"],
                        detail["actual_value"],
                        detail["predicted_value"],
                        detail["error"],
                        detail["absolute_error"],
                        detail["squared_error"],
                        detail["percentage_error"],
                    )
                    for index, detail in enumerate(result["details"])
                ],
            )
        return self.get_run(run_id)

    def list_runs(self, scenario_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM forecast_runs
                WHERE scenario_id = ?
                ORDER BY created_at DESC, id DESC
                """,
                (scenario_id,),
            ).fetchall()
        return [self._inflate_run(dict(row)) for row in rows]

    def list_distinct_methods(self, scenario_id: int) -> set[str]:
        return {str(run["method"]) for run in self.list_runs(scenario_id)}

    def has_two_methods(self, scenario_id: int) -> bool:
        return len(self.list_distinct_methods(scenario_id)) >= 2

    def get_run(self, forecast_run_id: int) -> dict[str, Any]:
        with get_connection(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM forecast_runs WHERE id = ?",
                (forecast_run_id,),
            ).fetchone()
            if row is None:
                raise ValueError("预测运行不存在")
            detail_rows = connection.execute(
                """
                SELECT *
                FROM forecast_details
                WHERE forecast_run_id = ?
                ORDER BY period_index
                """,
                (forecast_run_id,),
            ).fetchall()
        run = self._inflate_run(dict(row))
        run["details"] = [dict(detail) for detail in detail_rows]
        return run

    def get_selected_run(self, scenario_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM forecast_runs
                WHERE scenario_id = ? AND is_selected = 1
                ORDER BY id DESC
                LIMIT 1
                """,
                (scenario_id,),
            ).fetchone()
        return self._inflate_run(dict(row)) if row is not None else None

    def select_official_forecast(
        self,
        scenario_id: int,
        forecast_run_id: int,
        adopted_forecast_value: float,
        student_reason: str,
        method_limit: str,
    ) -> bool:
        run = self.get_run(forecast_run_id)
        if int(run["scenario_id"]) != scenario_id:
            raise ValueError("预测运行不属于当前实验方案")

        with get_connection(self.db_path) as connection:
            connection.execute(
                "UPDATE forecast_runs SET is_selected = 0 WHERE scenario_id = ?",
                (scenario_id,),
            )
            connection.execute(
                """
                UPDATE forecast_runs
                SET is_selected = 1,
                    adopted_forecast_value = ?,
                    student_reason = ?,
                    method_limit = ?
                WHERE id = ?
                """,
                (
                    adopted_forecast_value,
                    student_reason,
                    method_limit,
                    forecast_run_id,
                ),
            )

        snapshot = {
            "forecast_run_id": forecast_run_id,
            "method": run["method"],
            "forecast_value": round(float(run["forecast_value"]), 6),
            "adopted_forecast_value": round(float(adopted_forecast_value), 6),
        }
        return complete_module(
            scenario_id,
            "forecast",
            snapshot,
            db_path=self.db_path,
        )

    def _inflate_run(self, run: dict[str, Any]) -> dict[str, Any]:
        run["parameters"] = loads_json(run.get("parameters_json"))
        run["method_label"] = METHOD_LABELS.get(str(run["method"]), str(run["method"]))
        return run
