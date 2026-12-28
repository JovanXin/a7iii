"""How close does a three-stage look (matrix, curve, 405-point table, the recipe of the public repository's
"Arrivederci Cinema" port) come to a .cube, against Film Sims 3D as our look tool fills it?

The three-stage fit is rewritten here from the description of src/arrivederci_cinema/fit_cube_a7m3.py (GPL-3.0,
abetllacer/a7iii-mods-private, branch feature/arrivederci-live-a7m3); none of their code is run or imported.
Camera model and Film Sims 3D fit: our tools/looks (camlooks).

    ~/a7iii-mods/tools/looks/.venv/bin/python -B measure.py [scratch folder]
"""
import hashlib, sys, tempfile
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path.home() / "a7iii-mods/tools/looks"))
from camlooks import cube as cubes, fit, model as m, table
from camlooks.colour import colour_error, gamut_matrix, slog3, slog3_inverse, trilinear

AVCAM = Path.home() / "a7iii-lab/fw404/av-cam.bin"
MODS = Path.home() / "a7iii-mods/components/experimental/FilmSims3D.mod"
BASE_VA = 0x635C6000
LOOKS = (16, 19, 23, 53, 51)                      # ClassicChrome, Eterna, BleachBypass, VisionTeal, Tungsten
SPACING = (3, 3, 4, 4, 3, 3, 3, 4, 3)             # the S-Log3 curve record's knot spacing
G = gamut_matrix("S-Gamut3.Cine", "Rec.709")
CAM_PP8 = m.CAMERA_SGAMUT3_CINE                   # the camera's own matrix with Picture Profile 8 (our look tool)


def firmware():
    raw = AVCAM.read_bytes()
    rec = np.frombuffer(raw, "<u2", 109, 0x63E7D90C - BASE_VA)
    perm = np.frombuffer(raw, "<u2", 405, 0x63E6F658 - BASE_VA).astype(int)
    assert tuple(rec[96:105]) == SPACING and sorted(perm) == list(range(405))
    return rec[:96].astype(float), perm


def our_cubes(folder):
    """Five S-Log3 grades: a plain S-Log3 to Rec.709 conversion followed by one of our built-in looks."""
    looks = table.Mod(MODS.read_bytes()).looks
    g = gamut_matrix("Rec.709", "S-Gamut3.Cine")
    inv_cam = np.linalg.inv(m.CAMERA)
    for n in LOOKS:
        look = looks[n - 1]

        def grade(code, look=look):
            scene = np.maximum(slog3_inverse(code) @ np.linalg.inv(g).T, 0)
            base = m.standard_picture(m.standard_tone(scene * fit.GREY_STANDARD / 0.18))
            v = np.nan_to_num(m.standard_undo(base), nan=0.0)
            light = m.standard_light(np.clip(v, 0, 1)) @ inv_cam.T
            return m.look_picture(np.maximum(light, 0), look, "photo")

        path = folder / f"{look.name}.cube"
        cubes.write(path, grade, 33, look.name)
        yield look.name, cubes.parse(path.read_text(), look.name)


# ------------------------------------------------ the three-stage fit, as they describe it

def ycc(rgb):                                     # 8-bit style Y, Cb, Cr (Rec.709)
    y = rgb @ [0.2126, 0.7152, 0.0722]
    return np.stack([y, (rgb[..., 2] - y) / 1.8556, (rgb[..., 0] - y) / 1.5748], -1) * 255


def rgb_of(c):
    y, cb, cr = np.moveaxis(c / 255, -1, 0)
    return np.clip(np.stack([y + 1.5748 * cr, y - 0.187324 * cb - 0.468124 * cr, y + 1.8556 * cb], -1), 0, 1)


def positions(c):                                 # their assumption: evenly spaced steps of 64 (Y) and 32 (Cb, Cr)
    return np.stack([np.clip(c[..., 0], 0, 255.999) / 64,
                     np.clip(c[..., 1] + 128, 0, 255.999) / 32, np.clip(c[..., 2] + 128, 0, 255.999) / 32], -1)


