"""Build an upward-looking POSIM Heavy and a floe-fixed survey in Gazebo."""
import argparse
import os
import shutil
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

ET.register_namespace("gz", "http://gazebosim.org")
MOUNT = .143  # Radiating center above base_link, clear of the 136.8 mm rails.
DATES = ("20200107", "20200505")
EDGE_BOUNDS = {"near": (-17, 13, -8, 27), "far": (-21, 21, -27, 8),
               "wide": (-17, 13, -8, 49)}


def waypoints(date, check=False):
    # X is the direction of travel in the simulator. Rotate the entire January
    # scene +90 degrees back to the field frame when exporting results.
    rows = []
    for i, y in enumerate(np.arange(-276, 277, 23)):
        x = np.sqrt(300**2 - y**2) * (-1)**i
        rows.extend([(-x, y, -20.19, -1), (x, y, -20.19, i)])
    if date == "plate":
        rows = [(-8, 0, -20.19, -1), (8, 0, -20.19, 0),
                (8, 3, -20.19, -1), (-8, 3, -20.19, 1)]
    if check:
        rows = [(-22, -11, -20.19, -1), (22, -11, -20.19, 0),
                (22, 12, -20.19, -1), (-22, 12, -20.19, 1)]
    return np.array(rows)


def heavy(sdf, start, speed, ray_skips=1, camera=False):
    model = ET.parse(sdf).getroot().find("model")
    model.find("pose").text = " ".join(map(str, start[:3])) + " 0 0 0"
    # Direct thrust commands replace the competing SITL bridge.
    base = model.find("link[@name='base_link']")
    base.remove(base.find("sensor"))
    if camera:
        # Gazebo 10 needs a rendering sensor to initialize the underwater scene
        # when the custom sonar is the only other sensor. Keep the original RGB
        # view on the base without adding mass or feeding it into navigation.
        rgb = model.find("link[@name='camera_link']/sensor")
        ET.SubElement(rgb, "pose").text = model.findtext("link[@name='camera_mount_link']/pose")
        rgb.find("always_on").text = "true"
        base.append(rgb)
    for name in ("ArduPilotPlugin", "posim::Gnss", "gz::sim::systems::OdometryPublisher",
                 "gz::sim::systems::JointStatePublisher", "gz::sim::systems::Imu"):
        model.remove(model.find(f"plugin[@name='{name}']"))
    for item in ("gnss", "camera", "camera_mount"):
        for tag in ("link", "joint"):
            model.remove(model.find(f"{tag}[@name='{item}_{tag}']"))
    link = model.find("link[@name='sonar_link']")
    link.find("pose").text = f"0 0 {MOUNT} 0 {-np.pi/2} 0"
    # In this orientation mesh X points up. Fit the stem inside the central
    # housing, preserving the head diameter. Only the cap displaces extra water.
    link.find("visual/pose").text = "-0.014 0 0 0 0 0"
    link.find("visual/geometry/mesh/scale").text = "0.475 0.6 0.6"
    collision = link.find("collision")
    collision.find("pose").text = f"-0.006 0 0 0 {np.pi/2} 0"
    geometry = collision.find("geometry")
    geometry.remove(geometry.find("mesh"))
    geometry.append(ET.fromstring(
        "<cylinder><radius>0.03835</radius><length>0.030</length></cylinder>"))
    sensor = link.find("sensor")
    sensor.find("update_rate").text = "9.37"
    mb = sensor.find("{http://gazebosim.org}multibeam_sonar")
    for axis, width, count, n in [("horizontal", 120, "beams", 480), ("vertical", 3, "rays", 3)]:
        scan = mb.find("ray/scan/" + axis)
        scan.find(count).text = str(n)
        scan.find("min_angle").text = str(-np.deg2rad(width/2))
        scan.find("max_angle").text = str(np.deg2rad(width/2))
    mb.find("ray/range/max").text = "70"
    for name, value in dict(verticalFOV=3, sonarFreq=240000, soundSpeed=1436,
                            bandwidth=2000, maxDistance=70, raySkips=ray_skips, writeLog="false",
                            debugFlag="false", frameName="upward_sonar").items():
        mb.find("spec/" + name).text = str(value)
    plugin = ET.SubElement(model, "plugin", name="Guide", filename="libguide.so")
    ET.SubElement(plugin, "speed").text = str(speed)
    return model


