# Importing required functions
from pathlib import Path

import pandas as pd
from flask import Flask, render_template, request
from bokeh.embed import components
from bokeh.models import ColumnDataSource, HoverTool, NumeralTickFormatter
from bokeh.plotting import figure
from bokeh.transform import dodge

# Flask constructor
app = Flask(__name__)

DATA_PATH = Path(__file__).resolve().parent / "data" / "amazon_sales_dataset.csv"
df = pd.read_csv(DATA_PATH)
df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
df["year_month"] = df["order_date"].dt.to_period("M").astype(str)
for col in ["price", "discount_percent", "quantity_sold", "rating", "review_count", "discounted_price", "total_revenue"]:
    df[col] = pd.to_numeric(df[col], errors="coerce")
df = df.dropna(subset=["order_date", "rating", "total_revenue", "quantity_sold"])
year_month_options = sorted(df["year_month"].dropna().unique().tolist())
product_category_options = sorted(df["product_category"].dropna().unique().tolist())


def empty_plot(title):
    p = figure(height=350, sizing_mode="stretch_width", title=title)
    p.text(x=[0], y=[0], text=["No data for selected filters"], text_font_size="12pt")
    p.xgrid.grid_line_color = None
    p.ygrid.grid_line_color = None
    return p


def apply_filters(source_df, year_month, product_category):
    filtered = source_df
    if year_month:
        filtered = filtered[filtered["year_month"] == year_month]
    if product_category:
        product_category = product_category.strip()
        if product_category:
            filtered = filtered[
                filtered["product_category"].str.lower() == product_category.lower()
            ]
    return filtered


# Root endpoint
@app.route("/", methods=["GET", "POST"])
def homepage():
    selected_year_month = request.form.get("year_month", "").strip()
    selected_product_category = request.form.get("product_category", "").strip()
    filtered_df = apply_filters(df, selected_year_month, selected_product_category)
    top_10_df = filtered_df.head(10).copy()
    if "order_date" in top_10_df.columns:
        top_10_df["order_date"] = top_10_df["order_date"].dt.strftime("%Y-%m-%d")
    top_10_df = top_10_df.fillna("")
    table_columns = top_10_df.columns.tolist()
    table_rows = top_10_df.to_dict(orient="records")

    # First Chart - Combined Histogram: Avg Revenue and Avg Discounted Price
    combined_df = (
        filtered_df.groupby("product_category", as_index=False)
        .agg(
            avg_revenue=("total_revenue", "mean"),
            avg_discounted_price=("discounted_price", "mean"),
        )
        .sort_values("avg_revenue", ascending=False)
    )
    if combined_df.empty:
        p1 = empty_plot("Average Revenue and Average Discounted Price by Product Category")
    else:
        categories = combined_df["product_category"].tolist()
        source = ColumnDataSource(combined_df)
        p1 = figure(
            x_range=categories,
            height=380,
            sizing_mode="stretch_width",
            title="Average Revenue and Average Discounted Price by Product Category",
        )
        revenue_bars = p1.vbar(
            x=dodge("product_category", -0.18, range=p1.x_range),
            top="avg_revenue",
            width=0.35,
            color="#2a9d8f",
            source=source,
            legend_label="Avg Revenue",
        )
        discount_bars = p1.vbar(
            x=dodge("product_category", 0.18, range=p1.x_range),
            top="avg_discounted_price",
            width=0.35,
            color="#3a86ff",
            source=source,
            legend_label="Avg Discounted Price",
        )
        p1.add_tools(
            HoverTool(
                renderers=[revenue_bars],
                tooltips=[
                    ("Category", "@product_category"),
                    ("Avg Revenue", "@avg_revenue{0,0}"),
                ],
            ),
            HoverTool(
                renderers=[discount_bars],
                tooltips=[
                    ("Category", "@product_category"),
                    ("Avg Discounted Price", "@avg_discounted_price{0,0}"),
                ],
            ),
        )
        p1.xgrid.grid_line_color = None
        p1.y_range.start = 0
        p1.xaxis.major_label_orientation = 0.8
        p1.yaxis.axis_label = "Amount"
        p1.yaxis.formatter = NumeralTickFormatter(format="0,0")
        p1.legend.location = "top_right"

    # Second Chart - Weekly Sales Amount (Price) and Weekly Revenue (Total Revenue)
    weekly_df = (
        filtered_df.assign(
            week_start=filtered_df["order_date"].dt.to_period("W").apply(lambda p: p.start_time)
        )
        .groupby("week_start", as_index=False)[["price", "total_revenue"]]
        .sum()
        .rename(
            columns={
                "price": "weekly_sales_amount",
                "total_revenue": "weekly_revenue",
            }
        )
        .sort_values("week_start")
    )
    if weekly_df.empty:
        p2 = empty_plot("Weekly Sales Amount (Price) and Weekly Revenue")
    else:
        weekly_df["week_label"] = weekly_df["week_start"].dt.strftime("%Y-%m-%d")
        source = ColumnDataSource(weekly_df)
        p2 = figure(
            x_axis_type="datetime",
            height=350,
            sizing_mode="stretch_width",
            title="Weekly Sales Amount (Price) and Weekly Revenue",
        )
        sales_line = p2.line(
            x="week_start",
            y="weekly_sales_amount",
            source=source,
            line_width=2,
            color="#2a9d8f",
            legend_label="Weekly Sales Amount (Price)",
        )
        p2.circle(
            x="week_start",
            y="weekly_sales_amount",
            source=source,
            size=6,
            color="#2a9d8f",
        )
        revenue_line = p2.line(
            x="week_start",
            y="weekly_revenue",
            source=source,
            line_width=2,
            color="#e76f51",
            legend_label="Weekly Revenue (Total Revenue)",
        )
        p2.square(
            x="week_start",
            y="weekly_revenue",
            source=source,
            size=6,
            color="#e76f51",
        )
        p2.add_tools(
            HoverTool(
                renderers=[sales_line, revenue_line],
                tooltips=[
                    ("Week", "@week_label"),
                    ("Weekly Sales Amount", "@weekly_sales_amount{0,0}"),
                    ("Weekly Revenue", "@weekly_revenue{0,0}"),
                ],
            )
        )
        p2.legend.location = "top_left"
        p2.yaxis.axis_label = "Amount"
        p2.yaxis.formatter = NumeralTickFormatter(format="0,0")

    script1, div1 = components(p1)
    script2, div2 = components(p2)

    # Return all the charts to the HTML template
    return render_template(
        template_name_or_list="Template.html",
        script=[script1, script2],
        div=[div1, div2],
        year_month_options=year_month_options,
        product_category_options=product_category_options,
        selected_year_month=selected_year_month,
        selected_product_category=selected_product_category,
        table_columns=table_columns,
        table_rows=table_rows,
    )


# Main Driver Function
if __name__ == '__main__':
    # Run the application on the local development server
    app.run()
