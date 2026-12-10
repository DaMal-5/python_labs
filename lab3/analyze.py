"""Анализ замеров lab3: таблицы, графики и отчёт README.md (части 2-4).

Читает только сохранённые сырые данные из lab3/results/ и строит
из них все таблицы (lab3/results/tables/*.csv), графики
(lab3/figures/*.png) и отчёт lab3/README.md. Все числа в выводах
вычисляются здесь средствами pandas и NumPy.

    uv run lab3/analyze.py

Скрипт можно запускать в чистом клоне репозитория: входные файлы
с данными для него не нужны. Необязательные эксперименты (параллельная
версия, время на сервере) пропускаются, если их данных нет.
"""
import json
import math

import matplotlib

matplotlib.use("Agg")                      # рисуем в файлы, без окна
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from common import FIGURES, FIRST, LAB3, LAST, RESULTS, VERSIONS

TABLES = RESULTS / "tables"
SIZE_LABELS = {"1m": "1 млн", "10m": "10 млн", "100m": "100 млн"}
DPI = 150

sns.set_theme(style="whitegrid")
plt.rcParams["figure.dpi"] = 100


# ---------------------------------------------------------------- утилиты

def read(name: str) -> pd.DataFrame | None:
    path = RESULTS / name
    return pd.read_csv(path) if path.exists() else None


def iqr(s: pd.Series) -> float:
    return s.quantile(0.75) - s.quantile(0.25)


def save(fig, name: str) -> str:
    FIGURES.mkdir(exist_ok=True)
    fig.savefig(FIGURES / name, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    return f"figures/{name}"


def save_table(df: pd.DataFrame, name: str) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    df.to_csv(TABLES / name, index=False)


def md(df: pd.DataFrame, floatfmt: str = ".3f") -> str:
    return df.to_markdown(index=False, floatfmt=floatfmt)


def fmt(x: float, digits: int = 2) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}".replace(".", ",") + " %"


def add_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Производные столбцы одного запуска (векторные операции pandas)."""
    df = df.copy()
    df["cpu_s"] = df["user_s"] + df["sys_s"]
    df["cpu_util"] = df["cpu_s"] / df["wall_s"]
    df["sys_share"] = df["sys_s"] / df["cpu_s"]
    df["ns_per_row"] = df["wall_s"] / df["rows"] * 1e9
    df["mb_per_s"] = df["file_mb"] / df["wall_s"]
    df["bytes_per_row"] = df["max_rss_mb"] * 2**20 / df["rows"]
    return df


def summarize(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Сводная таблица по конфигурациям (раздел 3.5 методички)."""
    s = (df.groupby(keys, sort=False, dropna=False, observed=True)
           .agg(runs=("wall_s", "size"),
                median_s=("wall_s", "median"),
                min_s=("wall_s", "min"),
                iqr_s=("wall_s", iqr),
                mean_s=("wall_s", "mean"),
                std_s=("wall_s", "std"),
                rows=("rows", "first"),
                file_mb=("file_mb", "first"),
                cpu_util=("cpu_util", "mean"),
                sys_share=("sys_share", "mean"),
                rss_mb=("max_rss_mb", "max"))
           .reset_index())
    s["cv_%"] = 100 * s["std_s"] / s["mean_s"]
    s["ns_per_row"] = s["median_s"] / s["rows"] * 1e9
    s["mb_per_s"] = s["file_mb"] / s["median_s"]
    s["bytes_per_row"] = s["rss_mb"] * 2**20 / s["rows"]
    return s


# ---------------------------------------------------------------- данные

class Report:
    """Собирает разделы README по мере построения графиков."""

    def __init__(self) -> None:
        self.parts: list[str] = []

    def add(self, text: str) -> None:
        self.parts.append(text.strip("\n") + "\n")

    def figure(self, path: str, caption: str, conclusion: str) -> None:
        self.add(f"![{caption}]({path})\n\n*Рисунок: {caption}.* {conclusion}\n")

    def text(self) -> str:
        return "\n".join(self.parts)


def size_order(df: pd.DataFrame) -> list[str]:
    return [s for s in SIZE_LABELS if s in set(df["size"])]


# ================================================================= часть 2.1