def train_set():
    checker = np.array([[115, 82, 68], [194, 150, 130], [98, 122, 157], [87, 108, 67], [133, 128, 177], [103, 189, 170],
                        [214, 126, 44], [80, 91, 166], [193, 90, 99], [94, 60, 108], [157, 188, 64], [224, 163, 46],
                        [56, 61, 150], [70, 148, 73], [175, 54, 60], [231, 199, 31], [187, 86, 149], [8, 133, 161],
                        [243, 243, 242], [200, 200, 200], [160, 160, 160], [122, 122, 121], [85, 85, 85], [52, 52, 52]]) / 255
    lin = np.where(checker <= 0.04045, checker / 12.92, ((checker + 0.055) / 1.055) ** 2.4)
    sg = np.maximum(lin @ np.linalg.inv(G).T, 0)
    pts = [sg * e for e in (0.25, 0.5, 1, 1.8, 3)]
    w = [np.full(24, 3.0 if e == 1 else 1.5) for e in (0.25, 0.5, 1, 1.8, 3)]
    pts.append(np.geomspace(0.002, 5, 48)[:, None] * np.ones(3)); w.append(np.full(48, 4.0))
    a = np.linspace(0.12, 0.76, 7)
    u = np.stack(np.meshgrid(a, a, a, indexing="ij"), -1).reshape(-1, 3)
    pts.append(np.maximum(slog3_inverse(u), 0)); w.append(np.ones(len(u)))
    return np.vstack(pts), np.concatenate(w)      # linear S-Gamut3.Cine, 0.18 = grey


def smooth_penalty():
    L = np.zeros((405, 405))
    at = np.arange(405).reshape(5, 9, 9)
    for axis in range(3):
        a = np.moveaxis(at, axis, 0)
        for i, j in zip(a[:-1].ravel(), a[1:].ravel()):
            L[i, i] += 0.15; L[j, j] += 0.15; L[i, j] -= 0.15; L[j, i] -= 0.15
    return L


def their_fit(cube, stock_y, free_white):
    knot_lin = np.maximum(slog3_inverse(stock_y / 65535), 0)
    for i in range(1, 96):
        if knot_lin[i] <= knot_lin[i - 1]:
            knot_lin[i] = knot_lin[i - 1] * 1.08 + 1e-4
    target_of = lambda x: np.clip(cube.sample(slog3(x)), 0, 1)
    y = target_of(knot_lin[:, None] * np.ones(3)) @ [0.2126, 0.7152, 0.0722]
    gamma = np.round(np.maximum.accumulate(np.clip(y, 0, 1)) * 65535)
    curve = lambda x: np.interp(np.clip(x, 0, knot_lin[-1]), knot_lin, gamma / 65535)
    X, W = train_set()
    Y = target_of(X)
    if free_white:
        unpack = lambda p: p.reshape(3, 3); p = G.ravel().copy()
    else:
        unpack = lambda p: np.column_stack([p.reshape(3, 2), 1 - p.reshape(3, 2).sum(1)]); p = G[:, :2].ravel().copy()
    res = lambda p: ((curve(np.maximum(X @ unpack(p).T, 0)) - Y) * np.sqrt(W)[:, None]).ravel()
    lam, r = 1e-2, res(p)
    for _ in range(20):
        J = np.stack([(res(p + 1e-4 * e) - r) / 1e-4 for e in np.eye(len(p))], 1)
        step = np.linalg.solve(J.T @ J + lam * np.eye(len(p)), -J.T @ r)
        r2 = res(p + step)
        if r2 @ r2 < r @ r and np.abs(unpack(p + step)).max() <= 3.5:
            p, r, lam = p + step, r2, max(1e-5, lam / 2)
        else:
            lam = min(1e3, lam * 4)
    q = np.round(unpack(p) * 1024)
    if not free_white:
        q[np.diag_indices(3)] += 1024 - q.sum(1)
    mat = q / 1024
    c_in = ycc(curve(np.maximum(X @ mat.T, 0)))
    at = positions(c_in)
    low = np.minimum(np.floor(at).astype(int), [3, 7, 7])
    f = at - low
    A = np.zeros((len(X), 405))
    for corner in np.ndindex(2, 2, 2):
        idx = (low + corner) @ [81, 9, 1]
        A[np.arange(len(X)), idx] += np.where(corner, f, 1 - f).prod(1)
    H = (A * W[:, None]).T @ A + 0.25 * np.eye(405) + smooth_penalty()
    d = np.linalg.solve(H, (A * W[:, None]).T @ (ycc(Y) - c_in))
    delta = np.clip(np.round(d), -62, 61).reshape(5, 9, 9, 3)
    return dict(mat=mat, curve=curve, gamma=gamma, delta=delta)


