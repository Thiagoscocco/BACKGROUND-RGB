from matplotlib.figure import Figure

from backgroundrgb.config import APP_NAME, AUTHOR_CREDIT


COLORS = {
    "Planta": "#2f9e44",
    "Palhada": "#c9a227",
    "Solo": "#8a5a44",
    "Descarte": "#808080",
}
BRAND = f"{APP_NAME}  •  {AUTHOR_CREDIT}"
TEMPORAL_CLASSES = ("Planta", "Palhada", "Solo")


def field_label(name):
    label = name.replace("_", " ").strip().title()
    if label.startswith("Talhao "):
        return "Talhão " + label[len("Talhao "):]
    return label


def composition_chart(summary, label_key="Talhão", entity="talhão", subtitle=""):
    figure = Figure(figsize=(10, 5), dpi=100, facecolor="white")
    axis = figure.subplots()
    labels = [field_label(row[label_key]) for row in summary]
    base = [0.0] * len(summary)
    for category, color in COLORS.items():
        values = [row[f"{category} média (%)"] for row in summary]
        axis.bar(labels, values, bottom=base, label=category, color=color)
        base = [old + value for old, value in zip(base, values)]
    axis.set(
        xlabel=entity.capitalize(), ylabel="Percentual médio (%)",
        title=f"Composição média da cobertura por {entity}" + (f"\n{subtitle}" if subtitle else ""),
        ylim=(0, max(105, max(base) + 5))
    )
    handles, categories = axis.get_legend_handles_labels()
    figure.legend(handles, categories, ncol=4, loc="lower center", bbox_to_anchor=(0.5, 0.06), frameon=False)
    axis.spines[["top", "right"]].set_visible(False)
    axis.tick_params(axis="x", rotation=25)
    axis.grid(axis="y", alpha=0.15)
    axis.set_axisbelow(True)
    figure.tight_layout(rect=(0, 0.16, 1, 1))
    figure.text(0.99, 0.01, BRAND, ha="right", va="bottom", fontsize=8, color="#666666")
    return figure


def parcel_pages(summary, label_key="Talhão", entity="talhão", subtitle="",
                 footnote="Média das imagens de cada talhão (%)"):
    figures = []
    categories = ("Planta", "Palhada", "Solo")
    for page_number, start in enumerate(range(0, len(summary), 8), start=1):
        page = summary[start:start + 8]
        figure = Figure(figsize=(8.27, 11.69), dpi=100, facecolor="white")
        axes = figure.subplots(4, 2).ravel()
        for axis, row in zip(axes, page):
            values = [row[f"{category} média (%)"] for category in categories]
            axis.barh(categories, values, color=[COLORS[category] for category in categories], height=0.65)
            axis.invert_yaxis()
            axis.set_xlim(0, 100)
            axis.set_xticks((0, 25, 50, 75, 100))
            axis.set_title(field_label(row[label_key]), loc="left", fontsize=10, weight="bold")
            axis.tick_params(axis="both", labelsize=8)
            axis.grid(axis="x", alpha=0.2)
            axis.set_axisbelow(True)
            axis.spines[["top", "right"]].set_visible(False)
            for index, value in enumerate(values):
                if value <= 88:
                    axis.text(value + 1.5, index, f"{value:.1f}%", va="center", fontsize=8)
                else:
                    axis.text(value - 1.5, index, f"{value:.1f}%", va="center", ha="right", color="white", fontsize=8)
        for axis in axes[len(page):]:
            axis.axis("off")
        title = f"Planta, palhada e solo por {entity}"
        if subtitle:
            title += f"  •  {subtitle}"
        if len(summary) > 8:
            title += f"  •  página {page_number}"
        figure.suptitle(title, fontsize=15, weight="bold", y=0.975)
        figure.text(0.5, 0.035, footnote, ha="center", fontsize=9)
        figure.text(0.97, 0.015, BRAND, ha="right", va="bottom", fontsize=8, color="#666666")
        figure.subplots_adjust(left=0.16, right=0.97, top=0.93, bottom=0.08, hspace=0.62, wspace=0.48)
        figures.append(figure)
    return figures


def temporal_chart(series, title, subtitle="", note=""):
    from datetime import date, timedelta

    import matplotlib

    palette = matplotlib.colormaps["tab10"].colors
    figure = Figure(figsize=(10, 10), dpi=100, facecolor="white")
    axes = figure.subplots(3, 1, sharex=True)
    tick_codes = {}
    skipped = []
    for index, (entity, points) in enumerate(series.items()):
        dated = [p for p in points if p["data"]]
        skipped.extend(p["leitura"] for p in points if not p["data"])
        if not dated:
            continue
        xs = [date.fromisoformat(p["data"]) for p in dated]
        for x, point in zip(xs, dated):
            tick_codes.setdefault(x, set()).add(point["leitura"])
        color = palette[index % len(palette)]
        for axis, category in zip(axes, TEMPORAL_CLASSES):
            ys = [p[category] for p in dated]
            sds = [p[f"{category} DP"] for p in dated]
            axis.plot(xs, ys, marker="o", markersize=5, linewidth=1.8, color=color, label=field_label(entity))
            if any(sds):
                axis.fill_between(
                    xs, [y - s for y, s in zip(ys, sds)], [y + s for y, s in zip(ys, sds)],
                    color=color, alpha=0.12, linewidth=0
                )
    for axis, category in zip(axes, TEMPORAL_CLASSES):
        axis.set_title(category, loc="left", fontsize=11, weight="bold", color=COLORS[category])
        axis.set_ylabel("Cobertura (%)")
        axis.set_ylim(0, 100)
        axis.grid(alpha=0.2)
        axis.set_axisbelow(True)
        axis.spines[["top", "right"]].set_visible(False)
    if tick_codes:
        ticks = sorted(tick_codes)
        axes[-1].set_xticks(ticks)
        axes[-1].set_xticklabels(
            [f"{'/'.join(sorted(tick_codes[t]))}\n{t.strftime('%d/%m/%y')}" for t in ticks], fontsize=8
        )
        if len(ticks) == 1:
            axes[-1].set_xlim(ticks[0] - timedelta(days=3), ticks[0] + timedelta(days=3))
        else:
            margin = max((ticks[-1] - ticks[0]).days * 0.04, 1)
            axes[-1].set_xlim(ticks[0] - timedelta(days=margin), ticks[-1] + timedelta(days=margin))
    axes[-1].set_xlabel("Leitura e data da coleta")
    handles, labels = axes[0].get_legend_handles_labels()
    legend_rows = max(1, -(-len(labels) // 4))
    bottom = 0.08 + 0.03 * legend_rows
    if handles:
        figure.legend(handles, labels, ncol=min(len(labels), 4), loc="lower center",
                      bbox_to_anchor=(0.5, 0.025), frameon=False, fontsize=9)
    figure.suptitle(title, fontsize=15, weight="bold", y=0.985)
    notes = [text for text in (subtitle, note) if text]
    if skipped:
        notes.append("Sem data (fora do gráfico): " + ", ".join(sorted(set(skipped))))
    if notes:
        figure.text(0.5, 0.945, "  •  ".join(notes), ha="center", fontsize=9, color="#444444")
    figure.text(0.99, 0.005, BRAND, ha="right", va="bottom", fontsize=8, color="#666666")
    figure.subplots_adjust(left=0.09, right=0.97, top=0.91, bottom=bottom + 0.05, hspace=0.32)
    return figure