def analyze_versions(rep: Report, info: pd.DataFrame) -> dict:
    raw = read("bench_versions.csv")
    if raw is None:
        rep.add("> Нет файла results/bench_versions.csv -- выполните `uv run lab3/bench.py versions`.")
        return {}
    df = add_metrics(raw)
    df["version"] = pd.Categorical(df["version"], VERSIONS, ordered=True)
    sizes = size_order(df)
    df["size"] = pd.Categorical(df["size"], sizes, ordered=True)
    df = df.sort_values(["size", "version", "run"])
    df["строк"] = pd.Categorical(df["size"].map(SIZE_LABELS), [SIZE_LABELS[x] for x in sizes], ordered=True)

    summary = summarize(df, ["version", "size"]).sort_values(["size", "version"])
    summary["строк"] = summary["size"].map(SIZE_LABELS)
    # вклад каждого изменения: ускорение к предыдущей версии и накопленное (раздел 3.5)
    summary["step_speedup"] = summary.groupby("size", observed=True)["median_s"].shift(1) / summary["median_s"]
    summary["total_speedup"] = summary["step_speedup"].fillna(1).groupby(summary["size"], observed=True).cumprod()
    summary["place"] = summary.groupby("size", observed=True)["median_s"].rank().astype(int)
    save_table(summary, "summary_versions.csv")

    rep.add("## 3. Версии решения и размер файла (пункт 2.1)")
    cols = ["version", "size", "runs", "median_s", "min_s", "iqr_s", "cv_%", "ns_per_row",
            "mb_per_s", "cpu_util", "sys_share", "rss_mb", "bytes_per_row"]
    nice = summary[cols].rename(columns={
        "version": "версия", "size": "строк", "runs": "запусков", "median_s": "медиана, с",
        "min_s": "минимум, с", "iqr_s": "IQR, с", "cv_%": "CV, %", "ns_per_row": "нс/строку",
        "mb_per_s": "МБ/с", "cpu_util": "загрузка CPU", "sys_share": "доля sys",
        "rss_mb": "пик памяти, МБ", "bytes_per_row": "байт/строку"})
    nice["строк"] = nice["строк"].map(SIZE_LABELS)
    rep.add("### Сводная таблица замеров\n\nМедиана и разброс по всем запускам каждой конфигурации; "
            "нс/строку и МБ/с вычислены по медиане, загрузка CPU = (user + sys) / wall, "
            "доля sys = sys / (user + sys), память -- пиковое значение RSS процесса.\n")
    rep.add(md(nice, ".3f"))

    out: dict = {"summary": summary, "df": df, "sizes": sizes}
    big = sizes[-1]

    # ---- рис. 1: столбцы с отрезками погрешности (только matplotlib)
    fig, axes = plt.subplots(1, len(sizes), figsize=(4.2 * len(sizes), 4))
    axes = np.atleast_1d(axes)
    for ax, size in zip(axes, sizes):
        g = df[df["size"] == size].groupby("version", observed=True)["wall_s"].agg(["median", "min", "max"])
        yerr = [g["median"] - g["min"], g["max"] - g["median"]]
        ax.bar(g.index.astype(str), g["median"], yerr=yerr, capsize=4, color="tab:blue")
        ax.bar_label(ax.containers[1], fmt="%.2f", fontsize=8, padding=2)
        ax.set(title=f"{SIZE_LABELS[size]} строк", ylabel="Время, с", ylim=(0, g["max"].max() * 1.18))
        ax.tick_params(axis="x", rotation=30)
    fig.suptitle("Время работы версий (медиана, отрезок -- min–max)")
    fig.tight_layout()
    path = save(fig, "01_versions_bar.png")
    last_big = summary[(summary["size"] == big)].set_index("version")["median_s"]
    rep.add("### Время работы версий")
    rep.figure(path, "время работы версий на файлах разного размера",
               f"На файле {SIZE_LABELS[big]} строк самая быстрая версия -- "
               f"`{last_big.idxmin()}` ({fmt(last_big.min())} с), самая медленная -- "
               f"`{last_big.idxmax()}` ({fmt(last_big.max())} с); отношение "
               f"{fmt(last_big.max() / last_big.min())}×.")

    # ---- рис. 2: накопленное ускорение по шагам
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    sns.barplot(data=summary.dropna(subset=["step_speedup"]), x="version", y="step_speedup",
                hue="строк", ax=axes[0])
    axes[0].axhline(1, color="black", lw=1)
    axes[0].set(xlabel="Версия (шаг оптимизации)", ylabel="Ускорение к предыдущей версии, раз",
                title="Вклад каждого шага")
    for size in sizes:
        s = summary[summary["size"] == size]
        axes[1].plot(s["version"].astype(str), s["total_speedup"], marker="o", label=SIZE_LABELS[size])
    axes[1].axhline(1, color="black", lw=1)
    axes[1].set(xlabel="Версия", ylabel=f"Ускорение относительно {FIRST}, раз",
                title="Накопленное ускорение")
    axes[1].legend(title="строк")
    for ax in axes:
        ax.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    path = save(fig, "02_speedup_steps.png")
    steps = summary.dropna(subset=["step_speedup"])
    best_step = steps.loc[steps.groupby("size", observed=True)["step_speedup"].idxmax()]
    worst_step = steps.loc[steps.groupby("size", observed=True)["step_speedup"].idxmin()]
    b = best_step[best_step["size"] == big].iloc[0]
    w = worst_step[worst_step["size"] == big].iloc[0]
    total_big = summary[summary["size"] == big]["total_speedup"].iloc[-1]
    same_best = best_step["version"].nunique() == 1
    out.update(best_step=str(b["version"]), best_step_val=b["step_speedup"],
               worst_step=str(w["version"]), worst_step_val=w["step_speedup"], total_big=total_big)
    rep.add("### Вклад каждого изменения")
    step_tbl = steps.pivot_table(index="version", columns="size", values="step_speedup", observed=True)
    step_tbl.columns = [f"шаг, {SIZE_LABELS[c]}" for c in step_tbl.columns]
    tot_tbl = summary.pivot_table(index="version", columns="size", values="total_speedup", observed=True)
    tot_tbl.columns = [f"накопл., {SIZE_LABELS[c]}" for c in tot_tbl.columns]
    rep.add(md(step_tbl.join(tot_tbl, how="right").reset_index().rename(columns={"version": "версия"}), ".3f"))
    rep.figure(path, "ускорение каждого шага и накопленное ускорение",
               f"Наибольший вклад на {SIZE_LABELS[big]} строк дал переход к `{b['version']}` "
               f"(×{fmt(b['step_speedup'])}), наименьший -- `{w['version']}` (×{fmt(w['step_speedup'])}); "
               f"итог `{LAST}` относительно `{FIRST}` -- ×{fmt(total_big)}. "
               + ("Лучший шаг одинаков на всех размерах файла." if same_best else
                  "Лучший шаг зависит от размера файла: " + ", ".join(
                      f"{SIZE_LABELS[r['size']]} -- `{r['version']}`" for _, r in best_step.iterrows()) + "."))

    # ---- рис. 3: масштабирование, линии в лог. координатах + polyfit
    scal = []
    for v, g in summary.groupby("version", observed=True):
        k, b0 = np.polyfit(np.log10(g["rows"]), np.log10(g["median_s"]), 1)
        slope, overhead = np.polyfit(g["rows"], g["median_s"], 1)      # t = overhead + slope * n
        scal.append({"version": v, "k": k, "overhead_s": overhead, "ns_per_row_fit": slope * 1e9})
    scal = pd.DataFrame(scal)
    save_table(scal, "scaling.csv")
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.lineplot(data=df, x="rows", y="wall_s", hue="version", marker="o", estimator="median",
                 errorbar=("pi", 50), ax=ax)
    ax.set(xscale="log", yscale="log", xlabel="Строк в файле", ylabel="Время, с",
           title="Масштабирование: медиана и IQR, лог. шкалы")
    fig.tight_layout()
    path = save(fig, "03_scaling_loglog.png")
    rep.add("### Масштабирование")
    rep.add("Наклон `k` -- по `np.polyfit(lg n, lg t, 1)`; постоянные накладные расходы и время на строку -- "
            "по линейной модели `t = t0 + c·n` (`np.polyfit(n, t, 1)`).\n")
    rep.add(md(scal.rename(columns={"version": "версия", "k": "наклон k", "overhead_s": "t0, с",
                                    "ns_per_row_fit": "c, нс/строку"}), ".3f"))
    rep.figure(path, "зависимость времени от числа строк (логарифмические оси)",
               f"Наклон k лежит в диапазоне {fmt(scal['k'].min())}–{fmt(scal['k'].max())}: "
               + ("рост близок к линейному. " if scal["k"].between(0.85, 1.15).all() else
                  "наклон меньше 1 из-за постоянных накладных расходов на малом файле; время на строку c "
                  "по линейной модели постоянно, т. е. основной цикл растёт линейно. ")
               + f"Постоянные расходы t0 = {fmt(scal['overhead_s'].min(), 3)}–{fmt(scal['overhead_s'].max(), 3)} с "
               f"(запуск интерпретатора, импорт, вывод) заметны только на малом файле, поэтому нс/строку "
               f"падают с ростом размера.")

    # ---- рис. 4: фасетная сетка catplot по двум факторам (версия × размер)
    g = sns.catplot(data=df, x="version", y="ns_per_row", col="строк", kind="box", sharey=False,
                    height=3.4, aspect=1.05, color="white")
    g.map_dataframe(sns.stripplot, x="version", y="ns_per_row", color="black", size=3)
    g.set_axis_labels("Версия", "нс на строку")
    g.set_titles("{col_name} строк")
    for ax in g.axes.flat:
        ax.set_ylim(bottom=0)
    for ax in g.axes.flat:
        ax.tick_params(axis="x", rotation=40)
    g.figure.suptitle("Время на строку: версия × размер файла", y=1.03)
    path = save(g.figure, "04_facet_ns_per_row.png")
    nsr = summary.pivot_table(index="version", columns="size", values="ns_per_row", observed=True)
    rep.figure(path, "время на строку по версиям и размерам (фасетная сетка catplot)",
               f"У `{LAST}` время на строку снижается с {fmt(nsr.loc[LAST, sizes[0]], 0)} нс "
               f"({SIZE_LABELS[sizes[0]]}) до {fmt(nsr.loc[LAST, big], 0)} нс ({SIZE_LABELS[big]}): "
               f"доля постоянных расходов падает с ростом файла.")

    # ---- рис. 5: стабильность -- распределение отклонений от медианы (раздел 3.8)
    med = df.groupby(["version", "size"], observed=True)["wall_s"].transform("median")
    df["dev"] = df["wall_s"] / med - 1
    df["abs_dev"] = df["dev"].abs()
    df["dev_bin"] = pd.cut(df["abs_dev"], bins=[0, 0.01, 0.05, 0.1, np.inf],
                           labels=["<1%", "1–5%", "5–10%", ">10%"], include_lowest=True)
    cross = pd.crosstab(df["version"], df["dev_bin"])
    fig, ax = plt.subplots(figsize=(8, 4.2))
    sns.boxplot(data=df, x="version", y=df["dev"] * 100, hue="строк", ax=ax, fliersize=0)
    sns.stripplot(data=df, x="version", y=df["dev"] * 100, hue="строк", dodge=True, ax=ax,
                  palette=["black"] * len(sizes), size=3, legend=False)
    ax.axhline(0, color="black", lw=1)
    ax.set(xlabel="Версия", ylabel="Отклонение от медианы конфигурации, %",
           title="Стабильность запусков")
    fig.tight_layout()
    path = save(fig, "05_stability_box.png")
    worst = summary.sort_values("cv_%", ascending=False).iloc[0]
    rep.add("### Стабильность запусков")
    rep.add("Число запусков по величине отклонения от медианы своей конфигурации (`pd.cut` + `pd.crosstab`):\n")
    rep.add(md(cross.reset_index().rename(columns={"version": "версия"}), ".0f"))
    share_small = (df["abs_dev"] < 0.05).mean()
    rep.figure(path, "распределение отклонений запусков от медианы",
               f"{pct(share_small)} запусков отклоняются от медианы менее чем на 5 %. Наибольший разброс -- "
               f"`{worst['version']}` на {SIZE_LABELS[str(worst['size'])]} строк (CV = {fmt(worst['cv_%'])} %); "
               f"вероятные причины -- фоновые процессы, изменение частоты процессора и, на малых файлах, "
               f"большая относительная доля запуска интерпретатора.")

    # ---- рис. 6-7: связь метрик -- тепловая карта корреляций и диаграмма рассеяния
    metrics = ["wall_s", "cpu_s", "user_s", "sys_s", "max_rss_mb", "cpu_util"]
    corr_all = df[metrics].corr()
    # внутри конфигурации: значения, нормированные на медиану своей группы
    norm = df[metrics].div(df.groupby(["version", "size"], observed=True)[metrics].transform("median"))
    corr_in = norm.corr()
    save_table(corr_all.reset_index(), "corr_all.csv")
    save_table(corr_in.reset_index(), "corr_within.csv")
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    sns.heatmap(corr_all, annot=True, fmt=".2f", cmap="vlag", vmin=-1, vmax=1, ax=axes[0], cbar=False)
    axes[0].set_title("Все запуски")
    sns.heatmap(corr_in, annot=True, fmt=".2f", cmap="vlag", vmin=-1, vmax=1, ax=axes[1], cbar=False)
    axes[1].set_title("Внутри конфигурации (значение / медиана)")
    fig.suptitle("Корреляция Пирсона между метриками")
    fig.tight_layout()
    path = save(fig, "06_corr_heatmap.png")
    rep.add("### Связь метрик")
    rep.figure(path, "матрицы корреляции метрик запусков",
               f"По всем запускам wall и CPU почти совпадают (r = {fmt(corr_all.loc['wall_s', 'cpu_s'])}): "
               f"обе определяются размером файла. Внутри конфигурации r(wall, cpu) = "
               f"{fmt(corr_in.loc['wall_s', 'cpu_s'])}, r(wall, sys) = {fmt(corr_in.loc['wall_s', 'sys_s'])}, "
               f"r(wall, память) = {fmt(corr_in.loc['wall_s', 'max_rss_mb'])}: память и доля sys несут "
               f"независимую от времени информацию.")

    fig, ax = plt.subplots(figsize=(6.5, 5))
    sns.scatterplot(data=df, x="cpu_s", y="wall_s", hue="version", style="строк", s=45, ax=ax)
    lim = [0, df[["cpu_s", "wall_s"]].max().max() * 1.05]
    ax.plot(lim, lim, color="gray", ls="--", lw=1, label="wall = CPU")
    ax.set(xscale="log", yscale="log", xlabel="Процессорное время user + sys, с",
           ylabel="Реальное время, с", title="Реальное и процессорное время")
    ax.legend(fontsize=8)
    fig.tight_layout()
    path = save(fig, "07_scatter_cpu_wall.png")
    util = df.groupby("size", observed=True)["cpu_util"].median()
    near = (df["cpu_util"] > 0.9).mean()
    rep.figure(path, "реальное время против процессорного (каждая точка -- запуск)",
               f"У {pct(near)} запусков загрузка CPU выше 0,9, т. е. точки у прямой wall = CPU: программа "
               "однопоточная и почти не ждёт диска (файл в кеше после прогрева). "
               "Медианная загрузка CPU: " + ", ".join(f"{SIZE_LABELS[s]} -- {fmt(u)}" for s, u in util.items())
               + "; значение меньше 1 на малом файле -- время запуска процесса и ожидание ввода-вывода.")
    out["df"] = df
    return out


