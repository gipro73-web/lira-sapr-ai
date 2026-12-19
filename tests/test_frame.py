"""Проверки без ЛИРЫ: равновесие, ручные формулы и состав текстового файла. Запуск: python -m unittest discover tests"""
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import check  # noqa: E402
import model  # noqa: E402


class FrameTests(unittest.TestCase):
    def test_equilibrium(self):
        _, reactions, _ = check.solve()
        weight = sum(model.stiffness[s][2] * check.length(e) for e, (s, _, _) in enumerate(model.elements, 1))
        total = sum(model.loads.values()) + weight * model.SELF_WEIGHT_FACTOR
        self.assertAlmostEqual(sum(z for _, z in reactions.values()), total, places=8)
        self.assertAlmostEqual(sum(x for x, _ in reactions.values()), 0, places=8)

    def test_simple_beam_point_load(self):
        with mock.patch.multiple(model, nodes={1: (0, 0), 2: (3, 0), 3: (6, 0)}, elements=[(1, 1, 2), (1, 2, 3)],
                                 hinges=[], supports=[1, 3], x_fixed=[1], loads={2: 2.0}):
            u, reactions, forces = check.solve(self_weight=False)
        self.assertAlmostEqual(reactions[1][1], 1.0, places=8)
        self.assertAlmostEqual(abs(forces[0][3]), 2.0 * 6 / 4, places=8)                          # PL/4
        self.assertAlmostEqual(-u[4], 2.0 * 6**3 / (48 * model.stiffness[1][1]), places=8)        # PL^3/48EI

    def test_simple_beam_self_weight(self):
        with mock.patch.multiple(model, nodes={1: (0, 0), 2: (6, 0)}, elements=[(1, 1, 2)],
                                 hinges=[], supports=[1, 2], x_fixed=[1], loads={}):
            _, _, forces = check.solve()
        q = model.stiffness[1][2] * model.SELF_WEIGHT_FACTOR
        self.assertAlmostEqual(abs(forces[0][4]), q * 6**2 / 8, places=8)                         # qL^2/8

    def test_hinges_carry_no_moment(self):
        _, _, forces = check.solve()
        for element, end in model.hinges:
            self.assertAlmostEqual(forces[element - 1][1 + end], 0, places=8)

    def test_text_file_uses_nodal_load_code_zero(self):
        text = model.lira_text()
        text.encode("cp1251")
        rows = [r.split() for r in text.split("( 6/")[1].split(")")[0].splitlines() if r.strip()]
        self.assertEqual(len(rows), len(model.loads))
        self.assertTrue(all(r[1] == "0" for r in rows))

    def test_matches_saved_lira_results(self):
        folder = pathlib.Path(__file__).resolve().parent.parent / "results" / "lira"
        self.assertEqual(check.compare_with_lira(folder), 0)

    def test_comparison_notices_a_changed_load(self):
        folder = pathlib.Path(__file__).resolve().parent.parent / "results" / "lira"
        with mock.patch.dict(model.loads, {6: model.loads[6] + 0.1}):
            self.assertEqual(check.compare_with_lira(folder), 1)


if __name__ == "__main__":
    unittest.main()
