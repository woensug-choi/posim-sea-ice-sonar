"""Render a recorded pose in the native POSIM scene with observer cameras."""
import argparse
import os
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np


def shaded_mesh(path, output):
    # Keep the simulation triangles and supply normals for camera lighting.
    lines = path.read_text().splitlines()
    v = np.array([line.split()[1:] for line in lines if line.startswith("v ")], float)
    f = np.array([line.split()[1:] for line in lines if line.startswith("f ")], int) - 1
    normal = np.zeros_like(v)
    a, b, c = v[f].transpose(1, 0, 2)
    cross = np.cross(b-a, c-a)
    for face in f.T:
        np.add.at(normal, face, cross)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    with (output / path.name).open("w") as stream:
        stream.write("mtllib floe.mtl\no ice\n")
        np.savetxt(stream, v, "v %.3f %.3f %.3f")
        np.savetxt(stream, normal, "vn %.6f %.6f %.6f")
        stream.write("usemtl ice\n")
        np.savetxt(stream, np.repeat(f+1, 2, axis=1), "f %d//%d %d//%d %d//%d")
    return str((output / path.name).resolve())


def capture(folder, output, time, clear=False):
    ET.register_namespace("gz", "http://gazebosim.org")
    tree = ET.parse(folder / "world.sdf")
    world = tree.getroot().find("world")
    rov = world.find("model[@name='bluerov2_heavy_multibeam_sonar']")
    log = np.loadtxt(folder / "nav.txt")
    sample = log[np.argmin(abs(log[:, 0]-time))]
    x, y, z = sample[9:12]
    print("Replaying pose", sample[0], sample[9:15])
    rov.find("pose").text = " ".join(map(str, sample[9:15]))
    ET.SubElement(rov, "static").text = "true"
    for plugin in list(rov.findall("plugin")):
        rov.remove(plugin)
    water = world.find("plugin[@name='posim::Underwater']")
    for plugin in list(world.findall("plugin")):
        if plugin.get("name") not in ("gz::sim::systems::Sensors", "gz::sim::systems::Physics"):
            world.remove(plugin)
    if water is None:
        scene = world.find("scene")
        ET.SubElement(scene, "background").text = "0.025 0.14 0.21 1"
        ET.SubElement(scene, "ambient").text = "0.20 0.27 0.34 1"
    if not clear and water is not None:
        world.append(water)
    elif not clear:
        # POSIM 1.2.0 settings 6–10 are haze, absorption, sun fading, caustics and specks.
        world.append(ET.fromstring(f"""<plugin name="posim::Underwater"
            filename="/opt/posim_ws/install/lib/posim_underwater.so">
          <session_nonce>iceview_{os.getpid()}</session_nonce>
          <initial_settings>1 0 1 1 0 0 1 0 0 0 1 10 5</initial_settings>
        </plugin>"""))
        # Open-water pixels need a distant surface for POSIM haze and specks.
        backdrop = ET.fromstring(f"""<model name="open_water"><static>true</static>
          <pose>{x} {y} {z} 0 0 0</pose><link name="backdrop"/></model>""")
        for name, offset, size in [
                ("west", "-49 0 0", "0.1 102 102"),
                ("north", "0 49 0", "102 0.1 102"),
                ("bottom", "0 0 -49", "102 102 0.1")]:
            backdrop.find("link").append(ET.fromstring(f"""<visual name="{name}">
              <pose>{offset} 0 0 0</pose><geometry><box><size>{size}</size></box></geometry>
              <material><ambient>0 0 0 1</ambient><diffuse>0 0 0 1</diffuse>
              <specular>0 0 0 1</specular></material></visual>"""))
        world.append(backdrop)
    output.mkdir(exist_ok=False)
    (output / "floe.mtl").write_text("newmtl ice\nKa 0.12 0.29 0.38\nKd 0.5 0.8 0.95\nKs 0 0 0\n")
    for visual in world.find("model[@name='floe']").iter("visual"):
        uri = visual.find(".//uri")
        if visual.find("material") is not None:
            uri.text = str((folder / uri.text).resolve(strict=True))
        else:
            uri.text = shaded_mesh(folder / uri.text, output)
            visual.append(ET.fromstring("""<material><ambient>0.22 0.51 0.61 1</ambient>
                <diffuse>0.57 0.90 0.98 1</diffuse></material>"""))
    if water is None:
        for name, direction, color in [("ice", "0.7 -0.4 0.4", "0.52 0.68 0.81"),
                                       ("key", "-0.4 0.6 -0.9", "1 1 1")]:
            world.append(ET.fromstring(f"""<light type="directional" name="{name}">
              <direction>{direction}</direction><diffuse>{color} 1</diffuse>
              <specular>0.2 0.2 0.2 1</specular><cast_shadows>false</cast_shadows></light>"""))
    for name, dx, dy, dz, pitch, fov in [
            ("floe", .83, -.86, -.18, -.36, 1.23),
            ("survey", .86, -.59, .05, -.175, 1.23),
            ("mount", .70, -.64, .49, .41, 1.04)]:
        world.append(ET.fromstring(f"""<model name="camera_{name}"><static>true</static>
          <pose>{x+dx} {y+dy} {z+dz} 0 {pitch} {np.arctan2(-dy,-dx)}</pose>
          <link name="observer"><sensor type="camera" name="{name}">
          <topic>/view/{name}</topic><always_on>true</always_on><update_rate>1</update_rate>
          <camera><horizontal_fov>{fov}</horizontal_fov>
          <image><width>1440</width><height>960</height><format>R8G8B8</format></image>
          <clip><near>0.025</near><far>90</far></clip>
          <save enabled="true"><path>{output.resolve()}</path></save>
          </camera></sensor></link></model>"""))
    tree.write(output / "view.sdf")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("time", type=float)
    parser.add_argument("--clear", action="store_true", help="omit underwater rendering")
    capture(**vars(parser.parse_args()))