# ================================================================= часть 2.2

def analyze_variants(rep: Report) -> None:
    raw = read("bench_variants.csv")
    if raw is None:
        rep.add("> Нет results/bench_variants.csv -- выполните `uv run lab3/bench.py variants`.")
        return
    df = add_metrics(raw)
    s = summarize(df, ["variant", "read", "chunk_mb", "loop"])
    base = s.loc[s["variant"] == "base", "median_s"].iloc[0]
    base_mem = s.loc[s["variant"] == "base", "rss_mb"].iloc[0]
    s["speedup_vs_base"] = base / s["median_s"]
    save_table(s, "summary_variants.csv")

    rep.add("## 4. Варианты улучшений (пункт 2.2)")
    rep.add(f"База -- `{LAST}` (построчное чтение, `split`, `float`, класс со `__slots__`), файл "
            f"{SIZE_LABELS.get(str(df['size'].iloc[0]), df['size'].iloc[0])} строк. "
            "Меняется один фактор за раз (переменные окружения `READ`, `CHUNK_MB`, `LOOP`).\n")
    rep.add(md(s[["variant", "median_s", "iqr_s", "cv_%", "rss_mb", "speedup_vs_base"]]
               .rename(columns={"variant": "вариант", "median_s": "медиана, с", "iqr_s": "IQR, с",
                                "cv_%": "CV, %", "rss_mb": "пик памяти, МБ",
                                "speedup_vs_base": "ускорение к базе"}), ".3f"))

    chunks = df[df["read"] == "chunks"].copy()
    cs = s[s["read"] == "chunks"].copy()
    cs["chunk_mb"] = cs["chunk_mb"].astype(float)
    cs = cs.sort_values("chunk_mb")
    best = cs.loc[cs["median_s"].idxmin()]
    # компромисс: минимальный блок, время которого не хуже лучшего более чем на 2 %
    good = cs[cs["median_s"] <= best["median_s"] * 1.02].iloc[0]
    tradeoff = (f"блок {good['chunk_mb']:g} МБ медленнее лучшего не более чем на 2 % при "
                f"{fmt(good['rss_mb'], 0)} МБ -- разумный компромисс" if good["chunk_mb"] != best["chunk_mb"]
                else "меньшие блоки не дают сопоставимого времени, поэтому компромисс -- сам этот блок")

    # рис. 8: размер блока -- время и память (две оси Y)
    fig, ax1 = plt.subplots(figsize=(7.5, 4.3))
    chunks["chunk_mb"] = chunks["chunk_mb"].astype(float)
    sns.lineplot(data=chunks, x="chunk_mb", y="wall_s", estimator="median", errorbar=("pi", 50),
                 marker="o", ax=ax1, color="tab:blue", label="время (медиана, IQR)")
    ax1.axhline(base, color="tab:blue", ls=":", lw=1.2, label="база: построчно")
    ax1.set(xscale="log", xlabel="Размер блока чтения, МБ (лог. шкала)", ylabel="Время, с",
            ylim=(0, chunks["wall_s"].max() * 1.15))
    ax2 = ax1.twinx()
    ax2.plot(cs["chunk_mb"], cs["rss_mb"], marker="s", color="tab:red", label="пик памяти")
    ax2.set(ylabel="Пик памяти, МБ", ylim=(0, cs["rss_mb"].max() * 1.15))
    ax2.grid(False)
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper center", fontsize=8)
    ax1.set_title("Чтение блоками: время и память")
    fig.tight_layout()
    path = save(fig, "08_chunk_size.png")
    rep.figure(path, "время и пиковая память при чтении блоками разного размера",
               f"Минимум времени -- блок {best['chunk_mb']:g} МБ ({fmt(best['median_s'])} с, "
               f"×{fmt(best['speedup_vs_base'])} к базе, {fmt(best['rss_mb'], 0)} МБ памяти); {tradeoff}. "
               f"При росте блока с {cs['chunk_mb'].min():g} до {cs['chunk_mb'].max():g} МБ память выросла с "
               f"{fmt(cs['rss_mb'].min(), 0)} до {fmt(cs['rss_mb'].max(), 0)} МБ. Память растёт пропорционально блоку: блок `bytes` и список строк от "
               f"`split` существуют одновременно.")

    # рис. 9: диаграмма рассеяния «время -- память» для всех вариантов
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    sns.scatterplot(data=s, x="rss_mb", y="median_s", hue="read", style="loop", s=80, ax=ax)
    for _, r in s.iterrows():
        ax.annotate(r["variant"], (r["rss_mb"], r["median_s"]), fontsize=7,
                    xytext=(4, 3), textcoords="offset points")
    ax.set(xscale="log", xlabel="Пик памяти, МБ (лог. шкала)", ylabel="Медиана времени, с",
           title="Компромисс «время — память»")
    ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    fig.tight_layout()
    path = save(fig, "09_tradeoff_scatter.png")
    loops = s.set_index("variant")
    bad = s[s["speedup_vs_base"] < 0.98]
    rep.figure(path, "медиана времени и пиковая память всех вариантов",
               "Варианты левее и ниже базы выгоднее по обоим показателям. "
               + ("Не дали ускорения (медленнее базы > 2 %): " + ", ".join(
                   f"`{r['variant']}` (×{fmt(r['speedup_vs_base'])})" for _, r in bad.iterrows()) + "."
                  if len(bad) else "Все варианты не медленнее базы."))
    def verdict(name: str) -> str:
        x = loops.loc[name, "speedup_vs_base"]
        word = "быстрее" if x > 1.02 else ("медленнее" if x < 0.98 else "в пределах шума от")
        return f"`{name}` ×{fmt(x)} ({word} базы)"

    rep.add("**Объяснение вариантов** (проверьте по профилю: `uv run python -m cProfile -s tottime "
            "lab3/variants/tuned/main.py data/measurements_10m.txt` с нужными `READ`/`LOOP`). "
            f"{verdict('loop-partition')}: `partition` всегда возвращает кортеж из трёх частей и не создаёт "
            "список, как `split`. "
            f"{verdict('loop-find')}: вместо одного вызова `split` -- `find` и два среза, т. е. три операции. "
            f"{verdict('loop-int10')}: `replace` + `int` -- два вызова вместо одного `float`, выигрыша в "
            "фазе «разбор» нет; в CPython целые не быстрее float. "
            f"{verdict('loop-list')}: нет вызова метода `update`, но есть индексация списка по номеру. "
            f"{verdict('mmap')}: `mm.readline` вызывается из Python на каждую строку, а итератор файла "
            "буферизован на C. Чтение блоками заменяет построчную итерацию одним `split` на блок; слишком "
            "большой блок увеличивает память (блок и список строк одновременно) и ухудшает работу кеша процессора.")


