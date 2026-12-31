"""Runs inside the COLMAP container: photos in, upright undistorted dataset out."""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import geometry
import numpy as np
import pycolmap

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mapper", choices=["incremental", "global", "both"], required=True)
    parser.add_argument("--overlap", type=int, required=True)
    parser.add_argument("--key-every", type=int, required=True)
    parser.add_argument("--max-image-size", type=int, required=True)
    parser.add_argument("--focal-factor", type=float, required=True)
    parser.add_argument("--camera-height", type=float, required=True)
    parser.add_argument("--threads", type=int, required=True)
    parser.add_argument("--seed", type=int, default=1)
    return parser.parse_args()


def log(message: str) -> None:
    print(f"[solve] {message}", flush=True)


def extract(database: Path, args: argparse.Namespace) -> None:
    reader = pycolmap.ImageReaderOptions()
    reader.camera_model = "SIMPLE_RADIAL"
    reader.default_focal_length_factor = args.focal_factor
    options = pycolmap.FeatureExtractionOptions()
    options.use_gpu = False
    options.num_threads = args.threads
    options.max_image_size = args.max_image_size
    pycolmap.extract_features(
        database,
        args.images,
        camera_mode=pycolmap.CameraMode.SINGLE,
        reader_options=reader,
        extraction_options=options,
        device=pycolmap.Device.cpu,
    )


def match(database: Path, names: list[str], args: argparse.Namespace) -> int:
    pairs = geometry.choose_pairs(len(names), args.overlap, args.key_every)
    pair_file = args.out / "pairs.txt"
    pair_file.write_text("".join(f"{names[i]} {names[j]}\n" for i, j in pairs))
    options = pycolmap.FeatureMatchingOptions()
    options.use_gpu = False
    options.num_threads = args.threads
    pycolmap.match_image_pairs(
        database,
        matching_options=options,
        pairing_options=pycolmap.ImportedPairingOptions(match_list_path=pair_file),
        device=pycolmap.Device.cpu,
    )
    return len(pairs)


def run_mapper(kind: str, database: Path, args: argparse.Namespace):
    """Return the largest model this mapper found, and how it went."""
    out = args.out / kind
    out.mkdir()
    started = time.monotonic()
    if kind == "incremental":
        options = pycolmap.IncrementalPipelineOptions()
        options.num_threads, options.random_seed = args.threads, args.seed
        models = pycolmap.incremental_mapping(database, args.images, out, options)
    else:
        options = pycolmap.GlobalPipelineOptions()
        options.num_threads, options.random_seed = args.threads, args.seed
        models = pycolmap.global_mapping(database, args.images, out, options)
    result = {"seconds": round(time.monotonic() - started, 2), "models": len(models)}
    if not models:
        return None, result | {"registered": 0}
    best = max(models.values(), key=lambda m: m.num_reg_images())
    result |= {
        "registered": best.num_reg_images(),
        "points": best.num_points3D(),
        "reprojection_error_px": round(best.compute_mean_reprojection_error(), 3),
    }
    return best, result


def pick(candidates: dict[str, tuple]) -> str | None:
    """More placed frames wins; within 2 % the lower reprojection error does."""
    solved = {k: r for k, (model, r) in candidates.items() if model is not None}
    if not solved:
        return None
    most = max(r["registered"] for r in solved.values())
    close = {k: r for k, r in solved.items() if r["registered"] >= 0.98 * most}
    return min(close, key=lambda k: close[k]["reprojection_error_px"])


def poses(model) -> tuple[list, np.ndarray, np.ndarray]:
    images = sorted((model.image(i) for i in model.reg_image_ids()), key=lambda im: im.name)
    rotations = np.stack([im.cam_from_world().rotation.matrix() for im in images])
    centers = np.stack([im.projection_center() for im in images])
    return images, rotations, centers


def write_dataset(model, args: argparse.Namespace) -> dict:
    _, rotations, centers = poses(model)
    points = np.array([p.xyz for p in model.points3D.values()]).reshape(-1, 3)
    placed = geometry.align(rotations, centers, points, args.camera_height)
    model.transform(pycolmap.Sim3d(placed.scale, pycolmap.Rotation3d(placed.rotation), placed.translation))

    upright = args.out / "upright"
    upright.mkdir()
    model.write_binary(upright)
    dataset = args.out / "dataset"
    pycolmap.undistort_images(
        dataset,
        upright,
        args.images,
        output_type="COLMAP",
        jpeg_quality=95,
        num_threads=args.threads,
    )
    # Keep only what a trainer reads; the rest is scaffolding for dense stereo.
    for leftover in ("stereo", "run-colmap-geometric.sh", "run-colmap-photometric.sh"):
        path = dataset / leftover
        shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    final = dataset / "sparse" / "0"
    final.mkdir()
    for file in (dataset / "sparse").glob("*.bin"):
        file.rename(final / file.name)

    clean = pycolmap.Reconstruction(final)
    images, rotations, centers = poses(clean)
    camera = images[0].camera
    frames = [
        {
            "name": image.name,
            "p": [round(float(v), 4) for v in center],
            "q": [round(float(v), 5) for v in geometry.viewer_quaternion(rotation)],
        }
        for image, rotation, center in zip(images, rotations, centers, strict=True)
    ]
    fov_y = 2 * np.degrees(np.arctan2(camera.height / 2, camera.focal_length_y))
    (args.out / "cameras.json").write_text(json.dumps({"fovY": round(float(fov_y), 3), "frames": frames}))
    return {"scale_is_estimated": placed.scale_is_estimated, "fov_y": round(float(fov_y), 2)}


def main() -> int:
    args = parse_args()
    names = sorted(p.name for p in args.images.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    report: dict = {"images": len(names)}
    database = args.out / "database.db"

    started = time.monotonic()
    log(f"finding features in {len(names)} images")
    extract(database, args)
    report["extract_seconds"] = round(time.monotonic() - started, 2)

    started = time.monotonic()
    log("matching images")
    report["pairs"] = match(database, names, args)
    report["match_seconds"] = round(time.monotonic() - started, 2)

    # The global mapper refines intrinsics, so it goes last to leave the others' input alone.
    kinds = ["incremental", "global"] if args.mapper == "both" else [args.mapper]
    candidates = {}
    for kind in kinds:
        log(f"placing cameras with the {kind} mapper")
        candidates[kind] = run_mapper(kind, database, args)
    report["mappers"] = {kind: result for kind, (_, result) in candidates.items()}
    report["chosen"] = chosen = pick(candidates)

    if chosen:
        model = candidates[chosen][0]
        registered = {model.image(i).name for i in model.reg_image_ids()}
        report["registered"] = len(registered)
        report["missing"] = [name for name in names if name not in registered]
        log(f"{chosen}: {len(registered)}/{len(names)} images placed; writing the dataset")
        started = time.monotonic()
        report |= write_dataset(model, args)
        report["dataset_seconds"] = round(time.monotonic() - started, 2)
    (args.out / "report.json").write_text(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
