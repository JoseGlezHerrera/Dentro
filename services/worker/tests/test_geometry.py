"""Run inside the solver image, where numpy lives. See tests/run.sh."""

import unittest

import geometry
import numpy as np


def random_rotation(rng):
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q * np.sign(np.diag(r))
    return q if np.linalg.det(q) > 0 else -q


def look(center, target, pitch=0.0):
    """World-to-camera rotation of a level phone in a Y-up world."""
    forward = target - center
    forward[1] = 0
    forward = forward / np.linalg.norm(forward)
    forward = np.cos(pitch) * forward + np.sin(pitch) * np.array([0.0, 1.0, 0.0])
    right = np.cross(forward, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(forward, right), forward])


def room(rng, count=60):
    """A lap around a 4 x 5 m room at 1.5 m, with the phone tilted down now and then."""
    angles = np.linspace(0, 2 * np.pi, count, endpoint=False)
    centers = np.stack([1.5 * np.cos(angles), np.full(count, 1.5), 2.0 * np.sin(angles)], axis=1)
    centers[:, 1] += rng.normal(0, 0.03, count)
    pitch = np.radians(rng.uniform(-35, 5, count))
    rotations = np.stack([look(c, np.zeros(3), p) for c, p in zip(centers, pitch)])
    floor = np.stack([rng.uniform(-2, 2, 3000), rng.normal(0, 0.01, 3000), rng.uniform(-2.5, 2.5, 3000)], axis=1)
    walls = np.stack([rng.choice([-2.0, 2.0], 3000), rng.uniform(0, 2.6, 3000), rng.uniform(-2.5, 2.5, 3000)], axis=1)
    return rotations, centers, np.concatenate([floor, walls])


class ShiftTest(unittest.TestCase):
    LENS = 0.9  # what the pictures are taken with, which nobody tells

    def pictures(self, rotations, centers, points, middle):
        """What each camera sees of the room, as a phone held upright: where in the picture, and whether it is there."""
        rng = np.random.default_rng(5)
        for rotation, center in zip(rotations, centers, strict=True):
            x, y, z = ((points - center) @ rotation.T).T
            where = self.LENS * np.column_stack([x, y]) / z[:, None] + [middle, 0] + rng.normal(0, 3e-4, (len(z), 2))
            yield where, (z > 0.3) & (abs(where) < [9 / 32, 1 / 2]).all(axis=1)

    def shift(self, rotations, centers, points, guess=0.75, middle=0.0, lying=False):
        rng = np.random.default_rng(6)
        seen = list(self.pictures(rotations, centers, points, middle))
        pairs, first, second = [], [], []
        for i, (a, in_a) in enumerate(seen):
            for j, (b, in_b) in enumerate(seen[i + 1 : i + 6], i + 1):
                both = np.flatnonzero(in_a & in_b)
                if len(both) >= 30:
                    some = rng.choice(both, 30, replace=False)
                    pairs.append((i, j))
                    first.append(a[some])
                    second.append(b[some])
        axes = [1, 0] if lying else [0, 1]
        return geometry.shift(
            np.array(pairs), np.array(first)[..., axes], np.array(second)[..., axes], guess, int(lying)
        )

    def test_tells_walking_from_turning_on_the_spot_without_knowing_the_lens(self):
        rng = np.random.default_rng(3)
        rotations, centers, points = room(rng)
        spot = np.array([0.3, 1.5, 0.2]) + rng.normal(0, 0.01, centers.shape)
        for guess in (0.6, 0.9, 1.3):
            self.assertGreater(self.shift(rotations, centers, points, guess), 20)
            self.assertLess(self.shift(rotations, spot, points, guess), 4)

    def test_a_picture_cut_from_one_of_its_edges_does_not_hide_the_turn(self):
        # The pretend phone makes a 16:9 video out of the top of a 4:3 picture, and turning looked like a walk.
        rng = np.random.default_rng(3)
        rotations, centers, points = room(rng)
        spot = np.array([0.3, 1.5, 0.2]) + rng.normal(0, 0.01, centers.shape)
        for middle, lying in ((-0.094, False), (0.094, False), (0.094, True)):
            self.assertLess(self.shift(rotations, spot, points, middle=middle, lying=lying), 4)
            self.assertGreater(self.shift(rotations, centers, points, middle=middle, lying=lying), 20)

    def test_standing_still_for_most_of_it_does_not_hide_the_turn(self):
        # While nothing moves any lens will do, and taking the wrong one made the turn look like a walk.
        rng = np.random.default_rng(3)
        rotations, _, points = room(rng)
        waits = np.concatenate([np.zeros(80, int), np.arange(12), np.full(80, 11)])
        spot = np.array([0.3, 1.5, 0.2]) + rng.normal(0, 0.002, (len(waits), 3))
        self.assertLess(self.shift(rotations[waits], spot, points), 4)

    def test_says_nothing_when_the_pictures_share_nothing(self):
        rotations, centers, points = room(np.random.default_rng(3))
        self.assertIsNone(geometry.shift(np.array([]), np.array([]), np.array([]), 0.75))
        self.assertIsNone(self.shift(rotations[:4], centers[:4], points))