# ================================================================= часть 2.3

PROFILE_GROUPS = [   # (подстрока имени функции, фаза)
    ("split", "parse"), ("partition", "parse"), ("rstrip", "parse"), ("decode", "parse"),
    ("update", "agg"), ("__init__", "agg"), ("get", "agg"),
    ("print", "out"), ("sorted", "out"), ("__repr__", "out"), ("avg", "out"), ("write", "out"),
    ("read_measurements", "loop"),
]


def profile_phase(func: str) -> str:
    for key, phase in PROFILE_GROUPS:
        if key in func:
            return phase
    return "other"


def analyze_phases(rep: Report) -> None:
    raw = read("bench_phases.csv")
    prof = read("profile.csv")
    rep.add("## 5. Фазы и профили (пункт 2.3)")
    if raw is None:
        rep.add("> Нет results/bench_phases.csv -- выполните `uv run lab3/bench.py phases`.")
        return
    phases = ["read", "parse", "agg", "out"]
    names = {"read": "чтение", "parse": "разбор", "agg": "агрегация", "out": "вывод",
             "loop": "цикл и чтение", "other": "прочее"}
    df = raw.copy()
    df["version"] = pd.Categorical(df["version"], VERSIONS, ordered=True)
    sizes = [s for s in SIZE_LABELS if s in set(df["size"])]
    med = df.groupby(["size", "version"], observed=True)[[f"{p}_s" for p in phases] + ["wall_s"]].median()
    med["other_s"] = med["wall_s"] - med[[f"{p}_s" for p in phases]].sum(axis=1)   # запуск интерпретатора
    save_table(med.reset_index(), "phases_median.csv")

    # рис. 10: составные столбцы фаз
    fig, axes = plt.subplots(1, len(sizes), figsize=(5.5 * len(sizes), 4.2))
    axes = np.atleast_1d(axes)
    for ax, size in zip(axes, sizes):
        t = med.loc[size][[f"{p}_s" for p in phases] + ["other_s"]]
        t.columns = [names[p] for p in phases] + ["запуск и прочее"]
        t.plot.bar(stacked=True, ax=ax, width=0.7)
        ax.set(title=f"{SIZE_LABELS[size]} строк", xlabel="Версия", ylabel="Время, с")
        ax.tick_params(axis="x", rotation=30)
        ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.suptitle("Время фаз (медиана, perf_counter)")
    fig.tight_layout()
    path = save(fig, "10_phases_stacked.png")

    big = sizes[-1]
    m = med.loc[big]
    delta = m[[f"{p}_s" for p in phases]].diff()            # изменение фаз при переходе к версии
    delta.columns = [names[p] for p in phases]
    main_phase = delta.iloc[1:].idxmin(axis=1)              # наибольшее сокращение
    main_phase[delta.iloc[1:].min(axis=1) >= 0] = "нет (все фазы выросли)"
    share = m[[f"{p}_s" for p in phases]].div(m[[f"{p}_s" for p in phases]].sum(axis=1), axis=0)
    rep.add("Каждая инструментированная копия (`lab3/phases/`) обрабатывает файл пачками по 100 000 строк "
            "и измеряет фазы через `time.perf_counter()`; «запуск и прочее» = wall − сумма фаз.\n")
    tbl = delta.iloc[1:].round(3).reset_index().rename(columns={"version": "переход к версии"})
    tbl["сократилась сильнее всего"] = main_phase.values
    rep.add(f"Изменение медианного времени фаз (с) при переходе к версии, {SIZE_LABELS[big]} строк:\n")
    rep.add(md(tbl, ".3f"))
    rep.figure(path, "время фаз по версиям (составные столбцы)",
               f"Самая затратная фаза у `{FIRST}` -- «{names[share.loc[FIRST].idxmax().removesuffix('_s')]}» "
               f"({pct(share.loc[FIRST].max())} времени фаз). Переходы: "
               + "; ".join(f"`{v}` -- «{p}»" for v, p in main_phase.items()) + ".")

    if prof is None:
        rep.add("> Нет results/profile.csv -- выполните `uv run lab3/profile_versions.py`.")
        return
    prof = prof.copy()
    prof["version"] = pd.Categorical(prof["version"], VERSIONS, ordered=True)
    prof["share"] = prof["tottime"] / prof.groupby("version", observed=True)["tottime"].transform("sum")
    top_funcs = (prof.sort_values("tottime", ascending=False).groupby("version", observed=True).head(6)["func"]
                 .unique())
    heat = prof[prof["func"].isin(top_funcs)].pivot_table(index="func", columns="version", values="share",
                                                           aggfunc="sum", fill_value=0, observed=False)
    heat = heat.loc[heat.max(axis=1).sort_values(ascending=False).index]
    save_table(heat.reset_index(), "profile_shares.csv")
    fig, ax = plt.subplots(figsize=(8.5, 0.45 * len(heat) + 1.8))
    sns.heatmap(heat, annot=True, fmt=".0%", cmap="rocket_r", cbar=False, ax=ax)
    ax.set(xlabel="Версия", ylabel="Функция", title="Доля tottime функций (cProfile, 10 млн строк)")
    fig.tight_layout()
    path = save(fig, "11_profile_heatmap.png")
    top5 = (prof.sort_values("tottime", ascending=False).groupby("version", observed=True).head(5)
                .sort_values(["version", "tottime"], ascending=[True, False]))
    rep.add("### Профили cProfile\n\nПервые 5 функций по `tottime` для каждой версии:\n")
    rep.add(md(top5[["version", "func", "ncalls", "tottime", "cumtime", "share"]]
               .rename(columns={"version": "версия", "func": "функция", "share": "доля"}), ".3f"))
    rep.figure(path, "доли собственного времени функций по версиям (тепловая карта)",
               "Видно перераспределение времени: в версиях с классом появляется строка `update`, при переходе "
               "на `bytes` вместо `str split` -- `bytes split`, в `v3-bytes` -- миллионы вызовов `decode`, "
               "исчезающие в `v4-rawbytes`.")

    # сравнение долей фаз: perf_counter против cProfile
    prof["phase"] = prof["func"].map(profile_phase)
    p_sh = prof.pivot_table(index="version", columns="phase", values="share", aggfunc="sum",
                            fill_value=0, observed=False)
    m10 = med.loc["10m"] if "10m" in med.index.get_level_values(0) else med.loc[big]
    pc = m10[[f"{p}_s" for p in phases]]
    pc = pc.div(pc.sum(axis=1), axis=0)
    comp = pd.DataFrame({
        "разбор: perf_counter": pc["parse_s"], "разбор: cProfile": p_sh.get("parse", 0),
        "агрегация: perf_counter": pc["agg_s"], "агрегация: cProfile": p_sh.get("agg", 0),
        "чтение: perf_counter": pc["read_s"], "цикл+чтение: cProfile": p_sh.get("loop", 0),
    })
    save_table(comp.reset_index(), "phases_vs_profile.csv")
    fig, axes = plt.subplots(1, 3, figsize=(13, 4), sharey=True)
    for ax, (a, b) in zip(axes, [("разбор: perf_counter", "разбор: cProfile"),
                                 ("агрегация: perf_counter", "агрегация: cProfile"),
                                 ("чтение: perf_counter", "цикл+чтение: cProfile")]):
        comp[[a, b]].plot.bar(ax=ax, width=0.75)
        ax.set(xlabel="Версия", ylabel="Доля времени", title=a.split(":")[0].replace("чтение", "чтение / цикл"))
        ax.tick_params(axis="x", rotation=30)
        ax.legend(fontsize=7)
    fig.suptitle("Доли фаз: perf_counter (копии из lab3/phases) и cProfile")
    fig.tight_layout()
    path = save(fig, "12_phases_vs_profile.png")
    diff = (comp["агрегация: cProfile"] - comp["агрегация: perf_counter"]).abs().mean()
    rep.figure(path, "сравнение долей фаз по perf_counter и по профилировщику",
               ("Доли в целом согласуются" if diff < 0.10 else "Доли заметно расходятся")
               + f": cProfile завышает долю функций с миллионами вызовов "
               f"(`update`, `split`), т. к. добавляет накладные расходы к каждому вызову, а время цикла, "
               f"чтения и `float` относит к `read_measurements`. Средняя разница доли агрегации -- "
               f"{pct(diff)}.")


