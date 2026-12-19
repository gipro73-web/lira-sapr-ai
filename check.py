"""Независимый расчёт плоской рамы методом перемещений. Без ЛИРЫ и без ИИ: обычная линейная алгебра.

    python check.py                 реакции, усилия, перемещения
    python check.py --lira ПАПКА    сверить с CSV ЛИРЫ (Work/<задача>.DOCS/AUTORES)

Сечения по нормам здесь не проверяются.
"""
import argparse
import math
import pathlib
import sys
import numpy as np
import model as m


def length(e):
    _, a, b = m.elements[e - 1]
    return math.dist(m.nodes[a], m.nodes[b])


def solve(x_fixed=None, self_weight=True):
    """Вернуть перемещения (м, рад), реакции и усилия в тс и тс*м.

    Усилия стержня: (N в начале, N в конце, M в начале, M в конце, M в середине); N > 0 растяжение.
    """
    x_fixed = m.x_fixed if x_fixed is None else x_fixed
    n, hinges = len(m.nodes), set(m.hinges)
    K, F, parts = np.zeros((3 * n, 3 * n)), np.zeros(3 * n), []
    for node, p in m.loads.items():
        F[3 * node - 2] -= p
    for e, (s, a, b) in enumerate(m.elements, 1):
        (x1, z1), (x2, z2) = m.nodes[a], m.nodes[b]
        l = length(e)
        c, sn, ea, ei = (x2 - x1) / l, (z2 - z1) / l, m.stiffness[s][0] / l, m.stiffness[s][1]
        q, r = 12 * ei / l**3, 6 * ei / l**2
        k = np.array([[ea, 0, 0, -ea, 0, 0], [0, q, r, 0, -q, r], [0, r, 4 * ei / l, 0, -r, 2 * ei / l],
                      [-ea, 0, 0, ea, 0, 0], [0, -q, -r, 0, q, -r], [0, r, 2 * ei / l, 0, -r, 4 * ei / l]])
        w = m.stiffness[s][2] * m.SELF_WEIGHT_FACTOR if self_weight else 0.0      # тс/м, вниз
        p = np.array([-w * sn / 2, -w * c / 2, -w * c * l / 12, -w * sn / 2, -w * c / 2, w * c * l / 12]) * l
        for end, i in ((1, 2), (2, 5)):                        # шарнир: исключаем поворот конца стержня
            if (e, end) in hinges and k[i, i] > 1e-9:
                p = p - k[:, i] * p[i] / k[i, i]
                k = k - np.outer(k[:, i], k[i, :]) / k[i, i]
        R = np.array([[c, sn, 0], [-sn, c, 0], [0, 0, 1]])
        T = np.block([[R, np.zeros((3, 3))], [np.zeros((3, 3)), R]])
        dof = [3 * a - 3, 3 * a - 2, 3 * a - 1, 3 * b - 3, 3 * b - 2, 3 * b - 1]
        K[np.ix_(dof, dof)] += T.T @ k @ T
        F[dof] += T.T @ p
        parts.append((k, T, dof, p, w * c * l * l / 8))
    fixed = {3 * i - 2 for i in m.supports} | {3 * i - 3 for i in x_fixed}
    # узел, где все стержни примыкают шарнирно (конёк), не имеет жёсткости на поворот: поворот закрепляем
    fixed |= {3 * i - 1 for i in m.nodes if K[3 * i - 1, 3 * i - 1] < 1e-6}
    free = [i for i in range(3 * n) if i not in fixed]
    U = np.zeros(3 * n)
    U[free] = np.linalg.solve(K[np.ix_(free, free)], F[free])
    reactions = K @ U - F
    forces = []
    for k, T, dof, p, sag in parts:
        f = k @ T @ U[dof] - p
        forces.append(tuple(float(v) for v in (-f[0], f[3], -f[2], f[5], (f[5] - f[2]) / 2 + sag)))
    return U, {i: (float(reactions[3 * i - 3]), float(reactions[3 * i - 2])) for i in m.supports}, forces


def compare_with_lira(folder):
    U, _, forces = solve()
    def rows(kind):
        f = next(pathlib.Path(folder).glob(f"tbl*.{kind}_1.csv"))
        return [line.split(";") for line in f.read_bytes().decode("latin-1").splitlines()]
    F, D = {}, {}
    for r in rows(6):
        try: F[int(r[5]), int(r[6])] = float(r[7]), float(r[9])
        except (ValueError, IndexError): pass
    for r in rows(5):
        try: D[int(r[4])] = float(r[5]), float(r[7])
        except (ValueError, IndexError): pass
    last = max(k for _, k in F)                                # номер сечения в конце стержня
    F = {(e, 1 if k == 1 else 2): v for (e, k), v in F.items() if k in (1, last)}
    assert len(F) == 2 * len(m.elements) and len(D) == len(m.nodes), "в CSV не все стержни или узлы"
    dn = max(abs(F[e, k][0] - f[k - 1]) for e, f in enumerate(forces, 1) for k in (1, 2))
    dm = max(abs(abs(F[e, k][1]) - abs(f[k + 1])) for e, f in enumerate(forces, 1) for k in (1, 2))
    du = max(abs(D[i][k] - 1000 * U[3 * i - 3 + k]) for i in m.nodes for k in (0, 1))
    ok = dn < 0.01 and dm < 0.01 and du < 0.05
    print(f"ЛИРА и независимый расчёт: dN = {dn:.5f} тс, dM = {dm:.5f} тс*м, перемещения {du:.5f} мм: {'совпадают' if ok else 'РАСХОЖДЕНИЕ'}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lira", metavar="ПАПКА")
    a = ap.parse_args()
    if a.lira:
        return compare_with_lira(a.lira)
    U, R, forces = solve()
    for i, (x, z) in R.items():
        print(f"  опора в узле {i}: X = {x:6.3f} тс, Z = {z:6.3f} тс")
    print(f"  сумма Z = {sum(z for _, z in R.values()):.3f} тс")
    for e, (n1, n2, m1, m2, mid) in enumerate(forces, 1):
        print(f"  стержень {e}: N = {n1:7.3f} / {n2:7.3f} тс, M = {m1:7.3f} / {m2:7.3f}, в середине {mid:7.3f} тс*м")
    z = max(m.nodes, key=lambda i: abs(U[3 * i - 2]))
    print(f"  наибольшее вертикальное перемещение {abs(U[3 * z - 2]) * 1000:.2f} мм в узле {z}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
