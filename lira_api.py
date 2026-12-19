"""Тонкая обёртка над API ЛИРА-САПР 2024 (COM). Особенности API описаны в docs/lira-api.md"""
import pythoncom
from win32com.client import CastTo, VARIANT, gencache

PROGID = "LiraSapr.Application.2024"
LIRA_EXE = r"C:\Program Files (x86)\LIRA SAPR\LIRA SAPR 2024\Bin\x64\LiraSapr.exe"
NODES, ELEMENTS, RESTRAINTS, STIFFNESSES, ELEMENT_STIFFNESS, HINGES = 2, 3, 4, 9, 10, 15      # LiraTableEnum
CSV_DISPLACEMENTS, CSV_FORCES = 5, 6                                                          # LiraCsvTableEnum
DEAD_WEIGHT_ADD_TO_ALL = 32                                                                   # LiraDeadWeightLoadEnum
CMD_VIEW_XOZ, CMD_FIT = 5112, 5085                                                            # LiraCmdIdEnum


def connect():
    """Подключиться к запущенной ЛИРЕ или запустить её."""
    attr = pythoncom.LoadTypeLib(LIRA_EXE).GetLibAttr()
    gencache.EnsureModule(attr[0], attr[1], attr[3], attr[4])
    return gencache.EnsureDispatch(PROGID)


class Tables:
    """Таблицы ввода документа. При выходе удаляет созданные: каждая хранит снимок схемы и раздувает .lir."""

    def __init__(self, doc):
        self.doc = doc

    def __enter__(self):
        self.before = self.doc.AllTables.ItemCount
        return self

    def __exit__(self, *_):
        tables = self.doc.AllTables
        while tables.ItemCount > self.before:
            tables.Delete(tables.ItemCount - 1)

    def _new(self, kind):
        return CastTo(self.doc.AllTables.CreateNewItem(kind), "ILiraTable")

    def read(self, kind):
        text = self._new(kind).GetContents("")                 # пустая строка = вернуть текст с табуляцией
        return [line.split("\t") for line in text.splitlines() if line.strip()]

    def write(self, kind, text):
        table = self._new(kind)
        table.SetContents(text)
        ok, errors = table.Apply()
        if not ok:
            raise RuntimeError(f"ЛИРА не приняла таблицу {kind}: {errors}")


def request_csv(doc, *kinds):
    doc.SetGenerateCsvTables(True, VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_I4, list(kinds)))