def hole_draft(x, y, draft):
    """Interpolate at (0, 0) on the same two triangles used by mesh()."""
    i, j = (max(0, np.searchsorted(axis, 0.) - 1) for axis in (x, y))
    u = -x[i] / (x[i+1] - x[i])
    v = -y[j] / (y[j+1] - y[j])
    (a, b), (c, d) = draft[j:j+2, i:i+2]
    if u + v <= 1:
        return a * (1-u-v) + b * u + c * v
    return d * (u+v-1) + b * (1-v) + c * (1-u)


def attach_tether(model, path, sdf, draft):
    """Translate the POSIM winch and its line outlet together to the hole."""
    guide = sdf.find(".//model[@name='guide']")
    cable = sdf.find(".//plugin[@name='posim::TetherSystem']")
    if guide is None or cable is None:
        raise ValueError("Expected the POSIM ice_survey tether template")
    mount = np.fromstring(guide.findtext("pose"), sep=" ")
    anchor = np.fromstring(cable.findtext("anchor"), sep=" ")
    if anchor[2] >= mount[2]:
        raise ValueError("Use an updated ice_survey template with the outlet below the ice mount.")
    shift = np.array([0., 0., -draft]) - mount[:3]
    mount[:3] += shift
    anchor += shift
    guide.find("pose").text = " ".join(map(str, mount))
    offset = np.fromstring(cable.findtext("attachment"), sep=" ")
    limit = float(cable.findtext("max_length"))
    # The guide starts below the deployment hole. Keep enough line for the
    # stern at yaw zero, including when a short check starts away from the hole.
    span = np.linalg.norm(path[0, :3] + offset - anchor)
    if span > limit or np.any(np.linalg.norm(path[:, :3] - anchor, axis=1) > limit):
        raise ValueError("Survey exceeds tether reach. Use a shorter route such as --check.")
    cable.find("anchor").text = " ".join(map(str, anchor))
    cable.find("initial_length").text = str(max(span + .05, float(cable.findtext("min_length"))))
    # Research tiles only have visuals for the sonar. The separate POSIM
    # ice_survey world supplies the collision mesh for ice contact experiments.
    cable.remove(cable.find("mesh_model"))
    model.append(cable)
    return guide


def tether_view(world, model, template, assets, start):
    """Use the installed POSIM survey's body, sonar finish and underwater lighting."""
    visuals = assets / "visuals.xml"
    if not visuals.is_file():
        raise ValueError("Use the installed ice_survey template alongside its heavy/ assets.")
    appearance = ET.parse(visuals)
    for item in appearance.findall(".//uri") + appearance.findall(".//albedo_map"):
        item.text = str((assets / item.text).resolve(strict=True))
    base = model.find("link[@name='base_link']")
    base.remove(base.find("visual[@name='base_link_visual']"))
    base.extend(appearance.find("body"))
    model.find("link[@name='sonar_link']/visual").append(appearance.find("sonar/material"))

    world.remove(world.find("scene"))
    for node in template:
        if node.tag in ("scene", "light", "gui", "{http://gazebosim.org}policies"):
            world.append(node)
        elif node.tag == "plugin" and node.get("name") in (
                "gz::sim::systems::SceneBroadcaster", "gz::sim::systems::UserCommands",
                "posim::Underwater"):
            world.append(node)
    water = world.find("plugin[@name='posim::Underwater']")
    water.set("filename", os.getenv("POSIM_UNDERWATER_PLUGIN", water.get("filename")))
    # The research survey starts at a different position from the short POSIM demo.
    x, y, z = start[:3]
    camera = world.find("gui/plugin[@filename='MinimalScene']/camera_pose")
    camera.text = f"{x-1.2} {y-1.5} {z-.4} 0 -.20 .896"