# ================================================================= часть 2.4

def analyze_micro(rep: Report, versions: dict) -> None:
    micro = read("micro.csv")
    mem = read("micro_mem.csv")
    rep.add("## 6. Способы хранения статистики (пункт 2.4)")
    if micro is None:
        rep.add("> Нет results/micro.csv -- выполните `uv run lab3/micro.py`.")
        return
    empty = micro[micro["method"] == "empty-loop"]["ns_per_update"].median()
    m = micro[micro["method"] != "empty-loop"].copy()
    m["net_ns"] = m["ns_per_update"] - empty
    s = m.groupby("method", sort=False).agg(median_ns=("ns_per_update", "median"),
                                            min_ns=("ns_per_update", "min"),
                                            iqr_ns=("ns_per_update", iqr),
                                            net_ns=("net_ns", "median")).reset_index()
    if mem is not None:
        s = s.merge(mem, on="method", how="left")
    save_table(s, "micro_summary.csv")
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    sns.boxplot(data=m, x="method", y="ns_per_update", ax=axes[0], color="white")
    sns.stripplot(data=m, x="method", y="ns_per_update", ax=axes[0], color="black", size=3)
    axes[0].axhline(empty, color="gray", ls="--", lw=1, label="пустой цикл")
    axes[0].legend(fontsize=8)
    axes[0].set(xlabel="Способ хранения", ylabel="нс на одно измерение",
                title=f"timeit, {micro['python'].iloc[0]}", ylim=(0, None))
    axes[0].tick_params(axis="x", rotation=30)
    if mem is not None:
        axes[1].bar(mem["method"], mem["bytes_per_object"], color="tab:green")
        axes[1].bar_label(axes[1].containers[0], fmt="%.0f", fontsize=8)
        axes[1].set(xlabel="Способ хранения", ylabel="Байт на объект", title="tracemalloc")
        axes[1].tick_params(axis="x", rotation=30)
    fig.tight_layout()
    path = save(fig, "13_micro_storage.png")
    ms = s.set_index("method")
    class_cost = ms.loc["class", "median_ns"] - ms.loc["list", "median_ns"]
    slots_gain = ms.loc["class", "median_ns"] - ms.loc["class-slots", "median_ns"]
    rep.add(md(s.rename(columns={"method": "способ", "median_ns": "медиана, нс", "min_ns": "минимум, нс",
                                 "iqr_ns": "IQR, нс", "net_ns": "без пустого цикла, нс",
                                 "bytes_per_object": "байт/объект"}), ".1f"))
    text = (f"По микробенчмарку класс добавляет {fmt(class_cost, 1)} нс на измерение по сравнению со списком "
            f"(вызов метода), `__slots__` " + ("экономит" if slots_gain > 0 else "добавляет")
            + f" {fmt(abs(slots_gain), 1)} нс и экономит "
            + (f"{fmt(ms.loc['class', 'bytes_per_object'] - ms.loc['class-slots', 'bytes_per_object'], 0)} байт на объект."
               if mem is not None else "."))
    summary = versions.get("summary")
    if summary is not None:
        big = versions["sizes"][-1]
        ns = summary[summary["size"] == big].set_index("version")["ns_per_row"]
        real_class = ns.loc["v2-class"] - ns.loc[FIRST]
        real_slots = ns.loc["v4-rawbytes"] - ns.loc[LAST]
        text += (f" В реальной программе на {SIZE_LABELS[big]} строк введение класса (`{FIRST}` → `v2-class`) "
                 f"изменило время на {fmt(real_class, 1)} нс/строку, `__slots__` (`v4-rawbytes` → `{LAST}`) -- на "
                 f"{fmt(-real_slots, 1)} нс/строку. "
                 + ("Знак эффекта класса совпадает с микробенчмарком"
                    if np.sign(real_class) == np.sign(class_cost) else
                    "Знак эффекта класса не совпадает с микробенчмарком")
                 + ", а разница в величине объясняется тем, что в программе на строку приходятся ещё чтение, "
                   "`split`, `float` и поиск в словаре, а также шумом замеров (сравните с IQR в сводной таблице).")
    rep.figure(path, "время одного учёта измерения и память на объект для разных способов хранения", text)


