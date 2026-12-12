"""Native editable chart builders for PowerPoint."""
from __future__ import annotations

from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches


def add_chart(
    slide,
    labels: list[str],
    values: list[float],
    chart_type: str,
    *,
    x: float,
    y: float,
    w: float,
    h: float,
):
    chart_data = ChartData()
    chart_data.categories = labels
    chart_data.add_series("Qiymat", values)
    kind = (
        XL_CHART_TYPE.PIE
        if chart_type == "pie"
        else XL_CHART_TYPE.COLUMN_CLUSTERED
    )
    return slide.shapes.add_chart(
        kind,
        Inches(x),
        Inches(y),
        Inches(w),
        Inches(h),
        chart_data,
    )
