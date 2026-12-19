"""Собрать схему в ЛИРА-САПР 2024 и сверить с исходными данными то, что программа прочитала.

    python build_lira.py                       собрать в out/demo_frame.lir
    python build_lira.py путь.lir --analyze    собрать и запустить расчёт
Открытые документы не трогает и существующий файл не перезаписывает.
"""
import argparse
import pathlib
import model as m
import lira_api as lira

OUT_DIR = pathlib.Path(__file__).resolve().parent / "out"


def verify(doc):
    """Прочитать таблицы из ЛИРЫ и сравнить с model.py."""
    filled = lambda cells: [i for i, c in enumerate(cells) if c.strip()]
    with lira.Tables(doc) as t:
        nodes = {int(r[0]): (float(r[1]), float(r[3])) for r in t.read(lira.NODES)}
        stiff = {int(r[0]): int(r[1]) for r in t.read(lira.ELEMENT_STIFFNESS)}
        elems = {int(r[0]): tuple(int(n) for n in r[2].split(",")) for r in t.read(lira.ELEMENTS)}
        sup = {int(r[0]): filled(r[1:8]) for r in t.read(lira.RESTRAINTS) if filled(r[1:8])}
        hin = sorted((int(r[0]), i // 7 + 1, i % 7) for r in t.read(lira.HINGES) for i in filled(r[1:15]))
    checks = {
        "узлы": nodes.keys() == m.nodes.keys() and all(
            abs(nodes[n][0] - x) < 1e-5 and abs(nodes[n][1] - z) < 1e-5 for n, (x, z) in m.nodes.items()),
        "стержни": [(stiff[e], *elems[e]) for e in sorted(elems)] == m.elements,
        "опоры": sup == {n: [0, 2] if n in m.x_fixed else [2] for n in m.supports},          # 0 = X, 2 = Z
        "шарниры": hin == sorted((e, end, 4) for e, end in m.hinges),                        # 4 = UY
    }
    for name, ok in checks.items():
        print(f"  {name}: {'совпадают' if ok else 'РАСХОЖДЕНИЕ'}")
    if not all(checks.values()):
        raise SystemExit("ЛИРА прочитала схему не так, как задано в model.py")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", type=pathlib.Path, default=OUT_DIR / "demo_frame.lir")
    ap.add_argument("--analyze", action="store_true", help="запустить расчёт и заказать CSV")
    ap.add_argument("--picture", type=pathlib.Path, help="сохранить вид схемы в EMF")
    ap.add_argument("--close", action="store_true", help="закрыть документ после сборки")
    a = ap.parse_args()
    out = a.out.resolve()
    if out.exists():
        raise SystemExit(f"{out.name} уже есть, выберите другое имя")
    text = out.with_suffix(".txt")
    if text.exists():
        raise SystemExit(f"{text.name} уже есть, выберите другое имя")
    out.parent.mkdir(parents=True, exist_ok=True)
    text.write_bytes(m.lira_text().encode("cp1251"))

    app = lira.connect()
    app.ImportFile(str(text))
    doc = app.ActiveDocument
    with lira.Tables(doc) as t:
        t.write(lira.STIFFNESSES, m.lira_stiffness_rows())     # числовые жёсткости заменяем профилями сортамента
    verify(doc)
    doc.CurrentLoadCase = 1
    doc.SetDeadWeightLoad(lira.DEAD_WEIGHT_ADD_TO_ALL, m.SELF_WEIGHT_FACTOR)
    app.StartCmd(lira.CMD_VIEW_XOZ)
    app.StartCmd(lira.CMD_FIT)
    if a.picture:
        with lira.Tables(doc) as t:
            t._new(lira.NODES).SaveInitialModelPictureEmf(str(a.picture.resolve()))
    doc.SaveAs(str(out))
    print(f"сохранено: {out.name}")
    if a.analyze:
        lira.request_csv(doc, lira.CSV_DISPLACEMENTS, lira.CSV_FORCES)
        doc.Save()
        print("расчёт запущен:", app.StartAnalysis(str(out)))
    elif a.close:
        doc.Close()


if __name__ == "__main__":
    main()
