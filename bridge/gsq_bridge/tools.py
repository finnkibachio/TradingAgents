"""
gs-quant analytics that need no Marquee session: the library's time-series functions, run on a series the
caller supplies (TradingAgents passes a price_history result's dates and closes).
"""

import inspect
import math
from typing import Annotated, Any, Callable, Literal, Optional

import pandas as pd
from fastmcp.exceptions import ToolError

from gs_quant.mcp.tools import mcp_tool
from gs_quant.timeseries import econometrics, statistics, technicals

# name -> (function, whether it takes a second series)
_FUNCTIONS: dict[str, tuple[Callable[..., Any], bool]] = {
    # econometrics
    "returns": (econometrics.returns, False),
    "prices": (econometrics.prices, False),
    "index": (econometrics.index, False),
    "change": (econometrics.change, False),
    "annualize": (econometrics.annualize, False),
    "volatility": (econometrics.volatility, False),
    "max_drawdown": (econometrics.max_drawdown, False),
    "correlation": (econometrics.correlation, True),
    "beta": (econometrics.beta, True),
    # technicals
    "moving_average": (technicals.moving_average, False),
    "smoothed_moving_average": (technicals.smoothed_moving_average, False),
    "exponential_moving_average": (technicals.exponential_moving_average, False),
    "bollinger_bands": (technicals.bollinger_bands, False),
    "relative_strength_index": (technicals.relative_strength_index, False),
    "macd": (technicals.macd, False),
    "exponential_volatility": (technicals.exponential_volatility, False),
    # statistics
    "min": (statistics.min_, False),
    "max": (statistics.max_, False),
    "range": (statistics.range_, False),
    "mean": (statistics.mean, False),
    "median": (statistics.median, False),
    "std": (statistics.std, False),
    "var": (statistics.var, False),
    "cov": (statistics.cov, True),
    "zscores": (statistics.zscores, False),
    "winsorize": (statistics.winsorize, False),
    "percentiles": (statistics.percentiles, False),
}

FunctionName = Literal[
    "returns", "prices", "index", "change", "annualize", "volatility", "max_drawdown", "correlation", "beta",
    "moving_average", "smoothed_moving_average", "exponential_moving_average", "bollinger_bands",
    "relative_strength_index", "macd", "exponential_volatility",
    "min", "max", "range", "mean", "median", "std", "var", "cov", "zscores", "winsorize", "percentiles",
]  # fmt: skip


def _series(dates: list[str], values: list[Optional[float]], what: str) -> pd.Series:
    if len(dates) != len(values):
        raise ToolError(f"{what}: {len(dates)} dates but {len(values)} values; give one value per date")
    if not dates:
        raise ToolError(f"{what}: no observations given")
    try:
        index = pd.DatetimeIndex(pd.to_datetime([d[:10] for d in dates], format="%Y-%m-%d"))
    except (ValueError, TypeError) as e:
        raise ToolError(f"{what}: dates must be YYYY-MM-DD ({e})")
    series = pd.Series(values, index=index, dtype=float).dropna()
    series = series[~series.index.duplicated(keep="last")].sort_index()
    if series.empty:
        raise ToolError(f"{what}: every value is missing")
    return series


def _number(value: Any) -> Optional[float]:
    value = float(value)
    return value if math.isfinite(value) else None


def _summary(function: Callable[..., Any]) -> str:
    doc = inspect.getdoc(function) or ""
    return " ".join(doc.split("\n\n")[0].split())


def _parameters(function: Callable[..., Any], second: bool) -> list[str]:
    names = list(inspect.signature(function).parameters)
    return names[(2 if second else 1) :]


@mcp_tool(tags={"analytics"})
def list_timeseries_functions() -> dict:
    """
    The gs-quant time-series functions the timeseries tool runs, each with what it computes and the
    extra parameters it accepts in `params`. No Marquee credentials are needed for any of them.
    """
    return {
        "functions": [
            f"{name}: {_summary(function)}"
            + (" Takes a second series (benchmark_dates, benchmark_values)." if second else "")
            + (f" params: {', '.join(_parameters(function, second))}." if _parameters(function, second) else "")
            for name, (function, second) in _FUNCTIONS.items()
        ]
    }


@mcp_tool(tags={"analytics"})
def timeseries(
    function: Annotated[FunctionName, "The gs-quant time-series function to run"],
    dates: Annotated[list[str], "The series' dates as YYYY-MM-DD, such as a price_history result's dates"],
    values: Annotated[list[Optional[float]], "The series' values, one per date, such as closes"],
    benchmark_dates: Annotated[
        Optional[list[str]], "Dates of the second series, for correlation, beta and cov"
    ] = None,
    benchmark_values: Annotated[Optional[list[Optional[float]]], "Values of the second series"] = None,
    params: Annotated[
        Optional[dict[str, Any]],
        "The function's other parameters by name, e.g. {\"w\": 22} for a 22-observation rolling window "
        "(or \"1m\", \"3m\"), {\"k\": 2} for bollinger_bands, {\"obs\": 5} for returns. "
        "See list_timeseries_functions.",
    ] = None,
) -> dict:
    """
    Run a gs-quant time-series function (volatility, max_drawdown, beta, correlation, bollinger_bands,
    relative_strength_index, zscores, ...) on a series of dated values. Needs no Marquee credentials.
    Answers with dates and values (bollinger_bands: lower and upper), and `latest`, the last value.
    volatility is annualized and in percent; a rolling window is set with params {"w": N}.
    """
    function_, second = _FUNCTIONS[function]
    x = _series(dates, values, "the series")
    args: list[pd.Series] = [x]
    if second:
        if benchmark_dates is None or benchmark_values is None:
            raise ToolError(f"{function} relates two series: give benchmark_dates and benchmark_values too")
        args.append(_series(benchmark_dates, benchmark_values, "the benchmark series"))
    params = dict(params or {})
    allowed = _parameters(function_, second)
    unknown = [name for name in params if name not in allowed]
    if unknown:
        raise ToolError(f"{function} does not take {', '.join(unknown)}; it takes {', '.join(allowed) or 'no params'}")
    try:
        result = function_(*args, **params)
    except ToolError:
        raise
    except Exception as e:  # a bad window, too few observations, ...
        raise ToolError(f"{function} failed: {type(e).__name__}: {e}")

    out: dict[str, Any] = {"function": function, "computes": _summary(function_), "observations": len(x)}
    if params:
        out["params"] = params
    if isinstance(result, pd.DataFrame):
        result = result.dropna(how="all")
        if function == "bollinger_bands":
            result.columns = ["lower", "upper"]
        out["dates"] = [d.strftime("%Y-%m-%d") for d in result.index]
        for column in result.columns:
            out[str(column)] = [_number(v) for v in result[column]]
            out[f"latest_{column}"] = out[str(column)][-1] if len(result) else None
    elif isinstance(result, pd.Series):
        result = result.dropna()
        out["dates"] = [d.strftime("%Y-%m-%d") for d in result.index]
        out["values"] = [_number(v) for v in result]
        out["latest"] = out["values"][-1] if len(result) else None
    else:
        out["value"] = _number(result)
    return out