# ================================================================= часть 2.5

def analyze_stations(rep: Report) -> None:
    raw = read("bench_stations.csv")
    rep.add("## 7. Размер словаря (пункт 2.5)")
    if raw is None:
        rep.add("> Нет results/bench_stations.csv -- выполните `gen_stations.py` и `bench.py stations`.")
        return
    df = add_metrics(raw)
    s = summarize(df, ["version", "stations"]).sort_values(["version", "stations"])
    save_table(s, "summary_stations.csv")
    fig, ax = plt.subplots(figsize=(7, 4.3))
    sns.lineplot(data=df, x="stations", y="ns_per_row", hue="version", marker="o", estimator="median",
                 errorbar=("pi", 50), ax=ax)
    ax.set(xscale="log", xlabel="Число различных станций (лог. шкала)", ylabel="нс на строку",
           title=f"Влияние размера словаря ({df['rows'].iloc[0]:,} строк)".replace(",", " "), ylim=(0, None))
    fig.tight_layout()
    path = save(fig, "14_stations.png")
    rows = []
    for v, g in s.groupby("version"):
        k, b0 = np.polyfit(np.log10(g["stations"]), g["ns_per_row"], 1)
        rows.append({"version": v, "ns_min_st": g["ns_per_row"].iloc[0], "ns_max_st": g["ns_per_row"].iloc[-1],
                     "growth": g["ns_per_row"].iloc[-1] / g["ns_per_row"].iloc[0], "ns_per_decade": k})
    t = pd.DataFrame(rows)
    save_table(t, "stations_fit.csv")
    lo, hi = s["stations"].min(), s["stations"].max()
    rep.add(md(t.rename(columns={"version": "версия", "ns_min_st": f"нс/строку, {lo} станций",
                                 "ns_max_st": f"нс/строку, {hi} станций", "growth": "рост, раз",
                                 "ns_per_decade": "нс/строку на 10× станций"}), ".2f"))
    same = abs(t["growth"].iloc[0] - t["growth"].iloc[-1]) < 0.05
    rep.figure(path, "время на строку в зависимости от числа различных станций",
               "Рост числа станций с {} до {} меняет время на строку в {} раза. ".format(
                   lo, hi, " и ".join(f"{fmt(g)} (`{v}`)" for v, g in zip(t["version"], t["growth"])))
               + ("Зависимость для версий практически одинакова: поиск в словаре -- O(1), а все станции "
                  "помещаются в кеш процессора." if same else
                  "Зависимость для версий различается: с ростом словаря и числа объектов статистики "
                  "больше промахов кеша процессора, и версии с разной структурой хранения реагируют по-разному."))