def their_model(t, sg):
    """What their fitter believes the camera shows for linear S-Gamut3.Cine values."""
    c = ycc(t["curve"](np.maximum(sg @ t["mat"].T, 0)))
    c = c + trilinear(t["delta"], positions(c))
    return rgb_of(np.clip(c, [0, -128, -128], [255, 127, 127]))


def our_model(t, scene, colour, keep_camera_matrix=False):
    """The same three tables in the camera as our look tool models it (movie side). Their matrix takes the place of
    the camera's matrix, so it works on the sensor's colours, unless keep_camera_matrix."""
    sensor = (scene * fit.ONE + fit.BLACK) @ np.linalg.inv(G @ CAM_PP8).T      # before the camera's matrix
    mat = t["mat"] @ CAM_PP8 if keep_camera_matrix else t["mat"]
    mat = np.round(mat * 1024) / 1024
    v = np.clip(sensor @ mat.T, 0, 8191)
    v = m.curve(v, t["gamma"], SPACING)
    return m.finish(v, colour, t["delta"], m.MOVIE)


def stats(a, b, w=None):
    e = colour_error(a, b)
    return e.mean(), np.percentile(e, 95), e.max()


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp())
    folder.mkdir(parents=True, exist_ok=True)
    stock_y, _ = firmware()
    scene_model = fit.SLog3(None)
    rows = {}
    for name, cube in our_cubes(folder):
        ours = fit.fit(cube, "slog3")
        values, target, _, _ = ours.scene.samples(np.random.default_rng(1), 6000)
        sg = np.maximum(np.minimum(values, (fit.FULL - fit.BLACK) / fit.ONE) @ np.linalg.inv(G).T, 0)
        t = their_fit(cube, stock_y, free_white=True)         # what their tool does for a user's own cube
        keep = dict(rows=None)
        r = {"Film Sims 3D, as our tool fills it": stats(ours.camera(values, "live"), target),
             "three-stage, by their own model": stats(their_model(t, sg), target)}
        for label, colour in (("exact colour numbers", m.recode(m.NEUTRAL)), ("Standard colour numbers", m.recode(m.STANDARD))):
            r[f"three-stage in our camera model, {label}"] = stats(our_model(t, values, colour), target)
        r["three-stage, camera matrix put back (not what they do)"] = stats(our_model(t, values, m.recode(m.NEUTRAL), True), target)
        rows[name] = r
        print(name)
        for k, (a, p, x) in r.items():
            print(f"    {k:58s} mean {a:5.2f}   95% {p:5.2f}   worst {x:5.1f}")
    print("average of the five")
    for k in next(iter(rows.values())):
        a, p, x = np.mean([r[k] for r in rows.values()], 0)
        print(f"    {k:58s} mean {a:5.2f}   95% {p:5.2f}   worst {x:5.1f}")


if __name__ == "__main__":
    main()