def survey_cameras(world, robot):
    """Two rendered views of the same physics scene and sonar target."""
    base = robot.find("link[@name='base_link']")
    rgb = base.find("sensor[@type='camera']")
    rgb.find("pose").text = f"0.19 0 0.067 0 {-np.deg2rad(25)} 0"
    rgb.find("topic").text = "/ice/onboard"
    rgb.find("update_rate").text = "10"
    for tag, value in [("image/width", 720), ("image/height", 405), ("clip/far", 70)]:
        rgb.find("camera/" + tag).text = str(value)
    base.append(ET.fromstring("""<sensor type="camera" name="observer">
        <pose>0.93 -0.87 -0.19 0 -0.37 2.39</pose>
        <topic>/ice/observer</topic><update_rate>10</update_rate><always_on>true</always_on>
        <camera><horizontal_fov>1.19</horizontal_fov>
          <image><width>960</width><height>768</height><format>R8G8B8</format></image>
          <clip><near>0.025</near><far>70</far></clip>
        </camera></sensor>"""))
    scene = world.find("scene")
    ET.SubElement(scene, "ambient").text = ".33 .44 .56 1"
    ET.SubElement(scene, "background").text = ".015 .085 .135 1"
    for name, direction, color in [("bounce", ".8 .28 .6", ".56 .72 .78"),
                                   ("sky", "-.3 .2 -1", ".72 .84 .93")]:
        world.append(ET.fromstring(f"""<light type="directional" name="{name}">
            <direction>{direction}</direction><diffuse>{color} 1</diffuse>
            <cast_shadows>false</cast_shadows></light>"""))
    world.append(ET.fromstring("""<plugin name="posim::Underwater"
        filename="/opt/posim_ws/install/lib/posim_underwater.so">
        <session_nonce>ice_survey</session_nonce>
        <initial_settings>1 0 1 1 0 0 1 0 0 0 1 10 5</initial_settings></plugin>"""))


def plate(link):
    # Draft 2 m with a 2 m deeper rectangle on port, clear of the center ray.
    for name, pose, size in [("flat", "0 0 -1.5", "100 100 1"),
                             ("keel", "0 6 -3", "6 4 2")]:
        link.append(ET.fromstring(f"""<visual name="{name}"><pose>{pose} 0 0 0</pose>
          <geometry><box><size>{size}</size></box></geometry></visual>"""))


def source(data, date):
    with np.load(data / (date + ".npz")) as f:
        x, y, z = f["x"], f["y"], f["draft"]
    if date == DATES[0]:
        x, y, z = y, -x[::-1], z[:, ::-1].T
    return x, y, z


def grid(data, date):
    x, y, z = source(data, date)
    # Predeclared 2 m clearance and nonnegative draft. Extend only the
    # simulated surface across voids. Evaluation always uses the source mask.
    valid = (z >= 0) & (z <= 18)
    from scipy.ndimage import distance_transform_edt
    nearest = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    return x, y, z[tuple(nearest)]


def mesh(link, folder, x, y, draft, shade=False):
    if shade:
        # Differentiate across tile boundaries so the lighting has no seams.
        dy, dx = np.gradient(-draft, y, x)
        normals = np.stack([dx, dy, -np.ones_like(dx)], axis=2)
        normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    # Downward normals. Tile the mesh so the renderer can cull distant triangles.
    for j in range(0, len(y)-1, 100):
        for i in range(0, len(x)-1, 100):
            xx, yy = np.meshgrid(x[i:i+101], y[j:j+101])
            zz = -draft[j:j+101, i:i+101]
            name = f"ice_{i}_{j}"
            coords = np.stack([xx, yy, zz], axis=2)
            n = xx.shape[1]
            k = np.arange(xx.size).reshape(xx.shape)[:-1, :-1].ravel()+1
            with (folder / (name + ".obj")).open("w") as f:
                np.savetxt(f, coords.reshape(-1, 3), "v %.3f %.3f %.3f")
                faces = np.column_stack([k, k+n, k+1, k+n, k+n+1, k+1]).reshape(-1, 3)
                if shade:
                    tile = normals[j:j+101, i:i+101].reshape(-1, 3)
                    np.savetxt(f, tile, "vn %.6f %.6f %.6f")
                    np.savetxt(f, np.repeat(faces, 2, axis=1), "f %d//%d %d//%d %d//%d")
                else:
                    np.savetxt(f, faces, "f %d %d %d")
            link.append(ET.fromstring(f"""<visual name="{name}">
                <geometry><mesh><uri>{name}.obj</uri></mesh></geometry></visual>"""))