# ================================================================= часть 2.6 / 2.7

def analyze_trace(rep: Report) -> None:
    tr = read("trace.csv")
    rep.add("## 8. Ресурсы во времени (пункт 2.6)")
    if tr is None:
        rep.add("> Нет results/trace.csv -- выполните `uv run lab3/trace.py`.")
        return
    tr = tr.copy()
    tr["cpu_util"] = tr.groupby("version")["cpu_s"].diff() / tr.groupby("version")["t"].diff()
    tr["cpu_smooth"] = tr.groupby("version")["cpu_util"].transform(lambda x: x.rolling(5, min_periods=1).mean())
    names = list(dict.fromkeys(tr["version"]))
    fig, axes = plt.subplots(len(names), 1, figsize=(9, 3 * len(names)), squeeze=False)
    for ax1, v in zip(axes[:, 0], names):
        g = tr[tr["version"] == v]
        ax1.plot(g["t"], 100 * g["cpu_smooth"], color="tab:blue", label="CPU, % одного ядра")
        ax1.set(ylabel="CPU, %", title=v, ylim=(0, max(110, 100 * g["cpu_smooth"].max() * 1.1)))
        ax2 = ax1.twinx()
        ax2.plot(g["t"], g["rss_mb"], color="tab:red", label="RSS, МБ")
        ax2.set(ylabel="Память RSS, МБ", ylim=(0, g["rss_mb"].max() * 1.2))
        ax2.grid(False)
        h1, l1 = ax1.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax1.legend(h1 + h2, l1 + l2, loc="lower center", fontsize=8)
    axes[-1, 0].set_xlabel("Время от запуска, с")
    fig.tight_layout()
    path = save(fig, "15_trace.png")
    st = tr.groupby("version", sort=False).agg(wall_s=("wall_s", "first"), cpu_util=("cpu_util", "median"),
                                               rss_max=("rss_mb", "max"), samples=("t", "size")).reset_index()
    save_table(st, "trace_summary.csv")
    rep.add(md(st.rename(columns={"version": "версия", "wall_s": "время, с", "cpu_util": "медиана загрузки CPU",
                                  "rss_max": "пик RSS, МБ", "samples": "отсчётов"}), ".2f"))
    rep.figure(path, "загрузка CPU и память во времени (две оси Y)",
               "Медианная загрузка CPU: " + ", ".join(f"`{r['version']}` -- {fmt(r['cpu_util'])}"
                                                    for _, r in st.iterrows())
               + " (1 = одно ядро полностью). Память выходит на постоянный уровень сразу после старта и не "
               "растёт с обработкой файла (" + ", ".join(
                   f"`{r['version']}` -- {fmt(r['rss_max'], 0)} МБ" for _, r in st.iterrows()) + ").")


def analyze_parallel(rep: Report) -> None:
    raw = read("bench_parallel.csv")
    if raw is None:
        return
    rep.add("## 9. Параллельность (необязательный пункт 2.7)")
    s = raw.groupby("workers").agg(median_s=("wall_s", "median"), cpu_s=("cpu_s", "median"),
                                   rss_mb=("max_rss_mb", "max")).reset_index()
    t1 = s.loc[s["workers"] == 1, "median_s"].iloc[0]
    s["speedup"] = t1 / s["median_s"]
    s["efficiency"] = s["speedup"] / s["workers"]
    s["cpu_util"] = s["cpu_s"] / s["median_s"]
    slope, f = np.polyfit(1 / s["workers"], s["median_s"] / t1, 1)   # t(N)/t(1) = f + (1-f)/N
    save_table(s, "summary_parallel.csv")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    axes[0].plot(s["workers"], s["speedup"], marker="o", label="измерено")
    axes[0].plot(s["workers"], s["workers"], ls="--", color="gray", label="идеал S(N) = N")
    n = np.linspace(1, s["workers"].max(), 50)
    axes[0].plot(n, 1 / (f + (1 - f) / n), ls=":", color="tab:red", label=f"Амдал, f = {f:.2f}")
    axes[0].set(xlabel="Число процессов N", ylabel="Ускорение S(N) = t(1)/t(N)", title="Ускорение")
    axes[0].legend()
    axes[1].plot(s["workers"], s["efficiency"], marker="o", color="tab:green")
    axes[1].axhline(1, ls="--", color="gray")
    axes[1].set(xlabel="Число процессов N", ylabel="Эффективность E(N) = S(N)/N", title="Эффективность",
                ylim=(0, 1.1))
    fig.tight_layout()
    path = save(fig, "16_parallel_speedup.png")
    s["workers"] = s["workers"].astype(int)
    rep.add(md(s.rename(columns={"workers": "N", "median_s": "медиана, с", "cpu_s": "CPU, с",
                                 "rss_mb": "пик RSS, МБ", "speedup": "S(N)", "efficiency": "E(N)",
                                 "cpu_util": "загрузка CPU"}), ".3f"))
    best = s.loc[s["speedup"].idxmax()]
    rep.figure(path, "ускорение и эффективность параллельной версии",
               f"Максимальное ускорение ×{fmt(best['speedup'])} при N = {int(best['workers'])}. Оценка "
               f"последовательной доли по закону Амдала (свободный член регрессии t(N)/t(1) по 1/N): "
               f"f = {fmt(f)}, предел ускорения 1/f = {fmt(1 / f if f > 0 else math.inf, 1)}. Временной ряд "
               f"загрузки CPU параллельной версии -- на рисунке 15 (если запускался `trace.py --parallel`).")


