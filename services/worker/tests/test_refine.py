"""Run inside the solver image, where COLMAP lives. See tests/run.sh."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pycolmap
import refine

LENS = [1280.0, 1280.0, 520.0, 390.0, 0.1, -0.15, 0.001, -0.001]  # its middle is not that of the picture either


class RefineTest(unittest.TestCase):
    def setUp(self):
        self.pretend(pycolmap.CameraModelId.OPENCV, LENS)

    def pretend(self, lens, params, noise=0.0):
        options = pycolmap.SyntheticDatasetOptions()
        options.num_rigs, options.num_frames_per_rig, options.num_points3D = 1, 14, 900
        options.camera_model_id, options.camera_params = lens, params
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "database.db"
        pycolmap.set_random_seed(1)
        with pycolmap.Database.open(self.database) as database:
            self.model = pycolmap.synthesize_dataset(options, database)
            if noise:
                wrong = pycolmap.SyntheticNoiseOptions()
                wrong.point2D_stddev = noise
                pycolmap.synthesize_noise(wrong, self.model, database)
            # What the mapper knows: a lens with one number, and its middle where that of the picture is.
            camera = next(iter(self.model.cameras.values()))
            camera.model, camera.params = pycolmap.CameraModelId.SIMPLE_RADIAL, [1280.0, 512.0, 384.0, 0.0]
            database.update_camera(camera)
        self.truth = {image.name: image.projection_center() for image in map(self.model.image, self.model.reg_image_ids())}

    def refined(self):
        return refine.refine(self.model, self.database, 2, lambda _: None)

    def off(self, model):
        """How far each picture is from where it was, once both maps are laid one on the other."""
        images = list(map(model.image, model.reg_image_ids()))
        found, true = np.array([i.projection_center() for i in images]), np.array([self.truth[i.name] for i in images])
        move = pycolmap.estimate_sim3d(found, true)
        return np.linalg.norm(np.array([move * p for p in found]) - true, axis=1).max() / np.ptp(true, axis=0).max()

    def test_describes_the_lens_in_full(self):
        model, facts = self.refined()
        self.assertGreater(facts["error_before_px"], 1)
        self.assertLess(facts["error_px"], 0.05)
        self.assertEqual(model.num_reg_images(), 14)
        camera = next(iter(model.cameras.values()))
        self.assertLess(abs(camera.mean_focal_length() - 1280), 15)
        self.assertLess(self.off(model), 0.01)

    def test_a_simple_lens_stays_simple(self):
        self.pretend(pycolmap.CameraModelId.SIMPLE_RADIAL, [1280.0, 512.0, 384.0, 0.05], noise=0.5)
        model, facts = self.refined()
        self.assertEqual(facts["lens"], "SIMPLE_RADIAL")
        self.assertEqual(model.num_reg_images(), 14)
        self.assertLess(self.off(model), 0.01)

    def test_pictures_out_of_place_go_back_to_where_they_were(self):
        apart = sorted(map(self.model.image, self.model.reg_image_ids()), key=lambda image: image.name)[:4]
        ids = {image.image_id for image in apart}
        for image in map(self.model.image, self.model.reg_image_ids()):
            for at, spot in enumerate(image.points2D):
                # Each point is either theirs or of the others: nothing says how far one group is from the other.
                if spot.has_point3D() and (image.image_id in ids) != (spot.point3D_id % 3 == 0):
                    self.model.delete_observation(image.image_id, at)
        for image in apart:
            pose = image.cam_from_world()
            self.model.frame(image.frame_id).rig_from_world = pycolmap.Rigid3d(pose.rotation, pose.translation + [0, 0, 1700])

        model, facts = self.refined()
        self.assertEqual(facts["apart"], 4)
        self.assertEqual(facts["back"], 4)
        self.assertEqual(model.num_reg_images(), 14)
        self.assertLess(self.off(model), 0.01)

    def test_in_a_video_nobody_leaps_away_and_back(self):
        options = pycolmap.SyntheticDatasetOptions()
        options.num_rigs, options.num_frames_per_rig, options.num_points3D = 1, 60, 100
        model = pycolmap.synthesize_dataset(options)
        images = sorted(map(model.image, model.reg_image_ids()), key=lambda image: image.name)
        names = [image.name for image in images]

        def walk(far: dict[int, float]) -> list[str]:
            for i, image in enumerate(images):
                place = np.array([0.1 * i + far.get(i, 0.0), 1.5, 0.3 * np.sin(i / 5)])
                model.frame(image.frame_id).rig_from_world = pycolmap.Rigid3d(pycolmap.Rotation3d(), -place)
            return sorted(model.image(i).name for i in refine.leaps(model, names))

        self.assertEqual(walk({}), [])
        self.assertEqual(walk({20: 0.3}), [], "a long step is only a long step")
        self.assertEqual(walk({30: 22.0, 31: 6.8, 32: 1.9, 33: 20.0}), names[30:34])
        self.assertEqual(walk({0: 9.0, 1: 9.0, 59: -40.0}), [names[0], names[1], names[59]])
        self.assertEqual(walk({i: 30.0 for i in range(40, 60)}), [], "half of the walk is for the matches to judge")

    def test_a_lens_that_folds_the_corners_is_not_believed(self):
        camera = pycolmap.Camera.create_from_model_name(1, "OPENCV", 1280.0, 1024, 768)
        self.assertTrue(refine.is_sane(camera, 1280.0))
        camera.params = LENS
        self.assertTrue(refine.is_sane(camera, 1280.0))
        self.assertFalse(refine.is_sane(camera, 400.0))
        camera.params = [1280.0, 1280.0, 512.0, 384.0, -2.5, 0.0, 0.0, 0.0]
        self.assertFalse(refine.is_sane(camera, 1280.0))


if __name__ == "__main__":
    unittest.main()