def scene(sdf, date, folder, data, flight=False, check=False, pilot=None, ray_skips=1,
          current=None, compensate_current=False, from_hole=False, adjust_depth=False,
          center_first=False, rtf=None, edge_probe=None, decision_m=None, tether=None,
          sensors=False):
    if sensors and (date != DATES[1] or any((pilot, flight, check, from_hole, edge_probe,
                                            current, tether)) or ray_skips != 1):
        raise ValueError("--sensors needs the 20200505 sensor transect with ray-skips 1")
    if decision_m is not None and (edge_probe != "near" or decision_m not in (1, 4)):
        raise ValueError("--decision-m requires the short near probe")
    if edge_probe is not None and (edge_probe not in EDGE_BOUNDS or date != DATES[1]
            or current is None or not compensate_current or pilot is not None
            or check or flight or from_hole or center_first or adjust_depth):
        raise ValueError("--edge-probe requires 20200505 --current --compensate-current alone")
    if center_first and not adjust_depth:
        raise ValueError("--center-first requires --adjust-depth")
    if adjust_depth and (date != DATES[1] or pilot not in ("fixed", "width", "adaptive")
                         or check or flight or not from_hole or current is None or not compensate_current):
        raise ValueError("--adjust-depth requires 20200505 fixed/width/adaptive --from-hole --current --compensate-current")
    if from_hole and not adjust_depth and (date != DATES[1] or pilot not in (None, "fixed", "width", "adaptive")
                      or check or (flight and pilot) or current is not None):
        raise ValueError("--from-hole requires 20200505 full survey or fixed/width/adaptive pilot without current")
    if compensate_current and current is None:
        raise ValueError("--compensate-current requires --current")
    if current is not None and not adjust_depth and not edge_probe and (date != "20200505" or flight or
                                not (pilot == "fixed" or (check and pilot is None))):
        raise ValueError("--current requires 20200505 and --check, --pilot fixed or compensated --edge-probe")
    folder.mkdir(exist_ok=False, parents=True)
    if adjust_depth:
        (folder / "adjust-depth").touch()
    if current is not None:
        shutil.copyfile(current, folder / "current.txt")
        if compensate_current:
            (folder / "compensate").touch()
    path = waypoints(date, check)
    if sensors:
        # Run into and out of the 36-second clip at survey speed.
        path = np.array([[162.8, 0., -20.19, -1], [194., 0., -20.19, 0]])
    if edge_probe:
        policy = "explore" if decision_m is None else f"explore {decision_m}"
        (folder / "policy.txt").write_text(policy + "\n")
        path = np.array([[0, 0, -20.19, -1], [decision_m or 4, 0, -20.19, 0]])
    elif pilot:
        if date != DATES[1]:
            raise ValueError("The pilot is defined in the 5 May frame")
        (folder / "policy.txt").write_text(pilot + "\n")
        path = np.array([[-60, -46, -20.19, -1], [60, -46, -20.19, 0]])
    if from_hole:
        if center_first:
            (folder / "center-first").touch()
            path = np.array([[0, 0, -20.19, -1], [60, 0, -20.19, 0]])
        else:
            path = np.vstack(([0, 0, -20.19, -1], path))
        (folder / "from-hole.txt").write_text(date + "\n")
    np.savetxt(folder / "waypoints.txt", path, fmt="%.6f %.6f %.6f %d")
    root = ET.fromstring("""<sdf version="1.10"><world name="ice">
      <physics name="physics" type="ignored"><max_step_size>0.01</max_step_size>
        <real_time_factor>0</real_time_factor></physics>
      <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
      <plugin filename="gz-sim-buoyancy-system" name="gz::sim::systems::Buoyancy">
        <uniform_fluid_density>1025</uniform_fluid_density></plugin>
      <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
        <render_engine>ogre2</render_engine></plugin>
      <plugin filename="multibeam_sonar_system" name="custom::MultibeamSonarSystem"/>
      <plugin filename="libguide.so" name="Cloud"/>
      <scene><shadows>false</shadows></scene>
      <model name="floe"><static>true</static><link name="ice"/></model>
    </world></sdf>""")
    world = root.find("world")
    robot = heavy(sdf, path[0], .55 if date == DATES[0] else .72, ray_skips,
                  camera=sensors or (tether is not None and not flight))
    world.append(robot)
    if sensors:
        survey_cameras(world, robot)
    link = world.find("model/link")
    if (sensors or tether is not None) and rtf is None:
        rtf = 1
    if rtf is not None or date == "plate" or check or pilot or edge_probe:
        world.find("physics/real_time_factor").text = str(2 if rtf is None else rtf)
    if date != "plate" and (not flight or tether is not None):
        x, y, z = grid(data, date)
        if sensors:
            rows, cols = abs(y) < 73, (x > 90) & (x < 267)
            x, y, z = x[cols], y[rows], z[np.ix_(rows, cols)]
        if check or pilot or edge_probe:
            # The pilot covers [-60,60] on each axis with a full range of padding.
            rows, cols = (abs(y) < 131, abs(x) < 131) if not check else (abs(y) < 90, abs(x) < 50)
            x, y, z = x[cols], y[rows], z[np.ix_(rows, cols)]
        if edge_probe:
            xmin, xmax, ymin, ymax = EDGE_BOUNDS[edge_probe]
            inside = np.outer((y >= ymin) & (y <= ymax), (x >= xmin) & (x <= xmax))
            z = np.where(inside, np.maximum(z, 1.), 0.)
    if tether is not None:
        draft = 2. if date == "plate" else hole_draft(x, y, z)
        template = ET.parse(tether).find("world")
        world.append(attach_tether(robot, path, template, draft))
        if not flight:
            tether_view(world, robot, template, Path(tether).parent / "heavy", path[0])
    if flight:
        # Record the physics and navigation only. The offline renderer applies
        # this same extrinsic to the simulated poses at the field ping rate.
        for name in ("Cloud", "custom::MultibeamSonarSystem", "gz::sim::systems::Sensors"):
            world.remove(world.find(f"plugin[@name='{name}']"))
        world.remove(world.find("model[@name='floe']"))
    elif date == "plate":
        plate(link)
    else:
        mesh(link, folder, x, y, z, shade=sensors or tether is not None)
        if sensors or tether is not None:
            # Research tiles have no UVs. Their extent differs from the POSIM crop.
            for visual in link.findall("visual"):
                visual.append(ET.fromstring("""<material>
                    <ambient>.12 .29 .38 1</ambient><diffuse>.50 .80 .95 1</diffuse>
                    <specular>0 0 0 1</specular></material>"""))
    ET.ElementTree(root).write(folder / "world.sdf")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdf", type=Path)
    parser.add_argument("date", choices=(*DATES, "plate"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--tether", type=Path, metavar="ICE_SDF",
                        help="Use the installed POSIM ice_survey/ice.sdf.in winch on short routes.")
    parser.add_argument("--data", type=Path, default=Path("data"))
    # POSIM 1.2.0 normalizes zero to stride one in MultibeamSonarSensor.
    parser.add_argument("--ray-skips", type=int, default=1, choices=(0, 1))
    parser.add_argument("--from-hole", action="store_true")
    parser.add_argument("--adjust-depth", action="store_true")
    parser.add_argument("--center-first", action="store_true")
    parser.add_argument("--rtf", type=int, choices=(0, 1, 2, 4),
                        help="Simulation rate target. 0 runs without throttling.")
    parser.add_argument("--current", type=Path)
    parser.add_argument("--compensate-current", action="store_true")
    parser.add_argument("--decision-m", type=int, choices=(1, 4),
                        help="Check the near floe at cruising speed every 1 or 4 m.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sensors", action="store_true", help="film the 5 May ridge with two RGB cameras and sonar")
    mode.add_argument("--flight", action="store_true", help="record motion for offline sonar")
    mode.add_argument("--check", action="store_true", help="two short native validation lanes")
    mode.add_argument("--pilot", choices=("fixed", "width", "adaptive", "depth"))
    mode.add_argument("--edge-probe", choices=EDGE_BOUNDS)
    scene(**vars(parser.parse_args()))
