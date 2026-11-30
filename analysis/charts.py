from matplotlib.figure import Figure


COLORS = {
    "Planta": "#2f9e44",
    "Palhada": "#c9a227",
    "Solo": "#8a5a44",
    "Descarte": "#808080",
}
BRAND = "BackgroundRGB  •  DEV Thiagoscocco 2026"


def field_label(name):
    label = name.replace("_", " ").strip().title()
    if label.startswith("Talhao "):
        return "Talhão " + label[len("Talhao "):]
    return label


def composition_chart(summary):
    figure = Figure(figsize=(10, 5), dpi=100, facecolor="white")
    axis = figure.subplots()
    labels = [field_label(row["Talhão"]) for row in summary]
    base = [0.0] * len(summary)
    for category, color in COLORS.items():
        values = [row[f"{category} média (%)"] for row in summary]
        axis.bar(labels, values, bottom=base, label=category, color=color)
        base = [old + value for old, value in zip(base, values)]
    axis.set(
        xlabel="Talhão", ylabel="Percentual médio (%)",
        title="Composição média da cobertura por talhão",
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


def parcel_pages(summary):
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
            axis.set_title(field_label(row["Talhão"]), loc="left", fontsize=10, weight="bold")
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
        title = "Planta, palhada e solo por talhão"
        if len(summary) > 8:
            title += f"  •  página {page_number}"
        figure.suptitle(title, fontsize=15, weight="bold", y=0.975)
        figure.text(0.5, 0.035, "Média das imagens de cada talhão (%)", ha="center", fontsize=9)
        figure.text(0.97, 0.015, BRAND, ha="right", va="bottom", fontsize=8, color="#666666")
        figure.subplots_adjust(left=0.16, right=0.97, top=0.93, bottom=0.08, hspace=0.62, wspace=0.48)
        figures.append(figure)
    return figures
