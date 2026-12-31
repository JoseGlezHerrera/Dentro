"""Run inside the solver image, where COLMAP lives. See tests/run.sh."""

import unittest

import numpy as np
import pycolmap
import solve


class StrayTest(unittest.TestCase):
    def test_a_frame_that_nothing_ties_to_the_rest_goes(self):
        options = pycolmap.SyntheticDatasetOptions()
        options.num_rigs, options.num_frames_per_rig, options.num_points3D = 1, 12, 200
        model = pycolmap.synthesize_dataset(options)
        self.assertEqual(solve.drop_strays(model), 0)

        # What the global mapper does with a frame of a bare wall: it sees next to nothing, and ends up anywhere.
        stray = min(map(model.image, model.reg_image_ids()), key=lambda image: image.name)
        seen = [i for i, point in enumerate(stray.points2D) if point.has_point3D()]
        for i in seen[5:]:
            model.delete_observation(stray.image_id, i)
        frame = model.frame(stray.frame_id)
        frame.rig_from_world = pycolmap.Rigid3d(pycolmap.Rotation3d(), np.array([0, 0, 1700.0]))
        others = {image.name for image in map(model.image, model.reg_image_ids())} - {stray.name}

        self.assertEqual(solve.drop_strays(model), 1)
        self.assertEqual({image.name for image in map(model.image, model.reg_image_ids())}, others)
        _, _, centers = solve.poses(model)
        self.assertLess(np.abs(centers).max(), 100)

    def test_when_everything_is_made_up_nothing_is_left(self):
        options = pycolmap.SyntheticDatasetOptions()
        options.num_rigs, options.num_frames_per_rig, options.num_points3D = 1, 6, 10
        model = pycolmap.synthesize_dataset(options)
        self.assertEqual(solve.drop_strays(model), 6)
        self.assertEqual(model.num_reg_images(), 0)


if __name__ == "__main__":
    unittest.main()