class AlignTest(unittest.TestCase):
    def test_recovers_upright_metric_room_from_arbitrary_frame(self):
        rng = np.random.default_rng(7)
        rotations, centers, points = room(rng)
        for _ in range(20):
            turn, size, shift = random_rotation(rng), rng.uniform(0.05, 20), rng.normal(0, 10, 3)
            moved = lambda x: size * x @ turn.T + shift
            placed = geometry.align(rotations @ turn.T, moved(centers), moved(points), 1.5)
            result = placed.apply(moved(centers))
            tilt = np.degrees(np.arccos(np.clip((placed.rotation @ turn @ [0, 1, 0])[1], -1, 1)))
            self.assertLess(tilt, 1.0)
            self.assertTrue(placed.scale_is_estimated)
            self.assertAlmostEqual(placed.scale * size, 1.0, delta=0.05)
            self.assertAlmostEqual(np.median(result[:, 1]), 1.5, delta=0.02)
            self.assertAlmostEqual(np.linalg.det(placed.rotation), 1.0, places=6)

    def test_first_camera_faces_minus_z(self):
        rotations, centers, points = room(np.random.default_rng(1))
        placed = geometry.align(rotations, centers, points, 1.5)
        forward = placed.rotation @ rotations[0, 2]
        self.assertAlmostEqual(forward[0], 0, places=6)
        self.assertLess(forward[2], 0)

    def test_sideways_walk_without_turning_still_finds_up(self):
        centers = np.stack([np.linspace(0, 3, 30), np.full(30, 1.4), np.zeros(30)], axis=1)
        rotations = np.stack([look(c, c + np.array([0.0, 0.0, -2.0]), -0.1) for c in centers])
        up = geometry.estimate_up(rotations)
        self.assertGreater(up[1], 0.99)

    def test_without_points_falls_back_to_a_nominal_size(self):
        rotations, centers, _ = room(np.random.default_rng(2))
        placed = geometry.align(rotations, centers * 9, np.empty((0, 3)), 1.5)
        self.assertFalse(placed.scale_is_estimated)
        self.assertAlmostEqual(np.median(placed.apply(centers * 9)[:, 1]), 1.5, places=5)


class QuaternionTest(unittest.TestCase):
    def test_matches_the_rotation_it_came_from(self):
        rng = np.random.default_rng(3)
        for _ in range(200):
            world_to_cam = random_rotation(rng)
            x, y, z, w = geometry.viewer_quaternion(world_to_cam)
            turn = lambda v: v + 2 * np.cross([x, y, z], np.cross([x, y, z], v) + w * np.array(v))
            np.testing.assert_allclose(turn(np.array([0.0, 0, -1])), world_to_cam[2], atol=1e-9)
            np.testing.assert_allclose(turn(np.array([0.0, 1, 0])), -world_to_cam[1], atol=1e-9)


class PairsTest(unittest.TestCase):
    def test_links_neighbours_and_closes_the_loop(self):
        pairs = geometry.choose_pairs(100, overlap=10, key_every=8)
        self.assertIn((0, 1), pairs)
        self.assertIn((40, 50), pairs)
        self.assertIn((0, 96), pairs)
        self.assertEqual(len(pairs), len(set(pairs)))
        self.assertTrue(all(i < j < 100 for i, j in pairs))
        self.assertLess(len(pairs), 100 * 99 // 2 // 4)

    def test_tiny_sets(self):
        self.assertEqual(geometry.choose_pairs(1, 10, 8), [])
        self.assertEqual(geometry.choose_pairs(2, 10, 8), [(0, 1)])


if __name__ == "__main__":
    unittest.main(verbosity=1)
