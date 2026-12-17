"""Export the simulator's floe tiles or one measured-only ice underside."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from scene import DATES, grid, mesh, source


def measured_obj(path, x, y, draft):
    """Keep the same diagonal and winding as scene.mesh, without extrapolation."""
    valid = (draft >= 0) & (draft <= 18)
    j, i = np.nonzero(valid)
    vertex = np.zeros(draft.shape, dtype=np.int32)
    vertex[j, i] = np.arange(1, len(i) + 1)
    a, b = vertex[:-1, :-1], vertex[1:, :-1]
    c, d = vertex[:-1, 1:], vertex[1:, 1:]
    count = 0
    with path.open("x") as out:
        np.savetxt(out, np.column_stack([x[i], y[j], -draft[j, i]]), "v %.3f %.3f %.3f")
        for corners in ((a, b, c), (b, d, c)):
            faces = np.stack(corners, axis=-1).reshape(-1, 3)
            faces = faces[(faces > 0).all(axis=1)]
            np.savetxt(out, faces, "f %d %d %d")
            count += len(faces)
    return count


def export(data, date, folder, measured_only=False):
    if measured_only:
        x, y, draft = source(data, date)
        folder.mkdir(parents=True)
        count = measured_obj(folder / "ice-measured.obj", x, y, draft)
        print(f"ice-measured.obj  {count} triangles")
    else:
        x, y, draft = grid(data, date)
        folder.mkdir(parents=True)
        root = ET.fromstring('<sdf version="1.10"><model name="floe"><static>true</static>'
                             '<link name="ice"/></model></sdf>')
        link = root.find("model/link")
        mesh(link, folder, x, y, draft)
        ET.ElementTree(root).write(folder / "model.sdf")
        print(f"model.sdf  {len(link)} tiles  {2*(len(x)-1)*(len(y)-1)} triangles")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("date", choices=DATES)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--measured-only", action="store_true", help="single OBJ, leave unobserved areas open")
    export(**vars(parser.parse_args()))