# ================================================================= отчёт

def machine_section() -> str:
    path = RESULTS / "machine.json"
    if not path.exists():
        return "> Нет results/machine.json -- выполните `uv run lab3/sysinfo.py`."
    m = json.loads(path.read_text(encoding="utf-8"))
    rows = [("Процессор", m["cpu"]),
            ("Ядер (физических / логических)", f"{m['physical_cores']} / {m['logical_cores']}"),
            ("Макс. частота, МГц", m.get("max_freq_mhz") or "—"),
            ("Оперативная память, ГБ", m["ram_gb"]), ("ОС", m["os"]),
            ("Python", f"{m['implementation']} {m['python']}")]
    return "| Параметр | Значение |\n| --- | --- |\n" + "\n".join(f"| {a} | {b} |" for a, b in rows)


def versions_section(summary: pd.DataFrame | None) -> str:
    info = pd.read_csv(LAB3 / "versions.csv")
    if summary is not None:
        big = summary["size"].cat.categories[-1] if hasattr(summary["size"], "cat") else summary["size"].iloc[-1]
        med = summary[summary["size"] == big].set_index("version")["median_s"].rename(f"медиана {SIZE_LABELS[str(big)]}, с")
        info = info.merge(med, left_on="version", right_index=True, how="left")
    return md(info.rename(columns={"version": "версия", "commit": "коммит", "change": "изменение"}), ".3f")


def server_section(summary: pd.DataFrame | None) -> str:
    path = LAB3 / "server.csv"
    if not path.exists() or summary is None:
        return "> Заполните lab3/server.csv временем с сервера проверки."
    srv = pd.read_csv(path).dropna(subset=["server_s"])
    if srv.empty:
        return "> В lab3/server.csv нет значений server_s -- впишите время с сервера проверки."
    loc = summary[["version", "size", "median_s"]].copy()
    loc["version"] = loc["version"].astype(str)
    loc["size"] = loc["size"].astype(str)
    j = srv.merge(loc, on=["version", "size"], how="left")
    j["local/server"] = j["median_s"] / j["server_s"]
    text = md(j.rename(columns={"version": "версия", "size": "размер", "server_s": "сервер, с",
                                "median_s": "локально (медиана), с"}), ".3f")
    by_size = j.dropna(subset=["median_s"]).groupby("size")
    notes = []
    for size, g in by_size:
        if len(g) >= 2:
            same = (g["server_s"].rank().values == g["median_s"].rank().values).all()
            notes.append(f"на {SIZE_LABELS.get(size, size)} строк порядок версий "
                         + ("совпадает" if same else "не совпадает"))
    ratio = j["local/server"].median()
    text += (f"\n\nЛокальное время в среднем в {fmt(ratio)} раза "
             + ("больше" if ratio > 1 else "меньше") + " серверного. "
             + ("; ".join(notes).capitalize() + ". " if notes else "")
             + "Различия объясняются другим процессором и частотой, другой ОС и версией Python, "
               "кешем диска и фоновой нагрузкой на сервере.")
    return text


def conclusions(versions: dict) -> str:
    lines = []
    if versions:
        lines.append(f"- Основной прирост дал шаг `{versions['best_step']}` (×{fmt(versions['best_step_val'])} на "
                     f"самом большом файле); итоговое ускорение `{LAST}` относительно `{FIRST}` -- "
                     f"×{fmt(versions['total_big'])}.")
        lines.append(f"- Наименее полезный шаг -- `{versions['worst_step']}` (×{fmt(versions['worst_step_val'])}); "
                     "значение меньше 1 означает замедление.")
    var = read("tables/summary_variants.csv")
    if var is not None:
        best = var.loc[var["speedup_vs_base"].idxmax()]
        worst = var.loc[var["speedup_vs_base"].idxmin()]
        lines.append(f"- Из вариантов улучшений лучший -- `{best['variant']}` (×{fmt(best['speedup_vs_base'])} "
                     f"к `{LAST}`), худший -- `{worst['variant']}` (×{fmt(worst['speedup_vs_base'])}).")
    lines.append("- Время растёт линейно с числом строк; на малых файлах заметна постоянная часть (запуск "
                 "интерпретатора), поэтому сравнивать версии нужно на нескольких размерах.")
    return "\n".join(lines)


def notes_section() -> str:
    """Собственные комментарии студента из lab3/notes.md (если файл есть) -- дописываются к выводам."""
    path = LAB3 / "notes.md"
    if not path.exists():
        return ""
    return "\n" + path.read_text(encoding="utf-8").strip() + "\n"


def main() -> None:
    np.random.seed(0)          # stripplot смещает точки случайно -- фиксируем, чтобы графики совпадали
    rep = Report()
    info = pd.read_csv(LAB3 / "versions.csv")
    versions = analyze_versions(rep, info)
    analyze_variants(rep)
    analyze_phases(rep)
    analyze_micro(rep, versions)
    analyze_stations(rep)
    analyze_trace(rep)
    analyze_parallel(rep)
    summary = versions.get("summary")

    head = f"""# Лабораторная работа №3. Исследование производительности версий решения «Миллиард строк»

Отчёт сгенерирован скриптом `lab3/analyze.py` из сырых замеров в `lab3/results/`.
Перестроить все таблицы и графики: `uv run lab3/analyze.py`.

## 1. Характеристики машины

{machine_section()}

## 2. Версии решения

{versions_section(summary)}

Методика: каждая конфигурация -- отдельный процесс (`lab3/runner.py` через `runpy.run_path`), прогревочный
запуск без записи, затем не менее 5 запусков (на 100 млн строк -- не менее 3). Фиксируются реальное время
(`perf_counter`), user, sys и пиковая память. В таблицах -- медиана и разброс (минимум, IQR, CV).
"""
    tail = f"""
## 10. Сравнение с сервером проверки

{server_section(summary)}

## 11. Итоговые выводы

{conclusions(versions)}
{notes_section()}
## Воспроизведение

```
uv sync                                   # окружение с библиотеками из группы dev
uv run lab3/analyze.py                    # таблицы, графики и этот README из results/
uv run lab3/check_versions.py             # корректность всех версий (нужны data/measurements_1k и _100k)
uv run lab3/bench.py recheck --version {LAST} --size 10m   # повтор одной конфигурации
```

Полный порядок замеров -- в docstring каждого скрипта (`bench.py`, `profile_versions.py`, `micro.py`,
`gen_stations.py`, `trace.py`, `sysinfo.py`).
"""
    (LAB3 / "README.md").write_text(head + "\n" + rep.text() + tail, encoding="utf-8")
    print("Готово: lab3/README.md, lab3/figures/, lab3/results/tables/")


if __name__ == "__main__":
    main()
