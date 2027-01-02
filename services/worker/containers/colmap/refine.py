"""Make the map that the mapper found a better one.

The mapper supposes a lens with one number of distortion. A phone's own camera app straightens its pictures and that is
enough, but pictures that come straight from the camera are off by up to a pixel, and a trainer turns that pixel into blur.
Here the lens is described in full. Pictures that nothing ties to the rest, and whose position is made up, leave; and
those that were lost come back if their neighbours say where they were.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pycolmap

LEAST_SHARED = 15  # points two pictures have to share to say anything about where the other one is
LEAST_RIGHT = 8  # two groups that share less are still believed if at least this many matches between them
RIGHT = 0.75  # and this part of all of them fall where they should
MATCHES = 15  # two pictures with fewer verified matches say nothing
MOST_SEEN = 30  # of the pictures that see a point, how many are looked at: a few say the same as all of them
LEAP = 6  # times the usual step between two pictures in a row: nobody who is recording moves that much faster
STRIDE = 0.4  # the same, next to the size of the walk, for those who hardly move most of the time
SHORT = 15  # pictures. A stretch this long is not a leap: whether it is well placed is for the matches to say
LEAST_PAIRS = 60  # matches, without a position yet, with which a lost picture may be placed next to its neighbours
ROUNDS = 8  # times that lost pictures are looked for. Each one that comes back may bring others
WORTH = 0.95  # a lens with more numbers has to leave less than this part of the error, or it only fits the noise
WORST_PIXELS = 3.0  # a point further than this from where it should be is a mistake

Log = Callable[[str], None]


def groups(model: pycolmap.Reconstruction) -> list[list[int]]:
    """The pictures tied by the points they share, largest group first. Between two groups nothing tells the distance."""
    shared: dict[tuple[int, int], int] = defaultdict(int)
    for point in model.points3D.values():
        seen = sorted({element.image_id for element in point.track.elements})
        seen = seen[:: len(seen) // MOST_SEEN + 1]
        for at, one in enumerate(seen):
            for other in seen[at + 1 :]:
                shared[one, other] += 1
    leader = {i: i for i in model.reg_image_ids()}

    def lead(i: int) -> int:
        while leader[i] != i:
            leader[i] = leader[leader[i]]
            i = leader[i]
        return i

    for (one, other), count in shared.items():
        if count >= LEAST_SHARED:
            leader[lead(one)] = lead(other)
    found = defaultdict(list)
    for i in leader:
        found[lead(i)].append(i)
    return sorted(found.values(), key=len, reverse=True)


def agreement(model: pycolmap.Reconstruction, group: dict[int, int], database: Path) -> dict[tuple[int, int], np.ndarray]:
    """For each two groups, how many of the matches between their pictures fall where they should, and out of how many.

    Few points are shared when somebody crosses a door or turns in front of a bare wall. Then this says whether the groups
    are well placed: what one of them knows has to be seen by the other just where it says.
    """
    camera = next(iter(model.cameras.values()))
    found: dict[tuple[int, int], np.ndarray] = defaultdict(lambda: np.zeros(2, int))
    with pycolmap.Database.open(database) as matches:
        pairs, geometries = matches.read_two_view_geometries()
    for pair, geometry in zip(pairs, geometries, strict=True):
        one, other = pycolmap.pair_id_to_image_pair(pair)
        if group.get(one) == group.get(other) or one not in group or other not in group or len(geometry.inlier_matches) < MATCHES:
            continue
        ends = model.image(one), model.image(other)
        for (known, seen), at in ((ends, (0, 1)), (ends[::-1], (1, 0))):
            spots = [(known.points2D[int(m[at[0]])], seen.points2D[int(m[at[1]])].xy) for m in geometry.inlier_matches]
            for spot, xy in spots:
                if spot.has_point3D():
                    said = camera.img_from_cam(seen.cam_from_world() * model.points3D[spot.point3D_id].xyz)
                    right = said is not None and np.linalg.norm(said - xy) < WORST_PIXELS
                    found[min(group[one], group[other]), max(group[one], group[other])] += (right, 1)
    return found


def apart(model: pycolmap.Reconstruction, database: Path) -> list[int]:
    """The pictures whose place nothing confirms: those of other groups than the largest."""
    found = groups(model)
    if len(found) < 2:
        return []
    said = agreement(model, {i: number for number, group in enumerate(found) for i in group}, database)
    believed, before = {0}, 0
    while len(believed) > before:
        before = len(believed)
        for number in set(range(len(found))) - believed:
            ties = [said[min(number, k), max(number, k)] for k in believed]
            right, out_of = np.sum(ties, axis=0)
            if right >= LEAST_RIGHT and right >= RIGHT * out_of:
                believed.add(number)
    return [i for number in set(range(len(found))) - believed for i in found[number]]


def leaps(model: pycolmap.Reconstruction, names: list[str]) -> list[int]:
    """The pictures of a video that are far from the ones taken right before and after them.

    When the phone turns without moving, the points it sees say which way it looks and not where it is. They tie the picture
    to the rest all the same, and it may end up at the other end of the street for a second.
    """
    turn = {name: number for number, name in enumerate(names)}
    images = sorted(map(model.image, model.reg_image_ids()), key=lambda image: turn[image.name])
    if len(images) < SHORT:
        return []
    at = np.array([turn[image.name] for image in images])
    places = np.array([image.projection_center() for image in images])

    def step(one: int, other: int) -> float:
        return float(np.linalg.norm(places[one] - places[other])) / abs(int(at[one] - at[other]))

    steps = np.array([step(i - 1, i) for i in range(1, len(images))])
    size = np.median(np.linalg.norm(places - np.median(places, axis=0), axis=1))
    most = max(LEAP * float(np.median(steps)), STRIDE * float(size))
    stretches = np.split(np.arange(len(images)), np.flatnonzero(steps > most) + 1)
    kept = [i for stretch in stretches if len(stretch) >= SHORT for i in stretch]
    if not kept:
        return []
    for stretch in sorted((s for s in stretches if len(s) < SHORT), key=len, reverse=True):
        before, after = [i for i in kept if i < stretch[0]], [i for i in kept if i > stretch[-1]]
        beside = [(i, stretch[0]) for i in before[-1:]] + [(i, stretch[-1]) for i in after[:1]]
        if all(step(one, other) <= most for one, other in beside):
            kept = sorted([*kept, *stretch])
    return [images[i].image_id for i in set(range(len(images))) - set(kept)]


def drop_misplaced(model: pycolmap.Reconstruction, database: Path, video: list[str] | None) -> int:
    """Takes out the pictures that are not where they were taken, as far as anybody can tell. Says how many."""
    wrong = apart(model, database)
    for i in wrong:
        model.deregister_frame(model.image(i).frame_id)
    far = leaps(model, video) if video else []
    for i in far:
        model.deregister_frame(model.image(i).frame_id)
    return len(wrong) + len(far)


def error(model: pycolmap.Reconstruction) -> float:
    """How far a typical point is from where the map says, in pixels."""
    camera = next(iter(model.cameras.values()))
    off = []
    for image in map(model.image, model.reg_image_ids()):
        seen = [(p.xy, model.points3D[p.point3D_id].xyz) for p in image.points2D if p.has_point3D()]
        if not seen:
            continue
        spots, points = (np.array(part) for part in zip(*seen, strict=True))
        pose = image.cam_from_world()
        said = np.asarray(camera.img_from_cam(points @ pose.rotation.matrix().T + pose.translation)).reshape(-1, 2)
        off.append(np.linalg.norm(spots - said, axis=1))
    return float(np.nanmedian(np.concatenate(off))) if off else float("inf")


def describe(camera: pycolmap.Camera, kind: str) -> None:
    """The same lens with room for more curves: OPENCV has four numbers of distortion, and FULL_OPENCV eight."""
    bends = list(camera.params[camera.extra_params_idxs()])
    if camera.model.name == "SIMPLE_RADIAL":
        bends = [bends[0], 0.0, 0.0, 0.0]
    focal, middle = camera.mean_focal_length(), (camera.principal_point_x, camera.principal_point_y)
    camera.model = pycolmap.CameraModelId.__members__[kind]
    bends = (bends + [0.0] * 8)[: 8 if kind == "FULL_OPENCV" else 4]
    camera.params = [focal, focal, *middle, *bends]


def is_sane(camera: pycolmap.Camera, focal: float) -> bool:
    """A lens that fits the points may still be absurd where there are none, and the corners of the pictures would fold."""
    if not np.isfinite(camera.params).all() or not 0.5 < camera.mean_focal_length() / focal < 2:
        return False
    across, down = camera.width, camera.height
    middle = np.array([camera.principal_point_x, camera.principal_point_y])
    if np.abs(middle - [across / 2, down / 2]).max() > 0.15 * max(across, down):
        return False
    # Along each way out of the middle, further in the world has to be further in the picture.
    for corner in np.array([[0, 0], [across, 0], [0, down], [across, down]], dtype=float):
        end = (corner - middle) / camera.mean_focal_length() * 1.1
        steps = np.linspace(0, 1, 60)[:, None] * end
        shown = np.asarray(camera.img_from_cam(np.column_stack([steps, np.ones(len(steps))])))
        if not (np.diff(np.linalg.norm(shown - middle, axis=1)) > 0).all():
            return False
    return True


def adjust(model: pycolmap.Reconstruction, threads: int, rounds: int) -> None:
    """Move pictures, points and lens together until they agree. Mistaken matches count less the further they are."""
    options = pycolmap.BundleAdjustmentOptions()
    options.refine_principal_point = next(iter(model.cameras.values())).model.name != "SIMPLE_RADIAL"
    options.print_summary = False
    options.ceres.use_gpu = False
    options.ceres.loss_function_type = pycolmap.LossFunctionType.CAUCHY
    options.ceres.solver_options.max_num_iterations = rounds
    options.ceres.solver_options.function_tolerance = 1e-5
    options.ceres.solver_options.num_threads = threads
    pycolmap.bundle_adjustment(model, options)


def recover(mapper: pycolmap.IncrementalMapper, threads: int) -> int:
    """Place the pictures that were lost, from the points they see or else from what they share with others."""
    model, seen = mapper.reconstruction, mapper.observation_manager
    options = pycolmap.IncrementalMapperOptions()
    options.num_threads, options.max_reg_trials, options.max_extra_param = threads, 50, 1e9
    options.abs_pose_refine_focal_length = options.abs_pose_refine_extra_params = False
    # Somebody who turns on the spot sees the same things from almost the same place. Those points are not good for telling
    # how far things are, but they do tell which way the next picture looks.
    points = pycolmap.IncrementalTriangulatorOptions()
    points.ignore_two_view_tracks, points.min_angle, points.max_extra_param = False, 0.5, 1e9
    mapper.retriangulate(points)
    mapper.complete_and_merge_tracks(points)
    back = 0
    for _ in range(ROUNDS):
        new = 0
        lost = [i for i in model.images if not model.image(i).has_pose]
        for i in sorted(lost, key=seen.num_visible_points3D, reverse=True):
            placed = seen.num_visible_points3D(i) >= LEAST_SHARED and mapper.register_next_image(options, i)
            if not placed and seen.num_visible_correspondences(i) >= LEAST_PAIRS:
                placed = mapper.register_next_structure_less_image(options, i)
            if not placed:
                continue
            mapper.triangulate_image(points, i)
            if model.image(i).num_points3D < LEAST_SHARED:
                seen.deregister_frame(model.image(i).frame_id)
            else:
                new += 1
        if not new:
            break
        back += new
        adjust(model, threads, 8)
    options.filter_max_reproj_error, options.filter_min_tri_angle = WORST_PIXELS, 0.5
    mapper.filter_points(options)
    return back


def put_back(model: pycolmap.Reconstruction, before: pycolmap.Reconstruction) -> None:
    """Undo an adjustment that went wrong."""
    for i in before.reg_frame_ids():
        model.frame(i).rig_from_world = before.frame(i).rig_from_world
    for i, point in before.points3D.items():
        model.points3D[i].xyz = point.xyz
    camera, old = next(iter(model.cameras.values())), next(iter(before.cameras.values()))
    camera.model = old.model
    camera.params = old.params


def refine(
    model: pycolmap.Reconstruction, database: Path, threads: int, log: Log, video: list[str] | None = None
) -> tuple[pycolmap.Reconstruction, dict]:
    """Returns the better map, and what changed. `video` has the names of all the pictures in a row, if they come from one."""
    facts = {"apart": drop_misplaced(model, database, video), "error_before_px": round(error(model), 3)}
    with pycolmap.Database.open(database) as matches:
        cache = pycolmap.DatabaseCache.create(matches, pycolmap.DatabaseCacheOptions())
    mapper = pycolmap.IncrementalMapper(cache)
    mapper.begin_reconstruction(model)
    better = mapper.reconstruction
    camera = next(iter(better.cameras.values()))
    focal = camera.mean_focal_length()
    adjust(better, threads, 30)
    safe, left = pycolmap.Reconstruction(better), error(better)
    for kind in ("OPENCV", "FULL_OPENCV"):
        describe(camera, kind)
        adjust(better, threads, 30)
        if not is_sane(camera, focal) or error(better) > WORTH * left:
            put_back(better, safe)
            break
        safe, left = pycolmap.Reconstruction(better), error(better)
    facts["back"] = recover(mapper, threads)
    adjust(better, threads, 30)
    final = pycolmap.Reconstruction(better)
    mapper.end_reconstruction(False)
    facts["apart_later"] = drop_misplaced(final, database, video)
    drop_misplaced(safe, database, video)  # or going back to it would bring back what has just been found out of place
    if not is_sane(next(iter(final.cameras.values())), focal) or final.num_reg_images() < safe.num_reg_images():
        final, facts["back"] = safe, 0
    facts |= {"lens": next(iter(final.cameras.values())).model.name, "error_px": round(error(final), 3)}
    log(
        f"the lens as {facts['lens']} leaves {facts['error_px']} pixels instead of {facts['error_before_px']}; "
        f"{facts['apart']} images out of place, {facts['back']} back"
    )
    return final, facts
